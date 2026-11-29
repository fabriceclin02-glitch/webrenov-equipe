"""Atlas aux commandes : souris, clavier et ouverture des logiciels du PC (Windows).

Qui peut le déclencher : uniquement un message que le propriétaire envoie lui-même à Atlas (appelé par le serveur, jamais par une routine,
un e-mail, un site visité ou l'IA locale). Il faut d'abord son accord (data/pilotage.json), qu'il peut retirer à tout moment.
Arrêt immédiat : touche Échap, ou souris poussée dans le coin en haut à gauche de l'écran, ou « tout arrêter ».
"""
import json, math, os, re, subprocess, sys, threading, time, urllib.parse
from pathlib import Path
from .base import DATA, journal, maintenant
from .projets import plat

ACCORD = DATA / "pilotage.json"
DISPONIBLE = sys.platform == "win32"
_verrou = threading.Lock()
_derniere_fenetre = None          # la dernière fenêtre ouverte par Atlas : c'est là qu'il écrit
_nous_envoyons_echap = False

QUESTION = ("Autoriser Atlas à prendre ta souris et ton clavier ? Il pourra ouvrir tes logiciels, cliquer et écrire quand tu le lui demandes. "
            "Arrêt immédiat à tout moment : touche Échap, ou souris dans le coin en haut à gauche.")
MODE_D_EMPLOI = ("Je peux : « ouvre Google, tape YouTube, lance YouTube et cherche la création de l'IA sur YouTube », « ouvre le bloc-notes et écris Bonjour », « écris «ton texte» », « appuie sur ctrl+s », « clique », "
                 "« double-clique à 500 300 », « clic droit », « déplace la souris au centre », « ferme la fenêtre », « démonstration », « rends la main ». "
                 "Je ne vois pas l'écran : pour cliquer au bon endroit, il me faut la position.")


class Arret(Exception):
    pass


def autorise():
    try:
        return json.loads(ACCORD.read_text(encoding="utf-8")).get("autorise") is True
    except (OSError, ValueError):
        return False


def autoriser(oui):
    ACCORD.write_text(json.dumps({"autorise": bool(oui), "le": maintenant().isoformat(timespec="seconds")}), encoding="utf-8")
    journal("atlas", "Pilotage de la souris et du clavier " + ("autorisé." if oui else "retiré."), action="reglage")


# ─── Windows ────────────────────────────────────────────────────────────────
if DISPONIBLE:
    import ctypes
    from ctypes import wintypes as W
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)     # positions exactes sur les écrans agrandis
    except OSError:
        pass

    class _KI(ctypes.Structure):
        _fields_ = [("wVk", W.WORD), ("wScan", W.WORD), ("dwFlags", W.DWORD), ("time", W.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class _MI(ctypes.Structure):
        _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("mouseData", W.DWORD), ("dwFlags", W.DWORD), ("time", W.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class _U(ctypes.Union):
        _fields_ = [("ki", _KI), ("mi", _MI)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", W.DWORD), ("u", _U)]

    u32.GetForegroundWindow.restype = W.HWND
    u32.IsWindow.argtypes = [W.HWND]; u32.SetForegroundWindow.argtypes = [W.HWND]; u32.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
    u32.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]; u32.IsIconic.argtypes = [W.HWND]

    def _envoyer(entree):
        if u32.SendInput(1, ctypes.byref(entree), ctypes.sizeof(_INPUT)) != 1:
            raise Arret("Windows a refusé l'action (fenêtre ouverte en administrateur, ou écran verrouillé)")

    def _touche(vk=0, scan=0, drapeaux=0):
        _envoyer(_INPUT(type=1, u=_U(ki=_KI(vk, scan, drapeaux, 0, 0))))

    def _bouton(drapeaux):
        _envoyer(_INPUT(type=0, u=_U(mi=_MI(0, 0, 0, drapeaux, 0, 0))))

    def position():
        p = W.POINT(); u32.GetCursorPos(ctypes.byref(p)); return p.x, p.y

    def taille_ecran():
        return u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)

    def titre(h):
        b = ctypes.create_unicode_buffer(300); u32.GetWindowTextW(h, b, 300); return b.value

    def fenetre_active():
        return u32.GetForegroundWindow()


def verifier_arret():
    from .chef import arrete
    x, y = position()
    if not _nous_envoyons_echap and u32.GetAsyncKeyState(0x1B) & 0x8000:
        raise Arret("touche Échap")
    if x <= 2 and y <= 2:
        raise Arret("souris dans le coin en haut à gauche")
    if arrete():
        raise Arret("« tout arrêter »")


def deplacer(x, y, duree=0.9):
    """La souris glisse jusqu'au point, à une vitesse qu'on voit."""
    l, h = taille_ecran(); x, y = max(5, min(l - 5, int(x))), max(5, min(h - 5, int(y)))
    x0, y0 = position(); pas = max(2, int(duree * 60))
    attendu = None
    for i in range(1, pas + 1):
        verifier_arret()
        t = i / pas; t = t * t * (3 - 2 * t)
        attendu = (round(x0 + (x - x0) * t), round(y0 + (y - y0) * t))
        u32.SetCursorPos(*attendu); time.sleep(duree / pas)
    return position()


def cliquer(droit=False, double=False):
    for _ in range(2 if double else 1):
        verifier_arret(); _bouton(0x0008 if droit else 0x0002); _bouton(0x0010 if droit else 0x0004); time.sleep(0.08)


def ecrire(texte, fenetre):
    """Frappe le texte caractère par caractère, et s'arrête si une autre fenêtre passe devant."""
    for car in texte[:2000]:
        verifier_arret()
        if fenetre_active() != fenetre:
            raise Arret("une autre fenêtre est passée devant : j'arrête d'écrire pour ne rien taper au mauvais endroit")
        if car == "\n":
            _touche(0x0D); _touche(0x0D, drapeaux=2)
        else:
            donnees = car.encode("utf-16-le")
            for i in range(0, len(donnees), 2):
                code = int.from_bytes(donnees[i:i + 2], "little")
                _touche(scan=code, drapeaux=4); _touche(scan=code, drapeaux=4 | 2)
        time.sleep(0.045)


TOUCHES = {"entree": 0x0D, "enter": 0x0D, "tab": 0x09, "tabulation": 0x09, "echap": 0x1B, "espace": 0x20, "retour arriere": 0x08, "effacer": 0x08,
           "suppr": 0x2E, "supprimer": 0x2E, "haut": 0x26, "bas": 0x28, "gauche": 0x25, "droite": 0x27, "debut": 0x24, "fin": 0x23,
           "ctrl": 0x11, "control": 0x11, "alt": 0x12, "maj": 0x10, "shift": 0x10, "windows": 0x5B, "win": 0x5B, **{f"f{i}": 0x6F + i for i in range(1, 13)}}


def codes_touches(texte):
    codes = []
    for m in [x.strip() for x in re.split(r"\s*\+\s*", plat(texte).strip(" .")) if x.strip()]:
        m = re.sub(r"^(la )?(touche )?(fleche )?(du |de )?", "", m)
        if m in TOUCHES:
            codes.append(TOUCHES[m])
        elif len(m) == 1 and m.isalnum():
            codes.append(ord(m.upper()))
        else:
            raise ValueError(f"touche inconnue : « {m} »")
    if not codes:
        raise ValueError("quelle touche ?")
    return codes


def appuyer(codes):
    global _nous_envoyons_echap
    verifier_arret(); _nous_envoyons_echap = 0x1B in codes
    try:
        for c in codes:
            _touche(c)
        for c in reversed(codes):
            _touche(c, drapeaux=2)
        time.sleep(0.25)
        if _nous_envoyons_echap:
            u32.GetAsyncKeyState(0x1B)       # on efface la trace de notre propre Échap
    finally:
        _nous_envoyons_echap = False


# ─── Les logiciels ──────────────────────────────────────────────────────────
ALIAS = {"bloc notes": "notepad.exe", "bloc-notes": "notepad.exe", "blocnote": "notepad.exe", "bloc note": "notepad.exe", "notepad": "notepad.exe",
         "calculatrice": "calc.exe", "calculette": "calc.exe", "paint": "mspaint.exe", "explorateur": "explorer.exe",
         "explorateur de fichiers": "explorer.exe", "parametres": "ms-settings:"}


def raccourcis():
    dossiers = [Path(os.environ.get("PROGRAMDATA", "")) / "Microsoft/Windows/Start Menu/Programs", Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
                Path.home() / "Desktop", Path(os.environ.get("PUBLIC", "")) / "Desktop"]
    for d in dossiers:
        if d.is_dir():
            for f in d.rglob("*"):
                if f.suffix.lower() in (".lnk", ".url", ".appref-ms") and not re.search(r"uninstall|desinstall", plat(f.stem)):
                    yield f


def trouver_logiciel(nom):
    n = re.sub(r"^(le |la |les |l'|l’|mon |ma |un |une |logiciel |application |appli )+", "", plat(nom).strip(" .!«»\"")).strip()
    if n in ALIAS:
        return ALIAS[n], n
    L = sorted(raccourcis(), key=lambda f: len(f.stem))
    # le nom exact, puis le mot entier (« chrome » → Google Chrome) ; le début d'un mot seulement pour les noms longs
    for test in (lambda s: s == n, lambda s: re.search(rf"\b{re.escape(n)}\b", s), lambda s: len(n) >= 6 and s.startswith(n)):
        for f in L:
            if len(n) > 1 and test(plat(f.stem)):
                return str(f), f.stem
    return None, n


def mettre_devant(h):
    if u32.IsIconic(h):
        u32.ShowWindow(h, 9)
    for _ in range(3):
        if fenetre_active() == h:
            return True
        _touche(0x12); u32.SetForegroundWindow(h); _touche(0x12, drapeaux=2); time.sleep(0.3)
    return fenetre_active() == h


def _fenetres():
    L = []
    @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def voir(h, _):
        if u32.IsWindowVisible(h) and titre(h):
            L.append(h)
        return True
    u32.EnumWindows(voir, 0)
    return L


def ouvrir(nom):
    """Ouvre un logiciel installé et renvoie sa nouvelle fenêtre."""
    global _derniere_fenetre
    cible, vu = trouver_logiciel(nom)
    if not cible:
        raise Arret(f"je ne trouve pas de logiciel nommé « {nom} » sur ce PC (menu Démarrer et Bureau)")
    verifier_arret(); avant = set(_fenetres()); os.startfile(cible)
    nouvelle = None
    for _ in range(100):
        time.sleep(0.2); verifier_arret()
        nouvelles = [h for h in _fenetres() if h not in avant]
        if nouvelles:
            time.sleep(0.8)
            nouvelle = fenetre_active() if fenetre_active() in nouvelles else nouvelles[0]
            break
    if not nouvelle:                       # logiciel déjà ouvert : il réutilise sa fenêtre
        h = fenetre_active()
        if h and plat(vu).split()[0] in plat(titre(h)):
            nouvelle = h
    if not nouvelle or not mettre_devant(nouvelle):
        raise Arret(f"j'ai lancé « {vu} » mais je ne vois pas sa fenêtre au premier plan : je ne tape rien")
    _derniere_fenetre = nouvelle
    return vu, nouvelle


# ─── Le Web : au clavier, comme une personne ────────────────────────────────
SITES = {"google": ("https://www.google.com/", "google"), "youtube": ("https://www.youtube.com/", "youtube")}
apres_etape = None          # pour garder des preuves : appelé après chaque étape réussie
ENTREE, SUPPR, CTRL = 0x0D, 0x2E, 0x11


SUFFIXE = re.compile(r"\s+[-–—]\s+(?:Google Chrome|Microsoft\W{0,3}Edge|Mozilla Firefox)\s*$", re.I)


def titre_de_page(titre_fenetre):
    """« YouTube - Google Chrome » → « YouTube ». La fenêtre « Qui utilise Chrome ? » s'appelle seulement « Google Chrome » : ce n'est pas une page."""
    return SUFFIXE.sub("", titre_fenetre) if SUFFIXE.search(titre_fenetre) else ""


def est_un_navigateur(h):
    return bool(h and u32.IsWindow(h) and titre_de_page(titre(h)))


def programme_navigateur():
    """(chemin de Chrome ou d'Edge, dossier de ses profils)"""
    import winreg
    for exe, profils in (("chrome.exe", r"Google\Chrome\User Data"), ("msedge.exe", r"Microsoft\Edge\User Data")):
        for ruche in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                chemin = winreg.QueryValue(ruche, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + exe)
            except OSError:
                continue
            if Path(chemin).is_file():
                return chemin, Path(os.environ.get("LOCALAPPDATA", "")) / profils
    raise Arret("je ne trouve ni Google Chrome ni Microsoft Edge sur ce PC")


def dernier_profil(dossier):
    """Le profil utilisé en dernier : on l'ouvre directement, sans passer par l'écran de choix."""
    try:
        return json.loads((dossier / "Local State").read_text(encoding="utf-8"))["profile"]["last_used"] or "Default"
    except (OSError, ValueError, KeyError):
        return "Default"


def ouvrir_navigateur():
    global _derniere_fenetre
    exe, profils = programme_navigateur()
    verifier_arret(); avant = set(_fenetres())
    subprocess.Popen([exe, f"--profile-directory={dernier_profil(profils)}", "--new-window", "about:blank"])
    for _i in range(120):
        time.sleep(0.25); verifier_arret()
        for h in _fenetres():
            if h not in avant and est_un_navigateur(h):
                time.sleep(1.2)
                if not mettre_devant(h):
                    raise Arret("le navigateur est ouvert mais Windows ne le met pas au premier plan : je ne tape rien")
                _derniere_fenetre = h
                return h
    raise Arret("la nouvelle fenêtre du navigateur ne s'est pas affichée")


def navigateur():
    """La fenêtre du navigateur où Atlas travaille ; il en ouvre une nouvelle au besoin."""
    if est_un_navigateur(_derniere_fenetre) and mettre_devant(_derniere_fenetre):
        return _derniere_fenetre
    return ouvrir_navigateur()


def attendre_titre(h, mot, secondes=25):
    """Attend que la page demandée soit vraiment là : le titre de la PAGE doit contenir le mot."""
    fin = time.time() + secondes
    while time.time() < fin:
        verifier_arret()
        t = titre_de_page(titre(h)).strip()
        # pendant le chargement, le titre n'est que l'adresse (« youtube.com ») : la page n'est pas encore là
        if plat(mot) in plat(t) and not (" " not in t and ("/" in t or t.lower().endswith((".com", ".fr")))):
            time.sleep(2.2)                       # la page finit de s'installer
            return titre_de_page(titre(h))
        time.sleep(0.25)
    raise Arret(f"la page attendue ne s'est pas affichée (titre à l'écran : « {titre(h)[:90]} »). Si une fenêtre de consentement ou de vérification est là, c'est à toi d'y répondre")


def barre_adresse(h, texte):
    appuyer([CTRL, ord("L")]); ecrire(texte, h); appuyer([SUPPR]); appuyer([ENTREE])     # Suppr efface la fin proposée automatiquement


def aller_sur(site):
    h = navigateur(); adresse, mot = SITES[site]
    barre_adresse(h, adresse)
    return f"j'ai ouvert {site.title()} (page « {attendre_titre(h, mot)} »)"


def chercher(quoi, site=None):
    quoi = quoi.strip(" .«»\"“”")
    if not quoi:
        raise Arret("que dois-je chercher ?")
    if site is None:
        site = "youtube" if est_un_navigateur(_derniere_fenetre) and "youtube" in plat(titre_de_page(titre(_derniere_fenetre))) else "google"
    if not (est_un_navigateur(_derniere_fenetre) and site in plat(titre_de_page(titre(_derniere_fenetre)))):
        aller_sur(site)
    h = navigateur(); repere = plat(quoi)[:18]
    if site == "youtube":                          # « / » place le curseur dans la recherche de YouTube
        code = u32.VkKeyScanW(ord("/"))
        appuyer(([0x10] if code & 0x100 else []) + [code & 0xFF]); time.sleep(0.6)
        appuyer([CTRL, ord("A")]); ecrire(quoi, h); time.sleep(0.8); appuyer([ENTREE])
        ou = "dans la barre de recherche de YouTube"
        try:
            t = attendre_titre(h, repere, 15)
        except Arret:
            if fenetre_active() != h:
                raise
            barre_adresse(h, "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(quoi))
            t = attendre_titre(h, repere); ou = "par la barre d'adresse, la barre de YouTube n'ayant pas répondu"
    else:
        barre_adresse(h, quoi); t = attendre_titre(h, repere); ou = "dans la barre de recherche du navigateur"
    return f"j'ai cherché « {quoi} » sur {site.title()}, {ou} (page « {t} »)"



def aller_a(adresse):
    h = navigateur(); barre_adresse(h, adresse)
    for _i in range(100):
        time.sleep(0.25); verifier_arret()
        t = titre_de_page(titre(h)).strip()
        if t and t != "about:blank" and not (" " not in t and ("/" in t or t.lower().endswith((".com", ".fr")))):
            break
    time.sleep(1.5)
    return f"j'ai saisi l'adresse {adresse} (page à l'écran : « {titre_de_page(titre(h))} »)"


def fermer(reste):
    """« ferme la page Google » ferme cet onglet ; « ferme le bloc-notes » ferme cette fenêtre (Windows laisse enregistrer)."""
    global _derniere_fenetre
    n = plat(reste).strip(" .!?")
    mot = re.sub(r"\b(la|le|les|l|cette|ce|ma|mon|page|onglet|fenetre|site|web|de|du|d|qui est ouverte?)\b|['’]", " ", n).strip()
    page = bool(re.search(r"\b(page|onglet|site)\b", n)) or mot in SITES
    candidates = ([_derniere_fenetre] if _derniere_fenetre and u32.IsWindow(_derniere_fenetre) else []) + _fenetres()
    if page:
        h = next((x for x in candidates if est_un_navigateur(x) and (not mot or mot in plat(titre_de_page(titre(x))))), None)
    elif not mot:
        h = candidates[0] if _derniere_fenetre and candidates else None
    else:
        h = next((x for x in candidates if mot in plat(titre(x)) and "web renov" not in plat(titre(x))), None)
    if not h:
        raise Arret(f"je ne vois pas {'de page' if page else 'de fenêtre'} « {mot or 'ouverte par moi'} » à fermer (pour un onglet caché, affiche-le d'abord)")
    nom = (titre_de_page(titre(h)) if page else titre(h)) or titre(h)
    if not mettre_devant(h):
        raise Arret("Windows ne met pas cette fenêtre au premier plan : je ne ferme rien")
    appuyer([CTRL, ord("W")] if page else [0x12, 0x73])
    if h == _derniere_fenetre and not u32.IsWindow(h):
        _derniere_fenetre = None
    return f"j'ai {'fermé la page' if page else 'demandé la fermeture de'} « {nom[:80]} »"


# ─── Les ordres ─────────────────────────────────────────────────────────────
VERBES = (r"(?:ouvre|ouvrir|lance|lancer|demarre|va sur|aller sur|ecris|ecrire|ecrit|tape|taper|saisis|appuie|appuyer|presse|double[- ]?clique|clique|cliquer|clic droit|"
          r"deplace|deplacer|bouge|bouger|ferme|fermer|fais une recherche|faire une recherche|recherche|rechercher|cherche|chercher|demonstration|demo)")
PRENOMS = r"(?:atlas|clipia|margaux|hugo|ines|leo|nina|paul|camille)"
# ce qu'on dit avant l'ordre lui-même
POLITESSES = (r"^(?:ok|okay|oui|non|alors|donc|bon|bien|super|parfait|allez|vas[- ]y|maintenant|stp|s['’]il te plait|s['’]il vous plait|merci|et|d['’]accord|"
              r"peux[- ]tu|tu peux|pourrais[- ]tu|tu pourrais|est[- ]ce que tu (?:peux|pourrais)|je veux que tu|je voudrais que tu|j['’]aimerais que tu|je veux|je te demande de|"
              r"fais[- ]le|tu vas)(?![a-z])[\s,!.:;-]*")


def sans_apostrophe(texte):
    """L'ordre sans « ok donc », « Hugo, », « demande à Atlas de », « -moi » ni « s'il te plaît »."""
    s = texte.strip()
    s = re.sub(r"(?i)[\s,]*(?:s['’]il (?:te|vous) pla[iî]t|stp|merci)\s*[.!?]*$", "", s)
    avant = None
    while s != avant:
        avant = s
        for motif in (rf"^{PRENOMS}\s*[,:]\s*", rf"^[a-z]{{2,20}}\s*,\s*(?={VERBES}\b)", rf"^(?:{PRENOMS}\s*[,:]?\s*)?(?:demande|dis) a atlas (?:de |d['’]\s*)?", r"^atlas\s+", POLITESSES):
            m = re.match(motif, plat(s))
            if m and m.end():
                s = s[m.end():].lstrip()
    m = re.match(r"fais(?:[- ]moi)?\s+(?=boug|deplac)", plat(s))          # « fais bouger ma souris »
    if m:
        s = s[m.end():]
    s = re.sub(rf"(?i)^([^\s-]+)[- ](?:moi|nous)\b", lambda g: g.group(1) if re.fullmatch(VERBES, plat(g.group(1))) else g.group(0), s)   # « lance-moi »
    g = re.match(r"(ouvres|lances|fermes|cherches|tapes|bouges|cliques)\b", plat(s))     # « je veux que tu ouvres »
    if g:
        s = s[:g.end() - 1] + s[g.end():]
    return s


def decouper(texte):
    """L'ordre en étapes (verbe, reste). Le texte à écrire entre guillemets est gardé tel quel."""
    s = sans_apostrophe(texte)
    etapes = []
    while s:
        n = plat(s)
        m = re.match(VERBES + r"\b", n)
        if not m:
            return []
        verbe = m.group(0); reste = s[m.end():].lstrip(" :")
        if re.match(r"(?:surtout )?(?:pas|rien)\b", plat(reste)):       # « ferme pas », « touche à rien » : ce n'est pas un ordre
            return []
        verbe = {"ouvrir": "ouvre", "lancer": "lance", "aller sur": "va sur", "ecrire": "ecris", "ecrit": "ecris", "saisis": "ecris", "taper": "tape",
                 "fermer": "ferme", "bouger": "bouge", "cliquer": "clique", "deplacer": "deplace", "appuyer": "appuie",
                 "rechercher": "cherche", "recherche": "cherche", "chercher": "cherche", "fais une recherche": "cherche", "faire une recherche": "cherche"}.get(verbe, verbe)
        if verbe in ("ecris", "tape"):
            g = re.match(r"[«\"“]\s*(.*?)\s*[»\"”]", reste, re.S)
            if g:
                etapes.append((verbe, g.group(1))); reste = reste[g.end():]
                s = re.sub(r"^\s*(?:(?:[,.;]|et ensuite\b|puis\b|ensuite\b|et\b)\s*)*", "", reste, flags=re.I)
                continue
        if verbe == "ecris":                    # un texte dicté garde ses virgules et ses « et »
            coupe = re.search(r"\s+(?:puis|ensuite)\s+(?=" + VERBES + r"\b)", reste, re.I)
        else:
            coupe = re.search(r"(?:\s*,\s*|\s+)(?:et ensuite|puis|ensuite|et)\s+(?=" + VERBES + r"\b)|\s*[,;]\s*(?=" + VERBES + r"\b)"
                              r"|\s+et\s+(?=(?:écris|écrit|déplace|démo)\b)", reste, re.I)
        etapes.append((verbe, (reste[:coupe.start()] if coupe else reste).strip()))
        s = reste[coupe.end():] if coupe else ""
    return etapes


def est_un_ordre(texte):
    n = plat(sans_apostrophe(texte))
    if re.match(r"(lancer?|demarre)[rz]? (la prospection|un cycle|le travail)", n):
        return False
    etapes = decouper(texte)
    if not etapes:
        return False
    verbe, reste = etapes[0]
    if verbe == "cherche" and len(etapes) == 1:       # « cherche des clients » reste un travail de prospection
        return bool(re.search(r"\b(google|youtube|internet|le web)\b", plat(reste))) or n.startswith(("fais une recherche", "faire une recherche"))
    return True


def demande_de_controle(texte):
    n = plat(texte)
    if re.search(r"rends? la main|retire.*(controle|pilotage)|lache (la souris|le clavier)|desactive.*(controle|pilotage)", n):
        return "retirer"
    if re.search(r"(prends?|prendre|active|autorise|donne).*(controle|pilotage|la souris|le clavier|les autorisations|la main)", n):
        return "donner"
    return None


def _position_demandee(reste):
    n = plat(reste); l, h = taille_ecran()
    m = re.search(r"(\d{1,5})\s*[ ,x;]\s*(\d{1,5})", n)
    if m:
        return int(m.group(1)), int(m.group(2))
    for mots, p in (("centre", (l // 2, h // 2)), ("milieu", (l // 2, h // 2)), ("haut a droite", (l - 40, 40)), ("bas a droite", (l - 40, h - 80)),
                    ("bas a gauche", (40, h - 80)), ("haut a gauche", (60, 60))):
        if mots in n:
            return p
    return None


def _une_etape(verbe, reste):
    global _derniere_fenetre
    nom = re.sub(r"^(sur |le site |la page |le )+", "", plat(reste).strip(" .!«»\""))
    if verbe in ("ouvre", "lance", "demarre", "va sur") and nom in SITES:
        return aller_sur(nom)
    if verbe in ("ouvre", "lance", "demarre", "va sur"):
        adresse = re.search(r"\b((?:https?://)?[\w-]+(?:\.[\w-]+)*\.(?:com|fr|net|org|io|eu|be|ch)(?:/\S*)?)", reste, re.I)
        if adresse:
            return aller_a(adresse.group(1))
        site = re.match(r"site (?:web |internet )?(?:de |du |des |d['’]\s*)?(.+)$", nom)
        if site:
            cible = site.group(1).strip()
            if cible in SITES:
                return aller_sur(cible)
            return chercher(cible, "google") + ". Je ne connais pas l'adresse de ce site et je ne vois pas l'écran : donne-moi son adresse (exemple.fr) pour que je l'ouvre directement"
    if verbe in ("ouvre", "lance", "demarre") and nom in ("chrome", "google chrome", "navigateur", "un navigateur", "edge", "microsoft edge"):
        ouvrir_navigateur()
        return "j'ai ouvert le navigateur"
    if verbe == "va sur":
        raise Arret("je connais Google et YouTube ; pour un autre site, dis « ouvre Chrome » puis « tape son adresse puis appuie sur Entrée »")
    if verbe == "cherche":
        m = re.search(r"\s*\bsur\s+(google|youtube|internet|le web)\b\s*", reste, re.I)
        site = None if not m else ("youtube" if m.group(1).lower() == "youtube" else "google")
        quoi = (reste[:m.start()] + " " + reste[m.end():]) if m else reste
        return chercher(re.sub(r"(?i)^\s*(par exemple\s*,?\s*)?(sur\s+)?", "", quoi), site)
    if verbe == "tape" and est_un_navigateur(_derniere_fenetre):       # dans le navigateur, on tape puis on valide
        if not mettre_devant(_derniere_fenetre):
            raise Arret("le navigateur n'est plus au premier plan")
        h = _derniere_fenetre; saisi = reste.strip(" «»\"")
        time.sleep(0.4); ecrire(saisi, h); time.sleep(0.8); appuyer([ENTREE])
        return f"j'ai tapé « {saisi} » et validé (page « {attendre_titre(h, saisi[:18])} »)"
    if verbe in ("ecris", "tape"):
        if not _derniere_fenetre or not u32.IsWindow(_derniere_fenetre) or not mettre_devant(_derniere_fenetre):
            raise Arret("dis-moi d'abord où écrire, par exemple « ouvre le bloc-notes et écris Bonjour »")
        time.sleep(0.4); ecrire(reste, _derniere_fenetre)
        return f"j'ai écrit {len(reste)} caractères"
    if verbe in ("appuie", "presse"):
        r = re.sub(r"^(sur\s+)", "", reste, flags=re.I)
        codes = codes_touches(r)
        if _derniere_fenetre and u32.IsWindow(_derniere_fenetre):
            mettre_devant(_derniere_fenetre)
        appuyer(codes)
        return f"j'ai appuyé sur {r.strip(' .')}"
    if "cli" in verbe:
        p = _position_demandee(reste)
        if p:
            deplacer(*p)
        cliquer(droit="droit" in verbe or "droit" in plat(reste), double=verbe.startswith("double"))
        return "j'ai cliqué en %d, %d" % position()
    if verbe in ("deplace", "bouge"):
        p = _position_demandee(reste)
        if p:
            return "la souris est en %d, %d" % deplacer(*p, duree=1.2)
        x, y = position()
        for dx, dy in ((220, 0), (220, 160), (0, 160), (0, 0)):
            deplacer(x + dx, y + dy, 0.5)
        return "j'ai bougé la souris"
    if verbe == "ferme":
        return fermer(reste)
    if verbe in ("demonstration", "demo"):
        return demonstration()
    raise Arret("ordre non compris. " + MODE_D_EMPLOI)


def demonstration():
    """La preuve : la souris fait un grand cercle, puis Atlas ouvre le Bloc-notes et écrit."""
    l, h = taille_ecran(); r = min(l, h) // 4
    deplacer(l // 2 + r, h // 2, 1.0)
    for i in range(1, 49):
        a = i / 48 * 2 * math.pi
        deplacer(l // 2 + r * math.cos(a), h // 2 + r * math.sin(a), 0.035)
    _, f = ouvrir("bloc-notes")
    time.sleep(0.5)
    ecrire("Bonjour, ici Atlas, le super agent.\nJe viens de déplacer ta souris, d'ouvrir le Bloc-notes et d'écrire ce texte moi-même, "
           f"le {maintenant():%d/%m/%Y à %H:%M}.\nPour m'arrêter : touche Échap, ou la souris dans le coin en haut à gauche.", f)
    return "démonstration terminée : le texte est dans le Bloc-notes"


def executer(texte):
    """Exécute un ordre déjà autorisé et renvoie le compte rendu."""
    if not DISPONIBLE:
        return "Le pilotage de la souris et du clavier n'existe que sous Windows pour l'instant."
    if not autorise():
        return "Je n'ai pas ton accord pour piloter le PC."
    etapes = decouper(texte)
    if not etapes:
        return MODE_D_EMPLOI
    if not _verrou.acquire(blocking=False):
        return "Je suis déjà en train de piloter : attends la fin ou appuie sur Échap."
    fait = []
    try:
        u32.GetAsyncKeyState(0x1B)
        journal("atlas", f"Je prends la souris et le clavier : « {texte[:120]} ». Échap pour m'arrêter.", action="pilotage")
        time.sleep(1.5)
        for verbe, reste in etapes[:12]:
            verifier_arret(); fait.append(_une_etape(verbe, reste)); time.sleep(0.4)
            if apres_etape:
                apres_etape(verbe, reste, fait[-1])
        bilan = "C'est fait : " + ", puis ".join(fait) + "."
    except Arret as e:
        bilan = (("Fait avant l'arrêt : " + ", puis ".join(fait) + ". ") if fait else "") + f"Je me suis arrêté : {e}."
    except (ValueError, OSError) as e:
        bilan = f"Je n'ai pas pu : {e}"
    finally:
        _verrou.release()
    journal("atlas", bilan, action="pilotage")
    return bilan
