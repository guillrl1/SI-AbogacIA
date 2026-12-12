@echo off
rem Compara modelos de embeddings candidatos con las 23 consultas de prueba. NO toca data\chroma ni cambia el modelo por defecto.
rem Cada candidato: ollama pull, indice propio en data\chroma_[etiqueta], evaluacion en los 3 modos, ollama stop.
rem Descargas aproximadas (fichas de ollama.com/library):
rem   qwen3-embedding:0.6b    639 MB
rem   embeddinggemma:300m     622 MB
rem   snowflake-arctic-embed2 1,2 GB
rem   qwen3-embedding:4b      2,5 GB   (solo si ejecutas:  comparar_embeddings.bat todos)
rem   bge-m3 (el actual)      1,2 GB   (ya instalado: solo se evalua su indice actual, en modo lectura)
rem Sin "todos" se descargan unos 2,5 GB; con "todos", unos 5 GB. Cierra el benchmark antes: usa la GPU y la falsea.
rem Resultado: data\comparacion_embeddings_[fecha].txt, data\log_indexar_[etiqueta].txt y data\processed\evaluacion_recuperacion_[modo]_[etiqueta].txt
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto sinentorno
set PYTHONUTF8=1
set "TODOS=%~1"

echo.
echo ===== bge-m3 actual: evaluacion del indice existente (solo lectura) =====
set "CHROMA_DIR=data\chroma"
"%PY%" -u -m scripts.evaluar_recuperacion --modo vectorial --sufijo _bge-m3
"%PY%" -u -m scripts.evaluar_recuperacion --modo hibrido --sufijo _bge-m3
"%PY%" -u -m scripts.evaluar_recuperacion --modo palabras --sufijo _bge-m3

rem Qwen3-Embedding: la consulta lleva instruccion; los documentos no.
set "EMBEDDING_PREFIJO_CONSULTA=Instruct: Given a legal question in Spanish, retrieve the articles of the Spanish Penal Code that answer it\nQuery:"
set "EMBEDDING_PREFIJO_DOCUMENTO="
call :candidato qwen3-0.6b qwen3-embedding:0.6b "639 MB"

rem EmbeddingGemma: prefijos de su ficha oficial (task: search result / query: / title: none / text: ).
set "EMBEDDING_PREFIJO_CONSULTA=task: search result | query: "
set "EMBEDDING_PREFIJO_DOCUMENTO=title: none | text: "
call :candidato gemma-300m embeddinggemma:300m "622 MB"

rem Snowflake Arctic Embed 2: solo la consulta lleva "query: ".
set "EMBEDDING_PREFIJO_CONSULTA=query: "
set "EMBEDDING_PREFIJO_DOCUMENTO="
call :candidato arctic2 snowflake-arctic-embed2:568m "1,2 GB"

if /i "%TODOS%"=="todos" goto cuatrob
goto tabla
:cuatrob
set "EMBEDDING_PREFIJO_CONSULTA=Instruct: Given a legal question in Spanish, retrieve the articles of the Spanish Penal Code that answer it\nQuery:"
set "EMBEDDING_PREFIJO_DOCUMENTO="
call :candidato qwen3-4b qwen3-embedding:4b "2,5 GB"

:tabla
set "EMBEDDING_PREFIJO_CONSULTA="
set "EMBEDDING_PREFIJO_DOCUMENTO="
set "CHROMA_DIR="
echo.
echo ===== Tabla comparativa =====
"%PY%" -u -m scripts.tabla_comparativa_embeddings bge-m3=data\chroma qwen3-0.6b=data\chroma_qwen3-0.6b gemma-300m=data\chroma_gemma-300m arctic2=data\chroma_arctic2 qwen3-4b=data\chroma_qwen3-4b
echo.
echo Terminado. Pasale a Claude el archivo data\comparacion_embeddings_*.txt mas reciente.
goto fin

:candidato
set "TAG=%~1"
set "MODELO=%~2"
echo.
echo ===== %TAG%: %MODELO%  (descarga aprox. %~3) =====
ollama pull %MODELO%
if errorlevel 1 goto fallopull
set "EMBEDDING_BACKEND=ollama"
set "EMBEDDING_MODEL=%MODELO%"
set "CHROMA_DIR=data\chroma_%TAG%"
echo Indexando en %CHROMA_DIR% ...
"%PY%" -u -m scripts.indexar > "data\log_indexar_%TAG%.txt" 2>&1
type "data\log_indexar_%TAG%.txt"
findstr /c:"Listo: colecci" "data\log_indexar_%TAG%.txt" >nul
if errorlevel 1 goto falloindex
"%PY%" -u -m scripts.evaluar_recuperacion --modo vectorial --sufijo _%TAG%
"%PY%" -u -m scripts.evaluar_recuperacion --modo hibrido --sufijo _%TAG%
"%PY%" -u -m scripts.evaluar_recuperacion --modo palabras --sufijo _%TAG%
ollama stop %MODELO%
set "CHROMA_DIR="
exit /b 0
:fallopull
echo No se pudo descargar %MODELO%. Se salta este candidato.
exit /b 1
:falloindex
echo No se pudo indexar con %MODELO% (mira data\log_indexar_%TAG%.txt). Se salta este candidato.
ollama stop %MODELO%
exit /b 1

:sinentorno
echo Ejecuta antes arrancar_demo.bat para crear el entorno.
:fin
pause
