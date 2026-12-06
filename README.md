# Le cinquième joueur — V0.2.0

Prototype Commander du cours 8IAR201 : bibliothèque locale de joueurs et de decks, interface d'administration et tracker pour 2 ou 4 joueurs. L'état de jeu reste déterministe. Aucun LLM ni clé API requis pour cette étape.

## Mise à jour depuis la V0.1.1

1. Arrêter le serveur (`Ctrl+C`).
2. Sauvegarder le dossier du projet, notamment `data/` (ou le fichier indiqué par `GAME_DB` si configuré).
3. Décompresser la nouvelle archive. Remplacer les fichiers du projet existant **en conservant le dossier `data/`**, ou copier le dossier `data/` sauvegardé dans le nouveau projet avant de le lancer. Ne pas écraser la base existante.
4. Activer l'environnement Conda déjà créé. Aucune nouvelle dépendance pour cette version.
5. Démarrer le serveur. Les nouvelles tables SQLite sont créées automatiquement; l'ancien schéma `games`, `players`, `events` reste intact. Les anciennes parties ne sont pas automatiquement transformées en profils de bibliothèque.

## Démarrage

Depuis la racine du projet, dans Anaconda Prompt ou VS Code avec Conda disponible :

```bash
# Première installation seulement :
conda env create -f environment.yml
# À chaque démarrage :
conda activate cinquieme-joueur
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers
```

Pour mettre à jour un environnement existant, si nécessaire : `conda env update -f environment.yml`.

- Administration sur l'ordinateur hôte : http://localhost:8000/admin
- Tracker sur l'ordinateur : http://localhost:8000/
- Tracker sur le téléphone : `http://ADRESSE_IPV4_DU_PC:8000/` (même réseau Wi-Fi, adresse obtenue avec `ipconfig` sous Windows).
- API interactive : http://localhost:8000/docs

Pour un usage exclusivement sur le PC, remplacer `0.0.0.0` par `127.0.0.1`. Le serveur doit être directement accessible, sans proxy inverse. `--no-proxy-headers` évite de faire dépendre la vérification du client d'en-têtes transférés. Autoriser le pare-feu Windows sur un réseau privé de confiance seulement.

## Utilisation

1. Sur le PC, ouvrir `/admin`, créer un profil pour chaque joueur.
2. Dans Bibliothèque de decks, sélectionner le propriétaire, saisir un nom, le ou les commandants et coller la decklist brute (ou sélectionner un fichier `.txt`). Cliquer sur Enregistrer. Plusieurs decks peuvent appartenir au même joueur. Les profils et les decks sont modifiables et archivables; décocher Archivé pour restaurer un élément.
3. Sur le téléphone, ouvrir le tracker puis Nouvelle partie. Choisir 2 ou 4 joueurs, sélectionner le profil et son deck pour chaque place. Un profil ne peut occuper deux places. Le mode invité permet une saisie manuelle, et un profil peut jouer sans deck enregistré.
4. Commencer la partie (40 PV initiaux dans les deux modes). Les noms, commandants et noms de decks sont affichés; les listes complètes restent sur le serveur.
5. Modifier les PV avec les boutons. Les événements sont horodatés; Annuler crée une correction. L'ancienne partie est conservée lors d'une nouvelle partie. Pas d'élimination automatique à 0 PV.

**Important :** la V0.2.0 stocke les decklists brutes sans interpréter les lignes ni valider les cartes ou la légalité Commander. Les commandants sont saisis manuellement. Le parseur et Scryfall appartiennent à la V0.2.1.

## Architecture et données

```text
app/
  main.py             API HTTP, validation, restriction d'administration
  store.py            État, bibliothèque et journal SQLite
  admin/index.html    Page admin servie par une route protégée
  static/             Tracker et ressources CSS/JS
    index.html
    style.css
    app.js
    admin.css
    admin.js
tests/
  test_game.py        Tests du tracker V0.1.1
  test_library.py     Tests bibliothèque, migration, accès et confidentialité
DECISIONS.md          Journal des choix techniques
data/                 Généré au démarrage (non versionné)
```

Les trois tables originales sont conservées (`players` désigne toujours les places de jeu, et non les profils permanents). `profiles` représente les personnes, `decks` leurs decks, et `game_selections` associe les places d'une partie aux profils et decks choisis. Elle contient une copie de la decklist et du nom du deck à la création de partie; le nom du joueur et le commandant sont copiés dans `players`. Les modifications ultérieures de la bibliothèque ne changent donc pas les données d'une ancienne partie. Les anciennes places sans sélection restent valides grâce à une jointure gauche. Pas de suppression physique des profils/decks dans cette version.

## API

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/game` | Partie active, joueurs et événements récents |
| POST | `/api/game` | Démarrer une partie, avec profils/decks ou saisie manuelle |
| POST | `/api/players/{seat}/life` | `{"game_id":1,"delta":-5}` |
| POST | `/api/game/undo` | `{"game_id":1}` |
| GET | `/api/events?game_id=1&after=0&limit=100` | Journal par curseur |
| GET | `/api/catalog` | Profils et métadonnées des decks actifs, sans decklists |
| GET | `/api/admin/catalog` | Bibliothèque complète (local seulement) |
| POST / PUT | `/api/admin/profiles` / `/api/admin/profiles/{id}` | Création / modification |
| POST / PUT | `/api/admin/decks` / `/api/admin/decks/{id}` | Création / modification |

Exemple de nouvelle partie : `{"players":[{"profile_id":1,"deck_id":2},{"name":"Invité","commander":""}]}`. Le serveur vérifie les propriétaires, les éléments archivés et les profils en double; les noms et commandants des decks enregistrés proviennent du serveur. L'ancien format avec `name` et `commander` reste accepté.

## Sécurité et limites

L'administration et ses API vérifient le pair réseau direct (boucle locale), l'en-tête Host local et les requêtes cross-origin. Les fichiers de la page d'administration ne sont pas dans la racine statique publique. Les scripts et feuilles de style ne contiennent pas de données privées; ils peuvent être téléchargés sur le LAN. Ce contrôle est prévu pour un déploiement direct sur un PC de confiance, sans proxy ni tunnel. Il ne remplace pas une authentification pour un déploiement multi-utilisateurs. Les appareils du LAN peuvent encore consulter/modifier la partie et créer une nouvelle partie; ils voient les métadonnées de la bibliothèque. Ne pas exposer à Internet. Pas de synchronisation automatique entre clients ni de contrôle par siège. Ne pas envoyer les decklists au LLM sans filtrer les informations privées. Les listes ne prouvent pas que des cartes ont été jouées.

## Tests

```bash
conda activate cinquieme-joueur
python -m unittest discover -s tests -v
```

22 tests automatisés : les 11 tests précédents et 11 nouveaux tests couvrant les modes 2/4, les permissions, les listes privées, la validation, la persistance, l'archivage, les instantanés historiques et la migration. Les vérifications de syntaxe JS passent. Les essais navigateur/tactile, l'installation effective Conda sur la machine cible et la connexion réseau réelle restent à réaliser pour cette version.

## Prochaine étape

V0.2.1 : parseur déterministe des formats exportés (quantités, éditions, cartes à plusieurs faces), Scryfall et cache SQLite, validation des cartes introuvables. Puis préparation du contexte, LLM, personnalité et TTS.
