"""Respuestas simuladas de un LLM para el caso de demostración (EXP-2026-882).

``Guion`` se usa como ``responder`` de FakeBackend o del servidor Ollama falso. Identifica al
agente por la línea ``ROL: ...`` del prompt de sistema. No evalúa calidad de ningún modelo:
solo permite comprobar el flujo, los formatos y el bucle de corrección.
"""

from __future__ import annotations

import json
import threading


class Guion:
    def __init__(self, fiscal_con_error: bool = True, juez_falla_primero: bool = False, fallo: str = "CULPABLE"):
        self.fiscal_con_error = fiscal_con_error
        self.juez_falla_primero = juez_falla_primero
        self.fallo = fallo
        self.llamadas: list[str] = []
        self._lock = threading.Lock()
        self._juez_intentos = 0

    # -- helpers --------------------------------------------------------------
    @staticmethod
    def rol(mensajes) -> str:
        sistema = mensajes[0]["content"]
        return sistema.splitlines()[0].replace("ROL:", "").strip()

    def __call__(self, modelo, mensajes, esquema=None) -> str:
        rol = self.rol(mensajes)
        usuario = mensajes[1]["content"]
        with self._lock:
            self.llamadas.append(rol + (":consultas" if "Formula entre 2 y 4 consultas" in usuario else ""))
        if rol == "PERITO":
            return json.dumps(PERITO)
        if rol in ("FISCAL", "DEFENSA"):
            if "Formula entre 2 y 4 consultas" in usuario:
                return json.dumps({"consultas": CONSULTAS[rol]})
            if rol == "FISCAL":
                corregir = "CORRECCIÓN" in usuario or not self.fiscal_con_error
                return json.dumps(FISCAL_OK if corregir else FISCAL_ERROR)
            return json.dumps(DEFENSA)
        if rol in ("FISCAL_REPLICA", "DEFENSA_REPLICA"):
            return json.dumps(REPLICA[rol])
        if rol == "JUEZ":
            with self._lock:
                self._juez_intentos += 1
                primero = self._juez_intentos == 1
            sentencia = dict(SENTENCIA_CULPABLE if self.fallo == "CULPABLE" else SENTENCIA_ABSUELVE)
            if self.juez_falla_primero and primero:
                sentencia = {**sentencia, "pena_impuesta": None, "fallo": "CULPABLE", "aplicacion_in_dubio_pro_reo": False}
            return json.dumps(sentencia)
        raise AssertionError(f"Rol desconocido: {rol}")


PERITO = {
    "hechos": [
        "El 14/03/2026 desaparece el móvil de la denunciante (valor 450 €) en una cafetería.",
        "El acusado estuvo en la cafetería esa tarde.",
        "El 15/03/2026 el móvil aparece en la mochila del acusado sin la tarjeta SIM.",
    ],
    "evidencias": [
        {"tipo": "TESTIFICAL", "descripcion": "La denunciante vio a un hombre con sudadera gris marcharse con prisa.", "fuente": "folio 2", "favorece": "ACUSACION", "cita": "un hombre con sudadera gris se sentó en la mesa contigua"},
        {"tipo": "TESTIFICAL", "descripcion": "El camarero identifica al acusado y confirma que llevaba sudadera gris.", "fuente": "folio 3", "favorece": "ACUSACION", "cita": "esa tarde llevaba una sudadera gris"},
        {"tipo": "DOCUMENTAL", "descripcion": "La grabación muestra a un hombre con sudadera gris; no se distingue el rostro.", "fuente": "folio 4", "favorece": "NEUTRA", "cita": "no permite identificar el rostro"},
        {"tipo": "MATERIAL", "descripcion": "El móvil se halla en la mochila del acusado con la SIM retirada.", "fuente": "folio 5", "favorece": "ACUSACION", "cita": "en la mochila del acusado, con la tarjeta SIM retirada"},
        {"tipo": "TESTIFICAL", "descripcion": "El acusado afirma que encontró el móvil en la calle y pensaba devolverlo.", "fuente": "folio 6", "favorece": "DEFENSA", "cita": "encontró el móvil en el suelo de la calle"},
    ],
}

CONSULTAS = {
    "FISCAL": ["delito de hurto de cosa mueble ajena con ánimo de lucro", "cuantía superior a 400 euros hurto"],
    "DEFENSA": ["apropiación de cosa perdida", "legítima defensa y eximentes de responsabilidad criminal"],
}

FISCAL_ERROR = {
    "pretension": "Condena por un delito de hurto (art. 234.1 CP).",
    "pena_solicitada": "12 meses de prisión",
    "argumentos": [
        {"texto": "El acusado tomó el móvil con ánimo de lucro.", "evidencias": ["E1", "e2", "E 4"], "articulos": ["art. 234.1 CP"]},
        {"texto": "Un segundo testigo vio al acusado salir corriendo.", "evidencias": ["E7"], "articulos": ["Artículo 234"]},
    ],
}
FISCAL_OK = {
    "pretension": "Condena por un delito de hurto (art. 234.1 CP).",
    "pena_solicitada": "12 meses de prisión",
    "argumentos": [
        {"texto": "El acusado tomó el móvil con ánimo de lucro.", "evidencias": ["E1", "E2", "E4"], "articulos": ["art_234"]},
        {"texto": "Retirar la SIM demuestra la intención de quedarse el terminal.", "evidencias": ["E4", "E5"], "articulos": ["art_234"]},
        {"texto": "La SIM retirada contradice la versión de devolverlo.", "evidencias": ["E4"], "articulos": [], "replica": True},
    ],
}
DEFENSA = {
    "pretension": "Absolución; subsidiariamente, pena mínima.",
    "pena_solicitada": None,
    "argumentos": [
        {"texto": "La grabación no permite identificar el rostro.", "evidencias": ["E3"], "articulos": []},
        {"texto": "El acusado ofrece una explicación alternativa razonable.", "evidencias": ["E5"], "articulos": ["art. 254"]},
    ],
}
REPLICA = {
    "FISCAL_REPLICA": {"argumentos": [{"texto": "La SIM retirada contradice la versión de devolverlo.", "evidencias": ["E4"], "articulos": []}]},
    "DEFENSA_REPLICA": {"argumentos": [{"texto": "Una sudadera gris no identifica a nadie.", "evidencias": ["E3"], "articulos": []}]},
}
SENTENCIA_CULPABLE = {
    "hechos_probados": [
        {"descripcion": "El acusado estaba en la cafetería vestido con sudadera gris.", "evidencias": ["E1", "e2"]},
        {"descripcion": "El móvil apareció en su mochila con la SIM retirada.", "evidencias": ["E4"]},
    ],
    "hechos_no_probados": [{"descripcion": "Que lo encontrara en la calle.", "motivo": "Incompatible con retirar la SIM."}],
    "fundamentos_de_derecho": [
        {"texto": "Los hechos constituyen un delito de hurto.", "articulos": ["art. 234"]},
        {"texto": "La prueba indiciaria es plural y convergente.", "articulos": []},
    ],
    "valoracion_argumentos": {"fiscal_aceptados": ["Autoría por indicios"], "fiscal_rechazados": [], "defensa_aceptados": ["La grabación no identifica"], "defensa_rechazados": ["Hallazgo casual"]},
    "fallo": "CULPABLE",
    "pena_impuesta": "6 meses de prisión",
    "aplicacion_in_dubio_pro_reo": False,
    "nivel_de_confianza": "MEDIO",
}
SENTENCIA_ABSUELVE = {
    **SENTENCIA_CULPABLE,
    "fallo": "NO_CULPABLE",
    "pena_impuesta": "6 meses de prisión",  # el código la elimina al absolver
    "aplicacion_in_dubio_pro_reo": True,
}
