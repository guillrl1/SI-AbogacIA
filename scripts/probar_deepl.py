"""Comprueba que la clave de DeepL funciona y que las citas sobreviven a la traducción.

No se puede probar desde fuera de tu máquina: el proxy del entorno de trabajo bloquea
api-free.deepl.com. Ejecútalo en el portátil.

Uso:
  python -m scripts.probar_deepl
"""

from __future__ import annotations

import sys

from abogacia import config  # noqa: F401  (carga el .env)
from abogacia.traduccion import (
    _pedir_lote_deepl,
    conserva_ids,
    deepl_api_key,
    deepl_url,
    proteger,
)

EJEMPLO = (
    "El acusado tomó el móvil de la mesa con ánimo de lucro (E1, E4); "
    "el valor del terminal, 450 €, supera los 400 € del art_234."
)


def main() -> int:
    clave = deepl_api_key()
    if not clave:
        print("No hay DEEPL_API_KEY en el entorno. Añádela al .env (no se versiona).")
        return 1
    print(f"Clave: {len(clave)} caracteres, acaba en «{clave[-3:]}» -> {deepl_url()}")

    import requests

    try:
        r = requests.get(deepl_url().replace("/v2/translate", "/v2/usage"),
                         headers={"Authorization": f"DeepL-Auth-Key {clave}"}, timeout=30)
    except Exception as e:
        print(f"No se pudo conectar con DeepL: {e}")
        return 1
    if r.status_code != 200:
        print(f"DeepL respondió HTTP {r.status_code}: {r.text[:200]}")
        print("403 suele ser clave inválida; 456, cuota del mes agotada.")
        return 1
    uso = r.json()
    usados, tope = uso.get("character_count", 0), uso.get("character_limit", 0)
    print(f"Cuota: {usados:,} de {tope:,} caracteres usados este mes "
          f"({tope - usados:,} libres).".replace(",", "."))

    print(f"\nOriginal:  {EJEMPLO}")
    print(f"Protegido: {proteger(EJEMPLO)}")
    salida = _pedir_lote_deepl([EJEMPLO])
    if not salida:
        print("\nLa traducción falló (mira el aviso de arriba).")
        return 1
    traducido = salida[0]
    print(f"Traducido: {traducido}")
    ok = conserva_ids(EJEMPLO, traducido)
    print(f"\n¿Sobreviven los identificadores y las cifras?  {'sí' if ok else 'NO'}")
    for marca in ("E1", "E4", "art_234", "450", "400"):
        print(f"  {marca:<8} {'ok' if marca in traducido else 'PERDIDO'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
