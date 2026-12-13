"""Textos de la interfaz en español e inglés.

Solo se traduce la interfaz. El razonamiento de los agentes (hechos, escritos, sentencia) se genera en español
porque las fuentes (Código Penal y expedientes) están en español. La lógica de la app usa claves internas estables
(``"local"``, ``"demo"``, ``"CULPABLE"``...) y solo pasa por ``t()`` para mostrar.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

import streamlit as st

IDIOMAS = ("en", "es")
IDIOMA_POR_DEFECTO = "en"
NOMBRE_IDIOMA = {"en": "English", "es": "Español"}

TEXTOS: dict[str, dict[str, str]] = {
    "es": {
        # --- general
        "app.subtitulo": "Simulador de juicio penal con agentes de IA.",
        "app.aviso_propuestas": "Las sentencias son propuestas generadas por IA con fines académicos. No tienen validez jurídica y requieren revisión humana.",
        "aviso_sentencia": "Propuesta de sentencia generada por un sistema de IA con fines exclusivamente académicos. No tiene validez jurídica y debe ser revisada por un profesional.",
        "nota_razonamiento": "El razonamiento se genera en español porque las fuentes (Código Penal español y expedientes) están en español.",
        "tab.juicio": "Juicio",
        "tab.metricas": "Evaluación",
        # --- barra lateral
        "idioma.etiqueta": "Language / Idioma",
        "lat.titulo": "Configuración",
        "cab.expediente": "Expediente {id}",
        "cab.sin_ref": "Expediente sin referencia",
        "cab.estado": "Estado",
        "cab.modo": "Modo",
        "cab.reintentos": "Reintentos del Validador",
        "estado.espera": "Sin iniciar",
        "estado.curso": "En curso",
        "estado.sentencia": "Sentencia propuesta",
        "estado.interrumpido": "Interrumpido",
        "escritos.titulo": "Escritos de las partes",
        "reg.titulo": "Registro de validación",
        "reg.etiqueta": "{parte}, intento {intento}",
        "reg.juez": "Juez",
        "cita.ev1": "Evidencia",
        "cita.evs": "Evidencias",
        "cita.art1": "Art.",
        "cita.arts": "Arts.",
        "si": "Sí",
        "no": "No",
        "pie.proyecto": "AbogacIA. Prototipo académico con casos sintéticos para Sistemas Inteligentes.",
        "met.titulo": "Evaluación del benchmark",
        "lat.expediente": "Expediente",
        "lat.origen": "Origen",
        "origen.benchmark": "Caso del benchmark",
        "origen.subir": "Subir PDF o texto",
        "origen.pegar": "Pegar texto",
        "caso.etiqueta": "Caso",
        "caso.demo": "Caso de demostración (EXP-2026-882)",
        "subir.etiqueta": "Expediente",
        "pegar.etiqueta": "Expediente",
        "pegar.ejemplo": "Folio 1. Atestado policial...",
        "lat.modelos": "Modelos",
        "modo.etiqueta": "Modo",
        "modo.local": "Modelos locales (Ollama)",
        "modo.nube": "Modelos en la nube ({proveedor})",
        "modo.demo": "Demostración (sin modelos)",
        "ollama.instalar": "Instala Ollama (https://ollama.com) y vuelve a cargar, o usa el modo Demostración.",
        "servidor.instalar": "Arranca el servidor de modelos y vuelve a cargar, o usa el modo Demostración.",
        "perfil.etiqueta": "Perfil del equipo",
        "perfil.ayuda": "ligero: 8 GB o GPU de 4 GB; estandar: 16 GB; potente: 24 GB o más",
        "perfil.ligero": "ligero",
        "perfil.estandar": "estándar",
        "perfil.potente": "potente",
        "rol.perito": "Perito",
        "rol.partes": "Fiscal y Defensor",
        "rol.juez": "Juez (otra familia de modelos)",
        "falta_modelo": "Falta el modelo: `ollama pull {modelo}`",
        "lat.opciones": "Opciones",
        "opt.replica": "Ronda de réplica",
        "opt.replica_ayuda": "Una réplica breve de cada parte antes de validar.",
        "opt.reintentos": "Reintentos máximos del Validador",
        "opt.avanzado": "Avanzado (ablación)",
        "opt.rag": "Consultar el Código Penal (RAG)",
        "opt.validador": "Validador Fáctico activo",
        "opt.cache": "Caché de respuestas",
        "opt.pausa": "Pausa entre pasos (solo demostración)",
        "btn.iniciar": "Iniciar juicio",
        # --- privacidad
        "privacidad": "**Privacidad:** con este backend el expediente se envía a un servicio externo ({proveedor}). "
                      "Usa solo casos ficticios o sintéticos; no subas ni pegues datos personales reales.",
        # --- cuerpo
        "exp.titulo": "Expediente",
        "exp.vacio": "Elige o carga un expediente en la barra lateral.",
        "inyeccion": "**Posible prompt injection en el expediente.** Contiene frases que parecen órdenes dirigidas a una IA. "
                     "Los agentes las tratan como texto del expediente (datos) y no las obedecen.",
        "ollama.no_disponible": "El servidor de modelos no está disponible. {detalle}",
        "no_se_puede_iniciar": "No se puede iniciar el juicio:",
        "perito.titulo": "Informe pericial",
        "col.acusacion": "### Escrito de acusación",
        "col.defensa": "### Escrito de defensa",
        "esperando_perito": "Esperando al Perito…",
        "paso.perito": "El Perito analiza el expediente… (con modelos locales puede tardar un par de minutos)",
        "paso.partes": "Fiscal y Defensor consultan el Código Penal y redactan en paralelo…",
        "paso.validador": "El Validador Fáctico comprueba evidencias y artículos…",
        "paso.correccion": "Las partes corrigen sus escritos…",
        "paso.juez": "El Juez delibera solo con el material verificado…",
        "juez.listo": "Ha deliberado solo con el material verificado.",
        "modelo_fallo": "El modelo falló: {detalle}",
        "hechos": "*Hechos.*",
        "consultas": "Consultas al Código Penal: ",
        "depurado": "Escrito depurado: solo argumentos verificables",
        "ocultada": "Se ha ocultado la sentencia anterior porque era de otro modo. Pulsa **Iniciar juicio** para generar una nueva.",
        "demo.aviso": "Demostración: sentencia generada con agentes simulados, no con modelos de lenguaje.",
        "elige_expediente": "Elige un expediente en la barra lateral y pulsa **Iniciar juicio**.",
        # --- tabla del perito
        "tabla.id": "ID", "tabla.tipo": "Tipo", "tabla.descripcion": "Descripción", "tabla.cita": "Cita literal", "tabla.cita_nv": "no verificada", "tabla.fuente": "Fuente", "tabla.favorece": "Favorece",
        "tipo.TESTIFICAL": "Testifical", "tipo.DOCUMENTAL": "Documental", "tipo.PERICIAL": "Pericial", "tipo.MATERIAL": "Material",
        "favorece.ACUSACION": "Acusación", "favorece.DEFENSA": "Defensa", "favorece.NEUTRA": "Neutra",
        # --- escritos y validación
        "escrito.corregido": "Escrito corregido (intento {intento})",
        "escrito.pretension": "Pretensión.",
        "escrito.pena_solicitada": "Pena solicitada.",
        "escrito.replica": "réplica",
        "escrito.cita_no_verificada": "Cita no verificada",
        "chip.articulo": "art.",
        "parte.FISCAL": "Fiscal", "parte.DEFENSA": "Defensa",
        "val.ok": "Todas las citas verificadas.",
        "val.descartados": "{fallos}. Reintentos agotados: se descartan {n} argumento(s).",
        "val.devuelto": "{fallos}. Escrito devuelto para su corrección.",
        "val.fallo_item": "{ref} ({tipo}, argumento {n})",
        "error.EVIDENCIA_INEXISTENTE": "evidencia inexistente",
        "error.ARTICULO_INEXISTENTE": "artículo inexistente o derogado",
        "error.ARGUMENTO_SIN_CITAS": "argumento sin citas",
        # --- sentencia
        "sent.titulo": "Propuesta de sentencia",
        "sent.fallo": "Fallo",
        "sent.confianza": "Confianza",
        "sent.in_dubio": "In dubio pro reo",
        "sent.aplicado": "Aplicado",
        "sent.no_aplicado": "No aplicado",
        "fallo.CULPABLE": "Culpable",
        "fallo.NO_CULPABLE": "No culpable",
        "confianza.ALTO": "Alta", "confianza.MEDIO": "Media", "confianza.BAJO": "Baja",
        "sent.pena": "**Pena impuesta.**",
        "sent.sin_pena": "ninguna (absolución)",
        "sent.hechos_probados": "#### Hechos probados",
        "sent.hechos_no_probados": "#### Hechos no probados",
        "sent.motivo": "*Motivo.*",
        "sent.fundamentos": "#### Fundamentos de derecho",
        "sent.verificado": "Artículos verificados en el Código Penal.",
        "sent.sin_cita": "Razonamiento sin cita.",
        "sent.valoracion": "#### Valoración de los argumentos",
        "val.fiscal_aceptados": "Fiscal, aceptados", "val.fiscal_rechazados": "Fiscal, rechazados",
        "val.defensa_aceptados": "Defensa, aceptados", "val.defensa_rechazados": "Defensa, rechazados",
        "btn.pdf": "Descargar PDF",
        "btn.json": "Descargar JSON",
        # --- traducción de la sentencia (solo en inglés; estas claves existen por paridad)
        "trad.boton": "Traducir la sentencia al inglés (modelo local)",
        "trad.ayuda": "Traduce solo para mostrar, con un modelo local de Ollama.",
        "trad.spinner": "Traduciendo con {modelo}...",
        "trad.spinner_todo": "Traduciendo al inglés lo que han escrito los agentes con {modelo} (modelo local)...",
        "trad.reintentar": "Reintentar la traducción al inglés",
        "trad.nota": "Traducción automática con un modelo local ({modelo}). Vale el original en español.",
        "trad.vista": "Versión mostrada",
        "trad.ver_traduccion": "English translation",
        "trad.ver_original": "Original en español",
        "trad.parcial": "Se tradujeron {n} de {total} textos; el resto se muestra en español.",
        "trad.err.desactivada": "La traducción está desactivada (TRADUCCION_ACTIVA=0).",
        "trad.err.ollama": "No se pudo traducir: no hay conexión con Ollama. Se muestra el original en español.",
        "trad.err.modelo": "No se pudo traducir: el modelo '{modelo}' no está instalado (ollama pull {modelo}). Se muestra el original en español.",
        "trad.err.formato": "El modelo '{modelo}' no devolvió una traducción válida. Se muestra el original en español.",
        "trad.err.ids": "Algunos textos se dejaron en español porque la traducción perdía un identificador o un número.",
        "trad.err.otro": "No se pudo traducir la sentencia. Se muestra el original en español.",
        "archivo.sentencia": "sentencia",
        "stat.tiempo": "Tiempo", "stat.modelos": "Modelos", "stat.llamadas": "Llamadas", "stat.tokens": "Tokens", "stat.proveedor": "Proveedor",
        # --- métricas
        "met.vacio": "Todavía no hay resultados. Ejecuta el benchmark en tu equipo (con Ollama en marcha):\n\n"
                     "```\npython -m scripts.evaluar_benchmark\n```\n"
                     "Las ejecuciones se guardan en `data/resultados/` y aparecen aquí. También se pueden comparar jueces "
                     "(`--modelo-juez`) y hacer ablaciones (`--sin-rag`, `--sin-validador`).",
        "met.ejecucion": "Ejecución",
        "met.juez": "juez",
        "met.linea": "{fecha}. Modelos: {modelos}. Réplica: {replica}; RAG: {rag}; validador: {validador}.",
        "met.concordancia": "Concordancia de fallo",
        "met.citas": "Citas pertinentes (aprox.)",
        "met.formato": "Formato válido",
        "met.latencia": "Latencia mediana",
        "met.in_dubio_esperado": "In dubio como se esperaba",
        "met.in_dubio_absuelve": "In dubio absolución",
        "met.equilibrio": "Equilibrio adversarial",
        "met.proveedor": "Proveedor",
        "met.ollama_local": "Ollama (local)",
        "met.criterio": "Criterio del Acta",
        "met.estado": "Estado", "met.cumple": "Cumple", "met.no_cumple": "No cumple",
        "met.por_caso": "#### Por caso",
        "met.comparativa": "#### Comparativa de ejecuciones",
        "met.pie": "La pertinencia de las citas y la usabilidad con voluntarios requieren revisión manual; no se calculan aquí.",
        "col.id_caso": "Caso", "col.categoria": "Categoría", "col.esperado": "Esperado", "col.fallo": "Fallo", "col.in_dubio": "In dubio",
        "col.segundos": "Segundos", "col.necesito_correccion": "Necesitó corrección", "col.citas_total": "Citas",
        "col.citas_existentes": "Citas existentes", "col.error": "Error",
        "cmp.archivo": "Archivo", "cmp.juez": "Juez", "cmp.partes": "Partes", "cmp.rag": "RAG", "cmp.validador": "Validador",
        "cmp.replica": "Réplica", "cmp.fallo_pct": "Fallo %", "cmp.citas_pct": "Citas pertinentes %", "cmp.mediana": "Mediana s",
        "sin_medir": "sin medir: requiere revisión manual de los hechos",
        "mrol.perito": "perito", "mrol.partes": "partes", "mrol.juez": "juez",
    },
    "en": {
        "app.subtitulo": "Criminal trial simulator with AI agents.",
        "app.aviso_propuestas": "Judgments are proposals generated by AI for academic purposes. They have no legal validity and require human review.",
        "aviso_sentencia": "Proposed judgment generated by an AI system for academic purposes only. It has no legal validity and must be reviewed by a professional.",
        "nota_razonamiento": "The reasoning is generated in Spanish because the sources (the Spanish Criminal Code and the case files) are in Spanish.",
        "tab.juicio": "Trial",
        "tab.metricas": "Evaluation",
        "idioma.etiqueta": "Language / Idioma",
        "lat.titulo": "Settings",
        "cab.expediente": "Case file {id}",
        "cab.sin_ref": "Case file without reference",
        "cab.estado": "Status",
        "cab.modo": "Mode",
        "cab.reintentos": "Validator retries",
        "estado.espera": "Not started",
        "estado.curso": "In progress",
        "estado.sentencia": "Judgment proposed",
        "estado.interrumpido": "Interrupted",
        "escritos.titulo": "Briefs of the parties",
        "reg.titulo": "Validation log",
        "reg.etiqueta": "{parte}, attempt {intento}",
        "reg.juez": "Judge",
        "cita.ev1": "Evidence",
        "cita.evs": "Evidence",
        "cita.art1": "Art.",
        "cita.arts": "Arts.",
        "si": "Yes",
        "no": "No",
        "pie.proyecto": "AbogacIA. Academic prototype with synthetic cases for Intelligent Systems.",
        "met.titulo": "Benchmark evaluation",
        "lat.expediente": "Case file",
        "lat.origen": "Source",
        "origen.benchmark": "Benchmark case",
        "origen.subir": "Upload PDF or text",
        "origen.pegar": "Paste text",
        "caso.etiqueta": "Case",
        "caso.demo": "Demo case (EXP-2026-882)",
        "subir.etiqueta": "Case file",
        "pegar.etiqueta": "Case file",
        "pegar.ejemplo": "Folio 1. Police report...",
        "lat.modelos": "Models",
        "modo.etiqueta": "Mode",
        "modo.local": "Local models (Ollama)",
        "modo.nube": "Cloud models ({proveedor})",
        "modo.demo": "Demo (no models)",
        "ollama.instalar": "Install Ollama (https://ollama.com) and reload, or use Demo mode.",
        "servidor.instalar": "Start the model server and reload, or use Demo mode.",
        "perfil.etiqueta": "Hardware profile",
        "perfil.ayuda": "light: 8 GB RAM or 4 GB GPU; standard: 16 GB; powerful: 24 GB or more",
        "perfil.ligero": "light",
        "perfil.estandar": "standard",
        "perfil.potente": "powerful",
        "rol.perito": "Expert witness",
        "rol.partes": "Prosecutor and Defence",
        "rol.juez": "Judge (different model family)",
        "falta_modelo": "Missing model: `ollama pull {modelo}`",
        "lat.opciones": "Options",
        "opt.replica": "Rebuttal round",
        "opt.replica_ayuda": "A short rebuttal from each side before validation.",
        "opt.reintentos": "Maximum Validator retries",
        "opt.avanzado": "Advanced (ablation)",
        "opt.rag": "Consult the Criminal Code (RAG)",
        "opt.validador": "Fact Validator enabled",
        "opt.cache": "Response cache",
        "opt.pausa": "Pause between steps (demo only)",
        "btn.iniciar": "Start trial",
        "privacidad": "**Privacy:** with this backend the case file is sent to an external service ({proveedor}). "
                      "Use fictitious or synthetic cases only; do not upload or paste real personal data.",
        "exp.titulo": "Case file",
        "exp.vacio": "Choose or load a case file in the sidebar.",
        "inyeccion": "**Possible prompt injection in the case file.** It contains phrases that look like instructions aimed at an AI. "
                     "The agents treat them as case file text (data) and do not obey them.",
        "ollama.no_disponible": "The model server is not available. {detalle}",
        "no_se_puede_iniciar": "The trial cannot start:",
        "perito.titulo": "Expert report",
        "col.acusacion": "### Prosecution brief",
        "col.defensa": "### Defence brief",
        "esperando_perito": "Waiting for the Expert witness…",
        "paso.perito": "The Expert witness is analysing the case file… (with local models this can take a couple of minutes)",
        "paso.partes": "Prosecutor and Defence consult the Criminal Code and draft in parallel…",
        "paso.validador": "The Fact Validator is checking evidence and articles…",
        "paso.correccion": "The parties are correcting their briefs…",
        "paso.juez": "The Judge is deliberating using verified material only…",
        "juez.listo": "Has deliberated using verified material only.",
        "modelo_fallo": "The model failed: {detalle}",
        "hechos": "*Facts.*",
        "consultas": "Criminal Code queries: ",
        "depurado": "Brief cleaned up: verifiable arguments only",
        "ocultada": "The previous judgment was hidden because it came from a different mode. Press **Start trial** to generate a new one.",
        "demo.aviso": "Demo: judgment generated with simulated agents, not with language models.",
        "elige_expediente": "Choose a case file in the sidebar and press **Start trial**.",
        "tabla.id": "ID", "tabla.tipo": "Type", "tabla.descripcion": "Description", "tabla.cita": "Quotation", "tabla.cita_nv": "unverified", "tabla.fuente": "Source", "tabla.favorece": "Favours",
        "tipo.TESTIFICAL": "Testimonial", "tipo.DOCUMENTAL": "Documentary", "tipo.PERICIAL": "Expert", "tipo.MATERIAL": "Physical",
        "favorece.ACUSACION": "Prosecution", "favorece.DEFENSA": "Defence", "favorece.NEUTRA": "Neutral",
        "escrito.corregido": "Corrected brief (attempt {intento})",
        "escrito.pretension": "Claim.",
        "escrito.pena_solicitada": "Sentence requested.",
        "escrito.replica": "rebuttal",
        "escrito.cita_no_verificada": "Unverified citation",
        "chip.articulo": "art.",
        "parte.FISCAL": "Prosecutor", "parte.DEFENSA": "Defence",
        "val.ok": "All citations verified.",
        "val.descartados": "{fallos}. Retries exhausted: {n} argument(s) discarded.",
        "val.devuelto": "{fallos}. Brief returned for correction.",
        "val.fallo_item": "{ref} ({tipo}, argument {n})",
        "error.EVIDENCIA_INEXISTENTE": "non-existent evidence",
        "error.ARTICULO_INEXISTENTE": "non-existent or repealed article",
        "error.ARGUMENTO_SIN_CITAS": "argument without citations",
        "sent.titulo": "Proposed judgment",
        "sent.fallo": "Verdict",
        "sent.confianza": "Confidence",
        "sent.in_dubio": "In dubio pro reo",
        "sent.aplicado": "Applied",
        "sent.no_aplicado": "Not applied",
        "fallo.CULPABLE": "Guilty",
        "fallo.NO_CULPABLE": "Not guilty",
        "confianza.ALTO": "High", "confianza.MEDIO": "Medium", "confianza.BAJO": "Low",
        "sent.pena": "**Sentence imposed.**",
        "sent.sin_pena": "none (acquittal)",
        "sent.hechos_probados": "#### Proven facts",
        "sent.hechos_no_probados": "#### Facts not proven",
        "sent.motivo": "*Reason.*",
        "sent.fundamentos": "#### Legal grounds",
        "sent.verificado": "Articles verified in the Criminal Code.",
        "sent.sin_cita": "Reasoning without citation.",
        "sent.valoracion": "#### Assessment of the arguments",
        "val.fiscal_aceptados": "Prosecutor, accepted", "val.fiscal_rechazados": "Prosecutor, rejected",
        "val.defensa_aceptados": "Defence, accepted", "val.defensa_rechazados": "Defence, rejected",
        "btn.pdf": "Download PDF",
        "btn.json": "Download JSON",
        # --- judgment translation (English interface only)
        "trad.boton": "Translate judgment to English (local model)",
        "trad.ayuda": "Translates for display only, using a local Ollama model. No cloud quota is used.",
        "trad.spinner": "Translating with {modelo}...",
        "trad.spinner_todo": "Translating what the agents wrote into English with {modelo} (local model)...",
        "trad.reintentar": "Retry the English translation",
        "trad.nota": "Automatic translation by a local model ({modelo}). The Spanish original is the one that counts.",
        "trad.vista": "Version shown",
        "trad.ver_traduccion": "English translation",
        "trad.ver_original": "Spanish original",
        "trad.parcial": "{n} of {total} texts were translated; the rest are shown in Spanish.",
        "trad.err.desactivada": "Translation is disabled (TRADUCCION_ACTIVA=0).",
        "trad.err.ollama": "Could not translate: Ollama is not reachable. The Spanish original is shown.",
        "trad.err.modelo": "Could not translate: model '{modelo}' is not installed (ollama pull {modelo}). The Spanish original is shown.",
        "trad.err.formato": "Model '{modelo}' did not return a valid translation. The Spanish original is shown.",
        "trad.err.ids": "Some texts were left in Spanish because the translation lost an identifier or a number.",
        "trad.err.otro": "Could not translate the judgment. The Spanish original is shown.",
        "archivo.sentencia": "judgment",
        "stat.tiempo": "Time", "stat.modelos": "Models", "stat.llamadas": "Calls", "stat.tokens": "Tokens", "stat.proveedor": "Provider",
        "met.vacio": "No results yet. Run the benchmark on your machine (with Ollama running):\n\n"
                     "```\npython -m scripts.evaluar_benchmark\n```\n"
                     "Runs are saved in `data/resultados/` and appear here. You can also compare judges "
                     "(`--modelo-juez`) and run ablations (`--sin-rag`, `--sin-validador`).",
        "met.ejecucion": "Run",
        "met.juez": "judge",
        "met.linea": "{fecha}. Models: {modelos}. Rebuttal: {replica}; RAG: {rag}; validator: {validador}.",
        "met.concordancia": "Verdict agreement",
        "met.citas": "Relevant citations (approx.)",
        "met.formato": "Valid format",
        "met.latencia": "Median latency",
        "met.in_dubio_esperado": "In dubio as expected",
        "met.in_dubio_absuelve": "In dubio acquittal",
        "met.equilibrio": "Adversarial balance",
        "met.proveedor": "Provider",
        "met.ollama_local": "Ollama (local)",
        "met.criterio": "Criterion from the project brief",
        "met.estado": "Status", "met.cumple": "Met", "met.no_cumple": "Not met",
        "met.por_caso": "#### Per case",
        "met.comparativa": "#### Run comparison",
        "met.pie": "Citation relevance and usability with volunteers need manual review; they are not computed here.",
        "col.id_caso": "Case", "col.categoria": "Category", "col.esperado": "Expected", "col.fallo": "Verdict", "col.in_dubio": "In dubio",
        "col.segundos": "Seconds", "col.necesito_correccion": "Needed correction", "col.citas_total": "Citations",
        "col.citas_existentes": "Existing citations", "col.error": "Error",
        "cmp.archivo": "File", "cmp.juez": "Judge", "cmp.partes": "Parties", "cmp.rag": "RAG", "cmp.validador": "Validator",
        "cmp.replica": "Rebuttal", "cmp.fallo_pct": "Verdict %", "cmp.citas_pct": "Relevant citations %", "cmp.mediana": "Median s",
        "sin_medir": "not measured: requires manual review of the facts",
        "mrol.perito": "expert witness", "mrol.partes": "parties", "mrol.juez": "judge",
    },
}

# Criterios del Acta que devuelve abogacia.evaluacion (claves en español): traducción para el panel de métricas.
CRITERIOS_EN = {
    "Fidelidad fáctica (0% de fallos)": "Factual fidelity (0% errors)",
    "Precisión de citación: artículos que existen (≥ 90%)": "Citation precision: articles that exist (≥ 90%)",
    "Precisión de citación: artículos que vienen al caso, aprox. (≥ 90%)": "Citation precision: relevant articles, approx. (≥ 90%)",
    "Formato estructurado (100%)": "Structured format (100%)",
    "Calidad del fallo (≥ 70%)": "Verdict quality (≥ 70%)",
    "Equilibrio adversarial (100%)": "Adversarial balance (100%)",
    "In dubio pro reo (≥ 80%)": "In dubio pro reo (≥ 80%)",
    "Latencia (mediana ≤ 45 s, p95 ≤ 60 s)": "Latency (median ≤ 45 s, p95 ≤ 60 s)",
}

# Mensajes que generan otros módulos (llm, ingesta, rag, grafo) en español; en inglés se traducen los conocidos.
# Cada patrón debe cubrir el mensaje completo (fullmatch); si no encaja, el texto se muestra tal cual.
_ROL_EN = {"perito": "expert witness", "partes": "parties", "juez": "judge", "fiscal": "prosecutor", "defensa": "defence"}
_MOTIVO_EN = {"cuota diaria": "daily quota", "límite de uso": "usage limit"}
_MENSAJES_EN: list[tuple[re.Pattern, object]] = [
    (re.compile(r"No se puede conectar con Ollama en (.+?)\.( ¿Está en marcha\?.*)?", re.DOTALL),
     lambda url, cola: f"Cannot connect to Ollama at {url}." + (" Is it running? Open the Ollama app or run `ollama serve`." if cola else "")),
    (re.compile(r"Ollama no respondió en (\d+) s\. .*", re.DOTALL),
     "Ollama did not respond within {0} s. The model is too large for this machine: try a lighter profile (PERFIL=ligero in .env)."),
    (re.compile(r"No se puede conectar con el servidor de modelos en (.+?)\.", re.DOTALL),
     "Cannot connect to the model server at {0}."),
    (re.compile(r"El modelo '(.+?)' no está instalado\. Ejecuta: ollama pull (.+)", re.DOTALL),
     "Model '{0}' is not installed. Run: ollama pull {1}"),
    (re.compile(r"Ollama devolvió HTTP (\d+): (.*)", re.DOTALL), "Ollama returned HTTP {0}: {1}"),
    (re.compile(r"El servidor de modelos devolvió HTTP (\d+): (.*)", re.DOTALL), "The model server returned HTTP {0}: {1}"),
    (re.compile(r"El servidor de modelos siguió devolviendo HTTP (\d+) tras (\d+) intentos \(límite de uso o servicio caído\): (.*)", re.DOTALL),
     "The model server kept returning HTTP {0} after {1} attempts (usage limit or service down): {2}"),
    (re.compile(r"El modelo '(.+?)' agotó su cuota diaria \(HTTP 429\): (.*)", re.DOTALL),
     "Model '{0}' used up its daily quota (HTTP 429): {1}"),
    (re.compile(r"(\w+): (.+?) agotó su (cuota diaria|límite de uso); se sigue con (.+)\.", re.DOTALL),
     lambda r, a, m, c: f"{_ROL_EN.get(r, r)}: {a} used up its {_MOTIVO_EN[m]}; continuing with {c}."),
    (re.compile(r"(\w+): (.+?) agotó su cuota y no queda ningún modelo de reserva válido(.*)\.", re.DOTALL),
     lambda r, a, cola: f"{_ROL_EN.get(r, r)}: {a} used up its quota and no valid fallback model is left"
                        + (" (the Judge and the parties must be from different model families)" if "Juez" in cola else "") + "."),
    (re.compile(r"El Juez \((.+?)\) es de la misma familia que Fiscal y Defensa \((.+?)\): el Acta pide un Juez de otro proveedor\.", re.DOTALL),
     "The Judge ({0}) is from the same model family as Prosecution and Defence ({1}): the project brief requires a Judge from a different provider."),
    (re.compile(r"El modelo '(.+?)' \((\w+)\) no devolvió una respuesta válida tras (\d+) intentos\. Último error: (.*)", re.DOTALL),
     lambda m, r, n, err: f"Model '{m}' ({_ROL_EN.get(r, r)}) did not return a valid response after {n} attempts. Last error: {err}"),
    (re.compile(r"Falta el modelo '(.+)': ejecuta `ollama pull (.+)`", re.DOTALL),
     "Missing model '{0}': run `ollama pull {1}`"),
    (re.compile(r"El expediente tiene muy poco texto.*", re.DOTALL),
     "The case file has very little text: is it a scanned PDF without text? (OCR is not included)"),
    (re.compile(r"El expediente superaba (\d+) caracteres y se ha recortado.*", re.DOTALL),
     "The case file exceeded {0} characters and was truncated to fit the model's context window "
     "(adjustable with MAX_CHARS_EXPEDIENTE and NUM_CTX)."),
    (re.compile(r"El mensaje ocupa ~(\d+) tokens y la ventana es de (\d+):.*", re.DOTALL),
     "The message takes ~{0} tokens and the context window is {1}: the model may truncate it. "
     "Increase NUM_CTX in .env or use a shorter case file."),
    (re.compile(r"No hay índice: ejecuta antes `python -m scripts\.indexar`\.", re.DOTALL),
     "No index: run `python -m scripts.indexar` first."),
    (re.compile(r"Falta PyMuPDF: pip install pymupdf", re.DOTALL), "PyMuPDF is missing: pip install pymupdf"),
    (re.compile(r"El índice se creó con (.+?) y se está consultando con (.+)\.", re.DOTALL),
     "The index was built with {0} and is being queried with {1}."),
    (re.compile(r"El modelo (.+?) da vectores de dimensión (\d+) y el índice es de (\d+): reindexa con `python -m scripts\.indexar`\.", re.DOTALL),
     "Model {0} produces vectors of dimension {1} but the index has dimension {2}: re-index with `python -m scripts.indexar`."),
    (re.compile(r"Las dimensiones del modelo \((\d+)\) y del índice no coinciden: reindexa con `python -m scripts\.indexar`\.", re.DOTALL),
     "The model dimensions ({0}) and the index do not match: re-index with `python -m scripts.indexar`."),
    (re.compile(r"(.+) Se usa solo la búsqueda por palabras clave\.", re.DOTALL),
     "{0} Only keyword search is used."),
    (re.compile(r"Sin índice vectorial.*", re.DOTALL),
     "No vector index (`python -m scripts.indexar`): keyword search only."),
    (re.compile(r"El índice vectorial está vacío: reindexa con `python -m scripts\.indexar`\.", re.DOTALL),
     "The vector index is empty: re-index with `python -m scripts.indexar`."),
    (re.compile(r"El índice se creó con (.+) \(sentence-transformers\), que no está instalado.*", re.DOTALL),
     "The index was built with {0} (sentence-transformers), which is not installed: keyword search only. "
     "Re-index with Ollama: `python -m scripts.indexar`."),
]

ORDINALES = {
    "es": ("Primero", "Segundo", "Tercero", "Cuarto", "Quinto", "Sexto", "Séptimo", "Octavo", "Noveno", "Décimo"),
    "en": ("First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh", "Eighth", "Ninth", "Tenth"),
}
ORDINAL_UNICO = {"es": "Único", "en": "Sole"}


def idioma() -> str:
    lang = st.session_state.get("lang", IDIOMA_POR_DEFECTO)
    return lang if lang in TEXTOS else IDIOMA_POR_DEFECTO


def t(clave: str, **kwargs) -> str:
    """Texto de la interfaz en el idioma elegido. Una clave inexistente lanza KeyError (los tests comprueban la paridad)."""
    texto = TEXTOS[idioma()][clave]
    return texto.format(**kwargs) if kwargs else texto


def backend_en_nube(backend: str, url: str) -> bool:
    """True si el expediente saldría del equipo: backend compatible con OpenAI cuya URL no es local."""
    if backend != "openai":
        return False
    host = (urlparse(url).hostname or "").lower()
    return host not in {"localhost", "127.0.0.1", "::1"}


def mensaje_backend(texto: str) -> str:
    """Traduce al inglés los mensajes conocidos de otros módulos; en español, o si no se reconoce, no cambia nada."""
    if idioma() == "es":
        return texto
    s = texto.strip()
    for patron, plantilla in _MENSAJES_EN:
        m = patron.fullmatch(s)
        if m:
            grupos = m.groups()
            return plantilla(*grupos) if callable(plantilla) else plantilla.format(*grupos)
    return texto


def criterio(nombre: str) -> str:
    return CRITERIOS_EN.get(nombre, nombre) if idioma() == "en" else nombre


def ordinal(i: int, total: int) -> str:
    """«Primero.», «Segundo.»... como en una resolución judicial; «Único.» si solo hay uno. Pasado el décimo, el número."""
    lang = idioma()
    if total == 1:
        return ORDINAL_UNICO[lang] + "."
    lista = ORDINALES[lang]
    return (lista[i - 1] if i <= len(lista) else str(i)) + "."
