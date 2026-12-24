@echo off
rem Graphic Sync: duplo clique, ou arrastar para aqui a pasta GraphicSync do projeto.
chcp 65001 >nul
set "PROJETO=%~1"
call "%~dp0preparar.bat" || goto erro
if "%PROJETO%"=="" set /p "PROJETO=Pasta GraphicSync do projeto (ao lado do .pln): "
if "%PROJETO%"=="" goto erro
rem Copiar como caminho, no Explorador, traz aspas; e uma barra no fim estragava o argumento.
set "PROJETO=%PROJETO:"=%"
if "%PROJETO:~-1%"=="\" set "PROJETO=%PROJETO:~0,-1%"
"%~dp0.venv\Scripts\graphicsync.exe" run "%PROJETO%" %2 || goto erro
exit /b 0

:erro
if "%~2"=="" pause
exit /b 1
