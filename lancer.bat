@echo off
setlocal
cd /d "%~dp0"
title Data Science Toolbox (DST)
echo.
echo  ============================================
echo   Data Science Toolbox (DST)
echo  ============================================
echo.

rem --- 1. Trouver Python (version 3.10 ou plus)
set "PY="
where py >nul 2>&1 && set "PY=py -3"
if not defined PY where python >nul 2>&1 && set "PY=python"
if not defined PY goto sans_python
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if errorlevel 1 goto sans_python

rem --- 2. Preparer DST (la premiere fois seulement)
if not exist ".venv\Scripts\python.exe" (
  echo  Premiere utilisation : preparation de DST, cela prend une minute...
  %PY% -m venv .venv
  if errorlevel 1 goto erreur
)
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
if errorlevel 1 goto erreur

rem --- 3. Demarrer et ouvrir le navigateur
echo  DST demarre. Il s'ouvre dans ton navigateur dans quelques secondes.
echo  Pour quitter : bouton "Quitter DST" dans l'application, ou ferme cette fenetre.
echo.
start "" cmd /c "timeout /t 3 /nobreak >nul & start http://127.0.0.1:8000"
set "DST_LANCEUR=1"
:serveur
".venv\Scripts\python.exe" -m uvicorn server:app --app-dir moteur --host 127.0.0.1 --port 8000
rem Code 43 = "tout remettre a neuf" demande depuis l'application : on refait .venv
if errorlevel 43 (
  echo  Remise a neuf : suppression des outils Python installes pour DST...
  rmdir /s /q .venv
  echo  Preparation de DST, cela prend quelques minutes...
  %PY% -m venv .venv
  if errorlevel 1 goto erreur
  ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
  if errorlevel 1 goto erreur
  goto serveur
)
rem Code 42 = redemarrage demande depuis l'application (apres une mise a jour)
if errorlevel 42 (
  echo  Redemarrage de DST...
  ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
  goto serveur
)
if errorlevel 1 goto erreur
goto fin

:sans_python
echo  Python (version 3.10 ou plus) n'est pas installe sur cet ordinateur.
echo.
choice /C ON /M " Veux-tu que DST l'installe maintenant (O = oui, N = non) "
if errorlevel 2 goto python_manuel
where winget >nul 2>&1
if errorlevel 1 goto python_manuel
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto python_manuel
echo.
echo  Python est installe. Ferme cette fenetre, puis double-clique de nouveau sur lancer.bat.
goto pause_fin

:python_manuel
echo.
echo  Telecharge Python sur https://www.python.org/downloads/
echo  (coche "Add python.exe to PATH" pendant l'installation),
echo  puis double-clique de nouveau sur lancer.bat.
goto pause_fin

:erreur
echo.
echo  Un probleme est survenu. Lis le message d'erreur juste au-dessus : il dit
echo  la vraie cause (bibliotheque manquante, port 8000 deja utilise parce que DST
echo  est peut-etre deja ouvert, etc.). Si tu ne le comprends pas, envoie-le tel quel.
goto pause_fin

:pause_fin
echo.
pause
:fin
endlocal
