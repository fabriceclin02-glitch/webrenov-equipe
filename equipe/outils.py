"""La boîte à outils : des logiciels et des modèles libres, installés AU CHOIX de l'utilisateur, utilisés en local.

L'installation passe par l'outil officiel du système (winget, Homebrew) dans une fenêtre visible : c'est l'utilisateur qui lit et
accepte les conditions. Les agents n'exécutent que les actions prévues ici ; ils ne lancent jamais de commande libre.
"""
import glob, os, shutil, subprocess, sys

def _o(ident, nom, famille, usage, licence, taille, materiel, site, winget="", brew="", apt="", executables=(), dossiers=()):
    return dict(id=ident, nom=nom, famille=famille, usage=usage, licence=licence, taille=taille, materiel=materiel, site=site,
                winget=winget, brew=brew, apt=apt, executables=executables, dossiers=dossiers)

PF = [os.environ.get(v, "") for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
CATALOGUE = [
 _o("ffmpeg", "FFmpeg", "Vidéo et son", "Les agents montent seuls des clips à partir des visuels.", "LGPL / GPL", "≈ 100 Mo", "tout ordinateur",
    "https://ffmpeg.org", "Gyan.FFmpeg", "ffmpeg", "ffmpeg", ("ffmpeg",)),
 _o("gimp", "GIMP", "Images", "Retoucher les visuels et les photos.", "GPL", "≈ 400 Mo", "tout ordinateur", "https://www.gimp.org",
    "GIMP.GIMP", "gimp", "gimp", ("gimp", "gimp-3.0", "gimp-2.10"), ("GIMP*",)),
 _o("inkscape", "Inkscape", "Images", "Logos et dessins vectoriels.", "GPL", "≈ 400 Mo", "tout ordinateur", "https://inkscape.org",
    "Inkscape.Inkscape", "inkscape", "inkscape", ("inkscape",), ("Inkscape",)),
 _o("krita", "Krita", "Images", "Illustration et dessin.", "GPL", "≈ 500 Mo", "tout ordinateur", "https://krita.org", "KDE.Krita", "krita", "krita", ("krita",), ("Krita*",)),
 _o("blender", "Blender", "Vidéo et 3D", "Scènes et animations 3D.", "GPL", "≈ 1 Go", "carte graphique conseillée", "https://www.blender.org",
    "BlenderFoundation.Blender", "blender", "blender", ("blender",), ("Blender Foundation",)),
 _o("kdenlive", "Kdenlive", "Vidéo et son", "Montage vidéo.", "GPL", "≈ 500 Mo", "tout ordinateur", "https://kdenlive.org", "KDE.Kdenlive", "kdenlive", "kdenlive", ("kdenlive",), ("kdenlive",)),
 _o("shotcut", "Shotcut", "Vidéo et son", "Montage vidéo simple.", "GPL", "≈ 400 Mo", "tout ordinateur", "https://shotcut.org", "Meltytech.Shotcut", "shotcut", "shotcut", ("shotcut",), ("Shotcut",)),
 _o("obs", "OBS Studio", "Vidéo et son", "Enregistrer l'écran.", "GPL", "≈ 400 Mo", "tout ordinateur", "https://obsproject.com", "OBSProject.OBSStudio", "obs", "obs-studio", ("obs",), ("obs-studio",)),
 _o("audacity", "Audacity", "Musique et son", "Enregistrer et retoucher le son.", "GPL", "≈ 100 Mo", "tout ordinateur", "https://www.audacityteam.org",
    "Audacity.Audacity", "audacity", "audacity", ("audacity",), ("Audacity",)),
 _o("libreoffice", "LibreOffice", "Bureautique", "Documents et tableurs pour les exports.", "MPL", "≈ 1,5 Go", "tout ordinateur", "https://fr.libreoffice.org",
    "TheDocumentFoundation.LibreOffice", "libreoffice", "libreoffice", ("soffice",), ("LibreOffice",)),
 _o("ollama", "Ollama (modèles de texte)", "Intelligence artificielle", "Le cerveau local de Clipia et des agents.", "MIT (chaque modèle a sa licence)", "programme + 0,4 à 2 Go par modèle",
    "tout ordinateur (petits modèles)", "https://ollama.com/download", "Ollama.Ollama", "ollama", "", ("ollama",), ("Programs\\Ollama",)),
 # modèles de création par IA : lourds, installation depuis leur site officiel ; les agents ne les pilotent pas encore
 _o("artcraft", "ArtCraft", "IA images et vidéo", "Atelier de création d'images et de vidéos par IA : composer en 2D, mettre en scène en 3D, choisir le modèle.",
    "MIT ou Apache 2.0 (logiciel ; chaque modèle a ses conditions)", "taille : voir le site", "Windows, macOS, Linux ; certains modèles sont en ligne (compte chez leur fournisseur)", "https://getartcraft.com/"),
 _o("comfyui", "ComfyUI", "IA images et vidéo", "Atelier local pour les modèles d'images et de vidéo.", "GPL", "plusieurs Go", "carte graphique nécessaire", "https://www.comfy.org/download"),
 _o("flux", "FLUX.1 schnell", "IA images et vidéo", "Création d'images.", "Apache 2.0", "plus de 10 Go", "carte graphique nécessaire", "https://huggingface.co/black-forest-labs/FLUX.1-schnell"),
 _o("wan", "Wan 2.2", "IA images et vidéo", "Création de vidéos.", "Apache 2.0", "plus de 10 Go", "carte graphique puissante nécessaire", "https://github.com/Wan-Video/Wan2.2"),
 _o("acestep", "ACE-Step", "IA musique", "Création de musique.", "licence à vérifier sur la page officielle", "plusieurs Go", "carte graphique nécessaire", "https://github.com/ace-step/ACE-Step"),
]

def trouver(o):
    """Le chemin du programme s'il est installé, sinon ''."""
    for e in o["executables"]:
        if shutil.which(e):
            return shutil.which(e)
    if sys.platform == "win32":
        for racine in PF:
            for motif in o["dossiers"]:
                trouves = glob.glob(os.path.join(racine, motif)) if racine else []
                if trouves:
                    return trouves[0]
    if sys.platform == "darwin" and o["dossiers"]:
        trouves = glob.glob(f"/Applications/{o['nom'].split(' ')[0]}*.app")
        if trouves:
            return trouves[0]
    return ""

def commande(o, systeme=None):
    systeme = systeme or sys.platform
    if systeme == "win32" and o["winget"]:
        return ["winget", "install", "-e", "--id", o["winget"]]
    if systeme == "darwin" and o["brew"]:
        return ["brew", "install", o["brew"]]
    if systeme.startswith("linux") and o["apt"]:
        return ["sudo", "apt", "install", o["apt"]]
    return []

def vue():
    return [{k: o[k] for k in ("id", "nom", "famille", "usage", "licence", "taille", "materiel", "site")}
            | {"installe": bool(trouver(o)), "commande": " ".join(commande(o))} for o in CATALOGUE]

def installer(ident):
    """Déclenché par le clic de l'utilisateur. Sous Windows, ouvre une fenêtre où il suit et valide l'installation."""
    o = next((x for x in CATALOGUE if x["id"] == ident), None)
    if not o:
        raise ValueError("outil inconnu")
    c = commande(o)
    if sys.platform == "win32" and c and shutil.which("winget"):
        subprocess.Popen(["cmd", "/k", *c], creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
        return {"message": "Une fenêtre s'est ouverte : suivez-la et acceptez vous-même les conditions."}
    return {"message": ("Tapez dans un terminal : " + " ".join(c)) if c else "Installez-le depuis son site officiel : " + o["site"]}

def ffmpeg():
    chemin = trouver(CATALOGUE[0])
    if chemin:
        return chemin
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return ""
