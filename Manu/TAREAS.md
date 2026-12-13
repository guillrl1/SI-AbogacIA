# Tareas pendientes (en orden de prioridad)

Marca cada una cuando esté hecha y verificada. Para cada tarea, el criterio de "hecho" es verificable.

## 1. Modo Groq listo y probado (opcional, para ir rápido)
- [x] Reintentos ante HTTP 429/5xx y reserva cuando el servidor no admite `response_format=json_schema`: ya están en
  `OpenAICompatBackend` (`abogacia/llm.py`), con tests (`tests/test_openai_compat.py`). Estado al día en `Manu/SEGUIMIENTO.md`.
- [x] Clave gratuita de Groq en `.env` y nombres de modelos y URL verificados (`probar_proveedores.bat`, `probar_modelos_groq.bat`, 12-12). Solo hay 4 modelos de texto.
- [x] BM-01 con Groq (25 s, NO_CULPABLE con el Perito en `gpt-oss-20b`) y los 10 casos (mediana 87,6 s): `Manu/SEGUIMIENTO.md`.
- [ ] Comprobar con modelos reales los arreglos de prompts (G1, G2, G3, E3): `bench_groq_ahora.bat` hoy y `bench_groq.bat` mañana.
- Hecho cuando: tests en verde, un caso completo con Groq y tiempos registrados, sin la clave en ningún fichero versionado.

## 2. Acelerar el modo local (medido) — aparcado el 12-12
- [ ] Probar un perfil de modelo único (por ejemplo `qwen2.5:3b` en los tres roles), `KEEP_ALIVE` largo y `NUM_CTX=4096`.
- [ ] Registrar tiempo por rol y por llamada (si no lo hace ya `evaluacion.py`).
- [ ] Si mejora, añadir un perfil `rapido` en `abogacia/config.py` y documentarlo.
- Hecho cuando: hay una tabla con tiempos antes/después medidos en el mismo equipo.

## 3. Mejorar la recuperación del RAG
- [x] Medido el 12-12: híbrido 61 %/74 %, palabras 48 %/70 %, vectorial 65 %/87 %. Los agentes usan ya el modo vectorial. Comparados 4 modelos de embeddings: se queda `bge-m3`.
- [ ] Probar la fusión con peso BM25 0,25 y K 10 (70 %/87 % en 23 consultas) con más consultas antes de aplicarla.
- [x] (A1-A4) BM-01 ya no cita los artículos irrelevantes (una ejecución). Se revisaron las consultas que formula el agente
  (`abogacia/agentes/prompts.py`), añadir filtrado por relevancia o por umbral, o limitar `k`.
- [ ] Añadir un test para cada mejora. Hecho cuando: el acierto@5 del híbrido iguala o supera al vectorial (medido; **hoy no se cumple**, sigue por debajo) y BM-01
  deja de citar artículos irrelevantes (comprobado en una ejecución).

## 4. Benchmark completo con métricas reales
- [~] Benchmark de 10 casos con Groq hecho una vez (más una segunda ejecución parcial); falta el del reparto nuevo (`bench_groq.bat`).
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

## 7. Decisiones del equipo (pendientes)
- [ ] Qué esquema de rediseño elegir (hay cinco, del conservador al radical): <https://claude.ai/artifact/4P6uarwjjEazG84axS3vPX>.
- [ ] Cita literal del Perito comprobada por código (propuesta; ver `Manu/SEGUIMIENTO.md`).
- [ ] Qué definición de «Precisión de citación» es la del Acta (existen o vienen al caso).
- [ ] Cuándo y cómo subir la rama `manu/revision-12-12` (no se ha subido nada).

## Ideas opcionales (si sobra tiempo)
- Ejecutar agentes Fiscal y Defensor con un modelo cuantizado distinto o con LM Studio/MLX en Mac, y comparar.
- Una vista en la interfaz que muestre por qué se descartó un escrito (errores del Validador).
- Más casos de benchmark (con revisión ciega antes de usarlos).
