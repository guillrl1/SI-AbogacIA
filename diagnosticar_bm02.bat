@echo off
rem Repite BM-02 para ver en que paso se atasca Ollama. Lanzar cuando haya terminado el benchmark.
cd /d "%~dp0"
set PYTHONUTF8=1
echo Ejecutando BM-02. Puede tardar mas de 10 minutos sin mostrar nada. No cierres la ventana.
".venv\Scripts\python.exe" -u -m scripts.ejecutar_caso BM-02 --perfil ligero > data\resultados\diag_bm02.log 2>&1
type data\resultados\diag_bm02.log
pause
