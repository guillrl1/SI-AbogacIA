@echo off
rem Mide la recuperacion del RAG en modo vectorial e hibrido (no pisa informes existentes).
cd /d "%~dp0"
set PYTHONUTF8=1
echo [1/2] Midiendo modo vectorial. No muestra nada hasta terminar las 23 consultas...
".venv\Scripts\python.exe" -u -m scripts.evaluar_recuperacion --modo vectorial
echo [2/2] Midiendo modo hibrido. No muestra nada hasta terminar las 23 consultas...
".venv\Scripts\python.exe" -u -m scripts.evaluar_recuperacion --modo hibrido
echo Terminado. Ya puedes cerrar esta ventana.
pause
