@echo off
rem Prueba BM-01 (caso ficticio) con Groq. La clave va en .env como LLM_API_KEY=... y no se muestra.
rem Necesita Ollama abierto (embeddings). No cambia el modo local.
cd /d "%~dp0"
findstr /r /c:"^LLM_API_KEY=." .env >nul || (echo Falta la clave: anade la linea LLM_API_KEY=tu_clave al archivo .env & pause & exit /b 1)
set PYTHONUTF8=1
set LLM_BACKEND=openai
set LLM_URL=https://api.groq.com/openai/v1
set MODELO_PERITO=openai/gpt-oss-20b
set MODELO_PARTES=qwen/qwen3.8-27b
set MODELO_JUEZ=openai/gpt-oss-120b
".venv\Scripts\python.exe" -u -m scripts.evaluar_benchmark --casos BM-01 --etiqueta groq
pause
