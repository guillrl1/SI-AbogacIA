# Manu: estado actual de AbogacIA y cómo seguir

Hola, Manu. Esta carpeta es para ti. Resume en qué punto está el proyecto, qué se ha comprobado de verdad y qué falta, y te da
todo lo necesario para continuar tú solo con tu propio Claude Code.

**Fecha de este documento:** 12-12-2026. **Rama de trabajo:** `claude/keen-edison-n2xtbf` (la más avanzada; contiene todo lo anterior de `dev`).

Ficheros de esta carpeta:

| Fichero | Para qué sirve |
|---|---|
| `README.md` | Este resumen: estado, puesta en marcha, qué falta |
| `CLAUDE.md` | Instrucciones largas para tu Claude Code (contexto, reglas, comandos, arquitectura, trampas conocidas) |
| `TAREAS.md` | Lista priorizada de tareas con criterio de "hecho" |
| `PROMPTS.md` | Mensajes listos para pegar en Claude Code, uno por tarea |

---

## 1. Qué es AbogacIA

Simulador de un juicio penal adversarial con varios agentes de IA. Se le da un expediente (texto o PDF) y:

1. El **Perito** extrae una matriz de evidencias (E1, E2...) con IDs calculados por el código, no por el modelo.
2. El **Fiscal** y el **Defensor** (en paralelo) formulan consultas legales, el sistema recupera artículos del Código Penal
   (RAG con ChromaDB y bge-m3, más BM25) y cada uno redacta su escrito citando evidencias y artículos.
3. Un **Validador determinista** (sin LLM) comprueba que cada evidencia citada existe y que cada artículo existe en el índice.
   Si algo falla, devuelve el escrito a su parte con el error (máximo 2 reintentos; si no se corrige, se descarta).
4. Opcionalmente hay una **réplica**.
5. El **Juez** solo ve la matriz, los escritos validados y el texto de los artículos citados (no el expediente en bruto) y
   dicta sentencia: CULPABLE, INOCENTE o duda razonable (*in dubio pro reo*).
6. Todo se exporta a PDF/JSON y se mide con un benchmark de 10 casos.

Todo funciona **en local, sin APIs de pago**, con Ollama. Hay un modo opcional con Groq (ver sección 4).

## 2. Qué se ha comprobado de verdad y qué no

### Comprobado con tests automáticos (`python -m pytest`)
- Grafo LangGraph, bucle de corrección, descarte tras 2 reintentos, réplica, ablaciones.
- Cliente LLM, ingesta segura (anti prompt injection), RAG híbrido, exportación a PDF, interfaz Streamlit.
- Todo con un **Ollama simulado** (`tests/fake_ollama.py`) y respuestas guionizadas (`tests/guion.py`).
- La suite pasa en Python 3.11 y 3.13. Hay 10 tests que se saltan (`test_codigo_penal_real`) porque necesitan el XML del Código Penal
  en `data/raw/` (se baja con `python -m scripts.descargar_codigo_penal`).

Esto demuestra que las piezas están bien conectadas. **No demuestra que un modelo real razone bien.**

### Comprobado con modelos reales (primera ejecución, en el MacBook Air de Guillermo, perfil `ligero`)
- `comprobar_entorno`, `instalar_modelos` (llama3.2:3b, qwen2.5:3b, gemma3:4b, bge-m3) e `indexar` (742 fragmentos en 149 s) funcionan.
- El caso **BM-01** corre de extremo a extremo en unos **6,5 minutos** y el Juez dictó CULPABLE con 18 meses de prisión
  (coincide con lo esperado).
- **Problema visto:** en BM-01 el RAG recuperó artículos irrelevantes (`art_319`, `art_615_bis`, `art_127_sexies`).
  Hay que mejorar la formulación de consultas o el filtrado, y medirlo.
- **Problema serio:** unos 6 min por caso. El benchmark de 10 casos tarda cerca de una hora. Es demasiado lento para iterar.
  Causas probables (hipótesis, aún sin perfilar): tres modelos distintos que se cargan y descargan en 8 GB de RAM, el Juez
  corriendo parte en CPU (con `NUM_CTX=8192`) y muchas llamadas por caso.
- **Estado a las 15:06 UTC del 12-12-2026:** el benchmark completo de 10 casos seguía ejecutándose en el Mac de Guillermo
  (llevaba más de una hora, con la salida en búfer, así que no se veía el avance) y **no hay métricas todavía**. La sesión de Claude
  que lo lanzó **no ha subido ningún commit** a la rama. Mira `data/resultados/` tras `git pull` por si ya hay resultados reales;
  si no los hay, el benchmark habrá que relanzarlo (ver `TAREAS.md`, tareas 2 y 4).
- **Cambios de código pedidos y aún sin hacer:** esa sesión rechazó (con razón) un encargo recibido de otra sesión porque no podía
  comprobar quién lo enviaba, así que **no existe todavía** el reintento ante 429/5xx ni la reserva para `json_schema`, ni el
  perfil `rapido`, ni el progreso con `flush`. Son las tareas 1 y 2 de `TAREAS.md`.

### Datos reales medidos hasta ahora
- Recuperación solo por palabras clave (BM25), 23 consultas: acierto@1 11/23 (48 %), acierto@5 16/23 (70 %), MRR 0,552
  (`data/processed/evaluacion_recuperacion_palabras.txt`).
- Resultado vectorial anterior del equipo (H2): 65 % / 87 % / 0,739 (`data/processed/evaluacion_recuperacion.txt`).
- La recuperación **híbrida** (BM25 + vectorial con RRF) **no se ha medido**: ejecuta `python -m scripts.evaluar_recuperacion`.

### Lo que NO está hecho (y no se puede inventar)
- Las métricas del benchmark (fidelidad, citas, formato, concordancia de fallo, *in dubio pro reo*, equilibrio, latencia).
- La **revisión ciega** de los 10 casos de `benchmark/casos/`. Están en `BORRADOR` y sin `revisiones`; los escribió una IA.
  Cada caso tiene que leerlo otra persona del equipo sin ver el veredicto de referencia. Solo entonces pasa a `APROBADO`.
  Nadie debe rellenar `revisiones` por ellos.
- La prueba de usabilidad con 3-5 voluntarios, el informe, la presentación y el vídeo.
- El objetivo de latencia del Acta (mediana ≤ 45 s) es poco realista con modelos locales en un portátil modesto. Con Groq sí
  podría cumplirse, pero eso solo se sabrá midiendo.
- `docs/grafo.png` no incluye el nodo de réplica (`docs/grafo.mmd` sí). Se regenera con mermaid.live.

## 3. Puesta en marcha (modo local con Ollama)

```bash
git fetch origin
git checkout claude/keen-edison-n2xtbf
git pull
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Instala Ollama (ollama.com/download), ábrelo y ejecuta:

```bash
python -m scripts.comprobar_entorno     # revisa dependencias, RAM/GPU y Ollama; sugiere perfil
python -m scripts.instalar_modelos      # descarga los modelos del perfil y bge-m3
python -m scripts.indexar               # crea el índice vectorial (≈2-3 min)
python -m scripts.ejecutar_caso BM-01   # un caso de extremo a extremo
python -m pytest                        # los tests (no necesitan Ollama)
streamlit run app/prototipo.py          # la interfaz
```

Perfiles (`PERFIL=ligero|estandar|potente` en `.env`): elige según tu equipo. Los nombres de modelos están sin verificar
contra la biblioteca de Ollama; si alguno no existe, cámbialo con `MODELO_PERITO`, `MODELO_PARTES`, `MODELO_JUEZ`.
Más detalle en `docs/modelos_locales.md`.

## 4. Modo opcional con Groq (nube gratuita)

Es para iterar más rápido. **Rompe la regla "todo en local" y los expedientes salen de tu
equipo**, así que úsalo solo con los casos ficticios del benchmark. El cliente `OpenAICompatBackend` envía
`response_format` con `json_schema` estricto, reintenta ante 429/5xx y, si el servidor rechaza el esquema, prueba
un modo menos estricto. El plan gratuito tiene límites de tokens por minuto y por día: míralos en tu cuenta.

1. Crea una cuenta en `console.groq.com` y genera una clave API gratuita (no la compartas ni la subas).
2. En tu `.env` (que está en `.gitignore`) añade:

```bash
LLM_BACKEND=openai
LLM_URL=https://api.groq.com/openai/v1
LLM_API_KEY=<tu clave>
MODELO_PERITO=openai/gpt-oss-120b
MODELO_PARTES=openai/gpt-oss-120b
MODELO_JUEZ=qwen/qwen3.8-27b
MODELO_RESERVA_PERITO=openai/gpt-oss-20b,openai/gpt-oss-safeguard-20b,qwen/qwen3.8-27b
MODELO_RESERVA_PARTES=openai/gpt-oss-20b,openai/gpt-oss-safeguard-20b
```
(Es el reparto de `bench_groq.bat`: Juez de otra familia que las partes y reservas para cuando un modelo agota su cuota diaria.)

Modelos comprobados en la cuenta de Groq el 12-12-2026 (`probar_modelos_groq.bat`): solo 4 son de texto. Los embeddings siguen en Ollama (bge-m3). Más fácil: pon solo `LLM_API_KEY` en `.env` y usa `probar_groq.bat`.
3. Prueba `python -m scripts.ejecutar_caso BM-01` y anota el tiempo.
4. **Las métricas con los modelos de Groq no equivalen a las de modelos locales de 3B.** Apunta siempre con qué modelo se midió cada cifra.

Los `.bat` que se mencionan en este documento son atajos de Windows que no van al repositorio; los comandos equivalentes (macOS, Linux y Windows) están en `docs/comandos.md`.

**Google AI Studio (Gemini)** funciona igual, por su API compatible con OpenAI. Pon `GOOGLE_AI_STUDIO_API_KEY=...` en
`.env` (convive con la de Groq; las claves nuevas empiezan por `AQ.`). `probar_proveedores.bat` prueba las dos claves sin
mandar expedientes, `bench_google.bat` lanza los 10 casos con Gemini y `bench_paralelo.bat` lanza Groq y Google a la vez.
Con Google, los tres roles usan la misma familia (Gemini), lo que rompe la regla de «Juez de otro proveedor»: sirve para
comparar proveedores, no como configuración final.

## 5. Qué hacer primero

1. `git pull` y leer `git log --oneline -15` para ver lo último que subió la sesión del Mac.
2. Ejecutar la suite de tests.
3. Seguir `TAREAS.md` en orden. Lo más valioso: **medir de verdad** (benchmark con Groq o con un perfil local rápido) y
   **mejorar la recuperación del RAG**.
4. Abrir Claude Code en la raíz del repo y pegarle el primer mensaje de `PROMPTS.md`. Para que lea las instrucciones
   automáticamente, copia la guía a la raíz (`cp Manu/CLAUDE.md CLAUDE.md`) o dile que lea `Manu/CLAUDE.md` primero.
   Si usas la copia en la raíz, no la subas si Guillermo no está de acuerdo (avísale).

## 6. Dónde está cada cosa

```
abogacia/        código: config, llm, ingesta, agentes/, grafo/, rag/, pipeline, evaluacion, exportar
app/prototipo.py interfaz Streamlit
benchmark/       casos BM-01..BM-10 (JSON + PDF), plantilla
scripts/         comandos (python -m scripts.<nombre>)
tests/           pruebas con Ollama simulado
docs/            arquitectura, RAG, benchmark, modelos locales, estado y pendientes
data/            Código Penal procesado, índice, resultados
Manu/            esta carpeta
```
