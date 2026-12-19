# SparkLog Fix

SparkLog Fix est un workflow Mistral Workflows qui analyse les logs d’un traitement **PySpark**, propose une cause probable et un patch, puis génère un rapport **Markdown et JSON** avec un tableau de statut par log.

Le patch est toujours une **proposition** : il n’est jamais appliqué automatiquement et reste en attente de validation humaine.

## Fonctionnalités

- collecte de logs Spark driver/executors depuis des fichiers locaux, un répertoire ou des logs inline ;
- normalisation, corrélation des identifiants Spark et masquage des secrets ;
- diagnostic initial par règles PySpark, puis analyse structurée par LLM ;
- proposition de patch avec diff, fichiers impactés, tests, risques et retour arrière ;
- rapport Markdown et JSON ;
- sortie compatible avec la publication Vibe et le rapport affiché dans le chat ;
- notifications optionnelles par webhooks internes e-mail/SMS.

## Architecture

```text
Logs Spark / répertoire / logs inline
→ collect_logs
→ diagnose_with_rules
→ read_repository_context (optionnel)
→ analyze_with_llm (optionnel)
→ merge_diagnosis
→ generate_report
→ send_notifications (optionnel)
→ build_output
```

Le workflow est défini dans `apps/worker/src/worker/workflows/sparklog_fix.py` et est découvert automatiquement par le worker.

## Configuration

Le workflow utilise la clé Mistral déjà configurée pour le worker (`MISTRAL_API_KEY`). Les settings suivants sont déclarés dans `packages/py/env/src/env/sparklog_fix.py` et dans `.env.example`.

| Variable | Défaut | Usage |
|---|---|---|
| `SPARKLOG_FIX_MODEL` | `mistral-large-latest` | Modèle utilisé pour l’analyse LLM |
| `SPARKLOG_FIX_REPORT_DIR` | `reports` | Dossier des rapports quand `report_path` est absent |
| `SPARKLOG_FIX_EMAIL_WEBHOOK_URL` | non défini | Webhook interne d’e-mail |
| `SPARKLOG_FIX_SMS_WEBHOOK_URL` | non défini | Webhook interne de SMS |
| `SPARKLOG_FIX_EMAIL_FROM` | non défini | Expéditeur inclus dans le payload e-mail |
| `SPARKLOG_FIX_EMAIL_TO` | vide | Destinataires e-mail séparés par virgules ou points-virgules |
| `SPARKLOG_FIX_SMS_TO` | vide | Destinataires SMS séparés par virgules ou points-virgules |

Les valeurs locales se configurent dans `.env`, qui n’est pas commité.

## Entrée du workflow

Exemple avec des fichiers de logs :

```json
{
  "run_id": "job-123",
  "log_paths": ["/var/log/spark/driver.log"],
  "repository_path": "/workspace/my-app",
  "report_path": "reports/job-123.md",
  "use_llm": true,
  "notify": false
}
```

Pour un test sans fichier, utiliser `inline_logs` :

```json
{
  "run_id": "demo",
  "inline_logs": {
    "driver.log": "2026-01-01T00:00:00Z ERROR Executor: java.lang.OutOfMemoryError: Java heap space"
  },
  "use_llm": false,
  "notify": false,
  "report_path": "reports/demo.md"
}
```

## Lecture d’un répertoire de logs

Des exemples sont fournis dans `examples/logs/` : un log `KO` avec une erreur OOM et un log `Okay`. Tu peux remplacer ces fichiers ou indiquer ton propre répertoire avec `logs_directory` :

```json
{
  "logs_directory": "examples/logs",
  "use_llm": true,
  "model": "mistral-large-latest",
  "notify": false
}
```

Cet exemple utilise le modèle `mistral-large-latest`. Pour un test hors ligne sans appel LLM, conserve `use_llm: false`. Le champ `run_id` est facultatif : s’il est absent, le workflow génère automatiquement un identifiant `run-<UUID>`.

Le rapport contient un tableau **`Date | Log | Statut | Cause | Solution`** avec une ligne par fichier :

- `Okay` si aucune erreur n’est détectée ;
- `KO` si une erreur est détectée, avec la cause et une solution dans les colonnes correspondantes ;
- la date correspond au dernier enregistrement daté du fichier, ou `Non daté` si aucun timestamp n’est présent.

La lecture du répertoire n’est pas récursive et est limitée à 100 fichiers.

Champs principaux :

- `run_id` : identifiant du job analysé ; généré automatiquement sous la forme `run-<UUID>` s’il est absent ;
- `log_paths` : fichiers de logs locaux ;
- `logs_directory` : répertoire contenant les fichiers de logs à analyser ;
- `inline_logs` : association nom de source → contenu des logs ;
- `repository_path` : dépôt PySpark à lire pour contextualiser le patch ;
- `report_path` : chemin du rapport Markdown ; le JSON est écrit à côté avec l’extension `.json` ;
- `use_llm` : active l’analyse LLM ; `false` utilise uniquement les règles ;
- `model` : remplace le modèle par défaut pour cette exécution ;
- `notify` : active les webhooks e-mail/SMS configurés.

## Publication dans Vibe

La sortie du workflow est un `ChatAssistantWorkflowOutput`, compatible avec **Publish in Vibe**. Après avoir commité, poussé puis déployé avec `mistral deploy`, vous pouvez publier le workflow comme assistant dans Vibe.

Le rapport Markdown est inclus dans la réponse du chat et dans un canvas en lecture seule. Les chemins des fichiers Markdown et JSON, le diagnostic et les notifications sont également disponibles dans `structuredContent`. Le rapport reste ainsi lisible dans le chat même si les fichiers sont stockés sur le worker.

## Démarrage local

```bash
bun run install-all
mistral apps dev --filter worker --json
```

Le worker enregistre le workflow `sparklog_fix`.

## Test rapide offline

Depuis `apps/worker` :

```bash
uv run --all-packages python ../../.agents/skills/capability-workflows/scripts/test_workflow.py \
  src/worker/workflows/sparklog_fix.py \
  --input '{"run_id":"demo","inline_logs":{"driver.log":"2026-01-01T00:00:00Z ERROR Executor: java.lang.OutOfMemoryError: Java heap space"},"use_llm":false,"notify":false,"report_path":"reports/demo.md"}'
```

## Vérifications

```bash
bunx nx run worker:check
bunx nx run worker:semgrep
bun run check
```

Les tests SparkLog Fix sont dans `apps/worker/tests/test_sparklog_fix.py` et ne nécessitent pas d’appel LLM réel : le chemin LLM est simulé dans les tests.

## Webhooks de notification

Lorsque `notify` est vrai, le workflow appelle les URL configurées avec une requête HTTP POST JSON.

Payload e-mail :

```json
{
  "channel": "email",
  "run_id": "job-123",
  "from": "sparklog@example.com",
  "to": ["data@example.com"],
  "subject": "SparkLog Fix — job-123",
  "report_markdown": "# SparkLog Fix — job-123",
  "report_path": "reports/job-123.md"
}
```

Payload SMS :

```json
{
  "channel": "sms",
  "run_id": "job-123",
  "to": ["+33600000000"],
  "message": "SparkLog Fix job-123: high — Cause courte Rapport: reports/job-123.md"
}
```

Sans URL configurée, le canal correspondant est marqué `skipped`. Les destinataires ne sont pas passés dans l’entrée du workflow.

## Sécurité et limites

- les logs et le code lu sont masqués avant d’être transmis au LLM ;
- les logs sont bornés en taille et en nombre d’enregistrements ;
- seuls des fichiers `.py` sont lus dans le dépôt, avec une limite de fichiers et de taille ;
- pour la production, activer le chiffrement des payloads Workflows si les rapports contiennent des données sensibles ;
- le MVP lit des fichiers locaux ou des logs inline ; les collecteurs object storage/API sont à ajouter ;
- l’application du patch et la création de PR restent des extensions soumises à validation humaine.
