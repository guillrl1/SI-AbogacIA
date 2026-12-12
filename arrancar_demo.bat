@echo off
rem Prepara el entorno con uv y abre AbogacIA en http://localhost:8501
cd /d "%~dp0"

where uv >nul 2>nul
if not errorlevel 1 goto entorno
echo No se ha encontrado uv. Instalando con winget...
winget install --id=astral-sh.uv -e
set "PATH=%PATH%;%LOCALAPPDATA%\Microsoft\WinGet\Links"
where uv >nul 2>nul
if errorlevel 1 goto error

:entorno
if exist ".venv\Scripts\python.exe" goto dependencias
echo Creando el entorno con Python 3.13...
uv venv --python 3.13
if errorlevel 1 goto error

:dependencias
echo Instalando dependencias. La primera vez tarda unos minutos...
uv pip install --python ".venv\Scripts\python.exe" -r requirements.txt
if errorlevel 1 goto error

echo.
echo Abriendo la app. No cierres esta ventana mientras la uses.
".venv\Scripts\python.exe" -m streamlit run app\prototipo.py --server.address localhost --server.port 8501 --server.showEmailPrompt false
if errorlevel 1 goto error
goto fin

:error
echo.
echo Algo ha fallado. Copia el texto de esta ventana y pasaselo a Claude.

:fin
pause
