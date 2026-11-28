# Web Rénov Équipe — 8 agents

Huit agents qui travaillent seuls sur votre ordinateur tant que le logiciel est lancé : recherche d'entreprises, maquettes, créations,
envois avec **votre** Gmail, suivi des réponses, projets et paiements.

## Première utilisation
1. Ouvrez **Réglages** : votre agence, votre tarif, votre adresse Gmail et un « mot de passe d'application » Google, puis testez.
2. Les envois restent suspendus tant que vous ne les activez pas (agent Paul, ou en lui écrivant « active les envois »).
3. Fermer la fenêtre n'arrête pas les agents. « Quitter le logiciel » les arrête. Sous Windows, l'installateur propose de les démarrer avec Windows.

## Abonnement
30 jours gratuits à l'installation, puis à partir de 9,90 € par mois (10 envois par jour) ou 19,90 € par mois (illimité, 400 par jour au plus,
sous la limite de Gmail). Le paiement n'est pas encore relié : après les 30 jours, les envois s'arrêtent, le reste continue.

## Clipia, voix et boîte à outils
Dans « Réglages » : choisissez le modèle gratuit de Clipia (Ollama sur votre ordinateur, ou un service en ligne avec votre clé), testez la voix
et le micro, et installez au choix des outils libres (GIMP, Inkscape, Krita, Blender, Kdenlive, Shotcut, OBS, Audacity, FFmpeg, LibreOffice,
Ollama ; modèles de création par IA depuis leur site officiel). Une fois FFmpeg installé, les agents montent seuls des clips.

## Sans Internet
Discussions, tâches, projets, comptabilité, studio et logiciels créés restent disponibles. Recherche, vérification, envois, lecture des réponses,
Stripe, PayPal et dictée au micro reprennent avec la connexion.

## Vos données
Elles restent sur votre ordinateur. Mot de passe Gmail et clés de paiement : chiffrés par Windows ; sur macOS et Linux, fichier réservé à votre session.
La comptabilité est un outil de suivi, non certifié. Vous êtes responsable du respect des règles de prospection de votre pays.

## Module vidéo (facultatif, depuis les sources)
`INSTALLER_VIDEO.bat` (Chrome requis). Sans lui, les dossiers partent avec la maquette seule.

## Depuis les sources
`pip install -r requirements.txt` puis `python lancer.py`. Essais : `python tests/essai_installation.py` (et les autres fichiers de `tests/`).
