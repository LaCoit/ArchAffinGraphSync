@echo off
rem Sem o Add-On: arrastar para aqui os PDFs dos Layouts (uma página cada).
rem O projeto fica na pasta GraphicSync, ao lado dos PDFs. O nome do ficheiro identifica o Layout:
rem para atualizar, publicar com o mesmo nome e arrastar outra vez.
chcp 65001 <nul >nul
if "%~1"=="" (
    echo Arraste um ou mais PDFs para cima deste ficheiro.
    pause
    exit /b 1
)
call "%~dp0preparar.bat" || goto erro
set "FALHOU="

:seguinte
if "%~1"=="" goto fim
echo.
echo %~nx1
"%~dp0.venv\Scripts\graphicsync.exe" import "%~dp1GraphicSync" "%~f1" || set "FALHOU=1"
shift
goto seguinte

:fim
if defined FALHOU goto erro
if not defined GRAPHICSYNC_SEM_PAUSA pause
exit /b 0

:erro
if not defined GRAPHICSYNC_SEM_PAUSA pause
exit /b 1
