@echo off
chcp 65001 >nul
title Outils video de Nina (facultatif)
cd /d "%~dp0"
echo Installe de quoi filmer les maquettes avec une voix off hors ligne : environ 600 Mo. Chrome doit etre installe.
pause
if not exist ".venv\Scripts\python.exe" python -m venv --system-site-packages .venv
".venv\Scripts\python.exe" -m pip install --no-cache-dir -r requirements-video.txt || goto erreur
".venv\Scripts\python.exe" equipe\telecharger_voix.py || goto erreur
echo Termine : Nina filmera au prochain cycle.
pause
exit /b
:erreur
echo Une etape a echoue. Faites une capture de cette fenetre.
pause
