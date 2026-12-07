@echo off
setlocal
cd /d "%~dp0"
if not exist "tts_service\tts_server.py" (
    echo Fichier manquant : tts_service\tts_server.py
    exit /b 1
)
if not exist "tts_service\vercheval.mp3" (
    echo Fichier manquant : tts_service\vercheval.mp3
    exit /b 1
)
if not exist "tts_service\vercheval.txt" (
    echo Fichier manquant : tts_service\vercheval.txt
    exit /b 1
)
set HF_HUB_OFFLINE=1
call conda run --no-capture-output -n tts-qwen-fast python tts_service\tts_server.py
exit /b %errorlevel%
