"""Vidéo de présentation de l'équipe, aux couleurs de Clipia (bleu nuit, violet, bleu, cyan).

  python video/rendre_video.py sortie                 → sortie/presentation.mp4 et sortie/affiche.jpg (ffmpeg requis)
  python video/rendre_video.py --apercu dossier       → une image par scène, sans ffmpeg

Voix : edge-tts si disponible (seul le texte ci-dessous lui est envoyé) ; sinon la vidéo garde ses sous-titres et sa musique.
"""
import asyncio, math, os, random, subprocess, sys

from PIL import Image, ImageDraw, ImageFont

L, H, IPS = 1280, 720, 30
NUIT, CARTE, BORD = (11, 16, 38), (20, 27, 58), (46, 56, 104)
VIOLET, BLEU, CYAN = (139, 92, 246), (59, 130, 246), (34, 211, 238)
BLANC, DOUX = (236, 239, 255), (160, 170, 210)
AGENTS = [("Prospection", "choisit les prospects", VIOLET), ("Création", "prépare le brief", (110, 104, 247)),
          ("Fabrication", "met la maquette en ligne", BLEU), ("Expédition", "vérifie et envoie", (47, 168, 242)),
          ("Réception", "lit les réponses", CYAN)]
SCENES = [   # (genre, durée minimale en secondes, texte dit)
    ("titre", 4.5, "Voici l'équipe d'agents Web Rénov. Cinq agents qui se passent chaque dossier."),
    ("agent0", 4.0, "La Prospection choisit les entreprises, avec une adresse email publiée. Jamais devinée."),
    ("agent1", 3.5, "La Création prépare le brief de leur maquette, sans rien inventer."),
    ("agent2", 3.5, "La Fabrication construit la maquette, la met en ligne, et vérifie qu'elle s'ouvre."),
    ("agent3", 4.0, "L'Expédition contrôle tout, envoie à un rythme raisonnable, et relance."),
    ("agent4", 4.0, "La Réception lit les réponses et prépare la suite. Vous gardez le dernier mot."),
    ("tableau", 5.0, "Le tableau de bord montre chaque dossier, chaque passage de relais, les relances et les réponses."),
    ("prudence", 5.0, "Au départ, tout est en mode essai : les messages n'arrivent que chez vous."),
    ("fin", 5.0, "Pour Windows, Mac et Linux, avec une application Android pour suivre l'équipe. Téléchargez-la."),
]


def _police(gras: bool, taille: int):
    noms = (["DejaVuSans-Bold.ttf", "segoeuib.ttf"] if gras else ["DejaVuSans.ttf", "segoeui.ttf"])
    for nom in noms:
        for dossier in ("/usr/share/fonts/truetype/dejavu", r"C:\Windows\Fonts"):
            if os.path.exists(os.path.join(dossier, nom)):
                return ImageFont.truetype(os.path.join(dossier, nom), taille)
    return ImageFont.load_default(taille)


_polices = {}


def police(taille, gras=False):
    if (taille, gras) not in _polices:
        _polices[(taille, gras)] = _police(gras, taille)
    return _polices[(taille, gras)]


def melange(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def doux(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def fond_de_base():
    """Bleu nuit avec deux halos violet et cyan."""
    petit = Image.new("RGB", (160, 90), NUIT)
    px = petit.load()
    for y in range(90):
        for x in range(160):
            c = NUIT
            for cx, cy, teinte, rayon, force in ((20, 10, VIOLET, 85, .34), (150, 85, CYAN, 80, .22), (110, 0, BLEU, 60, .18)):
                d = math.hypot(x - cx, y - cy) / rayon
                if d < 1:
                    c = melange(c, teinte, force * (1 - d) ** 2)
            px[x, y] = c
    return petit.resize((L, H), Image.BICUBIC)


FOND = fond_de_base()
ALEA = random.Random(7)
POINTS = [(ALEA.uniform(0, L), ALEA.uniform(0, H), ALEA.uniform(.6, 2.4), ALEA.uniform(4, 22)) for _ in range(70)]


def centre(d, y, texte, taille, couleur, gras=False, alpha=1.0, fond=NUIT, x=L / 2):
    d.text((x, y), texte, font=police(taille, gras), fill=melange(fond, couleur, doux(alpha)), anchor="mm")


def degrade_texte(image, y, texte, taille, alpha):
    masque = Image.new("L", (L, H), 0)
    d = ImageDraw.Draw(masque)
    d.text((L / 2, y), texte, font=police(taille, True), fill=int(255 * doux(alpha)), anchor="mm")
    boite = masque.getbbox()
    if not boite:
        return
    largeur = boite[2] - boite[0]
    bande = Image.new("RGB", (largeur, 1))
    for x in range(largeur):
        t = x / max(1, largeur - 1)
        bande.putpixel((x, 0), melange(VIOLET, BLEU, t * 2) if t < .5 else melange(BLEU, CYAN, t * 2 - 1))
    couleurs = Image.new("RGB", (L, H))
    couleurs.paste(bande.resize((largeur, boite[3] - boite[1])), (boite[0], boite[1]))
    image.paste(couleurs, (0, 0), masque)


def sous_titre(d, texte, alpha):
    mots, lignes = texte.replace("Web Rénov", "WebRénov").split(), [""]
    for m in mots:
        essai = (lignes[-1] + " " + m).strip()
        if d.textlength(essai, font=police(27)) > L - 220:
            lignes.append(m)
        else:
            lignes[-1] = essai
    haut = H - 44 - 38 * len(lignes)
    for i, ligne in enumerate(lignes):
        centre(d, haut + 38 * i + 19, ligne, 27, BLANC, alpha=alpha)


def equipe(d, y, actif, t):
    """Les cinq agents reliés ; le dossier voyage jusqu'à l'agent actif."""
    xs = [150 + i * 245 for i in range(5)]
    d.line((xs[0], y, xs[-1], y), fill=BORD, width=4)
    if actif is not None and actif > 0:
        d.line((xs[0], y, xs[actif - 1] + (xs[actif] - xs[actif - 1]) * doux(t * 2.2), y), fill=BLEU, width=5)
    for i, (x, (nom, _, couleur)) in enumerate(zip(xs, AGENTS)):
        allume = actif is None or i == actif
        r = 44 + (7 * doux(t * 3) if i == actif else 0)
        if i == actif:
            onde = (t * 1.1) % 1
            d.ellipse((x - r - 34 * onde, y - r - 34 * onde, x + r + 34 * onde, y + r + 34 * onde), outline=melange(couleur, NUIT, onde), width=2)
        d.ellipse((x - r, y - r, x + r, y + r), fill=couleur if allume else CARTE, outline=couleur, width=3)
        centre(d, y, str(i + 1), 34, NUIT if allume else couleur, True, fond=couleur if allume else CARTE, x=x)
        centre(d, y + 85, nom, 23, BLANC if allume else DOUX, True, x=x)
    if actif is not None:
        depart = xs[max(0, actif - 1)]
        x = depart + (xs[actif] - depart) * doux(t * 2.2)
        d.rounded_rectangle((x - 30, y - 118, x + 30, y - 72), 8, fill=BLANC)
        for k, larg in enumerate((38, 28, 34)):
            d.rounded_rectangle((x - 19, y - 108 + k * 11, x - 19 + larg, y - 104 + k * 11), 2, fill=AGENTS[actif][2])


def image_de(genre, texte, t, duree):
    """t : secondes depuis le début de la scène."""
    image = FOND.copy()
    d = ImageDraw.Draw(image)
    for x, y, r, v in POINTS:
        yy = (y - v * t) % H
        d.ellipse((x, yy, x + r, yy + r), fill=melange(NUIT, CYAN, .35))
    a = min(t / .6, (duree - t) / .35, 1)
    if genre == "titre":
        degrade_texte(image, 215, "L'équipe d'agents WebRénov", 66, a)
        d = ImageDraw.Draw(image)
        centre(d, 300, "Cinq agents. Un dossier qui avance tout seul.", 31, BLANC, alpha=min(a, (t - .5) / .6))
        equipe(d, 468, None, t)
    elif genre.startswith("agent"):
        i = int(genre[5:])
        centre(d, 105, f"Agent {i + 1} sur 5", 24, AGENTS[i][2], True, alpha=a)
        degrade_texte(image, 175, AGENTS[i][0], 70, a)
        d = ImageDraw.Draw(image)
        centre(d, 252, AGENTS[i][1], 34, BLANC, alpha=min(a, (t - .3) / .5))
        equipe(d, 440, i, t)
    elif genre == "tableau":
        degrade_texte(image, 80, "Tout se suit au tableau de bord", 46, a)
        d = ImageDraw.Draw(image)
        d.rounded_rectangle((150, 135, 1130, 560), 18, fill=CARTE, outline=BORD, width=2)
        for k, (valeur, nom) in enumerate((("10", "dossiers du jour"), ("27", "messages"), ("4", "réponses"), ("2", "à valider"))):
            x = 180 + k * 235
            d.rounded_rectangle((x, 160, x + 215, 265), 12, fill=NUIT)
            centre(d, 198, str(round(int(valeur) * doux(t / 1.8))), 42, CYAN, True, x=x + 107)
            centre(d, 240, nom, 18, DOUX, x=x + 107)
        lignes = [("Prospection → Création", "Boulangerie du Parc : dossier choisi"), ("Création → Fabrication", "brief prêt"),
                  ("Fabrication → Expédition", "maquette en ligne"), ("Expédition → Réception", "proposition envoyée"),
                  ("Réception → Prospection", "réponse reçue et analysée")]
        for k, (qui, quoi) in enumerate(lignes):
            al = doux((t - .8 - k * .5) / .4)
            if al > 0:
                y = 305 + k * 46
                d.ellipse((190, y - 7, 204, y + 7), fill=AGENTS[k][2])
                d.text((225, y), qui, font=police(21, True), fill=melange(CARTE, BLANC, al), anchor="lm")
                d.text((600, y), quoi, font=police(21), fill=melange(CARTE, DOUX, al), anchor="lm")
        centre(d, 540, "Exemple d'affichage", 15, DOUX, fond=CARTE, alpha=a)
    elif genre == "prudence":
        degrade_texte(image, 105, "Prudente par réglage", 52, a)
        d = ImageDraw.Draw(image)
        for k, (titre, detail) in enumerate((("Mode essai au départ", "les messages n'arrivent que chez vous"),
                                             ("Adresses publiées", "aucune adresse devinée"),
                                             ("« Stop » respecté", "plus aucun message ensuite"),
                                             ("Vos identifiants", "saisis par vous, gardés sur votre machine"))):
            al = doux((t - .3 - k * .45) / .45)
            if al > 0:
                x, y = 140 + (k % 2) * 520, 190 + (k // 2) * 175 + 25 * (1 - al)
                d.rounded_rectangle((x, y, x + 480, y + 145), 16, fill=CARTE, outline=AGENTS[k][2], width=2)
                centre(d, y + 52, titre, 30, BLANC, True, fond=CARTE, alpha=al, x=x + 240)
                centre(d, y + 100, detail, 21, DOUX, fond=CARTE, alpha=al, x=x + 240)
    else:
        degrade_texte(image, 175, "L'équipe d'agents WebRénov", 62, a)
        d = ImageDraw.Draw(image)
        for k, nom in enumerate(("Windows", "macOS", "Linux", "Android*")):
            al = doux((t - .4 - k * .3) / .4)
            x = 170 + k * 245
            d.rounded_rectangle((x, 285, x + 210, 375), 16, fill=melange(NUIT, CARTE, al), outline=melange(NUIT, AGENTS[k][2], al), width=3)
            centre(d, 330, nom, 31, BLANC, True, fond=CARTE, alpha=al, x=x + 105)
        centre(d, 430, "* Android : pour suivre l'équipe, qui tourne sur l'ordinateur", 23, DOUX, alpha=min(a, (t - 1.6) / .5))
        centre(d, 510, "Téléchargez-la sur cette page", 36, CYAN, True, alpha=min(a, (t - 2) / .5))
    sous_titre(d, texte, min(a, (t - .15) / .3))
    return image


def voix(dossier: str) -> list:
    """Un fichier audio par scène, ou None pour toutes si le service de voix ne répond pas."""
    try:
        import edge_tts

        async def dire(i, texte):
            chemin = os.path.join(dossier, f"voix{i}.mp3")
            await edge_tts.Communicate(texte, "fr-FR-VivienneMultilingualNeural", rate="+4%").save(chemin)
            return chemin

        async def tout():
            return [await dire(i, s[2]) for i, s in enumerate(SCENES)]
        return asyncio.run(tout())
    except Exception as e:
        print("voix indisponible :", type(e).__name__, str(e)[:150])
        return [None] * len(SCENES)


def duree_audio(chemin: str) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", chemin],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def rendre(sortie: str):
    os.makedirs(sortie, exist_ok=True)
    travail = os.path.join(sortie, "travail")
    os.makedirs(travail, exist_ok=True)
    voix_ = voix(travail)
    durees = [max(mini, duree_audio(v) + .75 if v else mini) for (_, mini, _), v in zip(SCENES, voix_)]
    durees = [math.ceil(x * IPS) / IPS for x in durees]
    total = sum(durees)
    muette = os.path.join(travail, "images.mp4")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L}x{H}", "-r", str(IPS),
                          "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "23", "-pix_fmt", "yuv420p", muette], stdin=subprocess.PIPE)
    for (genre, _, texte), duree in zip(SCENES, durees):
        for n in range(round(duree * IPS)):
            p.stdin.write(image_de(genre, texte, n / IPS, duree).tobytes())
    p.stdin.close()
    if p.wait():
        raise SystemExit("ffmpeg a échoué")
    # musique de fond : un accord tenu, fabriqué par ffmpeg (aucun droit d'auteur), puis la voix placée au début de chaque scène
    commande = ["ffmpeg", "-y", "-loglevel", "error", "-i", muette]
    for f in (110, 164.81, 220, 329.63):
        commande += ["-f", "lavfi", "-i", f"sine=frequency={f}:sample_rate=48000:duration={total:.3f}"]
    filtres = [f"[1][2][3][4]amix=inputs=4:normalize=0,tremolo=f=0.12:d=0.5,lowpass=f=900,volume=0.09,"
               f"afade=t=in:d=2,afade=t=out:st={total - 2.5:.3f}:d=2.5[nappe]"]
    pistes, debut, numero = ["[nappe]"], 0.0, 5
    for v, duree in zip(voix_, durees):
        if v:
            commande += ["-i", v]
            ms = int((debut + .3) * 1000)
            filtres.append(f"[{numero}]aresample=48000,volume=1.5,adelay={ms}|{ms}[v{numero}]")
            pistes.append(f"[v{numero}]")
            numero += 1
        debut += duree
    filtres.append("".join(pistes) + f"amix=inputs={len(pistes)}:normalize=0:duration=longest,alimiter=limit=0.95[son]")
    finale = os.path.join(sortie, "presentation.mp4")
    commande += ["-filter_complex", ";".join(filtres), "-map", "0:v", "-map", "[son]", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                 "-t", f"{total:.3f}", "-movflags", "+faststart", finale]
    subprocess.run(commande, check=True)
    image_de("titre", SCENES[0][2], 3.0, 6.0).save(os.path.join(sortie, "affiche.jpg"), quality=88)
    for f in os.listdir(travail):
        os.remove(os.path.join(travail, f))
    os.rmdir(travail)
    print(f"{finale} : {total:.1f} s, {os.path.getsize(finale) / 1e6:.1f} Mo, voix : {'oui' if all(voix_) else 'non'}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--apercu"]:
        os.makedirs(sys.argv[2], exist_ok=True)
        for i, (genre, mini, texte) in enumerate(SCENES):
            image_de(genre, texte, mini - .8, mini).save(os.path.join(sys.argv[2], f"scene{i}.png"))
    else:
        rendre(sys.argv[1] if len(sys.argv) > 1 else "sortie")
