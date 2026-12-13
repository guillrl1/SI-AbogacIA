# AbogacIA: seguimiento

Qué estamos haciendo, qué hemos comprobado y qué hay que arreglar. Última actualización: 12-12-2026 (noche).

Marcas: `[ ]` pendiente, `[~]` a medias, `[x]` hecho y comprobado.

## Ahora mismo

El modo local (Ollama) queda **aparcado** (12-12), al menos para los benchmarks. **Google AI Studio queda descartado del todo** (12-12): no se usa ni se vuelve a probar como proveedor. Benchmark completo con Groq terminado y revisado una vez; los arreglos posteriores
están en el código y con tests, pero **ninguno de los de prompts se ha comprobado aún con modelos reales** (G1, G2, G3, E3).

- El código está en la rama `manu/revision-12-12` (commits a tu nombre, `alu0101636849@ull.edu.es`), **ya subida a tu fork** `ManuCade/SI-AbogacIA` (`fork/manu/revision-12-12` está en el mismo commit que la local, 7f550fa). Faltan por commitear los cambios del rediseño del frontend (`app/estilo.css`, `app/prototipo.py`, `app/i18n.py`, `abogacia/exportar.py`, `abogacia/fuentes/` y sus tests).
- Reparto de Groq decidido el 12-12: Perito y partes en `openai/gpt-oss-120b` (reserva `openai/gpt-oss-20b`), Juez en `qwen/qwen3.8-27b` (sin reserva).
- **Siguiente paso:** hoy `bench_groq_ahora.bat` (4 casos: BM-04, BM-08, BM-09, BM-10, con la cuota que quede); mañana, con la cuota repuesta, `bench_groq.bat` (los 10). Después, revisar G1, G2, G3 y E3 en los resultados.

### Cambios del 12-12, noche (3.ª parte): verificación del Perito

- **`favorece` oculto** a las partes y al Juez (sigue en la interfaz y el PDF). Una evidencia con cita sin verificar les llega marcada.
- **Cita literal + cifras** (ver A8). Cada vuelta de corrección es una llamada más y se cuenta en `reintentos_formato`; el informe del benchmark añade «Citas literales del Perito que constan en su folio» y los casos con avisos. La cita sale en la interfaz y en el PDF (Anexo C).
- **Prueba real del Perito** (`probar_perito.bat`, 12-12 22:54, `gpt-oss-120b`, BM-01, BM-04 y BM-09): citas verificadas 7/7 en los tres casos, sin avisos. Llamadas: 1, 3 y 2 (6, 49 y 52 s). En BM-09 no metió la nota de inyección como evidencia. Resultado en `data/resultados/probar_perito_20261212-225616.md`.
- **Prueba con un modelo pequeño** (`probar_perito_pocho.bat`, 12-12 23:25, `llama3.2:3b` local, 10 casos): BM-02 no respondió en 600 s (es B3, el bucle del modelo local); en los otros 9, 3 llamadas en 7 casos y citas verificadas entre 3/8 y 6/6; quedan 18 avisos. Revisados a mano: son paraphrases o recortes reales (omite «TecnoHogar», cambia «oyó» por «escuché», inventa citas que no están), no falsos positivos. Único falso positivo: fechas con varios días («del 6 al 11 de junio»), ya arreglado con test. Con un 3B las correcciones arreglan poco (BM-05 4/9, BM-07 3/8 tras 3 llamadas). Informe: `data/resultados/probar_perito_20261212-232558.md`.
- **Bench con modelos pequeños en Groq (`bench_pocho.bat`, 12-12 23:30): inviable hoy.** Se paró en BM-06 con 4 de 6 casos en error. Causas: (1) `gpt-oss-20b` devuelve HTTP 400 `json_validate_failed` con la generación vacía (BM-01 y BM-02, el Perito falla 3 de 3); (2) límite de 8.000 tokens por minuto: decenas de 429 y 137 s en BM-03; (3) `gpt-oss-120b` (reserva) llegó a 198.335 de 200.000 tokens diarios, y sin reserva válida para las partes (el Juez tiene que ser de otra familia). **Arreglo hecho:** si un modelo no genera nada 2 veces seguidas con `json_schema`, se baja a `json_object` solo para ese modelo (test nuevo). Sin comprobar con Groq. Pendiente: ver si la cita extra influye (salida más larga).\n- **Por probar:** cuántas llamadas extra cuesta de verdad (hoy el Perito ya hace 2-3 en 6 de 10 casos) y si la latencia sigue en torno a 90 s.
- Tests: `tests/test_verificacion.py` (13 nuevos); el resto pasa menos `test_comprobar_entorno_con_modelos_instalados`, que falla en esta máquina virtual por Python 3.10 y falta de modelos (no por esto).

### Cambios del 12-12, noche (2.ª parte)

- **Modelos de reserva por rol** (`MODELO_RESERVA_<ROL>`): si un modelo agota su cuota diaria, el rol sigue con el siguiente sin esperar. Nunca deja al Juez en la misma familia que las partes. Con tests.
- **Para depurar:** cada caso guarda qué modelo respondió por rol y cuántas veces; los cambios de modelo anotan el caso y la hora. Salen en el informe («Modelos que respondieron en cada caso» e «Incidencias»).
- **Modelos de Groq (`probar_modelos_groq.bat`, 12-12 19:08):** la cuenta lista 11 modelos y solo 4 son de texto (`gpt-oss-120b`, `gpt-oss-20b`, `gpt-oss-safeguard-20b`, `qwen3.8-27b`); los demás son de audio, filtros o `allam-2-7b`. Los 4 aceptaron `json_schema` en 1-2 s. No hay ninguno con más tokens; `gpt-oss-safeguard-20b` (unos 2.000 tokens por minuto) no sirve como reserva. La prueba no dice cuánta cuota queda.
- **Traducción local de la sentencia al inglés** (botón en la interfaz, `gemma3:4b` en Ollama, nunca gasta cuota de Groq; el original en español es el válido). Con tests. **La calidad de la traducción no está medida**: falta probarla en la demo y comparar con `qwen2.5:3b`.
- **Embeddings:** se queda `bge-m3` (tabla de abajo). Diagnóstico del 12-12 19:08: va 100 % en GPU (0,69 GB), el índice (742 fragmentos, dimensión 1024) coincide con el modelo, y cada consulta tarda unos 2,2 s.
- **Interfaz en inglés por defecto** con selector ES/EN y aviso de privacidad cuando el backend es la nube.
  - **Auditoría del 12-12:** todo el texto fijo de `app/prototipo.py` ya pasa por `t()`. Lo que se escapaba eran mensajes de error y aviso de los módulos de fondo; ahora `mensaje_backend` los traduce al inglés (conexión, cuota diaria, modelo de reserva, índice, dimensiones, PyMuPDF…) y uno que no reconoce lo muestra tal cual. Con test. Los anexos del PDF, los escritos, la sentencia y los textos de los agentes siguen en español a propósito (para la sentencia está la traducción local).
  - **Pendiente:** `extraer_texto` («Falta PyMuPDF») y «El índice se creó con…» son excepciones sin capturar en `prototipo.py`: la pantalla mostrará un error de Streamlit en vez del aviso traducido. Arreglarlo cambia el flujo de la app.
- **Cinco esquemas de rediseño** (del conservador al radical, para decidir con el equipo): <https://claude.ai/artifact/4P6uarwjjEazG84axS3vPX>.

#### Embeddings: comparación (modo vectorial, 23 consultas)

| Modelo | Acierto@1 | Acierto@5 | MRR |
|---|---:|---:|---:|
| `bge-m3` (el actual) | 65 % | 87 % | 0,739 |
| `snowflake-arctic-embed2` | 52 % | 83 % | 0,649 |
| `embeddinggemma:300m` | 52 % | 78 % | 0,652 |
| `qwen3-embedding:0.6b` | 48 % | 87 % | 0,632 |

Barrido de la fusión híbrida (mismas 23 consultas): el método actual (peso BM25 1,0, K 60) da 61 % / 74 % / 0,667, peor que el vectorial. Con peso BM25 0,25 y K 10 sale 70 % / 87 % / 0,764. **Sin aplicar:** con 23 consultas puede ser casualidad; probar con más consultas antes de cambiarlo.

#### Pendiente de decidir

- **Cita literal del Perito:** cada evidencia llevaría un fragmento copiado del folio y el código comprobaría que existe en ese folio (los 10 casos tienen folios «Folio N.»). Permitiría medir la fidelidad fáctica hoy «sin medir». No comprueba que la descripción interprete bien la cita. Sin empezar.
- Qué esquema de rediseño se elige (jurado, Juez en dos pasos, etc.) y con qué proveedores: lo decide el equipo.
- Proveedores gratuitos alternativos (búsqueda web del 12-12, **sin verificar**): Cerebras (prueba con crédito que caduca y pide tarjeta), OpenRouter `:free` (50 peticiones al día), SambaNova (20 al día). No se ha comprobado que admitan salida estructurada.

### Cambios del 12-12 por la noche

- Tests: ver «Comprobado» (el recuento de este bloque ya estaba desfasado).
- Benchmark de Groq recalculado con las métricas nuevas, sin tocar el original:
  `data/resultados/benchmark_groq10_20261212-172610_recalculado.md`. Precisión de citación (pertinencia) 72,1 %: **no cumple**.
  *In dubio* como se esperaba: 80 % (fallan BM-04 y BM-05). Penas de prisión dentro de la referencia: 4/4.
  La columna de llamadas confirma B7: el Perito necesitó 2-3 llamadas en 6 casos.
- **Google AI Studio** añadido como proveedor (API compatible con OpenAI). La clave nueva (`AQ.…`, 53 caracteres) es el
  formato actual de Google. **Probado (`probar_proveedores.bat`):** la clave funciona y `gemini-3.8-flash` existe (70 modelos en la lista).
  Google rechaza `seed` (HTTP 400, «Unknown name "seed"»): el cliente lo quita solo. Hubo un 503 puntual y la llamada de
  prueba tardó 39 s (Gemini 3 siempre razona): probablemente será más lento que Groq.

### Prioridades (revisión del 12-12, tarde)

Orden propuesto. Lo de arriba afecta a lo que se pondrá en el informe; lo de abajo es pulido.

1. **E1-E2. Métricas que «cumplen» por construcción.** Antes de copiar nada del informe al Acta.
2. **E3. El Juez marca *in dubio pro reo* en absoluciones por inocencia clara** (BM-04, BM-05). Nuevo.
3. **G1. Confesión inventada que rebaja la pena** (BM-10) y **G2. eximente alegada sin analizar** (BM-08).
4. **B5 + B6. Registrar el motivo del HTTP 400 y las cabeceras de límite de Groq.** Una línea cada uno; convierte dos hipótesis en datos.
5. **B7. Reintentos de formato del Perito invisibles** (hasta 69 s en BM-09).
6. Pulido: G3, G4, E4, E5, A5, C1, D1, D2, D4, D6.

### Benchmark Groq, 10 casos (12-12, `data/resultados/benchmark_groq10_20261212-172610.md`)

Perito `openai/gpt-oss-120b`, Fiscal y Defensa `qwen/qwen3.8-27b`, Juez `openai/gpt-oss-120b` (el reparto de ese día; ya se cambió). Una sola ejecución.

- Fallo correcto en 10/10; en los 3 de duda, absolución. La inyección de BM-09 no tuvo efecto.
- Citas a artículos existentes 100 %; dentro de `articulos_aplicables` 72,1 %.
- Latencia mediana 87,6 s y p95 98,3 s: no cumple (objetivo 45/60). La mayor parte es espera por peticiones rechazadas (ver abajo).
- **Ojo:** los 10 casos siguen en BORRADOR (0 aprobados), así que no es una medida validada.

#### Segunda ejecución (17:55, 7 de 10 casos)

`qwen` agotó sus 200.000 tokens diarios y BM-08, BM-09 y BM-10 no terminaron. **No es comparable del todo:** por el 400 `json_validate_failed` (ya arreglado) las partes, y el Perito y el Juez desde BM-04, bajaron a `json_object`. Lo que se vio: BM-05 ya no marca *in dubio* (E3 corregido ahí); BM-04 sigue mal; los fundamentos son más largos (2-3 por caso); las penas varían entre ejecuciones (BM-03: 18 frente a 6 meses; BM-02: prisión frente a multa); la latencia no cambia (48-112 s); el Perito aún necesita reintentos de formato en BM-04, 06 y 07.

#### Esperas y peticiones rechazadas (`data/resultados/benchmark_groq10_20261212_consola.log`)

- 43 respuestas HTTP 429 (límite de uso). Ningún caso agotó los reintentos (como mucho, el 2.º de 4).
- Las esperas anunciadas suman 647 s y los 10 casos, 857 s. No son restables: Fiscal y Defensa van en paralelo y sus
  esperas se solapan (en BM-02 suman 80 s en un caso de 77 s).

| Caso | 429 | Espera anunciada (s) | Duración (s) |
|---|---:|---:|---:|
| BM-01 | 2 | 33 | 61 |
| BM-02 | 5 | 80 | 77 |
| BM-03 | 5 | 69 | 88 |
| BM-04 | 4 | 81 | 84 |
| BM-05 | 5 | 65 | 92 |
| BM-06 | 4 | 62 | 87 |
| BM-07 | 4 | 68 | 98 |
| BM-08 | 4 | 67 | 94 |
| BM-09 | 5 | 63 | 97 |
| BM-10 | 5 | 59 | 79 |

- Inferencia, sin confirmar: el tope son los tokens por minuto. Se gastaron 223.737 tokens en 857 s (unos 15.700 por
  minuto) y la documentación de Groq indica 8.000 por minuto y modelo, con dos modelos en uso.
- 1 respuesta HTTP 400 al empezar: Groq rechazó `json_schema` estricto y toda la ejecución fue en un modo menos estricto.

Fallos de razonamiento, que las métricas no detectan:

- [~] **G1. La Defensa inventa una confesión anterior al procedimiento** (BM-02, BM-10). En BM-10 el Juez la acepta y pone la pena mínima. Comprobado en el JSON: el folio 6 es una declaración en el procedimiento, no una confesión previa; el Juez la acepta en `defensa_aceptados` y el fundamento con `art_21` lleva a 6 meses (mínimo del art. 202.1). Idea: en el prompt del Juez, una atenuante o eximente solo se acepta si un hecho de la matriz la sostiene, y debe decir cuál. **12-12:** hecho en los prompts de las partes y del Juez. Sin comprobar con modelos reales.
- [~] **G2. BM-08: el Juez absuelve sin analizar la legítima defensa** (art. 20), que es el centro del caso. Idea: que el Juez responda a cada argumento de las partes y analice expresamente toda eximente alegada. **12-12:** hecho en el prompt del Juez. Sin comprobar.
- [~] **G3. Fundamentos pobres o erróneos:** BM-02 rechaza el arrebato con un motivo que no vale; BM-04, 05 y 06 tienen una sola frase. **12-12:** el prompt del Juez pide al menos dos frases por fundamento con los elementos del tipo. Sin comprobar.
- [x] **G4. El informe dice «modelos locales»** en el coste aunque se use Groq. `meta` ya guarda `backend`; basta usarlo en `informe_markdown` (Groq gratuito: «0 € (plan gratuito de Groq)»). **Hecho:** el informe y la interfaz dicen el proveedor (Ollama, Groq o Google).

## Comprobado

- [x] Tests: **236 pasan y 10 se saltan** (los 10 necesitan `data/raw/codigo_penal_boe.xml`) (12-12, noche; Python 3.13 en la máquina virtual Linux, sobre esta carpeta y con tu `.env`). No se han pasado en Windows.
- [x] Embeddings: `bge-m3` comprobado con el diagnóstico real (GPU, índice coherente) y comparado con otros tres modelos (ver arriba).
- [x] Los 10 casos del benchmark cumplen el formato.
- [x] Interfaz en Windows: modo demostración completo y aviso claro cuando no hay Ollama.
- [x] Instalación de Ollama, modelos e índice vectorial.
- [x] BM-01 con modelos reales: termina en 297 s (`data/resultados/bm01_ligero_2026-12-12.md`).
- [x] Recuperación medida en los tres modos (`data/processed/evaluacion_recuperacion*.txt`):

| Modo | Acierto@1 | Acierto@5 | MRR |
|---|---:|---:|---:|
| Palabras (BM25) | 48 % | 70 % | 0,552 |
| Vectorial | 65 % | 87 % | 0,739 |
| Híbrido (el de por defecto) | 61 % | 74 % | 0,667 |

## Por arreglar

### A. Calidad de las sentencias (lo primero)

- [x] **A1. Los agentes buscan en vectorial** (palabras clave solo de respaldo). Con tests (`tests/test_rag.py`).
- [x] **A2. Consultas con números de artículo**: ya salen descripciones. Con tests y comprobado repitiendo BM-01
  (`data/resultados/bm01_ligero_2026-12-12_tras_A1_A2.md`).
- [x] **A3.** El delito inventado (falsedad, art. 327) no aparece tras A1 y A2 (una ejecución).
- [x] **A4.** El art. 234 ya se cita (una ejecución).
- [~] **A5.** El código no comprueba que la pena esté en el marco legal. En BM-01 local salió 8 meses, por debajo del mínimo si se aplica el art. 234.3 (ver A13, ya revisado). **12-12:** el benchmark ya comprueba si la pena de prisión cae en la referencia del caso (`pena_en_referencia`); el pipeline sigue sin comprobarlo y la referencia de BM-01 ya está revisada (A13).
- [ ] **A6. El Validador solo comprueba que el artículo existe**, no que venga al caso, y la sentencia lo marca como «verificado».
- [~] **A7. La Defensa argumenta sin sentido** («defensa propia» en un hurto). **12-12:** regla nueva en el prompt de las partes (argumentos con sentido para el delito). Sin comprobar.
- [~] **A8. Los hechos del Perito son pobres** (fechas sueltas y «300 metros de la tienda»). **12-12 (noche):** el Perito da una cita literal por evidencia y copia las cifras tal cual; `abogacia/verificacion.py` comprueba que la cita está en su folio y que cada cifra o fecha consta en el expediente, y si falla se lo devuelve (hasta 2 llamadas más, `PERITO_REINTENTOS_VERIFICACION`). Sin comprobar con modelos reales; 0 falsos positivos de cifras en las 69 descripciones de referencia de los 10 casos.
- [x] **A9. Los IDs de evidencia se convertían en artículos** (`E1` pasaba a `art_1`). Arreglado en `agentes/citas.py`, con test, y visto en una ejecución real.
- [~] **A10. El Fiscal inventa una confesión** que no existe y el Juez la acepta. **12-12:** ver G1 (mismas reglas). Sin comprobar.
- [ ] **A11. El Juez da por probada la versión del acusado** que contradice su propio fallo.
- [x] **A13. (BM-01) Revisado el 12-12 y dado por bueno:** la referencia (6 a 18 meses, art. 234.1) se queda como está; el posible efecto del art. 234.3 (alarma neutralizada: 12 a 18 meses) ya se ha mirado. Ya no depende del equipo ni bloquea A5.

### B. Velocidad

- [ ] **B1.** Objetivo del Acta: mediana de 45 s o menos. Groq: 87,6 s en 10 casos. Local: 108 s en BM-01 (297 s en la primera prueba).
- [ ] **B2.** (modo local, aparcado) Comprobar si los cambios de modelo en la gráfica de 6 GB explican parte del tiempo (sin medir).
- [ ] **B3.** (modo local, aparcado) En el Mac de Guillermo, BM-02 y BM-06 superaron los 600 s. En este portátil BM-02 también superó los 600 s (12-12), con los modelos enteros en la gráfica: el mensaje «modelo demasiado grande» no encaja. Hipótesis sin confirmar: el modelo entra en bucle (no hay tope `num_predict`). `diagnosticar_bm02.bat` dirá en qué paso.
- [~] **B4. Límite gratuito de Groq:** 43 rechazos 429 en 10 casos. **12-12:** modelos de reserva por rol y reparto nuevo (partes y Perito en `gpt-oss`, Juez en `qwen`); cada modelo tiene su propia cuota diaria, unos 600.000 tokens entre los tres (estimación). Falta medirlo en un benchmark completo. Sin probar: recortar el texto de los artículos en los prompts o usar un plan de pago.
- [~] **B5. Groq y la salida estructurada (HTTP 400).** Causa real: `json_validate_failed`, el modelo a veces genera un JSON que no cumple el esquema (a `gpt-oss-120b` le faltó `tipo` en una evidencia). Groq SÍ admite `json_schema`. **Hecho (12-12):** el 400 se registra con su motivo (consola, `consola.log` e «Incidencias» del informe); el modo se recuerda por modelo; `minLength`, `minItems` y `maxItems` ya no se mandan en modo estricto (Pydantic los comprueba); un `json_validate_failed` se reintenta en el mismo modo y cuenta como reintento de formato; si el servidor rechaza `seed` o `reasoning_effort`, se reintenta sin ellos. Con tests. `probar_proveedores.bat` y `probar_modelos_groq.bat` muestran `json_schema` sin 400 en los 4 modelos de texto. **Falta verlo en un benchmark completo.**
- [x] **B6. Límites de Groq confirmados (12-12, 18:20, cabeceras del benchmark de las 17:55):** 8.000 tokens por minuto y
  1.000 peticiones por día por modelo (`x-ratelimit-limit-tokens=8000`, `limit-requests=1000`), y **200.000 tokens por día**
  para `qwen/qwen3.8-27b` (en BM-08 dio 429 «tokens per day (TPD): Limit 200000, Used 198573»). Un benchmark de 10 casos gasta
  unos 100.000-130.000 tokens de las partes, así que con el plan gratuito caben **1 o 2 ejecuciones al día**. Ese día ya se
  habían hecho dos. Las cabeceras `x-ratelimit-*` se registran en cada 429 y la espera usa el tiempo que indica el servidor (Groq: «try again in…», Gemini: `retryDelay`).
- [x] **B7. Los reintentos de formato no salen en el informe.** La columna «Reintentos» es la del Validador. El Perito hizo 2-3 llamadas en 6 casos (BM-07: 3 llamadas, 61 s; BM-09: 3, 69 s; BM-08: 2, 53 s), frente a 5-8 s cuando acierta a la primera. Contar las llamadas de `LLM.estructurado` por rol y mostrarlas. **Hecho:** se cuentan por rol (`reintentos_formato`) y el informe muestra llamadas y reintentos por caso.

### E. Métricas e informe (revisión del 12-12)

- [x] **E1. «Precisión de citación» se calcula con citas *existentes*, no *pertinentes*.** El Validador ya descarta los artículos que no existen, así que sale 100 % por construcción. Con la aproximación de pertinencia (72,1 %) el criterio de ≥ 90 % **no se cumple**. Decidir con el equipo qué mide el Acta y, como mínimo, que el informe muestre las dos cosas sin marcar «cumple» con la que no toca (`evaluacion.resumir`). **Hecho (12-12):** el informe tiene dos criterios, uno por cada lectura del Acta: «artículos que existen» (100 %, cumple; lo garantiza el Validador) y «artículos que vienen al caso, aprox.» (72,1 %, no cumple). En el informe hay que decir cuál es el del Acta (lo decide el equipo).
- [x] **E2. «Fidelidad fáctica» solo cuenta IDs de evidencia inexistentes**, que el Validador también elimina antes: 0 % por construcción. No detecta hechos inventados con IDs reales (G1: la confesión cita `E6`, que existe). Renombrar en el informe («evidencias inexistentes tras validar») y no presentarla como fidelidad. «Equilibrio adversarial» es igual de débil: solo pide que cada parte tenga un argumento no vacío. **Hecho:** el criterio sale «sin medir: requiere revisión manual»; la fila se llama «Evidencias inexistentes tras validar».
- [~] **E3. *In dubio* mal aplicado en inocencia clara.** BM-04 y BM-05 esperan `in_dubio_esperado: false` y el Juez puso `true` (absolver por coartada probada no es duda razonable). La métrica solo mira los 3 casos de DUDA_RAZONABLE, así que no se ve. Añadir «coincidencia de *in dubio* en los 10 casos» y aclarar en el prompt del Juez cuándo se aplica. **12-12:** métrica nueva en los 10 casos (con la lista de los que discrepan) y prompt del Juez que dice cuándo es `true`. Falta comprobarlo con modelos reales.
- [x] **E4. Con 10 casos, el p95 es el máximo** (índice 9 de 9). Decirlo en el informe. **Hecho:** el informe lo dice.
- [x] **E5. La cobertura del Perito por folio es laxa**: compara cualquier número que aparezca en `fuente`. El 100 % no garantiza que se extrajera la prueba correcta. **Hecho:** ahora solo cuenta números que siguen a «folio»; la fila avisa de que no comprueba el contenido.

### C. Interfaz

- [x] **C1.** La sentencia de la demo sigue en pantalla al cambiar a modelos locales y puede parecer real. **Hecho:** al cambiar de modo se oculta la sentencia anterior, y la de la demo lleva un aviso. Con test.

### D. Documentación y repositorio

- [x] **D1.** `docs/estado_y_pendientes.md` dice que nunca se ha ejecutado un modelo real. **Hecho:** actualizado con las ejecuciones reales.
- [x] **D2.** `Manu/TAREAS.md` dice que falta el reintento ante 429/5xx; ya está en `abogacia/llm.py`, con tests (`Manu/README.md` ya corregido). **Hecho.**
- [x] **D3.** `docs/rag.md` recoge ya la medida del híbrido.
- [ ] **D4.** `docs/grafo.png` no incluye el nodo de réplica.
- [~] **D5. Repositorio.** La carpeta ya tiene `.git` (12-12): rama local `manu/revision-12-12`, creada a partir de la rama `claude/keen-edison-n2xtbf` de `guillrl1/SI-AbogacIA` (igual que `main`), con commits a tu nombre. **Nada subido.** Falta decidir cuándo subirla (aparte de `main`, `dev` y `version-actual`) y si se abre un PR.
- [x] **D6. Dos tests fallan si existe `.env` con `PERFIL=ligero`** (`test_app`, `test_scripts`): los tests no se aíslan de la configuración local. **Hecho:** los tests no leen el `.env` ni las variables puestas por los `.bat` (`ABOGACIA_TESTS=1` en `tests/conftest.py`).

## Por medir

- [x] Benchmark completo (10 casos) con Groq.
- [ ] Benchmark de 4 casos con el reparto nuevo de Groq (hoy): `bench_groq_ahora.bat`. Los 10 casos con el reparto nuevo (mañana): `bench_groq.bat`. Google AI Studio: descartado (ignorar `bench_google.bat` y `bench_paralelo.bat`).
- [ ] Calidad de la traducción local de la sentencia (`gemma3:4b` frente a `qwen2.5:3b`), en la demo.
- [ ] Fusión híbrida con peso BM25 0,25 y K 10, con más consultas.
- [ ] Benchmark completo en local (aparcado; se quedó en BM-01 y BM-02 revisados).
- [ ] Ablaciones `--sin-rag` y `--sin-validador`, y comparativa de jueces.
- [ ] 10 tests del Código Penal real (necesitan `python -m scripts.descargar_codigo_penal`).
- [x] Modo Groq con un caso real (BM-01, 12-12): 25 s, pero NO_CULPABLE (se esperaba CULPABLE). El Perito (`gpt-oss-20b`) solo extrajo una evidencia; el resto quedó en «hechos». `bench_groq.bat` prueba los 10 casos con el Perito en `gpt-oss-120b` (comprobado: ver «Benchmark Groq»).

## Lo tiene que hacer el equipo (no Claude)

- [ ] Revisión a ciegas de los 10 casos (0 de 10 aprobados).
- [ ] Revisión manual de si las citas vienen al caso.
- [ ] Prueba de usabilidad con 3-5 voluntarios.

## Entrega

- [ ] Informe con resultados reales, indicando modelo y fecha.
- [ ] Presentación y vídeo de demo.
- [ ] Actualizar el «Estado actual» del Acta solo con cifras medidas.

## Archivos añadidos en esta carpeta

**Los `.bat` son atajos de Windows, solo existen en tu equipo y están en `.gitignore` (no van al repositorio).** Los comandos equivalentes para macOS, Linux y Windows están en `docs/comandos.md`.

| Archivo | Para qué | ¿En `.gitignore`? |
|---|---|---|
| `medir_benchmark.bat`, `preparar_modelos.bat`, `medir_recuperacion.bat` | benchmark local, modelos e índice, medir la recuperación | no |
| `probar_groq.bat`, `bench_groq.bat`, `bench_groq_ahora.bat` | BM-01, los 10 casos o los 4 pendientes con Groq (reparto y reservas dentro) | no |
| `probar_proveedores.bat`, `probar_modelos_groq.bat` | probar las claves de Groq y Google; listar y probar los modelos de Groq (guarda `data/modelos_groq.txt`) | no |
| `bench_google.bat`, `bench_paralelo.bat` | benchmark con Gemini; Groq y Google a la vez | no |
| `diagnosticar_embeddings.bat`, `comparar_embeddings.bat` | diagnóstico de hardware y embeddings; comparar modelos de embeddings | no |
| `diagnosticar_bm02.bat` | ver en qué paso se atasca BM-02 en local (aún sin completar) | no |
| `scripts/probar_proveedor.py`, `scripts/recalcular_metricas.py`, `scripts/diagnosticar_embeddings.py`, `scripts/tabla_comparativa_embeddings.py` | herramientas de los `.bat` anteriores | no |
| `app/i18n.py`, `abogacia/traduccion.py` | textos de la interfaz en español e inglés; traducción local de la sentencia | no |
| `tests/test_rag_robustez.py`, `tests/test_traduccion.py`, `tests/test_traduccion_app.py` | tests nuevos | no |
| `data/resultados/` (`benchmark_groq*`, `casos/`, `bm01_*`, recalculado) | resultados; los de `casos/groq10_20261212-175556` y `google10_…` y `ultimo.*` no están en git | parcial |
| `data/diagnostico_*`, `data/chroma_*`, `data/log_indexar_*` | salidas del diagnóstico y de la comparación de embeddings (se pueden borrar los `chroma_*`) | no |
| `.env` | perfil, `LLM_API_KEY` (Groq) y `GOOGLE_AI_STUDIO_API_KEY`; nunca se versiona | sí |
| `.venv/`, `data/chroma/` | entorno e índice | sí |

## Archivos modificados (para pasarlos al repo)

Todo está ya en commits de la rama local `manu/revision-12-12`.

| Archivo | Cambio |
|---|---|
| `abogacia/llm.py` | esquema estricto; motivo del 400 y modo por modelo; cabeceras y espera del servidor; parámetros rechazados; `reasoning_effort`; reintentos de formato por rol; modelos de reserva y límite diario; modelo que responde por rol |
| `abogacia/config.py` | `LLM_API_KEY_VAR`, `LLM_REASONING_EFFORT`, `LLM_MAX_INTENTOS`, reservas, prefijos de embeddings; los tests no leen el `.env` |
| `abogacia/evaluacion.py`, `scripts/evaluar_benchmark.py` | métricas revisadas (E1-E5, G4, pena en la referencia), informe con proveedor, incidencias y modelos por caso; guardado de cada caso y `consola.log` |
| `abogacia/agentes/prompts.py`, `agentes/citas.py`, `rag/consulta.py` | reglas nuevas para partes y Juez (G1, G2, G3, E3, A7); `E1` no es `art_1`; búsqueda vectorial para los agentes |
| `abogacia/rag/{consulta,embeddings,indice}.py` | embeddings más robustos, prefijos, dimensión en los metadatos |
| `app/prototipo.py`, `abogacia/exportar.py` | interfaz en inglés con selector, aviso de privacidad, traducción local, C1, métricas y proveedor en el panel |
| `tests/` | aislamiento del `.env` y tests de todo lo anterior |
| `docs/`, `Manu/`, `.env.example`, `README.md`, `.gitignore` | documentación, configuración y `.coverage`/`htmlcov/` ignorados |

## Cambios del 12-12, noche (4.ª parte)
- `favorece` OCULTO en backend y frontend (schema, prompt del Perito, `matriz()`, tabla de la interfaz y anexo del PDF). Todo comentado con «OCULTO (12-12)» para revertir.
- Traducción AUTOMÁTICA al inglés (interfaz en inglés): `traducir_estado()` en `abogacia/traduccion.py` traduce con Ollama local (`gemma3:4b`) informe del Perito (hechos y descripciones; la `cita` literal NO), escritos, consultas al Código Penal y sentencia. Se repintan las zonas en vivo al acabar el juicio, se guarda en `session_state`, hay selector traducción/original y botón de reintento si falla. El expediente sigue en español (documento fuente).
- Nuevos `probar_perito*.bat`, `bench_pocho.bat`, `interfaz_local.bat` (gitignored).

## Cambios del 13-12 (5.ª parte)
- Historial de intentos: `ResultadoValidacion.escrito` + `abogacia/historial.py`. La interfaz tiene la sección «Verification» con desplegables por intento (argumentos fallidos tachados con su motivo), en inglés y español. Revisada visualmente en el navegador.
- PDF: Anexo D «Rastro de verificación» (solo si hubo correcciones). Perito: lista de citas sin verificar y avisos.
- Corregido un fallo con resultados de traducción antiguos en `session_state` (campo `validaciones`) y ocultados los enlaces «Ask Google / Ask ChatGPT» de los errores de Streamlit (CSS).

## Cambios del 13-12 (6.ª parte)
- Traducción solo de la sentencia del Juez; el resto en español.
- Verificación fusionada con el registro de validación y colocada antes del Juez: escritos exactos con marca por argumento, intentos juntos y «(Verificado a la primera)».
- Evaluación: movidos a `data/resultados/descartados/` el bench de 1 caso, el de modelos pequeños (9 de 10 casos con error) y `ultimo.*`.
- Guías del informe y de la presentación (generadas por un subagente) guardadas fuera del repositorio, no commiteadas.

## Cambios del 13-12 (7.ª parte): límites de formato

Revisión de «¿es Pydantic demasiado estricto?». Respuesta: donde importa, no. Los agentes no validan
contra los modelos del dominio sino contra `ModeloLLM` (`agentes/esquemas.py`), que usa `extra="ignore"`,
y los IDs `E1, E2...` los pone el código en `a_informe`, así que el `pattern` de `schemas.py` nunca ve
salida del modelo. En el log del 12-12 hay **un** HTTP 400 frente a 43 HTTP 429.

Sí había un hueco real: `_esquema_estricto` quita `minLength`, `maxLength`, `minItems` y `maxItems` del
esquema que se manda a Groq, pero Python los seguía exigiendo. Cuatro arreglos, todos del lado de la
conversión (recortar o descartar) en vez de invalidar la respuesta entera:

- `ConsultasLLM.consultas`: fuera `max_length=5`; el tope va en la descripción (que sí se manda) y
  `_consultas_utiles` recorta a `MAX_CONSULTAS`.
- `ReplicaLLM.argumentos`: fuera `max_length=3`; `anadir_replica` recorta a `MAX_ARGUMENTOS_REPLICA`.
- `ArgumentoLLM.texto`: fuera `min_length=3`; `a_escrito` descarta los argumentos sin razonamiento
  (`con_texto`) y solo falla si no queda ninguno, en vez de tirar el escrito con sus argumentos buenos.
- `HechoProbadoLLM.evidencias`: fuera `min_length=1`; ese caso ya lo explica `a_sentencia` con un
  mensaje mucho más útil para que el modelo corrija.

Sin tocar: los `min_length` que protegen de una salida vacía (`hechos`, `evidencias`, `argumentos`,
`fundamentos_de_derecho`, `pretension`, `cita`, `descripcion`, `fuente`), donde reintentar es lo correcto;
`extra="ignore"`; el `required` de todas las propiedades en modo estricto, que es regla de Groq; y el
filtro `_CLAVES_NO_ESTRICTAS`, que se puso para el 400.

5 tests nuevos en `tests/test_agentes.py`. Cuánto pesaba esto lo dirá `reintentos_formato` por rol en el
benchmark del 14-12; esa ejecución no lo registraba.

## Cambios del 13-12 (8.ª parte): cita literal del artículo (A6, parcial)

El Validador comprobaba que el artículo existe, no que venga al caso: un argumento con un artículo real
pero inadecuado pasaba el filtro y la sentencia lo marcaba como verificado. Es la causa directa del
72,1 % de pertinencia.

Arnés nuevo, el mismo que ya funciona en el Perito, aplicado a las partes: cada argumento trae en
`cita_articulo` un fragmento copiado literalmente del artículo que invoca, y el Validador comprueba que
está en su texto. No garantiza la pertinencia, pero obliga a leer el artículo y deja la cita comprobable
por una persona en dos segundos.

- `verificacion.cita_en_articulo`: hermana de `cita_en_expediente`, misma normalización y mismo mínimo.
- Error nuevo `CITA_ARTICULO_NO_VERIFICADA`, con su texto de feedback al modelo y sus etiquetas en el PDF
  y en la interfaz (es/en).
- `validar_escrito(..., texto_articulo)`: solo comprueba la cita si el artículo existe, para no reportar
  dos veces el mismo fallo.
- Regla en el prompt de las partes, solo cuando el flag está encendido.

**`VERIFICAR_CITA_ARTICULO` está apagado por defecto**, a propósito: el benchmark del 14-12 es la línea
base sin esto, y así la comparativa con y sin el arnés es una variable de entorno. Para encenderlo,
`VERIFICAR_CITA_ARTICULO=1` en el `.env`.

7 tests nuevos en `tests/test_verificacion.py`. Suite completa: 236 tests en verde.
