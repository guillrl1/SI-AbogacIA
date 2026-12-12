@echo off
rem Lanza los 10 casos del benchmark con el perfil ligero.
rem Cada caso se guarda al terminar en data\resultados\casos\
cd /d "%~dp0"
set PYTHONUTF8=1
echo Benchmark completo. Puede tardar 20-60 minutos o mas. No cierres esta ventana ni suspendas el equipo.
".venv\Scripts\python.exe" -u -m scripts.evaluar_benchmark --perfil ligero --etiqueta ligero
echo Terminado. Ya puedes cerrar esta ventana.
pause
