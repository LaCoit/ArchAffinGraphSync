@echo off
rem Usado por iniciar.bat e importar.bat: instala o motor na pasta .venv, se ainda não estiver.
"%~dp0.venv\Scripts\python.exe" -c "import graphicsync, pypdfium2, pikepdf" >nul 2>&1 && exit /b 0
echo A preparar o Graphic Sync, só na primeira vez ou depois de uma atualização. Pode demorar um minuto...
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1 || goto python
py -3 -m venv "%~dp0.venv" || goto erro
"%~dp0.venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -e "%~dp0." || goto erro
exit /b 0

:python
echo.
echo É preciso Python 3.11 ou mais recente: https://www.python.org/downloads/
exit /b 1

:erro
echo.
echo Não foi possível instalar. Confirme a ligação à Internet, apague a pasta .venv e tente de novo:
echo %~dp0.venv
exit /b 1
