# SparkLog Fix — Specification

## 1. Cadrage de l’idée

**SparkLog Fix** est un assistant qui analyserait les logs produits par les traitements **PySpark**, identifierait la cause probable d’un bug, proposerait un correctif, puis enverrait un **rapport synthétique** par e-mail, dans un fichier ou par SMS.

**Principe directeur : assistance à la correction, pas correction autonome.**  
**Aucun patch ne sera appliqué sans validation humaine.**

Hypothèses de départ :

- les logs Spark driver/executors sont accessibles via fichiers, object storage ou API ;
- le dépôt PySpark, sa configuration et sa version sont disponibles pour proposer un diff ;
- les canaux de notification sont configurables.

## 2. Workflow cible

```text
Événement Spark (échec ou anomalie)
→ Collecte des logs
→ Normalisation et corrélation
→ Identification de la cause probable
→ Proposition de patch
→ Validation humaine
→ Génération du rapport
→ E-mail / Fichier / SMS
```

Si les logs sont insuffisants, le workflow doit demander des informations complémentaires au lieu de générer un patch spéculatif.

## 3. Exigences fonctionnelles

| ID | Exigence |
|---|---|
| FR-01 | Collecter les logs driver/executors et les métadonnées du job : `appId`, `jobId`, `stageId`, `taskId`, timestamps et version du code. |
| FR-02 | Normaliser les logs texte/JSON, corréler les erreurs entre executors et masquer les secrets et données sensibles. |
| FR-03 | Distinguer la première erreur des erreurs en cascade et produire une cause probable avec preuves et niveau de confiance. |
| FR-04 | Reconnaître les patterns PySpark courants : OOM, skew, schéma incompatible, fichiers manquants, erreurs Python worker, réseau, dépendances. |
| FR-05 | Proposer un patch sous forme de diff unifié, avec fichiers impactés, justification, tests recommandés, risques et retour arrière. |
| FR-06 | Soumettre le patch à validation humaine : approbation, modification ou rejet. |
| FR-07 | Générer un rapport synthétique avec sévérité, résumé, cause, preuves et correctif proposé. |
| FR-08 | Envoyer le rapport par e-mail, le stocker dans un fichier sécurisé ou envoyer une alerte courte par SMS. |
| FR-09 | Garantir l’idempotence et les retries afin d’éviter les notifications dupliquées. |

## 4. Contenu du rapport

Le rapport complet contiendra :

- job Spark, version du code et période analysée ;
- sévérité : critique, haute, moyenne, basse ;
- résumé en quelques lignes ;
- cause probable et niveau de confiance ;
- extraits de logs masqués avec timestamps ;
- patch proposé ou explication de son impossibilité ;
- tests et validations recommandés ;
- lien vers le rapport complet.

### Canaux de diffusion

- **E-mail :** rapport complet avec preuves et diff ;
- **Fichier :** Markdown, PDF ou JSON dans un stockage sécurisé ;
- **SMS :** alerte très courte avec sévérité, job, cause résumée et lien — jamais de logs bruts ni de code.

## 5. Architecture proposée

```text
Sources logs Spark
→ Collecteur
→ Normaliseur / correlateur
→ Moteur de règles + analyse LLM
→ Générateur de patch
→ Validation et tests
→ Routeur de notification
```

Dans cet espace Mistral Apps, une implémentation avec **Mistral Workflows** serait adaptée : exécutions durables, retries, appels réseau isolés dans des activities et validation humaine avant application du patch.

## 6. Sécurité et qualité

- masquage des secrets et données personnelles avant analyse ou notification externe ;
- chiffrement, contrôle d’accès et rétention configurables ;
- traçabilité des versions de règles/modèles et des validations ;
- mesure de la précision des diagnostics, des faux positifs, des patches acceptés et des délais de notification.

## 7. Critères d’acceptation

Pour un job PySpark en échec avec logs et code disponibles :

1. le workflow corrèle les logs et fournit une cause probable étayée ;
2. il produit un rapport et un patch proposé, sans l’appliquer automatiquement ;
3. après validation, le patch peut être testé ou soumis en PR ;
4. chaque canal reçoit exactement une notification ;
5. en cas de logs insuffisants, le système signale une analyse incomplète au lieu d’inventer un correctif.

## 8. MVP proposé

- une plateforme Spark et les formats de logs texte/JSON ;
- quelques patterns d’erreurs PySpark bien documentés ;
- proposition de patch uniquement ;
- notification par e-mail et fichier ;
- SMS et application automatique via PR en extensions ultérieures.

## 9. Points à confirmer

- la source exacte des logs ;
- l’accès au dépôt PySpark ;
- les destinataires et canaux de notification.
