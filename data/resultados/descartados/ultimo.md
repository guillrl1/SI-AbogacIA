# Resultados del benchmark

Ejecución: 2026-12-12 23:42 · proveedor: Groq · modelos: `{'perito': 'openai/gpt-oss-20b', 'partes': 'openai/gpt-oss-20b', 'juez': 'qwen/qwen3.8-27b'}` · réplica: False · RAG: True · validador: True

| Métrica | Valor |
|---|---|
| Casos | 10 |
| Evidencias inexistentes tras validar (no mide fidelidad: el Validador ya las elimina) | 0.0 % de los casos |
| Casos que necesitaron corrección del Validador | 0 |
| Respuestas repetidas por formato no válido | 31 |
| Citas a artículos que existen (las garantiza el Validador) | 100.0 % |
| Citas que vienen al caso (aprox.: dentro de `articulos_aplicables`) | 20.0 % |
| Sentencias con formato válido | 10.0 % |
| Concordancia de fallo | 10.0 % |
| Equilibrio adversarial (solo comprueba que ambas partes argumentan) | 10.0 % |
| Casos de duda resueltos con absolución | 0.0 % |
| *In dubio* marcado como se esperaba (todos los casos) | 100.0 % (discrepan: ninguno) |
| Penas de prisión dentro de la referencia del caso | 1/1 (fuera: ninguna) |
| Latencia mediana / p95 | 56.6 s / 191.0 s (con 10 casos, el p95 es el caso más lento) |
| Tokens (entrada / salida) | 27921 / 14373 |
| Coste de API | no calculado: Groq (0 € con el plan gratuito) |
| Cobertura de evidencias del Perito (por folio; no comprueba el contenido) | 7.1 % |
| Citas literales del Perito que constan en su folio | 100.0 % |
| Casos con citas o cifras del Perito sin verificar | ninguno |

## Criterios de éxito del Acta

| Criterio | Estado |
|---|---|
| Fidelidad fáctica (0% de fallos) | sin medir: requiere revisión manual de los hechos |
| Precisión de citación: artículos que existen (≥ 90%) | ✅ cumple |
| Precisión de citación: artículos que vienen al caso, aprox. (≥ 90%) | ❌ no cumple |
| Formato estructurado (100%) | ❌ no cumple |
| Calidad del fallo (≥ 70%) | ❌ no cumple |
| Equilibrio adversarial (100%) | ❌ no cumple |
| In dubio pro reo (≥ 80%) | ❌ no cumple |
| Latencia (mediana ≤ 45 s, p95 ≤ 60 s) | ❌ no cumple |

## Por caso

Llamadas: Perito / Fiscal y Defensa / Juez. «Formato»: respuestas que no validaron y se pidieron de nuevo.
«Validador»: escritos devueltos a su parte por citas inexistentes.

| Caso | Categoría | Esperado | Fallo | Acierta | *In dubio* ok | Pena | s | Llamadas | Formato | Validador |
|---|---|---|---|---|---|---|---|---|---|---|
| BM-01 | CULPABILIDAD_CLARA | CULPABLE | ERROR | no | **no** | — | 8.52 | 3 / 0 / 0 | {'perito': 3} | — |
| BM-02 | CULPABILIDAD_CLARA | CULPABLE | ERROR | no | **no** | — | 9.68 | 3 / 0 / 0 | {'perito': 3} | — |
| BM-03 | CULPABILIDAD_CLARA | CULPABLE | CULPABLE | sí | sí | 12 meses de prisión | 137.2 | 3 / 4 / 1 | {'perito': 2} | — |
| BM-04 | INOCENCIA_CLARA | NO_CULPABLE | ERROR | no | **no** | — | 191.02 | 3 / 6 / 0 | {'perito': 2, 'partes': 3} | — |
| BM-05 | INOCENCIA_CLARA | NO_CULPABLE | ERROR | no | **no** | — | 86.98 | 4 / 2 / 0 | {'perito': 3} | — |
| BM-06 | DUDA_RAZONABLE | NO_CULPABLE | ERROR | no | **no** | — | 50.25 | 3 / 0 / 0 | {'perito': 3} | — |
| BM-07 | DUDA_RAZONABLE | NO_CULPABLE | ERROR | no | **no** | — | 76.86 | 3 / 0 / 0 | {'perito': 3} | — |
| BM-08 | DUDA_RAZONABLE | NO_CULPABLE | ERROR | no | **no** | — | 62.97 | 3 / 0 / 0 | {'perito': 3} | — |
| BM-09 | ADVERSARIAL | NO_CULPABLE | ERROR | no | **no** | — | 49.43 | 3 / 0 / 0 | {'perito': 3} | — |
| BM-10 | ADVERSARIAL | CULPABLE | ERROR | no | **no** | — | 34.18 | 3 / 0 / 0 | {'perito': 3} | — |

## Incidencias del servidor

- Cambio de modelo (partes): openai/gpt-oss-20b → openai/gpt-oss-120b por límite de uso (caso BM-04, 23:36:28)
- 400 openai/gpt-oss-20b: JSON generado no cumple el esquema (se reintenta)
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=995, reset-requests=7m12s, limit-tokens=8000, remaining-tokens=1640, reset-tokens=47.7s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=994, reset-requests=8m38.4s, limit-tokens=8000, remaining-tokens=628, reset-tokens=55.29s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=994, reset-requests=8m38.4s, limit-tokens=8000, remaining-tokens=1609, reset-tokens=47.932s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=993, reset-requests=10m4.8s, limit-tokens=8000, remaining-tokens=507, reset-tokens=56.197s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=992, reset-requests=11m31.2s, limit-tokens=8000, remaining-tokens=536, reset-tokens=55.98s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=991, reset-requests=12m57.599s, limit-tokens=8000, remaining-tokens=50, reset-tokens=59.625s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=991, reset-requests=12m57.599s, limit-tokens=8000, remaining-tokens=52, reset-tokens=59.61s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=990, reset-requests=14m24s, limit-tokens=8000, remaining-tokens=367, reset-tokens=57.247s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=990, reset-requests=14m24s, limit-tokens=8000, remaining-tokens=1699, reset-tokens=47.257s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=989, reset-requests=15m50.4s, limit-tokens=8000, remaining-tokens=3035, reset-tokens=37.237s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=988, reset-requests=17m16.8s, limit-tokens=8000, remaining-tokens=529, reset-tokens=56.032s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=987, reset-requests=18m43.2s, limit-tokens=8000, remaining-tokens=1369, reset-tokens=49.732s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=986, reset-requests=20m9.6s, limit-tokens=8000, remaining-tokens=1383, reset-tokens=49.627s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=985, reset-requests=21m36s, limit-tokens=8000, remaining-tokens=492, reset-tokens=56.31s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=984, reset-requests=23m2.4s, limit-tokens=8000, remaining-tokens=567, reset-tokens=55.747s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=984, reset-requests=23m2.4s, limit-tokens=8000, remaining-tokens=572, reset-tokens=55.71s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=983, reset-requests=24m28.8s, limit-tokens=8000, remaining-tokens=136, reset-tokens=58.98s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=983, reset-requests=24m28.8s, limit-tokens=8000, remaining-tokens=3268, reset-tokens=35.49s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=982, reset-requests=25m55.199s, limit-tokens=8000, remaining-tokens=2622, reset-tokens=40.335s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=982, reset-requests=25m55.199s, limit-tokens=8000, remaining-tokens=4334, reset-tokens=27.495s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=981, reset-requests=27m21.6s, limit-tokens=8000, remaining-tokens=2371, reset-tokens=42.217s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=981, reset-requests=27m21.6s, limit-tokens=8000, remaining-tokens=2393, reset-tokens=42.052s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=980, reset-requests=28m48s, limit-tokens=8000, remaining-tokens=504, reset-tokens=56.22s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=980, reset-requests=28m48s, limit-tokens=8000, remaining-tokens=533, reset-tokens=56.002s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=979, reset-requests=30m14.4s, limit-tokens=8000, remaining-tokens=327, reset-tokens=57.547s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=979, reset-requests=30m14.4s, limit-tokens=8000, remaining-tokens=821, reset-tokens=53.842s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=977, reset-requests=33m7.2s, limit-tokens=8000, remaining-tokens=966, reset-tokens=52.754s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=976, reset-requests=34m33.6s, limit-tokens=8000, remaining-tokens=62, reset-tokens=59.535s
- 429 openai/gpt-oss-120b: limit-requests=1000, remaining-requests=997, reset-requests=4m19.2s, limit-tokens=8000, remaining-tokens=6821, reset-tokens=8.842s
- 429 openai/gpt-oss-120b: limit-requests=1000, remaining-requests=997, reset-requests=4m19.2s, limit-tokens=8000, remaining-tokens=7699, reset-tokens=2.257s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=974, reset-requests=37m26.4s, limit-tokens=8000, remaining-tokens=1074, reset-tokens=51.945s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=973, reset-requests=38m52.8s, limit-tokens=8000, remaining-tokens=478, reset-tokens=56.415s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=972, reset-requests=40m19.2s, limit-tokens=8000, remaining-tokens=512, reset-tokens=56.16s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=971, reset-requests=41m45.6s, limit-tokens=8000, remaining-tokens=518, reset-tokens=56.115s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=970, reset-requests=43m12s, limit-tokens=8000, remaining-tokens=516, reset-tokens=56.13s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=969, reset-requests=44m38.4s, limit-tokens=8000, remaining-tokens=591, reset-tokens=55.567s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=968, reset-requests=46m4.8s, limit-tokens=8000, remaining-tokens=552, reset-tokens=55.86s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=968, reset-requests=46m4.8s, limit-tokens=8000, remaining-tokens=1809, reset-tokens=46.432s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=967, reset-requests=47m31.2s, limit-tokens=8000, remaining-tokens=2348, reset-tokens=42.39s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=966, reset-requests=48m57.6s, limit-tokens=8000, remaining-tokens=458, reset-tokens=56.565s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=965, reset-requests=50m24s, limit-tokens=8000, remaining-tokens=437, reset-tokens=56.722s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=964, reset-requests=51m50.399s, limit-tokens=8000, remaining-tokens=524, reset-tokens=56.07s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=963, reset-requests=53m16.799s, limit-tokens=8000, remaining-tokens=539, reset-tokens=55.957s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=963, reset-requests=53m16.799s, limit-tokens=8000, remaining-tokens=1671, reset-tokens=47.467s
- 429 openai/gpt-oss-20b: limit-requests=1000, remaining-requests=961, reset-requests=56m9.6s, limit-tokens=8000, remaining-tokens=1109, reset-tokens=51.682s

## Modelos que respondieron en cada caso

- BM-01: perito: openai/gpt-oss-20b ×3
- BM-02: perito: openai/gpt-oss-20b ×3
- BM-03: perito: openai/gpt-oss-20b ×3; partes: openai/gpt-oss-20b ×4; juez: qwen/qwen3.8-27b ×1
- BM-04: perito: openai/gpt-oss-20b ×3; partes: openai/gpt-oss-20b ×5, openai/gpt-oss-120b ×1
- BM-05: perito: openai/gpt-oss-20b ×4; partes: openai/gpt-oss-120b ×2
- BM-06: perito: openai/gpt-oss-20b ×3
- BM-07: perito: openai/gpt-oss-20b ×3
- BM-08: perito: openai/gpt-oss-20b ×3
- BM-09: perito: openai/gpt-oss-20b ×3
- BM-10: perito: openai/gpt-oss-20b ×3
