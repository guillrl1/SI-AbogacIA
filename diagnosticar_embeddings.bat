@echo off
rem Diagnostico de embeddings en este equipo: hardware, Ollama, bge-m3, coherencia con el indice y recuperacion real.
rem Guarda todo en data\diagnostico_embeddings_[fecha].txt (y data\diagnostico_rankings_[fecha].json). No modifica el indice.
rem Para que los tiempos sean representativos, cierra antes el benchmark y los juegos. Ollama debe estar abierto.
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto sinentorno
set PYTHONUTF8=1
echo Diagnosticando embeddings. Tarda unos minutos (mide 23 consultas en 3 modos)...
"%PY%" -u -m scripts.diagnosticar_embeddings
if errorlevel 1 goto error
echo.
echo Terminado. Pasale a Claude el archivo data\diagnostico_embeddings_*.txt mas reciente.
goto fin
:sinentorno
echo Ejecuta antes arrancar_demo.bat para crear el entorno.
goto fin
:error
echo.
echo Algo ha fallado. Copia el texto de esta ventana y pasaselo a Claude.
:fin
pause
