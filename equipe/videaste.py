"""Nina, la vidéaste : filme la maquette et ajoute une voix off française, 100 % hors ligne."""
import json, re, subprocess, tempfile, shutil
from pathlib import Path
from .base import db, journal, config, RACINE, lire_json

VOIX = RACINE / "voix"

def ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg") or "ffmpeg"

def outils_prets():
    import importlib.util
    return (all(importlib.util.find_spec(m) for m in ("playwright", "kokoro_onnx", "soundfile"))
            and (VOIX / "kokoro-v1.0.onnx").exists())

def _stabiliser_platform():
    """Sous Windows, platform.machine() échoue parfois (KeyError 'Architecture') quand la machine est chargée."""
    import platform
    origine = getattr(platform, "_wmi_query", None)
    if origine and not getattr(origine, "_protege", False):
        def protege(*a):
            try:
                return origine(*a)
            except KeyError as e:
                raise OSError("WMI indisponible") from e      # Python se rabat alors sur les variables d'environnement
        protege._protege = True
        platform._wmi_query = protege

_k = None
def dire(texte, sortie, voix="ff_siwis", vitesse=1.05):
    global _k
    _stabiliser_platform()
    import soundfile as sf
    from kokoro_onnx import Kokoro
    if _k is None:
        _k = Kokoro(str(VOIX / "kokoro-v1.0.onnx"), str(VOIX / "voices-v1.0.bin"))
    a, sr = _k.create(texte, voice=voix, speed=vitesse, lang="fr-fr")
    sf.write(sortie, a, sr)
    return len(a) / sr

def carte_titre(page, titre, sous, c1, c2):
    page.set_content(f"""<html><body style="margin:0;width:1280px;height:100vh;display:grid;place-items:center;
    background:radial-gradient(700px 400px at 70% 20%,{c1}66,transparent),#0b0f19;font-family:Arial;color:#fff;text-align:center">
    <div style="max-width:1120px"><div style="font-size:{74 if len(titre) <= 28 else 52}px;font-weight:900;letter-spacing:-1px;line-height:1.2;text-wrap:balance">{titre}</div>
    <div style="font-size:30px;margin-top:18px;background:linear-gradient(90deg,{c1},{c2});-webkit-background-clip:text;color:transparent;font-weight:800">{sous}</div>
    <div style="position:fixed;top:80px;right:30px;font-size:14px;letter-spacing:4px;color:#888">PROPOSITION {config().get('identite','marque').upper()}</div></div></body></html>""")

def _photo(page, chemin):
    """Une photo d'écran, avec deux nouveaux essais : sur un petit PC, Chrome en rate parfois une."""
    for essai in range(3):
        try:
            page.bring_to_front(); page.screenshot(path=str(chemin), timeout=60000); return
        except Exception:
            if essai == 2:
                raise
            page.wait_for_timeout(2500)

def _encoder(ff, entrees, duree, sortie):
    subprocess.run([ff, "-y", "-loglevel", "error", *entrees, "-t", f"{duree:.2f}", "-r", "25", "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "23", str(sortie)], check=True)

def _assembler(ff, plans, sortie, liste):
    liste.write_text("".join(f"file '{m.as_posix()}'\n" for m in plans))
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(liste), "-c", "copy", str(sortie)], check=True)

def tourner_un(p, reglages=None):
    from playwright.sync_api import sync_playwright
    c = config(); r = reglages or {}
    voix, vit = r.get("voix") or "ff_siwis", float(r.get("vitesse") or 1.05)
    nom = p["nom"] or p["domaine"]; maq = Path(p["maquette"]); dos = maq.parent
    d = json.loads(maq.read_text(encoding="utf-8").split("const D=", 1)[1].split(";\nconst $", 1)[0])
    off = c.get("identite", "offre")
    scenes = [
      ("titre", f"{nom}. {d['metier']}{', à ' + d['ville'] if d['ville'] else ''}. Voici une proposition de nouveau site, préparée pour vous."),
      ("hero", "Un site moderne, rapide, et pensé pour une seule chose : vous apporter des clients."),
      ("outil", "Avec l'outil interactif, vos clients choisissent leur prestation, leur type de travaux et leur délai. Leur demande vous arrive déjà remplie."),
      ("urgence", "L'assistant urgence leur donne les bons réflexes sans danger, puis vous envoie une demande précise."),
      ("logo", "Votre identité est modernisée, avec une proposition de nouveau logo."),
      ("mobile", "Le tout parfait sur téléphone, avec votre numéro toujours à portée de main."),
      # la voix lirait « 1 000 » comme « un, zéro zéro zéro » : on colle les milliers avant de la faire parler
      ("prix", f"Tout cela pour {re.sub(r'(?<=[0-9]) (?=[0-9]{3})', '', off).replace('€', 'euros')}. {c.get('identite','marque')}, {c.get('identite','nom')}."),
    ]
    tmp = Path(tempfile.mkdtemp())
    ff = ffmpeg(); morceaux = []
    try:
        with sync_playwright() as pw:
            options = dict(args=["--disable-gpu"])
            try:
                b = pw.chromium.launch(channel="chrome", **options)         # le Chrome déjà installé : aucun second navigateur à télécharger
            except Exception:
                b = pw.chromium.launch(channel="msedge", **options)
            pg = b.new_context(viewport={"width": 1280, "height": 780}).new_page()      # 60 pixels de plus : la place du défilement
            for i, (k, txt) in enumerate(scenes):
                wav = tmp / f"v{i}.wav"; dur = dire(txt, str(wav), voix, vit) + 0.7
                muet = tmp / f"m{i}.mp4"
                if k == "mobile":
                    mob = b.new_context(viewport={"width": 390, "height": 1560}).new_page()
                    mob.goto(maq.as_uri()); mob.wait_for_timeout(900)
                    _photo(mob, tmp / "tel.png"); mob.context.close()
                    course = 1560 - 680
                    _encoder(ff, ["-loop", "1", "-framerate", "25", "-i", str(tmp / "tel.png"), "-f", "lavfi", "-i", "color=c=0x0b0f19:s=1280x720:r=25",
                                  "-filter_complex", f"[0]crop=390:680:0:'min({course},t*{course}/{dur:.2f})',pad=410:700:10:10:color=0x222222[t];[1][t]overlay=435:10,format=yuv420p"],
                             dur, muet)
                else:
                    images = []
                    if k in ("titre", "prix"):
                        carte_titre(pg, nom if k == "titre" else off, d["metier"] if k == "titre" else f"{c.get('identite','marque')} · {c.get('identite','telephone')}", d["c1"], d["c2"])
                        _photo(pg, tmp / f"s{i}-0.png"); images.append(tmp / f"s{i}-0.png")
                    else:
                        pg.goto(maq.as_uri()); pg.wait_for_timeout(700)
                        ancre = {"hero": None, "outil": "#outil", "urgence": "#urgence", "logo": "#identite"}[k]
                        if ancre:
                            pg.evaluate(f"window.scrollTo({{top: document.querySelector('{ancre}').offsetTop-70, behavior: 'instant'}})")
                        clics = {"outil": [f"#c{n} button" for n in (1, 2, 3)], "urgence": ["#sym button"]}.get(k, [])
                        for etape, cible in enumerate([None] + clics):
                            if cible:
                                pg.evaluate("s => { const z=[...document.querySelectorAll(s)]; z[Math.min(1,z.length-1)]?.click() }", cible)
                            pg.wait_for_timeout(450)
                            _photo(pg, tmp / f"s{i}-{etape}.png"); images.append(tmp / f"s{i}-{etape}.png")
                    part = dur / len(images); pas = 60 / len(images); plans = []
                    for j, img in enumerate(images):                       # chaque photo défile un peu plus bas que la précédente
                        plan = tmp / f"p{i}-{j}.mp4"
                        _encoder(ff, ["-loop", "1", "-framerate", "25", "-i", str(img), "-vf",
                                      f"crop=1280:720:0:'min(60,{j * pas:.2f}+t*{pas / part:.4f})',format=yuv420p"], part, plan)
                        plans.append(plan)
                    _assembler(ff, plans, muet, tmp / f"liste{i}.txt")
                sc = tmp / f"sc{i}.mp4"
                subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(muet), "-i", str(wav), "-t", f"{dur:.2f}", "-c:v", "copy", "-af", "apad",
                                "-c:a", "aac", "-b:a", "96k", "-ar", "44100", "-ac", "1", str(sc)], check=True)
                morceaux.append(sc)
            b.close()
        liste = tmp / "l.txt"; liste.write_text("".join(f"file '{m.as_posix()}'\n" for m in morceaux))
        hd = dos / "video_presentation_HD.mp4"
        subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(liste), "-c", "copy", str(hd)], check=True)
        mail = dos / "video_presentation.mp4"
        subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(hd), "-c:v", "libx264", "-preset", "veryfast", "-b:v", "230k",
                        "-maxrate", "300k", "-bufsize", "600k", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", str(mail)], check=True)
        vig = dos / "apercu.jpg"
        subprocess.run([ff, "-y", "-loglevel", "error", "-ss", "1", "-i", str(hd), "-frames:v", "1", "-vf", "scale=600:-2", str(vig)], check=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)        # même après un échec : le disque est petit
    return hd, mail, vig

def brief_openmontage(p, dossier_om):
    """Prépare un dossier de tournage pour OpenMontage (à lancer depuis l'assistant de code de son choix)."""
    from .base import slug
    d = Path(dossier_om) / "projects" / f"webrenov-{slug(p['nom'] or p['domaine'])}"
    d.mkdir(parents=True, exist_ok=True)
    (d / "brief.md").write_text(f"""# Vidéo de présentation — {p['nom']}
Durée : 60 à 75 secondes, 1920x1080, voix off française, transitions dynamiques.
Ressource principale : la maquette interactive {Path(p['maquette']).as_uri()} (filmer l'outil « projet en 3 clics », l'assistant urgence, le logo, la version mobile).
Ne rien inventer : pas de prix autres que l'offre, pas d'avis clients, pas de labels non présents sur le site.
Fin : offre {config().get('identite','offre')}, {config().get('identite','marque')} · {config().get('identite','nom')} · {config().get('identite','telephone')}.
""", encoding="utf-8")
    return d

def tourner(reglages=None, max_n=1):
    con = db(); n = 0
    if not outils_prets():                # sans outils vidéo, le dossier part avec la seule maquette
        for p in con.execute("SELECT url,nom FROM prospects WHERE etat='maquette'").fetchall():
            con.execute("UPDATE prospects SET etat='pret' WHERE url=?", (p["url"],)); con.commit()
            journal("Nina", f"Outils vidéo non installés : le dossier de {p['nom']} est prêt avec la maquette seule.", p["url"], "attente")
        return 0
    for p in con.execute("SELECT * FROM prospects WHERE etat='maquette' LIMIT ?", (max_n,)).fetchall():
        try:
            hd, mail, vig = tourner_un(p, reglages)
            if mail.stat().st_size > 9_000_000:
                raise RuntimeError("vidéo trop lourde pour un e-mail")
            con.execute("UPDATE prospects SET etat='pret', video=?, video_hd=?, vignette=? WHERE url=?",
                        (str(mail), str(hd), str(vig), p["url"])); con.commit()
            journal("Nina", f"Vidéo prête pour {p['nom']} ({mail.stat().st_size//1024} Ko).", p["url"], "video"); n += 1
            r = reglages or {}; c = config()
            if (r.get("moteur") or c.get("video", "moteur", fallback="interne")) == "openmontage":
                om = r.get("openmontage_dossier") or c.get("video", "openmontage_dossier", fallback="")
                if om and Path(om).exists():
                    journal("Nina", f"Dossier de tournage OpenMontage préparé : {brief_openmontage(p, om)}", p["url"], "video")
                else:
                    journal("Nina", "Moteur OpenMontage choisi mais dossier OpenMontage introuvable : vidéo interne seulement.", p["url"], "attente")
        except Exception as e:
            con.execute("UPDATE prospects SET etat='erreur', raison=? WHERE url=?", (f"vidéo : {e}", p["url"])); con.commit()
            journal("Nina", f"Échec vidéo {p['nom']} : {e}", p["url"], "erreur")
    return n
