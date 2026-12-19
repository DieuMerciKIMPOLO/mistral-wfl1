# 📚 Documentation de l Application my-app

> **Mistral Apps Workspace** — Worker de Workflows Mistral

---

## 📋 Table des Matières

1. [Vue d'Ensemble](#vue-densemble)
2. [Structure Racine](#structure-racine)
3. [Fichiers de Configuration](#fichiers-de-configuration)
4. [Dossier `apps/`](#dossier-apps)
5. [Dossier `packages/`](#dossier-packages)
6. [Dossier `deploy/`](#dossier-deploy)
7. [Dossier `tools/`](#dossier-tools)
8. [Dossiers Cachés](#dossiers-cachés)
9. [Workflows Mistral](#workflows-mistral)
10. [Exposition en API](#exposition-en-api)
11. [Architecture Globale](#architecture-globale)

---

## 🌟 Vue d'Ensemble

**my-app** est une application **Mistral Apps** qui sert de **worker de workflows Mistral**. C'est un workspace monorepo combinant :

- **Backend Python** (uv workspace) : worker de workflows, configuration typée, utilitaires
- **Frontend/Tooling** (Bun + NX) : build, tests, orchestration

```
┌─────────────────────────────────────────────────────────────┐
│                      my-app                                  │
│              (Mistral Apps Workspace)                        │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│   ┌─────────────┐      ┌─────────────┐                      │
│   │   apps/     │      │  packages/  │                      │
│   │  worker/    │      │    py/      │                      │
│   │             │      │             │                      │
│   │  Worker     │      │  env +      │                      │
│   │  Python     │      │  utils/     │                      │
│   └─────────────┘      └─────────────┘                      │
│                                                              │
│   ┌─────────────┐      ┌─────────────┐                      │
│   │   deploy/   │      │   tools/    │                      │
│   │  Docker     │      │  Scripts    │                      │
│   └─────────────┘      └─────────────┘                      │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

---

## 📁 Structure Racine

```
my-app/
├── 📄 package.json              # Config Bun/Node.js
├── 📄 pyproject.toml            # Config Python/uv racine
├── 📄 bunfig.toml               # Config Bun
├── 📄 nx.json                   # Config NX (monorepo)
├── 📄 mistral.json              # Config app Mistral
├── 📄 .python-version           # Version Python (3.14)
├── 📄 .env                      # Variables d'environnement (local)
├── 📄 .env.example              # Template .env
├── 📄 .gitignore                # Fichiers ignorés par Git
├── 📄 .dockerignore             # Fichiers exclus de Docker
├── 📄 .nxignore                 # Exclusions NX
├── 📄 bun.lock                  # Lockfile Bun
├── 📄 uv.lock                   # Lockfile uv
├── 📄 README.md                 # Readme
├── 📄 AGENTS.md                 # Instructions pour agents IA
│
├── 📂 apps/                     # Applications
│   └── worker/                  # Worker Python principal
│
├── 📂 packages/                 # Packages partagés
│   └── py/                      # Packages Python
│       ├── env/                 # Configuration typée
│       └── utils/               # Utilitaires
│
├── 📂 deploy/                   # Configuration déploiement
│   └── docker/                  # Docker
│
├── 📂 tools/                    # Scripts utilitaires
│
├── 📂 .agents/                  # Skills agents IA
├── 📂 .mistral/                 # Config CLI Mistral
└── 📂 .git/                     # Repository Git
```

---

## 📄 Fichiers de Configuration

### package.json

Configuration Bun/Node.js du workspace.

| Champ | Description |
|-------|-------------|
| `workspaces.packages` | Glob patterns : `apps/*`, `packages/ts/*` |
| `scripts.build` | `nx run-many --target=build` |
| `scripts.test` | `nx run-many --target=test` |
| `scripts.check` | Build + checks de tous les projets |
| `scripts.install-all` | `bash tools/install.sh` |
| `dependencies` | `@mistralai-capabilities/*` (backend-workflows, base-core, deployment-apps) |
| `packageManager` | `bun@1.4.4` (version pinnée) |

### pyproject.toml

Configuration Python/uv racine.

| Section | Description |
|---------|-------------|
| `dependencies` | Capabilities Mistral installées |
| `tool.uv.workspace` | Members : `apps/worker`, `packages/py/*` |
| `tool.uv.index-strategy` | `first-index` (anti dependency-confusion) |
| `tool.uv.exclude-newer` | `2 days` (quarantine les nouvelles releases) |
| `tool.uv.constraint-dependencies` | Planchers de sécurité (dnspython, soupsieve, semver) |
| `tool.uv.required-environments` | macOS arm64, linux x86_64, linux aarch64 |

### bunfig.toml

Configuration Bun.

| Setting | Valeur | Description |
|---------|--------|-------------|
| `linker` | `hoisted` | Hoiste les dépendances à la racine |
| `minimumReleaseAge` | `172800` | 2 jours de quarantine |
| `install.scopes` | `@mistralai-capabilities` → npmjs | Registry pour les capabilities |
| `install.scopes` | `@mistral` → `127.0.0.1:0` | Bloque les packages Mistral publics |

### nx.json

Configuration NX (orchestration monorepo).

```json
{
  "targetDefaults": {
    "build": { "dependsOn": ["^build"], "cache": true },
    "test": { "dependsOn": ["^build"], "cache": false },
    "dev": { "cache": false }
  }
}
```

### mistral.json

Configuration de l'application Mistral.

| Champ | Valeur | Description |
|-------|--------|-------------|
| `name` | `my-app` | Nom de l'app |
| `deployment.workflow` | `my-app-worker` | Workflow de déploiement |
| `modules[0].name` | `worker` | Module worker |
| `modules[0].runtime` | `python` | Runtime Python |
| `modules[0].platform` | `workflows` | Plateforme workflows |
| `modules[0].build.dockerfile` | `deploy/docker/Dockerfile.worker` | Dockerfile |

### .env.example

Template expliquant les variables d'environnement :

```bash
# Variables lues par VOTRE code mais non déclarées par une capability
# Format : NOM_VARIABLE=
# La valeur par défaut est dans le code (packages/py/env/src/env/<name>.py)
MY_FEATURE_MODEL=
```

---

## 📂 Dossier `apps/`

### apps/worker/

Module worker Python principal.

```
apps/worker/
├── project.json              # Config NX du projet
├── pyproject.toml            # Config Python du module
├── src/
│   └── worker/
│       ├── __init__.py       # Docstring du package
│       ├── entrypoints/
│       │   ├── __init__.py   # Marqueur de package
│       │   ├── dev.py        # Point d'entrée mode dev
│       │   └── worker.py     # Point d'entrée production
│       └── workflows/
│           └── __init__.py   # Package des workflows métier
└── tests/
    ├── test_graceful_shutdown.py
    └── support/
        └── http_clients.py
```

#### project.json

Définit les targets NX pour le worker :

| Target | Commande | Description |
|--------|----------|-------------|
| `typecheck` | `ty check` | Vérification de types |
| `test` | `pytest` | Tests unitaires |
| `check` | dependsOn typecheck, test | Gate de validation |
| `semgrep` | `semgrep --config ...` | Linting de sécurité |

#### pyproject.toml (worker)

Dépendances du module worker :

```toml
dependencies = [
    "utils",                    # Package utils local
    "env",                      # Package env local
    "mistralai>=3.6.0",        # SDK Mistral
    "mistralai-workflows[mistralai]>=4.0.2,<5.0.0",
    "pydantic>=2.14.1",
    "structlog>=25.5.0",
]
```

#### src/worker/entrypoints/dev.py

Point d'entrée pour le **mode développement** :

```python
"""Serve the worker, restarting it when the code it serves changes."""
```

- Lance le worker avec **rechargement automatique** quand le code change
- Utilise `serve()` de `mistralai_capabilities.workflows.dev`
- Surveille `apps/worker/src` et `packages/py`

#### src/worker/entrypoints/worker.py

Point d'entrée pour la **production** :

```python
"""Discover every workflow class in the `worker.workflows` package and serve them."""
```

- Découvre toutes les classes de workflows dans `worker.workflows`
- Les sert via `run_worker()`
- N'installe **pas** de handler SIGTERM (c'est le SDK qui s'en charge)

#### src/worker/workflows/__init__.py

```python
"""All workflows of this app go in modules of this package; the worker discovers and serves them."""
```

> 💡 **C'est ici que vous ajoutez vos workflows métier !**

#### tests/test_graceful_shutdown.py

Test vérifiant que le entrypoint n'installe pas de handler SIGTERM (responsabilité du SDK).

#### tests/support/http_clients.py

Helper pour patcher les clients HTTP (httpx et httpx2) dans les tests.

---

## 📂 Dossier `packages/`

### packages/py/env/

Package de **configuration typée** (settings) pour l'application.

```
packages/py/env/
├── pyproject.toml
├── src/
│   └── env/
│       ├── __init__.py           # Exports publics
│       ├── _base.py              # BaseEnv (classe de base)
│       ├── _mistral_secrets.py   # Secrets du workspace Mistral
│       ├── app.py                # Identité de l'app
│       ├── gateway.py            # URL du gateway
│       ├── logging.py            # Settings logging
│       ├── mistral.py            # Settings API Mistral
│       ├── telemetry.py          # Settings telemetry OTLP
│       ├── workflows.py          # Settings workflows
│       └── py.typed              # Marquage typé (PEP 561)
└── tests/
    ├── test_deployed_app_name.py
    └── test_root_dotenv.py
```

#### src/env/_base.py

Classe de base `BaseEnv` qui :

- Charge le `.env` racine (sans override des variables d'environnement)
- Supporte les **secrets du workspace** Mistral
- Traite les valeurs vides comme "non définies"

```python
class BaseEnv(BaseSettings):
    """Shared BaseSettings base for the per-service env modules."""
```

#### src/env/_mistral_secrets.py

Source de settings qui lit les **secrets du workspace** Mistral (console.mistral.ai/secrets).

- activé par `MISTRAL_SECRETS_ENABLED=true`
- Un setting marqué `WorkspaceSecret` est rempli depuis le workspace si non défini localement
- Les variables d'environnement et `.env` ont toujours la priorité

#### src/env/app.py

Settings pour l'**identité de l'application** :

| Setting | Description |
|---------|-------------|
| `app_name` | Nom de l'app (défaut: `app-workspace`) |
| `public_origin` | URL publique injectée par Mistral Apps |
| `deployed_app_name()` | Fonction pour lire le nom depuis `DEPLOYMENT_NAME` |

#### src/env/gateway.py

Settings pour l'URL du **gateway Mistral Apps** :

```python
apps_proxy_url: str | None = Field(
    default=None,
    validation_alias=AliasChoices("__APPS_PROXY_URL", "__SPACES_PROXY_URL"),
)
```

#### src/env/logging.py

Settings pour le **logging** :

| Setting | Type | Défaut |
|---------|------|--------|
| `log_level` | `str` | `"INFO"` |
| `log_format` | `Literal["json", "console"]` | `"console"` |

#### src/env/mistral.py

Settings pour l'**API Mistral** :

| Setting | Type | Description |
|---------|------|-------------|
| `mistral_api_key` | `str \| None` | Clé API Mistral |
| `mistral_base_url` | `str \| None` | URL de base (défaut: API publique) |

#### src/env/telemetry.py

Settings pour la **telemetry OTLP** :

| Setting | Défaut | Description |
|---------|--------|-------------|
| `telemetry_endpoint` | `https://api.mistral.ai/telemetry/v1/logs` | Endpoint OTLP |
| `telemetry_service_name` | `app-workspace` | Nom du service |
| `telemetry_enabled` | `True` | Active/désactive l'export |
| `telemetry_export_timeout_seconds` | `5.0` | Timeout d'export |
| `otel_metrics_endpoint` | `None` | Endpoint metrics (None = désactivé) |

#### src/env/workflows.py

Settings pour les **workflows** :

| Setting | Description |
|---------|-------------|
| `workflows_base_url` | URL de l'API workflows |
| `deployment_name` | Nom du déploiement worker |
| `workflows_deployment_name` | Override du deployment name |

### packages/py/utils/

Package d'**utilitaires partagés** (logging, clients Mistral, telemetry).

```
packages/py/utils/
├── pyproject.toml
├── src/
│   └── utils/
│       ├── __init__.py
│       ├── logging.py            # Configuration structlog
│       ├── mistral.py            # Clients SDK Mistral
│       ├── telemetry.py          # Export OTLP evaluations
│       └── py.typed
└── tests/
    └── test_mistral.py
```

#### src/utils/logging.py

Configuration **structlog** partagée :

```python
def configure_logging(*, log_level: str = "INFO", log_format: str = "console") -> None:
    """Shared structlog configuration for the generated application."""
```

- Support JSON et console
- Intégration avec uvicorn
- Processors standard (timestamp, logger name, log level, etc.)

#### src/utils/mistral.py

Clients SDK Mistral avec gestion des **credentials** :

| Fonction | Description |
|----------|-------------|
| `mistral_client()` | Client agissant **comme l'app elle-même** |
| `caller_mistral_client()` | Client agissant **pour le caller** (utilisateur) |
| `new_caller_client()` | Client dédié pour un host qui configure ses propres clients |
| `install_caller_credentials()` | Installe un provider de credentials caller |
| `mistral_credential_configured()` | Vérifie si un credential est configuré |
| `mistral_app_token()` | Token bearer de l'app |
| `mistral_api_url()` | URL racine de l'API Mistral |

**Exceptions :**

| Exception | Description |
|-----------|-------------|
| `MistralNotConfiguredError` | Aucun credential configuré |
| `CallerNotAuthenticatedError` | Appel sans credential caller |

**Classes :**

| Classe | Description |
|--------|-------------|
| `CallerCredentials` | NamedTuple (server_url, token) pour le caller |

#### src/utils/telemetry.py

Export **OTLP des résultats d'évaluation GenAI** :

| Fonction | Description |
|----------|-------------|
| `configure_telemetry()` | Installe l'exporter OTLP |
| `shutdown_telemetry()` | Flush les logs en queue |
| `record_evaluation_result()` | Émet un résultat d'évaluation |

```python
record_evaluation_result(
    name="mon-evaluation",
    score_value=0.95,
    score_label="excellent",
    trace_id="...",
    span_id="...",
)
```

---

## 📂 Dossier `deploy/`

### deploy/docker/

Configuration Docker pour le déploiement.

```
deploy/docker/
├── Dockerfile.worker           # Dockerfile multi-stage
└── worker-packages/
    └── install.sh              # Install packages Debian
```

#### Dockerfile.worker

Dockerfile **multi-stage** avec 5 stages :

```
┌─────────────┐
│   build     │  → Build avec uv, installe les dépendances
└──────┬──────┘
       │
       ▼
┌─────────────┐      ┌─────────────┐
│   runtime   │ ───→ │  workflows  │  → Image de production
└─────────────┘      │  (avec      │
                     │   packages  │
                     │  système)   │
                     └─────────────┘

┌─────────────┐      ┌─────────────┐
│ development │ ───→ │workflows-dev│  → Image de développement
└─────────────┘      └─────────────┘
```

| Stage | Description |
|-------|-------------|
| `build` | Build avec uv, cache, normalise les lockfiles |
| `runtime` | Image runtime légère (user non-root) |
| `workflows` | Ajoute les packages Debian nécessaires |
| `development` | Avec dev dependencies |
| `workflows-dev` | Mode dev avec rechargement |

#### worker-packages/install.sh

Installe les packages Debian listés par les capabilities dans `worker-packages/<capability>.txt`.

---

## 📂 Dossier `tools/`

Scripts utilitaires pour le workspace.

| Script | Description |
|--------|-------------|
| **`install.sh`** | Installation du workspace (Bun + uv + dépendances) |
| **`uv.sh`** | Wrapper pour `uv` avec l'environnement correct |
| **`lib.sh`** | Fonctions shell partagées (`skipped`, `require`) |
| **`normalise-lockfiles.sh`** | Normalise les lockfiles pour les builds Docker |

#### install.sh

Script d'installation qui :

1. Installe Bun (version pinnée dans `package.json`)
2. Source `uv.sh` pour l'environnement
3. Exécute `uv sync --all-packages`
4. Exécute `bun install`
5. Installe les pre-commit hooks (si configurés)

#### uv.sh

Wrapper pour `uv` qui configure :

- `UV_EXTRA_INDEX_URL=""` (sécurité)
- `UV_CONCURRENT_DOWNLOADS=4`
- `UV_HTTP_TIMEOUT=120`
- Drop la variable `AGENT` (lue par le SDK workflows)

#### normalise-lockfiles.sh

Normalise `bun.lock` et `uv.lock` pour pointer vers les **registries publics** au lieu des mirrors du développeur. Utilisé dans les builds Docker qui ne peuvent pas accéder au mirror local.

---

## 📂 Dossiers Cachés

### .agents/skills/

Skills pour les agents IA.

```
.agents/skills/
└── capability-workflows/
    ├── SKILL.md
    ├── references/          # Documentation de référence
    ├── scripts/             # Scripts de test et linting
    └── ...
```

### .mistral/

Configuration du CLI Mistral Apps.

| Fichier | Description |
|---------|-------------|
| `capabilities.json` | Capabilities installées (workflows, base/core, deployment/apps) |
| `generated.json` | Fichier généré |
| `registries.json` | Configuration des registries |
| `snapshots/` | Cache local des registries |

---

## ⚙️ Workflows Mistral

### Qu'est-ce qu'un Workflow ?

Un **workflow** est un processus durable et déterministe qui orchestre des **activités** et gère l'état d'exécution. Caractéristiques clés :

- Défense comme classes Python
- Peut tourner de quelques secondes à des années (avec checkpointing)
- Maintient un historique d'exécution complet
- Récupération automatique après échec
- Input/output limités à 2MB
- Timeout si du code Python synchrone CPU-bound dépasse 2 secondes

### Anatomy d'un Workflow

```python
import mistralai.workflows as workflows
from pydantic import BaseModel

# 1. Models Pydantic pour l'input/output
class HelloInput(BaseModel):
    name: str

# 2. Activités (travail non-déterministe : I/O, API, DB)
@workflows.activity()
async def hello_world(name: str) -> dict:
    return {"message": f"Hello, {name}!"}

# 3. Workflow (logique métier déterministe)
@workflows.workflow.define(name="simple_example_workflow")
class SimpleExampleWorkflow:
    @workflows.workflow.entrypoint
    async def run(self, hello: HelloInput) -> dict:
        return await hello_world(hello.name)
```

### Règles de Déterminisme

Les workflows doivent être **déterministes** : mêmes inputs = mêmes commandes.

| ✅ Correct | ❌ Dangerous |
|------------|--------------|
| `workflow.now()` | `datetime.now()` |
| `workflow.uuid4()` | `uuid.uuid4()` |
| `workflow.random()` | `random.random()` |
| Appels d'activités | I/O directe (fichiers, HTTP, DB) |

> 💡 **Toutes les opérations non-déterministes (I/O, API, DB) doivent être dans des `@activity`**

### Initialiser un Workflow

#### Étape 1 : Créer le fichier

Créez `apps/worker/src/worker/workflows/mon_workflow.py` :

```python
import mistralai.workflows as workflows
from pydantic import BaseModel


class MonInput(BaseModel):
    name: str


@workflows.activity()
async def ma_activity(name: str) -> dict:
    return {"message": f"Hello, {name}!"}


@workflows.workflow.define(name="mon_workflow")
class MonWorkflow:
    @workflows.workflow.entrypoint
    async def run(self, data: MonInput) -> dict:
        return await ma_activity(data.name)
```

> ✅ Le worker **auto-découvre** toutes les classes `@workflows.workflow.define` dans `worker.workflows`. Aucune inscription manuelle nécessaire !

#### Étape 2 : Lancer le Worker

Depuis la racine de l'app :

```bash
mistral apps dev --filter worker --json
```

Le worker :
- Lit `MISTRAL_API_KEY` depuis le `.env` racine
- Se connecte à l'API Mistral
- Enregistre vos workflows
- Redémarre automatiquement à chaque modification de fichier `.py`

#### Étape 3 : Tester le Workflow

**Option A : Via la Console Mistral**

1. Ouvrez [https://console.mistral.ai/](https://console.mistral.ai/)
2. Cliquez sur `Workflows` dans la sidebar
3. Sélectionnez votre workflow
4. Lancez-le avec vos inputs

**Option B : Script de test rapide**

```bash
cd apps/worker
uv run --all-packages python ../../.agents/skills/capability-workflows/scripts/test_workflow.py \
  src/worker/workflows/mon_workflow.py \
  --input '{"name": "World"}'
```

---

## 🌐 Exposition en API

### Est-ce possible ?

**Oui, mais pas directement en HTTP REST depuis le worker.** Voici comment ça fonctionne :

```
┌─────────────┐         ┌──────────────┐         ┌─────────────┐
│   Client    │ ──────> │  Mistral     │ ──────> │   Worker    │
│  (Python,   │         │   Apps       │         │ (Workflows) │
│   JS, etc.) │         │   Platform   │         │             │
└─────────────┘         └──────────────┘         └─────────────┘
                              │
                              │ API REST
                              │ (gérée par Mistral)
                              ▼
                       https://api.mistral.ai/v1/workflows
```

### Options d'Exposition

#### Option 1 : API Mistral Workflows (Recommandé)

Les workflows sont automatiquement exposés via l'API Mistral. Vous pouvez les appeler depuis n'importe quel client :

```python
from mistralai import Mistral

client = Mistral(api_key="your-api-key")

# Exécuter un workflow
result = await client.workflows.execute_workflow_and_wait_async(
    workflow_identifier="mon_workflow",
    input={"name": "World"}
)
print(result)
```

**Endpoints disponibles :**

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `POST` | `/v1/workflows/execute` | Exécuter un workflow |
| `GET` | `/v1/workflows` | Lister les workflows |
| `GET` | `/v1/workflows/{id}` | Détails d'un workflow |
| `GET` | `/v1/workflows/executions/{id}` | Statut d'une exécution |
| `POST` | `/v1/workflows/executions/{id}/signal` | Envoyer un signal |
| `POST` | `/v1/workflows/executions/{id}/query` | Interroger l'état |

#### Option 2 : Webhooks (Triggers)

Pour déclencher un workflow depuis un service externe (GitHub, Stripe, etc.) :

```python
# Le workflow est déclenché par un webhook
# Configuré dans la console Mistral ou via l'API
```

#### Option 3 : Scheduling

Planifier des exécutions récurrentes :

```python
from mistralai.workflows.models import ScheduleDefinition

schedule = await client.workflows.schedules.schedule_workflow_async(
    workflow_identifier="mon_workflow",
    schedule=ScheduleDefinition(
        input={"name": "Scheduled"},
        cron_expressions=["0 0 * * *"]  # Tous les jours à minuit
    ),
    schedule_id="daily-mon-workflow"
)
```

### Exemple Complet : Appel depuis une Autre Application

```python
# app_client.py
import os
from mistralai import Mistral
from dotenv import load_dotenv

load_dotenv()

async def call_workflow():
    client = Mistral(api_key=os.environ["MISTRAL_API_KEY"])
    
    # Exécuter et attendre le résultat
    result = await client.workflows.execute_workflow_and_wait_async(
        workflow_identifier="mon_workflow",
        input={"name": "Alice"}
    )
    
    print(f"Résultat : {result}")
    return result

# Exécution
import asyncio
asyncio.run(call_workflow())
```

### Limites et Contraintes

| Contrainte | Valeur |
|------------|--------|
| Taille input/output | 2 MB max |
| Timeout workflow synchrone | 2 secondes (CPU-bound) |
| Exécutions simultanées | Selon le plan Mistral |
| Retention des executions | Selon le plan Mistral |

> ⚠️ **Note** : Le worker ne expose pas d'endpoints HTTP propres. L'exposition passe obligatoirement par la **plateforme Mistral Apps** qui gère l'API REST, l'authentification, et le routing.

---

## 🏗️ Architecture Globale

```
┌─────────────────────────────────────────────────────────────────────┐
│                         my-app                                       │
│                   (Mistral Apps Workspace)                           │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ┌────────────────────┐    ┌────────────────────┐                   │
│  │   apps/worker/     │    │   packages/py/     │                   │
│  │                    │    │                    │                   │
│  │  ┌──────────────┐  │    │  ┌──────────────┐  │                   │
│  │  │ entrypoints/ │  │    │  │     env/     │  │                   │
│  │  │              │  │    │  │              │  │                   │
│  │  │ dev.py       │  │    │  │ Configuration│  │                   │
│  │  │ worker.py    │  │    │  │ typée        │  │                   │
│  │  └──────────────┘  │    │  └──────────────┘  │                   │
│  │  ┌──────────────┐  │    │                    │                   │
│  │  │ workflows/   │  │    │  ┌──────────────┐  │                   │
│  │  │              │  │    │  │    utils/    │  │                   │
│  │  │ Vos workflows│  │    │  │              │  │                   │
│  │  │ ici !        │  │    │  │ Logging      │  │                   │
│  │  └──────────────┘  │    │  │ Mistral      │  │                   │
│  └────────────────────┘    │  │ Clients      │  │                   │
│           │                │  │ Telemetry    │  │                   │
│           │                │  └──────────────┘  │                   │
│           ▼                └────────────────────┘                   │
│  ┌────────────────────┐                                            │
│  │   Mistral          │                                            │
│  │   Workflows        │                                            │
│  │   Platform         │                                            │
│  └────────────────────┘                                            │
│                                                                      │
├─────────────────────────────────────────────────────────────────────┤
│  deploy/docker/  │  tools/  │  .mistral/  │  .agents/              │
│  (Docker)        │  (Scripts)│  (CLI Config)│  (AI Skills)          │
└─────────────────────────────────────────────────────────────────────┘
```

### Flux d'Exécution

```
┌──────────┐     ┌──────────┐     ┌──────────┐     ┌──────────┐
│  Developer│────>│   NX     │────>│   uv/bun │────>│  Worker  │
│          │     │  Tasks   │     │ Install  │     │          │
└──────────┘     └──────────┘     └──────────┘     └────┬─────┘
                                                         │
                        ┌────────────────────┐          │
                        │   Mistral Apps     │◄─────────┘
                        │   Platform         │
                        │   (Workflows)      │
                        └────────────────────┘
```

### Gestion de la Configuration

```
                    ┌─────────────────┐
                    │   Variables     │
                    │  d'Environnement │
                    └────────┬────────┘
                             │
           ┌─────────────────┼─────────────────┐
           │                 │                 │
           ▼                 ▼                 ▼
    ┌──────────┐      ┌──────────┐      ┌──────────┐
    │   .env   │      │  Process │      │ Workspace│
    │  (local) │      │ Environment│     │ Secrets  │
    └────┬─────┘      └────┬─────┘      └────┬─────┘
         │                 │                 │
         └─────────────────┼─────────────────┘
                           │
                           ▼
                    ┌──────────┐
                    │   env/   │
                    │ Package  │
                    │  Settings│
                    └──────────┘
```

**Priorité** (de haut en bas) :
1. Variables d'environnement du process
2. Fichier `.env` racine
3. Secrets du workspace Mistral
4. Valeurs par défaut dans le code

---

## 📊 Résumé

| Dossier/Fichier | Rôle |
|-----------------|------|
| `apps/worker/` | Worker Python qui sert les workflows Mistral |
| `apps/worker/src/worker/workflows/` | **Votre code métier va ici** |
| `packages/py/env/` | Configuration typée (settings) |
| `packages/py/utils/` | Utilitaires (logging, clients Mistral, telemetry) |
| `deploy/docker/` | Configuration Docker pour le déploiement |
| `tools/` | Scripts d'installation et utilitaires |
| `.mistral/` | Configuration du CLI Mistral |
| `package.json` | Configuration Bun/Node.js |
| `pyproject.toml` | Configuration Python/uv |
| `mistral.json` | Configuration de l'app Mistral |

---

> **Documentation générée pour my-app** — Mistral Apps Workspace
> Version : 1.0 | Date : 2024
