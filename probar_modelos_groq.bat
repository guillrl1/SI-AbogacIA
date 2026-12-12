@echo off
rem Lista los modelos de Groq y prueba los que indiques (o los de reserva por defecto) con una peticion
rem pequena y salida estructurada. Cada modelo tiene su propia cuota diaria, asi que los que hoy no has
rem usado deberian responder. Uso:  probar_modelos_groq.bat   o   probar_modelos_groq.bat modelo1 modelo2
rem Guarda lo que sale en data\modelos_groq.txt (no contiene claves).
cd /d "%~dp0"
set PYTHONUTF8=1
set LLM_BACKEND=openai
set LLM_URL=https://api.groq.com/openai/v1
set LLM_API_KEY_VAR=LLM_API_KEY
set MODELOS=%*
if "%MODELOS%"=="" set MODELOS=openai/gpt-oss-20b openai/gpt-oss-120b qwen/qwen3.8-27b openai/gpt-oss-safeguard-20b
".venv\Scripts\python.exe" -u -m scripts.probar_proveedor %MODELOS% > data\modelos_groq.txt 2>&1
type data\modelos_groq.txt
echo.
echo Guardado en data\modelos_groq.txt. Pasalo a Claude.
pause
