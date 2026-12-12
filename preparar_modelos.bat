@echo off
rem Descarga los modelos del perfil ligero, crea el indice y comprueba el entorno.
rem Requiere Ollama instalado y abierto, y haber ejecutado antes arrancar_demo.bat.
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto sinentorno
set PYTHONUTF8=1
"%PY%" -u -m scripts.instalar_modelos
if errorlevel 1 goto error
"%PY%" -u -m scripts.indexar
if errorlevel 1 goto error
"%PY%" -u -m scripts.comprobar_entorno
goto fin
:sinentorno
echo Ejecuta antes arrancar_demo.bat para crear el entorno.
goto fin
:error
echo.
echo Algo ha fallado. Copia el texto de esta ventana y pasaselo a Claude.
:fin
pause
