@echo off
rem Prueba rapida de Groq y de Google AI Studio: lista modelos y manda a cada uno una peticion pequena
rem (sin expedientes). Las claves van en .env (LLM_API_KEY y GOOGLE_AI_STUDIO_API_KEY) y no se muestran.
cd /d "%~dp0"
set PYTHONUTF8=1
set LLM_BACKEND=openai

echo ===== Groq =====
setlocal
set LLM_URL=https://api.groq.com/openai/v1
set LLM_API_KEY_VAR=LLM_API_KEY
".venv\Scripts\python.exe" -u -m scripts.probar_proveedor openai/gpt-oss-120b qwen/qwen3.8-27b
endlocal

echo.
echo ===== Google AI Studio =====
setlocal
set LLM_URL=https://generativelanguage.googleapis.com/v1beta/openai
set LLM_API_KEY_VAR=GOOGLE_AI_STUDIO_API_KEY
set LLM_REASONING_EFFORT=low
".venv\Scripts\python.exe" -u -m scripts.probar_proveedor gemini-3.8-flash
endlocal
pause
