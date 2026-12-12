# Mensajes para pegar en Claude Code

Abre Claude Code en la **raíz** del repositorio (`cd SI-AbogacIA && claude`) y pega el mensaje que toque. Todos asumen que
`Manu/CLAUDE.md` es la guía; el primero se la hace leer.

## 0. Arranque (siempre el primero)

```text
Lee Manu/README.md, Manu/CLAUDE.md y Manu/TAREAS.md. Después haz git fetch, git status y git log --oneline -15 para ver el estado real de la
rama claude/keen-edison-n2xtbf, ejecuta python -m pytest y dime en pocas líneas: qué hay hecho, si los tests pasan, qué encuentras
distinto de lo que dicen esos documentos y por qué tarea empezarías. No cambies nada todavía.
```

## 1. Groq

```text
Quiero usar Groq como modo opcional para ir rápido. Mira si abogacia/llm.py ya tiene reintento con espera ante 429/5xx y una reserva cuando
el servidor rechaza response_format json_schema. Si falta, impleméntalo con tests contra un servidor falso (amplía tests/fake_ollama.py).
Mi clave está en .env como LLM_API_KEY; nunca la imprimas ni la subas. Prueba python -m scripts.ejecutar_caso BM-01 y dime el tiempo.
Verifica los nombres de modelos de Groq con su documentación antes de fijarlos. Documenta el modo en .env.example y docs/modelos_locales.md.
```

## 2. Acelerar el modo local

```text
El modo local tarda unos 6 minutos por caso en un MacBook Air. Mide dónde se va el tiempo (por rol y por llamada), prueba un perfil de modelo único con
NUM_CTX=4096 y KEEP_ALIVE largo, comprueba que el test de presupuesto de contexto sigue pasando y compárame los tiempos antes y después
en una tabla. Añade un perfil "rapido" solo si mejora. No inventes números.
```

## 3. RAG

```text
En BM-01 el RAG recuperó artículos irrelevantes (art_319, art_615_bis, art_127_sexies). Mide la búsqueda híbrida con scripts.evaluar_recuperacion
contra los modos palabras y vectorial, averigua por qué pasa mirando las consultas que generan los agentes, propón un arreglo (umbral de relevancia,
consultas mejor formuladas, menos resultados) y añade tests. Enséñame antes y después con datos reales.
```

## 4. Benchmark

```text
Lanza python -u -m scripts.evaluar_benchmark en segundo plano con una etiqueta que incluya el modelo, vigila el log y, cuando termine, resúmeme las métricas
reales frente a los objetivos del Acta (también lo que salga mal). Después lanza las ablaciones --sin-rag y --sin-validador. Guarda los resultados en
data/resultados/ y haz commit en mi rama. No rellenes revisiones humanas ni cambies el estado de los casos.
```

## 5. Hoja de revisión ciega

```text
Prepara, sin tocar los JSON de benchmark/casos, una hoja de revisión (Markdown) por caso que muestre solo el expediente y las preguntas que tiene que
contestar el revisor (qué fallo cree que procede, qué evidencias son clave, si hay duda razonable) y que oculte veredicto_esperado, evidencias_referencia
y justificacion. Déjala en Manu/revision/. No rellenes ninguna respuesta.
```

## 6. Informe

```text
Con los resultados reales de data/resultados/ redacta el borrador de la sección de resultados del informe: tabla de métricas, comparativas, ablaciones,
latencia y limitaciones, indicando para cada cifra el modelo y la fecha. Si falta una métrica, escribe "sin medir". No inventes datos.
```

## Cuando algo falla

```text
Esto ha fallado: <pega aquí el error o la salida>. Busca la causa leyendo el código y los tests, explícamela, propón el arreglo mínimo, añade un test
que lo cubra y ejecuta python -m pytest antes de decirme que está resuelto.
```
