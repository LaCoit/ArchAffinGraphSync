@echo off
rem Graphic Sync: duplo clique, ou arrastar para aqui a pasta GraphicSync do projeto.
chcp 65001 >nul
call "%~dp0preparar.bat" || goto erro
rem Sem pasta, é o motor que a pergunta: o set /p perde caminhos com acentos.
"%~dp0.venv\Scripts\graphicsync.exe" run "%~1" %2 || goto erro
exit /b 0

:erro
if "%~2"=="" pause
exit /b 1
