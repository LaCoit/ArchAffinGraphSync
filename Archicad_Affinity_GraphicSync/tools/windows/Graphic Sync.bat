@echo off
rem Abre a janela do Graphic Sync. Tambem se podem largar PDFs em cima deste ficheiro.
if not exist "%~dp0motor\python\pythonw.exe" (
    echo Falta a pasta "motor". Extraia o ZIP inteiro antes de abrir.
    pause
    exit /b 1
)
start "" /d "%~dp0motor" "%~dp0motor\python\pythonw.exe" -m graphicsync.app %*
