# Comandos para ejecutar el proyecto (macOS, Linux y Windows)

En el portátil de Manu hay unos `.bat` con atajos para Windows. **No están en el repositorio** (`*.bat` está en `.gitignore`): este
documento recoge lo que hace cada uno para que se pueda repetir en cualquier sistema. Los `.bat` siguen funcionando en su equipo.

Todos los comandos se lanzan desde la raíz del repositorio. Las claves van **solo en `.env`** (nunca en estos comandos ni en git):
`LLM_API_KEY` para Groq y `GOOGLE_AI_STUDIO_API_KEY` para Google AI Studio. Los casos del benchmark son ficticios; no mandes
expedientes reales a ningún proveedor en la nube.

| | macOS / Linux | Windows (cmd) |
|---|---|---|
| Python del entorno | `.venv/bin/python` | `.venv\Scripts\python.exe` |
| Variable de entorno | `export VAR=valor` (o `VAR=valor comando`) | `set VAR=valor` |
| Texto en UTF-8 | no hace falta | `set PYTHONUTF8=1` |

Más abajo se escribe `python` para abreviar: usa el de `.venv` (`source .venv/bin/activate` en macOS/Linux; `.venv\Scripts\activate` en Windows).

## 1. Instalar y arrancar

```bash
# requisitos: uv (https://docs.astral.sh/uv/) y, para el modo local y los embeddings, Ollama
uv venv --python 3.13
uv pip install -r requirements.txt
python -m streamlit run app/prototipo.py --server.address localhost --server.port 8501 --server.showEmailPrompt false   # demo (arrancar_demo.bat)
```

Modelos, índice vectorial y comprobación del entorno (`preparar_modelos.bat`; necesita Ollama abierto):

```bash
python -m scripts.instalar_modelos
python -m scripts.indexar
python -m scripts.comprobar_entorno
```

Tests (no necesitan Ollama ni claves): `ABOGACIA_TESTS=1 python -m pytest` (en Windows: `set ABOGACIA_TESTS=1` y luego `python -m pytest`).

## 2. Benchmark con Groq

Reparto actual (el Juez debe ser de otra familia que las partes; las reservas se usan si un modelo agota su cuota diaria de 200.000 tokens):

```bash
export LLM_BACKEND=openai
export LLM_URL=https://api.groq.com/openai/v1
export MODELO_PERITO=openai/gpt-oss-120b
export MODELO_PARTES=openai/gpt-oss-120b
export MODELO_JUEZ=qwen/qwen3.8-27b
export MODELO_RESERVA_PERITO=openai/gpt-oss-20b,openai/gpt-oss-safeguard-20b,qwen/qwen3.8-27b
export MODELO_RESERVA_PARTES=openai/gpt-oss-20b,openai/gpt-oss-safeguard-20b

python -u -m scripts.evaluar_benchmark --etiqueta groq10                                   # los 10 casos (bench_groq.bat)
python -u -m scripts.evaluar_benchmark --casos BM-04 BM-08 BM-09 BM-10 --etiqueta groq_ahora   # solo los 4 pendientes (bench_groq_ahora.bat)
```

Un benchmark de 10 casos gasta unos 220.000 tokens: con el plan gratuito caben 1 o 2 al día. Los resultados quedan en `data/resultados/`.
Un caso suelto (`probar_groq.bat`, con el reparto antiguo): `python -u -m scripts.evaluar_benchmark --casos BM-01 --etiqueta groq`.

## 3. Google AI Studio (Gemini)

```bash
export LLM_BACKEND=openai
export LLM_URL=https://generativelanguage.googleapis.com/v1beta/openai
export LLM_API_KEY_VAR=GOOGLE_AI_STUDIO_API_KEY      # nombre de la variable de .env que lleva la clave
export LLM_REASONING_EFFORT=low
export LLM_MAX_INTENTOS=8
export MODELO_PERITO=gemini-3.8-flash MODELO_PARTES=gemini-3.8-flash MODELO_JUEZ=gemini-3.8-flash

python -u -m scripts.evaluar_benchmark --etiqueta google10                                  # bench_google.bat
```

Con Google los tres roles son de la misma familia, así que sirve para comparar proveedores y no como configuración final.
Groq y Google a la vez (`bench_paralelo.bat`): lanza los dos bloques anteriores en dos terminales distintas.

## 4. Probar las claves y los modelos sin mandar expedientes

```bash
export LLM_BACKEND=openai
# Groq (probar_modelos_groq.bat; sin argumentos prueba los cuatro modelos de texto)
LLM_URL=https://api.groq.com/openai/v1 LLM_API_KEY_VAR=LLM_API_KEY \
  python -u -m scripts.probar_proveedor openai/gpt-oss-20b openai/gpt-oss-120b qwen/qwen3.8-27b > data/modelos_groq.txt
# solo listar los modelos del proveedor
LLM_URL=https://api.groq.com/openai/v1 python -m scripts.probar_proveedor --solo-listar
# Google (probar_proveedores.bat)
LLM_URL=https://generativelanguage.googleapis.com/v1beta/openai LLM_API_KEY_VAR=GOOGLE_AI_STUDIO_API_KEY LLM_REASONING_EFFORT=low \
  python -u -m scripts.probar_proveedor gemini-3.8-flash
```

## 5. Modo local (Ollama) y recuperación del RAG

```bash
python -u -m scripts.evaluar_benchmark --perfil ligero --etiqueta ligero      # los 10 casos en local (medir_benchmark.bat; aparcado)
python -u -m scripts.ejecutar_caso BM-02 --perfil ligero                       # un caso, para ver dónde se atasca (diagnosticar_bm02.bat)
python -u -m scripts.evaluar_recuperacion --modo vectorial                     # medir la recuperación (medir_recuperacion.bat)
python -u -m scripts.evaluar_recuperacion --modo hibrido
python -u -m scripts.evaluar_recuperacion --modo palabras
```

## 6. Embeddings: diagnóstico y comparación

```bash
python -u -m scripts.diagnosticar_embeddings        # hardware, Ollama, GPU, coherencia del índice y barrido de la fusión (diagnosticar_embeddings.bat)
```

Comparación de modelos (`comparar_embeddings.bat`). Para cada candidato: descargar el modelo, indexar en su propia carpeta, medir los tres
modos y descargarlo de memoria. Ejemplo con `embeddinggemma:300m` (cada modelo tiene sus prefijos):

```bash
ollama pull embeddinggemma:300m
export EMBEDDING_BACKEND=ollama EMBEDDING_MODEL=embeddinggemma:300m CHROMA_DIR=data/chroma_gemma-300m
export EMBEDDING_PREFIJO_CONSULTA='task: search result | query: ' EMBEDDING_PREFIJO_DOCUMENTO='title: none | text: '
python -u -m scripts.indexar > data/log_indexar_gemma-300m.txt 2>&1
for m in vectorial hibrido palabras; do python -u -m scripts.evaluar_recuperacion --modo $m --sufijo _gemma-300m; done
ollama stop embeddinggemma:300m
unset CHROMA_DIR EMBEDDING_PREFIJO_CONSULTA EMBEDDING_PREFIJO_DOCUMENTO
```

Prefijos de los otros candidatos: `qwen3-embedding:0.6b` (carpeta `data/chroma_qwen3-0.6b`) usa consulta
`'Instruct: Given a legal question in Spanish, retrieve the articles of the Spanish Penal Code that answer it\nQuery:'` y documento vacío;
`snowflake-arctic-embed2:568m` (`data/chroma_arctic2`) usa consulta `'query: '` y documento vacío. El modelo de producción (`bge-m3`, `data/chroma`)
no lleva prefijos. Tabla final:

```bash
python -u -m scripts.tabla_comparativa_embeddings bge-m3=data/chroma qwen3-0.6b=data/chroma_qwen3-0.6b gemma-300m=data/chroma_gemma-300m arctic2=data/chroma_arctic2
```

## 7. Subir la rama al repositorio (`subir_rama.bat`)

```bash
git branch --show-current                  # debe ser manu/revision-12-12
git log --oneline origin/main..HEAD        # lo que se va a subir
git push -u origin manu/revision-12-12     # nunca main, dev ni version-actual; nunca --force
```

Después, abrir un pull request hacia `main` desde la web de GitHub (o con `gh pr create --base main`). Hace falta permiso de escritura en
`guillrl1/SI-AbogacIA`; si no, hacer un fork y abrir el PR desde el fork.

## Comparativa con y sin la cita literal del artículo (13-12)

El arnés está detrás de `VERIFICAR_CITA_ARTICULO` y apagado por defecto. Para medir lo que aporta,
dos ejecuciones con la misma cuota diaria de Groq:

```bash
python -m scripts.evaluar_benchmark --sin-cita-articulo --etiqueta base
python -m scripts.evaluar_benchmark --cita-articulo     --etiqueta con-cita-articulo
```

El informe guarda `verificar_cita_articulo` en los metadatos de cada ejecución, así que las dos se
distinguen después. Para dejarlo encendido en la interfaz y en el pipeline, `VERIFICAR_CITA_ARTICULO=1`
en el `.env`.

## Motor de traducción (13-12)

La traducción de la sentencia tiene dos motores, con el mismo contrato: entra una lista de textos y
sale la misma lista en inglés, o nada (y entonces el texto se queda en español).

```bash
# Modelo local con Ollama (por defecto, no hace falta tocar nada)
TRADUCCION_MOTOR=ollama

# DeepL: la clave va en .env, que no se versiona. Las gratuitas acaban en «:fx»
# y el código elige solo el servidor api-free.deepl.com.
TRADUCCION_MOTOR=deepl
DEEPL_API_KEY=...
```

Con DeepL, los identificadores (`E1`, `art_234`), las cifras, las fechas y los importes se envuelven en
una etiqueta `<noxlate>` y se mandan con `tag_handling=xml` e `ignore_tags`, de modo que el servicio no
puede tocarlos. No es que se confíe en que los respete: se le impide. La comprobación `conserva_ids`
sigue como red de seguridad para el motor local.

Si falta la clave, si DeepL no responde o si agota la cuota (456), el lote devuelve `None` y esos textos
se muestran en español, igual que ya ocurría con el modelo local.
