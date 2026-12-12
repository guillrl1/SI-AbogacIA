@echo off
rem Bench rapido de hoy: solo BM-04 (in dubio), BM-08 (legitima defensa), BM-09 y BM-10 (confesion), con los modelos y reservas de bench_groq.bat.
rem Si un modelo agota su cuota diaria, el informe lo anota (seccion Incidencias) y sigue con la reserva.
rem Lanza los 10 casos (ficticios) con Groq. La clave va en .env como LLM_API_KEY=... y no se muestra.
rem Necesita Ollama abierto (embeddings). No cambia el modo local.
cd /d "%~dp0"
findstr /r /c:"^LLM_API_KEY=." .env >nul || (echo Falta la clave: anade la linea LLM_API_KEY=tu_clave al archivo .env & pause & exit /b 1)
set PYTHONUTF8=1
set LLM_BACKEND=openai
set LLM_URL=https://api.groq.com/openai/v1
set MODELO_PERITO=openai/gpt-oss-120b
set MODELO_PARTES=openai/gpt-oss-120b
set MODELO_JUEZ=qwen/qwen3.8-27b
rem Reservas: si un modelo agota sus 200.000 tokens diarios, el rol sigue con el siguiente de la lista.
rem Nunca se elige una reserva que deje al Juez en la misma familia que Fiscal y Defensa.
rem Reparto: Perito y partes en gpt-oss (reserva gpt-oss-20b), Juez en qwen (sin reserva: la otra familia es la de las partes).
set MODELO_RESERVA_PERITO=openai/gpt-oss-20b,qwen/qwen3.8-27b
set MODELO_RESERVA_PARTES=openai/gpt-oss-20b
".venv\Scripts\python.exe" -u -m scripts.evaluar_benchmark --casos BM-04 BM-08 BM-09 BM-10 --etiqueta groq_ahora
pause
