PATCH INTERFACE — LE CINQUIÈME JOUEUR

1. Arrêter le serveur.
2. Copier le contenu de cette archive à la racine du projet existant.
   Accepter le remplacement de ces trois fichiers seulement :
   app/admin/index.html, app/static/admin.css, app/static/admin.js.
   Ne pas supprimer les autres fichiers ou le dossier data/.
3. Dans un terminal Conda, depuis la racine du projet :
   python patch_store.py
   Ce script modifie uniquement la requête du catalogue admin dans store.py,
   crée app/store.py.before-ui-patch et ne change pas la base de données.
   Il s'arrête sans modifier store.py si sa version est différente.
4. Relancer le serveur :
   python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers
5. Ouvrir http://localhost:8000/admin et actualiser avec Ctrl+F5.

Les deux endpoints d'analyse précédemment ajoutés doivent déjà fonctionner.
Aucune nouvelle dépendance. Le parseur, Scryfall, main.py et le tracker restent inchangés.
Les résultats incomplets et les erreurs restent visibles jusqu'à fermeture du toast.
Le nombre de cartes affiché reflète la decklist parsée, pas un contrôle de légalité.
