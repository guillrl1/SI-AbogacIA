@echo off
rem Lanza los 10 casos (ficticios) con Google AI Studio (Gemini). La clave va en .env como
rem GOOGLE_AI_STUDIO_API_KEY=... y no se muestra. Necesita Ollama abierto (embeddings).
rem Cambia aqui los modelos si probar_proveedores.bat muestra otros nombres.
cd /d "%~dp0"
findstr /r /c:"^GOOGLE_AI_STUDIO_API_KEY=." .env >nul || (echo Falta la clave: anade GOOGLE_AI_STUDIO_API_KEY=tu_clave al archivo .env & pause & exit /b 1)
set PYTHONUTF8=1
set LLM_BACKEND=openai
set LLM_URL=https://generativelanguage.googleapis.com/v1beta/openai
set LLM_API_KEY_VAR=GOOGLE_AI_STUDIO_API_KEY
rem Gemini 3 no deja desactivar el razonamiento; "low" lo acorta.
set LLM_REASONING_EFFORT=low
rem El plan gratuito limita peticiones por minuto: mas intentos antes de rendirse.
set LLM_MAX_INTENTOS=8
set MODELO_PERITO=gemini-3.8-flash
set MODELO_PARTES=gemini-3.8-flash
set MODELO_JUEZ=gemini-3.8-flash
".venv\Scripts\python.exe" -u -m scripts.evaluar_benchmark --etiqueta google10
pause
