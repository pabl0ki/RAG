@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Local Python environment .venv was not found.
    echo Create it and install requirements.txt before starting the application.
    pause
    exit /b 1
)

echo Starting RAG at http://127.0.0.1:8501
echo Open this address in your browser. Press Ctrl+C to stop the server.
echo.
".venv\Scripts\python.exe" -B app.py
set "rag_exit_code=%errorlevel%"
if not "%rag_exit_code%"=="0" (
    echo.
    echo Application stopped with error %rag_exit_code%.
    pause
)
exit /b %rag_exit_code%
