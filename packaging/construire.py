"""Construit le logiciel avec PyInstaller (sur les machines de GitHub Actions).   python packaging/construire.py"""
import os, sys
import PyInstaller.__main__

linux, mac = sys.platform.startswith("linux"), sys.platform == "darwin"
args = ["lancer.py", "--name", "webrenov-equipe" if linux else "WebRenovEquipe", "--noconfirm", "--clean",
        "--collect-data", "certifi", "--onedir" if mac else "--onefile"]
for source, cible in [("bureau.html", "."), ("gestion.html", "."), ("reglages.html", "."), ("prospection.html", "."), ("tableau.html", "."), ("logo.png", "."), ("logo-dashboard.png", "."), ("icone.ico", "."),
                      ("config.exemple.ini", "."), ("equipe/modeles", "equipe/modeles"), ("equipe/donnees", "equipe/donnees"), ("VERSION", ".")]:
    args += ["--add-data", f"{source}{os.pathsep}{cible}"]
for lourd in ("playwright", "kokoro_onnx", "onnxruntime", "numpy"):      # la vidéo s'installe à part
    args += ["--exclude-module", lourd]
if not linux:
    args += ["--windowed"]
if sys.platform == "win32":
    args += ["--icon", "icone.ico"]
if mac:
    args += ["--osx-bundle-identifier", "fr.webrenov.equipe8"]
PyInstaller.__main__.run(args)
