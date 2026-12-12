"""BM25 en Python puro sobre el Código Penal (sin dependencias ni modelos).

Sirve para la búsqueda por palabras clave de la búsqueda híbrida y como respaldo
cuando todavía no existe el índice vectorial. Tokenización pensada para español:
minúsculas, sin tildes, sin palabras vacías y con un "stemming" muy ligero
(se recortan terminaciones frecuentes y el resto se trunca a ``LARGO_RAIZ``).
"""

from __future__ import annotations

import math
import re
from collections import Counter

from abogacia.ids import quitar_tildes

LARGO_RAIZ = 6

PALABRAS_VACIAS = set(
    """a al algo ante con contra cual cuando de del desde donde e el ella ellos en entre era es esa ese eso esta este
    esto fue ha han hasta la las le les lo los mas me mi muy ni no nos o otra otro para pero por que quien se sea
    sean si sin sobre su sus tambien tiene un una uno unos y ya articulo codigo penal caso casos""".split()
)

_SUFIJOS = (
    "aciones", "uciones", "imientos", "amientos", "amiento", "imiento", "ciones", "cion", "mente",
    "adores", "adora", "ador", "ables", "able", "iendo", "ando", "aron", "aren", "ieron", "ieren",
    "ados", "adas", "ado", "ada", "idos", "idas", "ido", "ida", "es", "os", "as", "s",
)


def raiz(palabra: str) -> str:
    for suf in _SUFIJOS:
        if palabra.endswith(suf) and len(palabra) - len(suf) >= 4:
            palabra = palabra[: -len(suf)]
            break
    palabra = palabra.rstrip("aeiou") if len(palabra) > 4 else palabra
    return palabra[:LARGO_RAIZ]


def tokenizar(texto: str) -> list[str]:
    palabras = re.findall(r"[a-z0-9ñ]+", quitar_tildes(texto.lower()))
    return [raiz(p) for p in palabras if p not in PALABRAS_VACIAS and len(p) > 1]


class BM25:
    def __init__(self, ids: list[str], textos: list[str], k1: float = 1.4, b: float = 0.75):
        self.ids = ids
        self.k1, self.b = k1, b
        self._tf = [Counter(tokenizar(t)) for t in textos]
        self._largos = [sum(tf.values()) for tf in self._tf]
        self._media = (sum(self._largos) / len(self._largos)) if self._largos else 0.0
        df: Counter[str] = Counter()
        for tf in self._tf:
            df.update(tf.keys())
        n = len(ids)
        self._idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def puntuar(self, consulta: str) -> list[float]:
        terminos = [t for t in tokenizar(consulta) if t in self._idf]
        puntos = [0.0] * len(self.ids)
        for i, tf in enumerate(self._tf):
            norma = self.k1 * (1 - self.b + self.b * self._largos[i] / (self._media or 1.0))
            for t in terminos:
                f = tf.get(t)
                if f:
                    puntos[i] += self._idf[t] * f * (self.k1 + 1) / (f + norma)
        return puntos

    def buscar(self, consulta: str, k: int = 10) -> list[tuple[str, float]]:
        puntos = self.puntuar(consulta)
        orden = sorted(range(len(puntos)), key=lambda i: -puntos[i])[:k]
        return [(self.ids[i], puntos[i]) for i in orden if puntos[i] > 0]
