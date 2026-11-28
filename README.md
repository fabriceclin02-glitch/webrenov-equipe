# L'équipe d'agents WebRénov

Application de bureau : cinq agents (Prospection → Création → Fabrication → Expédition → Réception) qui préparent une maquette de site
pour chaque prospect, l'envoient et suivent les réponses. Tableau de bord intégré, mode essai au départ.

- Lancer depuis les sources : `pip install -r requirements.txt` puis `python lancer.py`
- Tests (sans réseau) : `python -m unittest discover -s tests`
- Construction : tout se fait dans GitHub Actions (`.github/workflows/construire.yml`) : exécutables Windows, macOS, Linux,
  APK Android de pilotage, vidéo et site de présentation (branche `gh-pages`).
- Nouvelle version : changer `__version__` dans `equipe_app/__init__.py` (et `versionName` / `versionCode` dans `android/app/build.gradle`), puis pousser sur `main`.

Aucun identifiant n'est contenu dans ce dépôt : chaque utilisateur saisit les siens au premier lancement, et ils restent sur sa machine.
