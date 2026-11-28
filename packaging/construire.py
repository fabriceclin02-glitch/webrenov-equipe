"""Construit l'exécutable avec PyInstaller sur la machine de GitHub Actions.   python packaging/construire.py [--dossier]"""
import os, sys
import PyInstaller.__main__

mac = sys.platform == "darwin"
nom = "webrenov-equipe" if sys.platform.startswith("linux") else "WebRenovEquipe"
args = ["lancer.py", "--name", nom, "--noconfirm", "--clean", "--collect-data", "certifi",
        "--add-data", f"equipe_app/web{os.pathsep}equipe_app/web",
        "--add-data", f"equipe_app/maquette{os.pathsep}equipe_app/maquette",
        "--onedir" if mac else "--onefile"]
if not sys.platform.startswith("linux"):
    args.append("--windowed")
if mac:
    args += ["--osx-bundle-identifier", "fr.webrenov.equipe"]
PyInstaller.__main__.run(args)
