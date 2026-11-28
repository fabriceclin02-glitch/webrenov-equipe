"""Logo futuriste propre à chaque entreprise, en SVG (aucune image téléchargée, aucun droit d'auteur).

L'emblème est tiré du nom : initiales, forme (hexagone, anneau orbital, losange, double cadre) et couple de couleurs néon
changent d'une entreprise à l'autre, mais restent les mêmes pour une même entreprise d'une fois sur l'autre.
"""
import hashlib, html, math, re, unicodedata

PALETTES = [("#8b5cf6", "#22d3ee"), ("#6366f1", "#2dd4bf"), ("#a855f7", "#f472b6"), ("#3b82f6", "#22d3ee"),
            ("#14b8a6", "#a3e635"), ("#f59e0b", "#f43f5e"), ("#0ea5e9", "#818cf8"), ("#ec4899", "#8b5cf6")]
FORMES = ("hexagone", "orbite", "losange", "cadre")
MOTS_VIDES = {"le", "la", "les", "l", "de", "du", "des", "d", "et", "au", "aux", "a", "en", "chez", "sarl", "sas", "eurl", "the"}


def _plat(t: str) -> str:
    t = unicodedata.normalize("NFD", t)
    return "".join(c for c in t if not unicodedata.combining(c))


def initiales(nom: str) -> str:
    nom = re.split(r"\s*Connu sous\s*:", nom or "")[0]
    mots = [m for m in re.findall(r"[A-Za-zÀ-ÿ0-9]+", nom) if m.lower() not in MOTS_VIDES]
    if not mots:
        return "W"
    if len(mots) == 1:
        return _plat(mots[0][:2]).upper()
    return _plat(mots[0][0] + mots[1][0]).upper()


def _graine(nom: str) -> int:
    return int(hashlib.sha1((nom or "").strip().lower().encode("utf-8")).hexdigest()[:8], 16)


def emblem(nom: str, taille: int = 40, ident: str = "") -> str:
    """L'emblème seul, carré, en SVG en ligne."""
    g = _graine(nom)
    c1, c2 = PALETTES[g % len(PALETTES)]
    forme = FORMES[(g >> 4) % len(FORMES)]
    lettres = html.escape(initiales(nom))
    i = ident or f"lg{g % 100000}"
    if forme == "hexagone":
        pts = " ".join(f"{50 + 44 * math.cos(math.radians(60 * k - 90)):.1f},{50 + 44 * math.sin(math.radians(60 * k - 90)):.1f}" for k in range(6))
        trace = (f'<polygon points="{pts}" fill="#0b0b1e" stroke="url(#{i}g)" stroke-width="4"/>'
                 f'<polygon points="{pts}" fill="none" stroke="{c2}" stroke-opacity=".35" stroke-width="1" transform="scale(.82) translate(11 11)"/>')
    elif forme == "orbite":
        trace = (f'<circle cx="50" cy="50" r="36" fill="#0b0b1e" stroke="url(#{i}g)" stroke-width="4"/>'
                 f'<ellipse cx="50" cy="50" rx="47" ry="15" fill="none" stroke="{c2}" stroke-width="2" stroke-dasharray="2 5" transform="rotate(-24 50 50)"/>'
                 f'<circle cx="91" cy="34" r="3.5" fill="{c2}"/>')
    elif forme == "losange":
        trace = (f'<rect x="20" y="20" width="60" height="60" rx="10" fill="#0b0b1e" stroke="url(#{i}g)" stroke-width="4" transform="rotate(45 50 50)"/>'
                 f'<path d="M50 3 L50 13 M50 87 L50 97 M3 50 L13 50 M87 50 L97 50" stroke="{c2}" stroke-width="2.5" stroke-linecap="round"/>')
    else:
        trace = (f'<rect x="8" y="8" width="84" height="84" rx="22" fill="#0b0b1e" stroke="url(#{i}g)" stroke-width="4"/>'
                 f'<path d="M8 34 V22 Q8 8 22 8 H34 M66 92 H78 Q92 92 92 78 V66" fill="none" stroke="{c2}" stroke-width="3" stroke-linecap="round" transform="translate(-5 -5) scale(1.1)"/>')
    police = 34 if len(lettres) > 1 else 42
    return (f'<svg class="emblem" viewBox="0 0 100 100" width="{taille}" height="{taille}" role="img" aria-label="Logo {html.escape(nom)}" '
            f'xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="{i}g" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>'
            f'<filter id="{i}f" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="2.2" result="b"/>'
            f'<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>'
            f'<g filter="url(#{i}f)">{trace}</g>'
            f'<text x="50" y="50" dy=".35em" text-anchor="middle" font-family="Space Grotesk, Inter, system-ui, sans-serif" font-weight="700" '
            f'font-size="{police}" letter-spacing="1" fill="url(#{i}g)">{lettres}</text></svg>')


def couleurs(nom: str) -> tuple:
    return PALETTES[_graine(nom) % len(PALETTES)]


CSS = """
.logo{display:inline-flex;align-items:center;gap:10px}
.logo .emblem{flex:none;filter:drop-shadow(0 0 10px var(--lg1,rgba(139,92,246,.45)))}
.logo .mot{text-transform:uppercase;letter-spacing:.14em;font-size:.86em;overflow:hidden;text-overflow:ellipsis}
.emblem-hero{display:block;margin:0 0 18px;filter:drop-shadow(0 0 28px var(--lg1,rgba(139,92,246,.55)))}
@media (max-width:640px){.emblem-hero{width:72px;height:72px}}
"""
