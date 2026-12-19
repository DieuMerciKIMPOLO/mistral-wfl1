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

## Lancement direct

Aucun formulaire, payload ou `run_id` n’est nécessaire. Le workflow analyse automatiquement **tous les fichiers du répertoire `examples/logs/`**, relatif à la racine du projet.

- `run_id` est généré automatiquement sous la forme `run-<UUID>` ;
- l’analyse LLM utilise le modèle configuré par `SPARKLOG_FIX_MODEL` (`mistral-large-latest` par défaut) ;
- les notifications sont désactivées par défaut ;
- le rapport Markdown et JSON est généré automatiquement.

Des exemples sont fournis dans `examples/logs/` : un log `KO` avec une erreur OOM et un log `Okay`. Tu peux ajouter tes propres logs dans ce répertoire.

Le rapport contient un tableau **`Date | Log | Statut | Cause | Solution`** avec une ligne par fichier :

- `Okay` si aucune erreur n’est détectée ;
- `KO` si une erreur est détectée, avec la cause et une solution dans les colonnes correspondantes ;
- la date correspond au dernier enregistrement daté du fichier, ou `Non daté` si aucun timestamp n’est présent.

La lecture du répertoire n’est pas récursive et est limitée à 100 fichiers.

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
  --input '{}'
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
