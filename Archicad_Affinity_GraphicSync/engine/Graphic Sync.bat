@echo off
rem Abre a janela do Graphic Sync a partir do codigo-fonte. O pacote de Windows traz tudo e nao precisa disto.
call "%~dp0preparar.bat" || (
    pause
    exit /b 1
)
start "" "%~dp0.venv\Scripts\pythonw.exe" -m graphicsync.app %*
