# Web Rénov Équipe — 8 agents

Huit agents qui travaillent seuls sur votre ordinateur tant que le logiciel est lancé : recherche d'entreprises, maquettes, créations,
envois avec **votre** Gmail ou le service d'envoi de votre choix (clé API), suivi des réponses, projets et paiements.

## Première utilisation
1. Ouvrez **Réglages** : votre agence, votre tarif, puis l'envoi des e-mails : votre adresse Gmail avec un « mot de passe d'application » Google, ou un service d'envoi (Brevo, SendGrid, Mailgun, Mailjet, Postmark, Resend, Amazon SES, OVHcloud, IONOS, Zoho, autre SMTP) avec votre clé API, puis testez.
2. Les envois restent suspendus tant que vous ne les activez pas (agent Paul, ou en lui écrivant « active les envois »).
3. Fermer la fenêtre n'arrête pas les agents. « Quitter le logiciel » les arrête. Sous Windows, l'installateur propose de les démarrer avec Windows.

## Abonnement
3 jours gratuits à l'installation, puis à partir de 9,90 € par mois (10 envois par jour) ou 19,90 € par mois (illimité, 400 par jour au plus,
sous la limite de Gmail). Le paiement n'est pas encore relié : après les 3 jours, les envois s'arrêtent, le reste continue.

## Atlas pilote le PC (Windows)

Désactivé à l'installation. Écrivez à Atlas « prends le contrôle », puis acceptez la carte.

Exemples : « ouvre Google, tape YouTube, lance YouTube et cherche la création de l'IA sur YouTube », « ouvre le bloc-notes et écris Bonjour », « appuie sur ctrl+s », « rends la main ».

- **Un seul agent** touche au PC. Les autres lui transmettent vos demandes. Une routine programmée attend votre clic.
- **Seuls vos messages** le déclenchent : jamais un e-mail reçu, un site visité ou l'IA locale.
- **Arrêt immédiat** : touche Échap, souris dans le coin en haut à gauche, ou « Tout arrêter ».
- Atlas exécute des ordres ; il **ne voit pas l'écran** et ne décide pas seul où cliquer. Pour cliquer, donnez la position.
- Il s'arrête s'il voit une autre fenêtre passer devant pendant qu'il écrit. Les fenêtres de connexion, de consentement ou de vérification restent à vous.
- Dans le navigateur, il ouvre votre dernier profil utilisé.

## Clipia, voix et boîte à outils
Dans « Réglages » : choisissez le modèle gratuit de Clipia (Ollama sur votre ordinateur, ou un service en ligne avec votre clé), testez la voix
et le micro, et installez au choix des outils libres (GIMP, Inkscape, Krita, Blender, ArtCraft, Kdenlive, Shotcut, OBS, Audacity, FFmpeg, LibreOffice,
Ollama ; modèles de création par IA depuis leur site officiel). Une fois FFmpeg installé, les agents montent seuls des clips.

## Agents sur AWS
Si vos agents Clipia tournent sur un serveur AWS (guide `source/deploiement/aws/GUIDE-AWS.md` du dépôt clipia) : Réglages → **Agents sur AWS**, collez l'adresse `https://….sslip.io` et le code d'accès, testez, puis confiez une mission (bouton, ou « AWS : … » écrit à Clipia ou à un agent). Une mission ne part que d'un message ou d'un clic du propriétaire.

## Sans Internet
Discussions, tâches, projets, comptabilité, studio et logiciels créés restent disponibles. Recherche, vérification, envois, lecture des réponses,
Stripe, PayPal et dictée au micro reprennent avec la connexion.

## Vos données
Elles restent sur votre ordinateur. Mot de passe Gmail, clés d'envoi d'e-mails et clés de paiement : chiffrés par Windows ; sur macOS et Linux, fichier réservé à votre session.
La comptabilité est un outil de suivi, non certifié. Vous êtes responsable du respect des règles de prospection de votre pays.

## Module vidéo (facultatif, depuis les sources)
`INSTALLER_VIDEO.bat` (Chrome requis). Sans lui, les dossiers partent avec la maquette seule.

## Depuis les sources
`pip install -r requirements.txt` puis `python lancer.py`. Essais : `python tests/essai_installation.py` (et les autres fichiers de `tests/`).
