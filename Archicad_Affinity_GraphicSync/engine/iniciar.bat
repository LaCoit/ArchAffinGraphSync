@echo off
rem Graphic Sync: duplo clique, ou arrastar para aqui a pasta GraphicSync do projeto.
chcp 65001 >nul
set "PROJETO=%~1"
"%~dp0.venv\Scripts\python.exe" -c "import graphicsync, pypdfium2, pikepdf" >nul 2>&1 || (
    echo A preparar o Graphic Sync, só na primeira vez ou depois de uma atualização...
    py -3 -m venv "%~dp0.venv" || goto erro
    "%~dp0.venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -e "%~dp0." || goto erro
)
if "%PROJETO%"=="" set /p "PROJETO=Pasta GraphicSync do projeto (ao lado do .pln): "
"%~dp0.venv\Scripts\graphicsync.exe" run "%PROJETO%" %2 || goto erro
exit /b 0

:erro
echo.
echo Não funcionou. É preciso Python 3.11 ou mais recente: https://www.python.org/downloads/
if "%~2"=="" pause
exit /b 1
