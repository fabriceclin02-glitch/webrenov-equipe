Web Rénov Équipe 2.3.0

Nouveautés
- WebRénov Dashboard, page « Prospection » : les 68 maquettes de Flize sont livrées avec le logiciel. Un clic les importe : une fiche et un projet par entreprise (nom, adresse, téléphone, maquette, aperçu).
- Audit complet du site actuel de chaque entreprise par Inès : sécurité (https, certificat, bibliothèques anciennes), mobile, Google (titre, description, fiche entreprise, plan du site), contact (appel direct, devis, horaires), obligations légales (mentions légales, confidentialité, cookies), liens cassés, contenu daté. Chaque point a une gravité et un conseil ; note sur 100. Sans site connu, l'audit porte sur la présence en ligne.
- Mail complet préparé par Margaux : aperçu de la nouvelle maquette, lien vers le site actuel et vers le nouveau, audit complet, tarifs (299,90 € puis 59,90 € par mois, modifiables dans Réglages → Votre agence). Paul l'envoie seulement sur votre clic et votre confirmation, une seule fois par entreprise, jamais à une adresse qui a répondu STOP.
- Pont entre les applications (Réglages → Relier les applications) : avec un jeton de liaison, Clipia X10 et le tableau de bord des applications ouverts sur le même ordinateur lisent l'état de l'équipe, écrivent à Margaux ou à un agent, créent un projet ou un agent. Rien qui touche au PC ne passe par le pont.

Depuis la 2.2.0
- Envoi des e-mails : en plus de Gmail, les agents peuvent envoyer par Brevo, SendGrid, Mailgun (Europe ou États-Unis), Mailjet, Postmark, Resend, Amazon SES, OVHcloud, IONOS, Zoho ou tout autre serveur SMTP, avec votre propre clé API (Réglages → Envoi des e-mails). La clé est gardée au coffre et n'est jamais réaffichée ; « Tester la clé » vérifie la connexion sans envoyer de message.
- Agents sur AWS : reliez vos agents Clipia installés sur un serveur AWS (Réglages → Agents sur AWS : adresse + code d'accès, gardé au coffre). Confiez-leur une mission par un bouton ou en écrivant « AWS : … » ; ils travaillent seuls sur leur machine (navigateur sans écran, fichiers) et vous suivez l'avancement.
- ArtCraft (atelier libre de création d'images et de vidéos par IA) dans la boîte à outils.
- Nouveau logo.

Limites connues
- Avec un autre fournisseur que Gmail, les réponses et les doublons ne sont pas lus automatiquement : la liste « à ne plus contacter » du logiciel reste appliquée.
- Agents AWS : essayés contre un faux serveur Clipia local, pas encore contre un vrai serveur AWS.
- Les fournisseurs n'ont pas été essayés avec de vrais comptes : la connexion a été testée sur un faux serveur SMTP local.

Depuis la 2.1.1

Correctif
- Atlas comprend les phrases courantes : « fais bouger ma souris », « ok ferme la page Google », « lance-moi le site … », « peux-tu ouvrir YouTube s'il te plaît ».
- Atlas ne fait plus répondre la petite IA locale à sa place : s'il n'a pas compris, il écrit qu'il n'a rien fait.
- Dans YouTube, si la barre de recherche du site ne répond pas, la recherche passe par la barre d'adresse et Atlas le dit.

Limites connues
- Atlas ne voit pas l'écran et ne décide pas seul : il exécute des ordres précis.
- La recherche d'entreprises dépend de services gratuits qui peuvent bloquer, être saturés ou connaître peu d'entreprises dans une zone.

Depuis la 2.1.0

Nouveautés
- Atlas, le super agent, peut piloter le PC sous Windows : ouvrir vos logiciels, le navigateur, Google et YouTube, écrire dans les barres de recherche, cliquer, bouger la souris.
- Un seul agent touche au PC : les autres, y compris ceux que vous créez, transmettent la demande à Atlas.
- Le pilotage est DÉSACTIVÉ à l'installation. Vous l'autorisez par une carte, et le retirez avec « rends la main ». Arrêt immédiat : touche Échap, ou souris dans le coin en haut à gauche.
- Les ordres « prospecte », « trouve des clients à … », « au travail » lancent l'équipe tout de suite. Rythme plus rapide.
- Hugo : liste d'une zone gardée en mémoire, nouveaux essais espacés et message clair quand le serveur d'OpenStreetMap est saturé ; métiers du bâtiment, par communes ou départements.
- Inès : plus de nom « Home » ou « Accueil » ; les métiers sans maquette adaptée sont écartés.
- Les agents n'annoncent plus d'actions qu'ils ne peuvent pas faire.

Rappels
- Les envois d'e-mails restent suspendus tant que vous ne les activez pas, avec votre propre Gmail.
- 3 jours gratuits, puis à partir de 9,90 € par mois (activation après paiement pas encore automatique).
- Windows : installateur ou version portable. macOS : .dmg. Linux : .deb ou .tar.gz. Le pilotage du PC n'existe que sous Windows.
- Le module vidéo avec voix off de Nina n'est pas inclus : sans lui, les dossiers partent avec la maquette seule.
- Exécutables non signés par un éditeur payant : avertissement au premier lancement.
