# Demo potente de AbogacIA: generarla y hornearla

Para Guille (se le puede pasar entero a un asistente de código). Escrito el 13-12-2026.

## Objetivo
Ejecutar el caso de demostración con los mejores modelos que tengamos, elegir la mejor ejecución y dejarla
**horneada**: que la interfaz la reproduzca al instante, sin modelos, sin internet y sin gastar cuota.

## Qué hay y qué falta
| Pieza | Estado |
|---|---|
| Caso `benchmark/casos_demo/DEMO-02.json` (incendio, art. 351 en tentativa; dentro se llama `BM-11`) | Hecho, en `BORRADOR` |
| `scripts/simular_demo.py`: N ejecuciones, puntúa y copia la mejor como `mejor.json` | Hecho, **sin ninguna tanda completa** (el intento local del 13-12 se cortó en la primera) |
| Modo demo de la interfaz | Reproduce un caso antiguo (hurto, `abogacia/demo.py`) con agentes simulados |
| Reproducir una ejecución guardada en la interfaz | **No existe: hay que programarlo** (paso 4) |

## 1. Preparar
- `git pull` de `main` en `guillrl1/SI-AbogacIA` (el PR #4 ya trae DEMO-02 y el script).
- Entorno con `requirements.txt`. Ollama abierto con `bge-m3` (lo usa la búsqueda en el Código Penal, también con Groq).
- Índice: `python -m scripts.indexar`.
- En tu `.env`: `LLM_API_KEY=` con tu clave de Groq (opcional `DEEPL_API_KEY=` para el inglés). No la subas.

## 2. Generar las ejecuciones (Groq, lo más potente que hemos usado)
PowerShell, desde la raíz del repo:

```powershell
$env:PYTHONUTF8="1"
$env:LLM_BACKEND="openai"
$env:LLM_URL="https://api.groq.com/openai/v1"
$env:MODELO_PERITO="openai/gpt-oss-120b"
$env:MODELO_PARTES="openai/gpt-oss-120b"
$env:MODELO_JUEZ="qwen/qwen3.8-27b"
$env:VERIFICAR_CITA_ARTICULO="1"
python -m scripts.simular_demo -n 3 --replica
```

En macOS/Linux, las mismas variables con `export NOMBRE=valor`.

- `--replica` añade la ronda de réplica: se ve más debate, pero tarda y gasta más.
- `VERIFICAR_CITA_ARTICULO=1` exige cita literal del artículo. **No se ha probado con modelos reales**: si falla,
  ponlo a `0` y repite.
- Empieza con 3 ejecuciones. El plan gratuito limita tokens por minuto y por día, así que habrá esperas.
- No pongas modelos de reserva para la demo: es mejor que falle y repetir otro día que hornear un modelo peor.

**Alternativa local**, solo con GPU de 12 GB o más (o 24 GB de memoria unificada): sin las variables de Groq,
`LLM_BACKEND=ollama`, `NUM_CTX=16384` (con 8192 el caso no cabe) y `python -m scripts.simular_demo -n 3 --perfil potente --replica`.

## 3. Elegir la buena
Abre `data/resultados/demo/<fecha>/resumen.md`. No te fíes solo de la puntuación: lee `mejor.json`.

- [ ] Fallo **CULPABLE** y sin aplicar *in dubio pro reo*.
- [ ] Trata la **tentativa** (arts. 15 y 16.1) y explica por qué no hay desistimiento eficaz (art. 16.2): no se sabe
      si paró el fuego el extintor o la humedad.
- [ ] Valora el peligro para el vigilante y la pena sale del marco del caso (2 a 5 años, ver `pena_orientativa`).
- [ ] Se pronuncia sobre la atenuante del art. 21.5 (apagar y llamar al 112).
- [ ] La Defensa **no se inventa hechos** (ya nos ha pasado: confesiones que no existían) y el Juez no los acepta.
- [ ] Los artículos citados vienen al caso, no solo existen.
- [ ] Las citas del Perito están verificadas, o las que no, salen marcadas.

La puntuación premia que el Validador devuelva un escrito y la parte lo corrija. Con modelos potentes puede no pasar:
**no lo fuerces ni edites el texto a mano**. Si algo está mal, repite la ejecución o arregla el prompt.
Que otra persona del equipo revise el caso (sigue en `BORRADOR`).

## 4. Hornear (hay que programarlo)
1. Copia el `mejor.json` elegido a `benchmark/casos_demo/DEMO-02_horneado.json` (lleva `meta`: modelos y fecha).
2. En `app/prototipo.py`, en modo demo, añade este caso al selector. El expediente sale de `DEMO-02.json`.
3. Reconstruye el estado con los modelos de `abogacia/schemas.py`: `informe` → `informe_pericial`,
   `fiscal` → `escrito_fiscal`, `defensa` → `escrito_defensa`, `sentencia`, `validaciones`; y pinta con las mismas
   funciones que una ejecución real (conserva la pausa entre pasos).
4. `mejor.json` **no guarda** `consultas_legales` (las búsquedas en el Código). Si se quieren enseñar, añádelas al
   `detalle` en `evaluar_caso` (`abogacia/evaluacion.py`) **antes** del paso 2.
5. Inglés: hoy se traduce al pintar. Para que vaya sin internet, guarda las traducciones junto al horneado y
   cárgalas en la caché de la interfaz.
6. Pon un aviso visible: **«Ejecución real grabada el <fecha> con <modelos>»**. El aviso actual de «agentes
   simulados» no vale para esta, y no debe parecer que se está generando en directo.
7. No borres `abogacia/demo.py`: lo usan los tests y el grafo simulado.
8. Añade un test que cargue el horneado y ejecuta `python -m pytest`.

## 5. Comprobar antes de exponer
- [ ] Con Ollama cerrado y sin red, la demo se reproduce entera en español y en inglés.
- [ ] Salen la verificación, la sentencia y la descarga del PDF.
- [ ] Probada en el portátil y la pantalla de la exposición.
