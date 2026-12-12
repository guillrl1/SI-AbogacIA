@echo off
rem Lanza a la vez el benchmark con Groq y con Google AI Studio, cada uno en su ventana.
rem Cada ejecucion guarda sus casos y su consola.log en data\resultados\casos\<etiqueta>_<fecha>\.
cd /d "%~dp0"
start "Benchmark Groq" cmd /c bench_groq.bat
start "Benchmark Google" cmd /c bench_google.bat
