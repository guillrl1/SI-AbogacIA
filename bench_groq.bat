@echo off
rem Lanza los 10 casos (ficticios) con Groq. La clave va en .env como LLM_API_KEY=... y no se muestra.
rem Necesita Ollama abierto (embeddings). No cambia el modo local.
cd /d "%~dp0"
findstr /r /c:"^LLM_API_KEY=." .env >nul || (echo Falta la clave: anade la linea LLM_API_KEY=tu_clave al archivo .env & pause & exit /b 1)
set PYTHONUTF8=1
set LLM_BACKEND=openai
set LLM_URL=https://api.groq.com/openai/v1
set MODELO_PERITO=openai/gpt-oss-120b
set MODELO_PARTES=qwen/qwen3.8-27b
set MODELO_JUEZ=openai/gpt-oss-120b
rem Reservas: si un modelo agota sus 200.000 tokens diarios, el rol sigue con el siguiente de la lista.
rem Nunca se elige una reserva que deje al Juez en la misma familia que Fiscal y Defensa.
rem Fiscal y Defensa (qwen) no tienen reserva valida en Groq: la unica otra familia es gpt-oss, la del Juez.
set MODELO_RESERVA_PERITO=qwen/qwen3.8-27b,openai/gpt-oss-20b
set MODELO_RESERVA_JUEZ=openai/gpt-oss-20b
".venv\Scripts\python.exe" -u -m scripts.evaluar_benchmark --etiqueta groq10
pause
