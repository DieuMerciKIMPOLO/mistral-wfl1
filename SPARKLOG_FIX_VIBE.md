# SparkLog Fix — Solution adaptée à Mistral Vibe

## 1. Objectif

Proposer un assistant d’entreprise qui analyse les logs des traitements **PySpark**, identifie la cause probable d’un bug, propose un correctif et produit un **rapport synthétique**.

La solution doit fonctionner avec **Mistral Vibe comme seul composant Mistral déployé**, sans dépendre de Mistral Workflows ou d’un autre service Mistral.

## 2. Contrainte principale

Mistral Vibe est un agent de développement utilisable via le CLI, Desktop ou un éditeur via ACP. Il peut lire des fichiers, analyser du code et proposer des modifications, mais il :

- ne surveille pas Spark en continu ;
- ne remplace pas un planificateur de tâches ;
- n’envoie pas nativement des e-mails ou des SMS.

La collecte, le déclenchement et les notifications doivent donc utiliser les outils déjà présents dans l’entreprise.

## 3. Principe directeur

**Vibe analyse et propose, l’humain valide.**

Aucun patch ne sera appliqué automatiquement. Les logs sensibles seront masqués et l’analyse utilisera l’endpoint Mistral interne configuré dans Vibe.

## 4. Workflow cible

```text
Job PySpark
→ déclenchement manuel ou planificateur existant
→ collecte locale des logs
→ Vibe : diagnostic et proposition de patch
→ validation humaine
→ génération du rapport local
→ e-mail/SMS via l’outil interne ou dépôt du fichier
```

Si aucun planificateur n’est disponible, l’analyse est lancée manuellement dans une session Vibe avec le chemin des logs et du dépôt PySpark.

## 5. Composants

| Composant | Description |
|---|---|
| Skill ou plugin Vibe `sparklog-fix` | Instructions, patterns PySpark, format du diagnostic et du rapport |
| Collecteur local | Script ou outil existant pour récupérer les logs driver/executors et les métadonnées du job |
| Vibe | Analyse des logs, corrélation des erreurs et proposition de diff |
| Validation humaine | Approbation, modification ou rejet du patch proposé |
| Rapport local | Fichier Markdown, PDF ou JSON |
| Notification | Messagerie ou SMS internes via un script/MCP existant, sinon envoi manuel |

## 6. Exigences fonctionnelles

| ID | Exigence |
|---|---|
| FR-01 | Permettre un déclenchement manuel ou par un planificateur externe existant. |
| FR-02 | Collecter les logs Spark et les métadonnées : `appId`, `jobId`, `stageId`, `taskId`, timestamps et version du code. |
| FR-03 | Normaliser les logs texte/JSON, corréler les erreurs et masquer les secrets ou données personnelles. |
| FR-04 | Produire une cause probable avec preuves et niveau de confiance, en distinguant la première erreur des erreurs en cascade. |
| FR-05 | Reconnaître les patterns PySpark courants : OOM, skew, schéma incompatible, fichiers manquants, erreurs Python worker, réseau et dépendances. |
| FR-06 | Proposer un patch sous forme de diff unifié, avec justification, tests recommandés, risques et retour arrière. |
| FR-07 | Ne jamais appliquer le patch sans validation humaine. |
| FR-08 | Générer un rapport synthétique dans un fichier local. |
| FR-09 | Envoyer le rapport via un outil interne existant ou le laisser disponible pour envoi manuel. |
| FR-10 | Prévoir une traçabilité et éviter les notifications dupliquées lorsque l’envoi est automatisé. |

## 7. Contenu du rapport

Le rapport complet contiendra :

- job Spark, version du code et période analysée ;
- sévérité : critique, haute, moyenne ou basse ;
- résumé en quelques lignes ;
- cause probable et niveau de confiance ;
- extraits de logs masqués avec timestamps ;
- patch proposé ou explication de son impossibilité ;
- tests et validations recommandés ;
- chemin ou lien vers le rapport complet.

### Canaux de diffusion

- **Fichier :** Markdown, PDF ou JSON dans un stockage interne ;
- **E-mail :** via la messagerie d’entreprise existante ;
- **SMS :** via la passerelle interne existante, avec une alerte courte sans logs bruts ni code.

## 8. Architecture proposée

```text
Sources logs Spark
→ Collecteur local
→ Vibe : skill sparklog-fix + modèle interne
→ Proposition de patch
→ Validation humaine
→ Rapport local
→ Notification interne ou fichier
```

## 9. Sécurité et qualité

- utiliser l’endpoint Mistral interne configuré dans Vibe, pas l’API publique par défaut ;
- masquer les secrets et données personnelles avant analyse ou notification ;
- limiter les permissions de Vibe aux fichiers et dépôts nécessaires ;
- conserver une trace des diagnostics, patchs proposés et validations ;
- ne jamais envoyer de logs bruts par SMS ;
- mesurer la précision des diagnostics, les faux positifs et les patches acceptés.

## 10. Critères d’acceptation

Pour un job PySpark en échec avec logs et code accessibles :

1. Vibe corrèle les logs et fournit une cause probable étayée ;
2. il produit un rapport et un patch proposé, sans modifier les fichiers ;
3. après validation humaine, le patch peut être testé ou soumis en PR ;
4. le rapport est disponible dans un fichier interne ;
5. toute notification passe par un outil d’entreprise existant ;
6. en cas de logs insuffisants, le système signale une analyse incomplète au lieu d’inventer un correctif.

## 11. MVP proposé

- déclenchement manuel dans Vibe ;
- analyse de logs texte/JSON ;
- quelques patterns PySpark documentés ;
- proposition de patch uniquement ;
- rapport Markdown local ;
- envoi e-mail via l’outil interne dans une seconde étape.

Les déclenchements automatiques, les notifications SMS et la création de PR seront ajoutés seulement si les outils d’entreprise correspondants sont disponibles.

## 12. Points à confirmer

- Vibe CLI, Desktop ou extension VS Code ;
- accès des logs Spark depuis la machine Vibe ;
- planificateur et outils d’e-mail/SMS déjà disponibles dans l’entreprise.
