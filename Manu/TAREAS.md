# Tareas pendientes (en orden de prioridad)

Marca cada una cuando esté hecha y verificada. Para cada tarea, el criterio de "hecho" es verificable.

## 1. Modo Groq listo y probado (opcional, para ir rápido)
- [ ] Mira `git log`: una sesión de Claude en el Mac de Guillermo estaba añadiendo reintentos ante HTTP 429/5xx y una reserva
  cuando el servidor no admite `response_format=json_schema` (cliente `OpenAICompatBackend` en `abogacia/llm.py`). Si no está, hazlo.
- [ ] Crear tu clave gratuita en `console.groq.com`, ponerla solo en `.env` y verificar nombres de modelos y URL.
- [ ] `python -m scripts.ejecutar_caso BM-01` con Groq. Anotar tiempo y resultado reales.
- Hecho cuando: tests en verde, un caso completo con Groq y tiempos registrados, sin la clave en ningún fichero versionado.

## 2. Acelerar el modo local (medido)
- [ ] Probar un perfil de modelo único (por ejemplo `qwen2.5:3b` en los tres roles), `KEEP_ALIVE` largo y `NUM_CTX=4096`.
- [ ] Registrar tiempo por rol y por llamada (si no lo hace ya `evaluacion.py`).
- [ ] Si mejora, añadir un perfil `rapido` en `abogacia/config.py` y documentarlo.
- Hecho cuando: hay una tabla con tiempos antes/después medidos en el mismo equipo.

## 3. Mejorar la recuperación del RAG
- [ ] Ejecutar `python -m scripts.evaluar_recuperacion --modo hibrido` y comparar con `palabras` (48 %/70 %) y `vectorial` (65 %/87 %).
- [ ] Investigar por qué en BM-01 salen `art_319`, `art_615_bis`, `art_127_sexies`: revisar las consultas que formula el agente
  (`abogacia/agentes/prompts.py`), añadir filtrado por relevancia o por umbral, o limitar `k`.
- [ ] Añadir un test para cada mejora. Hecho cuando: el acierto@5 del híbrido iguala o supera al vectorial (medido) y BM-01
  deja de citar artículos irrelevantes (comprobado).

## 4. Benchmark completo con métricas reales
- [ ] `python -m scripts.evaluar_benchmark --etiqueta <modelo>` y guardar los resultados.
- [ ] Ablaciones: `--sin-rag`, `--sin-validador`; comparativa de jueces con `--modelo-juez`.
- [ ] Informe en Markdown (`informe_markdown` en `abogacia/evaluacion.py`) y revisar las métricas contra los objetivos del Acta.
- Hecho cuando: hay resultados guardados con el modelo anotado y un resumen honesto (también de lo que sale mal).

## 5. Revisión humana (no la hace Claude)
- [ ] Marco y Manu revisan a ciegas los 10 casos y rellenan `revisiones`; solo entonces `estado: APROBADO`.
- [ ] Revisión manual de la pertinencia de las citas que producen los agentes (muestra de varias sentencias).
- [ ] Prueba de usabilidad con 3-5 voluntarios (tareas y cuestionario preparados por el equipo).
- Claude puede ayudar con las hojas de revisión (sin respuestas visibles) y con el cuestionario.

## 6. Entrega
- [ ] Informe del proyecto con los resultados reales (con modelos y fechas).
- [ ] Presentación y vídeo de demo (`streamlit run app/prototipo.py`).
- [ ] Regenerar `docs/grafo.png` con el nodo de réplica (mermaid.live con `docs/grafo.mmd`).
- [ ] Actualizar "Estado actual" del Acta **solo con cifras medidas**.

## Ideas opcionales (si sobra tiempo)
- Ejecutar agentes Fiscal y Defensor con un modelo cuantizado distinto o con LM Studio/MLX en Mac, y comparar.
- Una vista en la interfaz que muestre por qué se descartó un escrito (errores del Validador).
- Más casos de benchmark (con revisión ciega antes de usarlos).
