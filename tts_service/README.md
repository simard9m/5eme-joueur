# Service TTS local

Copier ici les fichiers fonctionnels du dossier de test :

- `tts_server.py`
- `vercheval.mp3` (référence vocale autorisée, privée)
- `vercheval.txt` (transcription exacte, privée)
- `requirements-qwen-fast.txt` et `environment-qwen-fast.yml` s'ils existent.

Le serveur utilise des chemins relatifs à `__file__`, donc aucune modification de code n'est requise. Garder le modèle dans le cache Hugging Face et l'environnement Conda `tts-qwen-fast` séparé de `5eme`.

Depuis une Anaconda Prompt à la racine du projet : `start_tts.bat`.
Arrêter l'ancien serveur avant de lancer celui-ci. Le port reste 8001, sur 127.0.0.1 uniquement. Sur un autre PC, installer les dépendances compatibles et télécharger le modèle dans le cache avant de passer hors ligne. Ne pas publier les fichiers vocaux sans autorisation adéquate.
