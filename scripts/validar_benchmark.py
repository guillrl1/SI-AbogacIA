"""Valida los casos de benchmark/casos/*.json y comprueba la composición del Anexo D.

Uso:  python -m scripts.validar_benchmark
"""

from __future__ import annotations

import json
from collections import Counter

from pydantic import ValidationError

from abogacia.benchmark import COMPOSICION, DIR_CASOS, CasoBenchmark, Categoria
from abogacia.ids import normalizar_id_articulo


def main() -> None:
    rutas = sorted(DIR_CASOS.glob("*.json"))
    validos: list[CasoBenchmark] = []
    for ruta in rutas:
        try:
            caso = CasoBenchmark(**json.loads(ruta.read_text(encoding="utf-8")))
        except (ValidationError, json.JSONDecodeError) as e:
            print(f"✗ {ruta.name}\n{e}\n")
            continue
        ids_ev = {e.id for e in caso.evidencias_referencia}
        citados = set()
        for palabra in caso.justificacion.replace(",", " ").replace(")", " ").replace("(", " ").split():
            if palabra.startswith("E") and palabra[1:].isdigit():
                citados.add(palabra)
        avisos = [f"cita {c} que no está en la matriz" for c in citados - ids_ev]
        for art in caso.articulos_aplicables:
            if normalizar_id_articulo(art) != art:
                avisos.append(f"artículo mal normalizado: {art}")
        print(f"✓ {ruta.name}  {caso.categoria:18s} {caso.estado:11s} {caso.titulo}" + "".join(f"\n    ⚠ {a}" for a in avisos))
        validos.append(caso)

    print(f"\n{len(validos)}/{len(rutas)} casos válidos. Composición (Anexo D):")
    cuenta = Counter(Categoria(c.categoria) for c in validos)
    for cat, objetivo in COMPOSICION.items():
        print(f"  {cat.value:18s} {cuenta.get(cat, 0)}/{objetivo}")
    aprobados = sum(c.estado == "APROBADO" for c in validos)
    print(f"Aprobados tras revisión ciega: {aprobados}/10")


if __name__ == "__main__":
    main()
