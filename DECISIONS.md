# Journal des décisions techniques

Document de travail à réviser et compléter au fil des expérimentations. Ces choix sont des propositions pour le prototype, et non des exigences imposées par le professeur.

| Décision | Choix retenu | Justification et compromis | Validation à faire |
|---|---|---|---|
| D01 — Backend | Python + FastAPI | Écosystème IA, types et validation Pydantic, OpenAPI. Flask serait aussi possible; Django apporte une infrastructure non nécessaire ici. | Tester l'API et les intégrations IA. |
| D02 — Interface | HTML/CSS/JavaScript sans framework | Aucun outil de compilation frontend; compatible avec navigateur de tablette ou écran tactile. Un framework plus riche pourrait devenir utile si les écrans se multiplient. | Tester la lisibilité, la taille des boutons et le nombre d'interactions en partie. |
| D03 — Persistance | SQLite | Une partie active, peu d'écritures; stockage dans un fichier sans serveur supplémentaire. PostgreSQL serait à considérer pour plusieurs parties concurrentes. | Vérifier reprise après redémarrage et conservation de l'historique. |
| D04 — Séparation état/IA | Backend déterministe, LLM pour le commentaire | Réduire les risques d'hallucination sur les PV, garder le tracker fonctionnel si le LLM est indisponible. Limite : le journal ne connaît pas automatiquement la cause des changements. | Comparer la fidélité des commentaires à l'état enregistré. |
| D05 — Communication | REST et JSON | Facile à tester; chaque action retourne l'état actualisé. Le futur consommateur peut lire le journal par curseur. WebSockets ou SSE pourront servir pour les mises à jour poussées. | Mesurer la latence de bout en bout; tester la synchronisation avant usage multi-écrans. |
| D06 — Journal structuré | Événements horodatés, corrections explicites | Traçabilité, historique pour le contexte du LLM, support de l'annulation. Le journal augmente en taille, et les corrections doivent être prises en compte. | Tester la cohérence état/historique et le filtrage des événements annulés. |
| D07 — Base de cartes | Scryfall, prévu pour l'étape 2/3 | Source de données de cartes spécialisée; mise en cache et regroupement des requêtes pour réduire les appels. Pas d'intégration active à ce stade. | Tester les noms ambigus, cartes recto-verso, cartes non trouvées. |
| D08 — Nombre de joueurs | Paramétrable à 2 ou 4 lors de la création de partie | Un seul modèle de données et une seule interface dynamique, plutôt que deux applications distinctes. Le nombre découle de la liste des joueurs, et la validation backend refuse les autres tailles. Aucun changement du schéma SQLite nécessaire. Les deux modes démarrent à 40 PV; pas de règles distinctes. | Tests de changement de mode, de persistance, d'annulation et de sièges invalides réussis; ergonomie tactile à tester. |
| D09 — Environnement | Conda, Python 3.12, `environment.yml` + requirements pip | Isoler Python et les dépendances du projet; faciliter l'installation sur d'autres ordinateurs et l'ajout ultérieur de bibliothèques IA avec dépendances natives. Les versions des dépendances directes existantes sont conservées. Alternative : venv + pip, plus léger mais ne gère pas l'installation de Python ni autant de dépendances non Python. Conda ne garantit pas à lui seul la reproductibilité exacte ni la compatibilité CUDA. | Exécuter `conda env create -f environment.yml` et les tests sur la machine cible; Conda indisponible dans l'environnement de validation. |
## Liens avec le cours

- D08 : interface adaptable au contexte d’utilisation et validation déterministe des configurations; le futur commentateur recevra le nombre réel de joueurs.
- D09 : isolation de l’environnement de développement et préparation à l’intégration des modules d’inférence et de traitement audio.
- D04 : sélectionner l'IA seulement lorsqu'elle apporte de la valeur (cf. présentation du concept, dernière diapositive; principes PAIR et utilisabilité).
- D05/D06 : conserver l'état et les observations dans le backend et fournir du contexte structuré à la génération; le futur commentateur n'aura pas besoin de modifier les PV.
- D02/D06 : visibilité des changements, contrôle et liberté grâce à l'annulation; prévention d'erreurs via la validation et la création explicite d'une nouvelle partie. L'évaluation heuristique et les tests utilisateurs sont encore à faire.

## Sources techniques

- FastAPI : https://fastapi.tiangolo.com/ et https://fastapi.tiangolo.com/features/
- SQLite : https://www.sqlite.org/whentouse.html
- Scryfall : https://scryfall.com/docs/api et https://scryfall.com/docs/faqs/i-m-having-trouble-accessing-the-scryfall-api-or-i-m-blocked-17

## Décisions ouvertes

- Choix du modèle de langage : local ou API, après mesure de la latence, coût, qualité et confidentialité.
- Choix TTS : français/anglais, expressivité, latence, coût.
- Stratégie de déclenchement : seuils, regroupement des changements, corrections et anti-répétition; pas de commentaire à chaque clic.
- Confidentialité : les decklists, une fois importées, ne constituent pas une preuve qu'une carte a été jouée; éviter les révélations de cartes cachées.

## V0.2.0 — Bibliothèque et interfaces séparées

D10 (validé sur V0.1.1 par l'utilisateur) : architecture client-serveur sur réseau local; le téléphone accède au tracker du PC, permettant de déporter les futurs traitements d'inférence. Compromis : dépendance au réseau, contrôle des accès nécessaire.

| ID | Choix retenu | Justification, alternative et compromis | Validation |
|---|---|---|---|
| D11 | Administration séparée du tracker | Séparer les tâches hors partie des actions fréquentes; éviter de surcharger l'écran tactile. Alternative : configuration complète dans le tracker, moins pratique pour des decks réutilisés. | Essai utilisateur à faire sur PC et téléphone. |
| D12 | Un seul backend FastAPI | Une source de vérité, pas de duplication des services ni de synchronisation entre deux backends. Un processus unique suffit pour le prototype; panne du serveur affecte les deux interfaces. | Tests de l'API et de la migration. |
| D13 | Profils persistants (`profiles`) | Distinguer personnes et places (`players` existante). Permettre la réutilisation du profil sans modifier l'historique. Alternative : ressaisie à chaque partie. | Persistance, sélection, rejet des doublons. |
| D14 | Bibliothèque de decks (`decks`) | Copier-coller ou fichier TXT, propriétaire associé; pas de dépendance aux API de Moxfield/Archidekt. Le texte brut n'est pas encore validé. Archivage plutôt que suppression pour préserver les références. | Tests de persistance, archivage, modification. |
| D15 | Relations et instantanés SQLite (`game_selections`) | Clés étrangères et transaction unique de création de partie. Copie du texte du deck et des métadonnées au début de partie; conservation de l'historique même après modification. Coût : duplication du texte par partie. Alternative : tables de versions de deck immuables, plus complexes. Migration additive de la V0.1.1. | Test de migration, test d'instantané après édition. |
| D16 | Menus déroulants dépendants | Reconnaissance plutôt que rappel, filtrage des decks par propriétaire et exclusion des profils déjà sélectionnés; validation équivalente côté serveur pour ne pas faire confiance au client. Mode invité pour réduire la friction. | Tests API d'appartenance, profils en double et éléments archivés; essais UX à faire. |
| D17 | Administration restreinte à la boucle locale | Contrôle côté serveur du client direct, du Host et de l'origine. Catalogue LAN limité aux métadonnées; pas de decklists brutes. Alternative : identifiants et sessions, à envisager pour administration distante. Pas de proxy, pas d'Internet, LAN de confiance uniquement; aucune authentification générale du tracker. | Tests LAN simulé, Host falsifié, origine externe, absence de decklists dans l'API publique. |
| D18 | Import structuré déterministe (à suivre V0.2.1) | Le texte brut est stocké sans LLM. Parseur Python et recherches exactes Scryfall permettront d'identifier les cartes sans dépendre de la génération probabiliste. Compromis : formats d'export hétérogènes à gérer. | À implémenter et tester lors de la prochaine étape. |

Liens avec le cours : D11/D16 relèvent de l'utilisabilité (réduire la charge de configuration, reconnaissance plutôt que rappel, prévention des erreurs; 07-EvalHeuristiques.pdf, notamment la synthèse p. 56). D17 relève du moindre privilège et de la protection de l'information (OWASP LLM01/LLM02/LLM06); ce n'est pas une garantie de sécurité de bout en bout. D15 prépare un historique stable pour les futurs modules de contexte; ne pas confondre les données persistantes avec les poids du modèle. D18 concrétise la séparation du code déterministe et des tâches génératives présentée dans le concept initial.
