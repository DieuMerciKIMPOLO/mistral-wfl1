# SparkLog Fix — demo-001

- **Statut :** diagnosis_only
- **Sévérité :** critical
- **Confiance :** high
- **Source :** rules

## Résumé

Mémoire insuffisante sur un executor Spark (OOM). Première erreur : 2026-01-01T00:00:00Z ERROR Executor: java.lang.OutOfMemoryError: Java heap space

## Cause probable

Mémoire insuffisante sur un executor Spark (OOM).

## Preuves

- `driver.log:1` — 2026-01-01T00:00:00Z — 2026-01-01T00:00:00Z ERROR Executor: java.lang.OutOfMemoryError: Java heap space

## Patch proposé

Aucun patch proposé.

## Erreurs d'analyse

Aucune erreur d'analyse.

## Validation

Aucun patch n'a été appliqué. Validation humaine requise avant toute application.
