"""Historial de intentos de las partes: qué escribieron, qué falló en la verificación y cómo acabó.

Solo lee el estado (``validaciones``, ``escrito_fiscal``, ``escrito_defensa``); no llama a ningún modelo. La interfaz lo usa
para los desplegables «Intento 1 / Intento 2» y la tarjeta de verificación.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from abogacia.schemas import ErrorValidacion, Escrito, ResultadoValidacion

ROLES = ("FISCAL", "DEFENSA")
CLAVE_ESCRITO = {"FISCAL": "escrito_fiscal", "DEFENSA": "escrito_defensa"}

# Resultado de un intento
VALIDO = "valido"              # pasó la verificación
DEVUELTO = "devuelto"          # falló y la parte lo corrigió en el intento siguiente
DEPURADO = "depurado"          # falló sin reintentos que quedaran: se descartaron sus argumentos no verificables
SIN_CORREGIR = "sin_corregir"  # falló pero la depuración está desactivada (ablación): se mantiene tal cual


@dataclass
class Intento:
    rol: str
    numero: int
    escrito: Optional[Escrito]
    errores: list[ErrorValidacion] = field(default_factory=list)
    resultado: str = VALIDO
    descartados: int = 0
    final: bool = False  # es el escrito que llega al Juez (si fue depurado, el que llega es el depurado, no este)

    @property
    def argumentos_con_error(self) -> set[int]:
        return {e.argumento for e in self.errores}

    def errores_de(self, indice: int) -> list[ErrorValidacion]:
        return [e for e in self.errores if e.argumento == indice]


def historial_por_rol(estado: dict) -> dict[str, list[Intento]]:
    """Intentos de cada parte en orden. Un rol sin validaciones registradas no aparece."""
    por_rol: dict[str, list[ResultadoValidacion]] = {}
    for v in estado.get("validaciones") or []:
        por_rol.setdefault(v.rol, []).append(v)
    salida: dict[str, list[Intento]] = {}
    for rol in ROLES:
        vs = sorted(por_rol.get(rol, []), key=lambda v: v.intento)
        intentos: list[Intento] = []
        for i, v in enumerate(vs):
            ultimo = i == len(vs) - 1
            if v.valido:
                res = VALIDO
            elif v.argumentos_descartados:
                res = DEPURADO
            elif not ultimo:
                res = DEVUELTO
            else:
                res = SIN_CORREGIR
            intentos.append(Intento(rol=rol, numero=v.intento, escrito=v.escrito, errores=list(v.errores), resultado=res,
                                    descartados=v.argumentos_descartados, final=ultimo))
        if intentos:
            salida[rol] = intentos
    return salida


def hubo_correccion(intentos: list[Intento]) -> bool:
    """¿Hay algo que mostrar además del escrito final? (algún intento falló)"""
    return any(i.resultado != VALIDO for i in intentos)


def resumen_rol(intentos: list[Intento]) -> dict:
    """Datos para la tarjeta de verificación de un rol."""
    if not intentos:
        return {"intentos": 0, "estado": "sin_datos", "errores": 0, "descartados": 0, "argumentos": 0}
    ultimo = intentos[-1]
    if ultimo.resultado == VALIDO:
        estado = "corregido" if len(intentos) > 1 else "valido"
    elif ultimo.resultado == DEPURADO:
        estado = "depurado"
    else:
        estado = "con_errores"
    return {
        "intentos": len(intentos),
        "estado": estado,
        "errores": sum(len(i.errores) for i in intentos),
        "descartados": sum(i.descartados for i in intentos),
        "argumentos": len(ultimo.escrito.argumentos) if ultimo.escrito else 0,
    }
