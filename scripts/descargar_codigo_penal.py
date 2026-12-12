"""Descarga el texto consolidado del Código Penal desde la API de datos abiertos del BOE.

Uso:  python -m scripts.descargar_codigo_penal
Salida: data/raw/codigo_penal_boe.xml
"""

from __future__ import annotations

import urllib.request

from abogacia.config import URL_API_BOE, XML_CODIGO_PENAL


def main() -> None:
    XML_CODIGO_PENAL.parent.mkdir(parents=True, exist_ok=True)
    peticion = urllib.request.Request(URL_API_BOE, headers={"Accept": "application/xml"})
    print(f"Descargando {URL_API_BOE} ...")
    with urllib.request.urlopen(peticion, timeout=120) as resp:
        datos = resp.read()
    if b"<texto>" not in datos[:5000] and b"<bloque" not in datos:
        raise SystemExit("La respuesta no parece el texto consolidado (¿error de la API?).")
    XML_CODIGO_PENAL.write_bytes(datos)
    print(f"Guardado en {XML_CODIGO_PENAL} ({len(datos) / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
