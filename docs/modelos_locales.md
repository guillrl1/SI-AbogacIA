# Modelos locales: qué usar según el equipo

AbogacIA funciona **100 % en local y sin claves de API**. Los modelos los ejecuta [Ollama](https://ollama.com)
(macOS, Windows y Linux; usa Metal en Mac y CUDA en GPU NVIDIA). El coste de API es siempre 0 €.

> **Importante.** Los nombres de modelo de esta página son los *valores por defecto* de
> `abogacia/config.py`. Se escogieron por ser modelos pequeños, multilingües y con salida estructurada fiable,
> pero **no se han podido descargar ni ejecutar al desarrollar esta versión** (el entorno de desarrollo no tenía
> acceso a Ollama ni a Hugging Face). Compruébalos con `ollama list` y cámbialos en `.env` (`MODELO_*`) si prefieres
> otros o si hay versiones más recientes. Los tamaños son aproximados.

## Perfiles

| Perfil | Equipo orientativo | Perito | Fiscal y Defensor | Juez | Embeddings |
|---|---|---|---|---|---|
| `ligero` | MacBook Air de 8 GB · portátil con GPU de 4 GB de VRAM | `llama3.2:3b` (~2 GB) | `qwen2.5:3b` (~2 GB) | `gemma3:4b` (~3,3 GB) | `bge-m3` (~1,2 GB) |
| `estandar` (por defecto) | 16 GB de RAM: MacBook Air M-series de 16 GB · portátil RTX 3050 con 16 GB de RAM | `llama3.2:3b` | `qwen2.5:7b` (~4,7 GB) | `llama3.1:8b` (~4,9 GB) | `bge-m3` |
| `potente` | 24 GB o más de memoria unificada · GPU de 12 GB o más | `qwen2.5:7b` | `qwen2.5:14b` (~9 GB) | `gemma3:12b` (~8 GB) | `bge-m3` |

```bash
python -m scripts.comprobar_entorno     # detecta tu RAM/GPU y sugiere perfil
python -m scripts.instalar_modelos      # descarga los modelos del perfil (ollama pull)
```

Por qué así:

* **Juez de otra familia.** El Acta recomienda que el Juez use otro proveedor para reducir el sesgo de autoafinidad.
  En local equivale a otra *familia* de modelos (Qwen para las partes, Llama o Gemma para el Juez).
* **Fiscal y Defensor, el mismo modelo.** Se ejecutan en paralelo; con un único modelo cargado, Ollama atiende las dos
  peticiones sin cambiar de modelo (`OLLAMA_NUM_PARALLEL=2` si tu equipo tiene memoria de sobra).
* **Perito ligero.** Extraer hechos y evidencias es la tarea más mecánica.
* **Sin modelos «razonadores».** Se evitan por defecto (largas cadenas de pensamiento = lentitud). Si usas un `qwen3`,
  el cliente envía `think: false` automáticamente.

## Portátil con RTX 3050

Casi todos los portátiles con RTX 3050 tienen **4 GB de VRAM** (algunos 6 GB). Un modelo de 7-8 B en 4 bits no cabe
entero: Ollama reparte capas entre GPU y CPU y funciona, pero más despacio.

* Para **demos fluidas**: `PERFIL=ligero` (los modelos de 3-4 B caben en la GPU).
* Para **calidad** (benchmark): `PERFIL=estandar`; espera varios minutos por caso.
* Ollama detecta CUDA solo si el controlador NVIDIA está instalado. `ollama ps` indica cuánto va en GPU.

## MacBook Air

La memoria es unificada: el modelo y el sistema comparten los 8/16 GB. Con 8 GB usa `ligero` y cierra otras
aplicaciones; con 16 GB va bien `estandar`. Ollama usa Metal sin configurar nada.

## Otros servidores locales (NVIDIA y similares)

Si prefieres otro motor local con API compatible con OpenAI (LM Studio, `llama-server` de llama.cpp, vLLM o un
contenedor de NVIDIA NIM), en `.env`:

```ini
LLM_BACKEND=openai
LLM_URL=http://localhost:1234/v1      # la URL de tu servidor
MODELO_PERITO=...  MODELO_PARTES=...  MODELO_JUEZ=...   # nombres tal como los expone el servidor
```

El servidor debe soportar `response_format` con `json_schema` (salida estructurada). Solo se usan servidores locales.
Los modelos de NVIDIA publicados en la biblioteca de Ollama (por ejemplo `nemotron-mini`, de unos 4 B) se pueden
probar con `MODELO_*` igual que cualquier otro.

## Groq (opcional, en la nube)

No es local: el expediente sale del equipo, así que **solo con los casos ficticios del benchmark**. La clave va en `.env`
(`LLM_API_KEY=...`) y `probar_groq.bat` lanza BM-01 con estos modelos sin cambiar el modo local:

```ini
LLM_BACKEND=openai
LLM_URL=https://api.groq.com/openai/v1
MODELO_PERITO=openai/gpt-oss-20b
MODELO_PARTES=qwen/qwen3.8-27b
MODELO_JUEZ=openai/gpt-oss-120b
```

Nombres comprobados el 12-12-2026 (https://console.groq.com/docs/models); `qwen/qwen3.8-27b` es un modelo *preview*.
El plan gratuito limita los tokens por minuto y por día. Los embeddings siguen en Ollama.

## Rendimiento: qué esperar

Un juicio completo son unas 6-8 llamadas al modelo (Perito, consultas y escrito de cada parte, a veces una corrección,
Juez). Con modelos de 7-8 B a 4 bits en un portátil modesto, cada llamada de varios cientos de tokens se mide en
decenas de segundos a minutos. **El objetivo del Acta (mediana ≤ 45 s, p95 ≤ 60 s) pensaba en APIs remotas y no es
realista en local con estos equipos**; mide tu latencia con `python -m scripts.evaluar_benchmark` y documéntala en el informe.
La primera llamada a cada modelo, además, incluye el tiempo de carga en memoria (`KEEP_ALIVE=15m` lo mantiene cargado).

Ajustes útiles:

| Variable | Para qué |
|---|---|
| `NUM_CTX=8192` | Ventana de contexto. Ollama usa por defecto una mucho menor y **truncaría el expediente en silencio**. |
| `MAX_CHARS_EXPEDIENTE` | Recorta expedientes muy largos (por defecto ~45 % de la ventana: ~9000 caracteres con `NUM_CTX=8192`). Los artículos del Código Penal se recortan solos para que el prompt completo quepa en `NUM_CTX` (`tests/test_agentes.py` lo comprueba con el caso peor). |
| `LLM_TIMEOUT` | Sube el límite en equipos lentos. |
| `LLM_CACHE=1` | Guarda las respuestas en `data/cache/`; repetir una demo es instantáneo. |
| `OLLAMA_MAX_LOADED_MODELS`, `OLLAMA_NUM_PARALLEL` | Variables de Ollama: cuántos modelos mantiene cargados y cuántas peticiones a la vez. |
