"""Los GUID de las listas de SharePoint pasan a variables de entorno (ini_FIRMA_Lista*).

Hasta el 2026-12-01 los cinco GUID iban literales en los JSON (y el sitio en `ini_FIRMA_SitioUrl`), así
que un mismo flujo solo podía apuntar a un sitio. Para que IN_DevTest trabaje contra el subsitio
`…/FirmaMemos/dev` sin tocar producción, cada lista se resuelve por variable de entorno, igual que la
biblioteca (`ini_FIRMA_BibliotecaId`). `comun.py` ya emite las expresiones para los flujos generados
(F01, F02, F07); este módulo hace lo mismo con los JSON de línea base (F03, F04, F05) y con la base de F01.

Uso:
    python flujos/ajustar_listas.py            # reescribe F03/F04/F05 (idempotente)
    python flujos/ajustar_listas.py --ensayo   # solo cuenta ocurrencias

Reemplazo literal con conteo (§6.1 del skill): si un GUID aparece 0 veces en un archivo, se avisa y sigue.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from comun import LISTAS_PROD_GUID, VARIABLES_ENTORNO  # noqa: E402

ARCHIVOS = ("FIRMA_F03_Rechazar.json", "FIRMA_F04_Cancelar.json", "FIRMA_F05_Recordatorios.json")


def sustituir_guids(texto: str) -> tuple[str, dict[str, int]]:
    """GUID literal de cada lista → "@parameters('ini_FIRMA_ListaX (ini_FIRMA_ListaX)')"."""
    conteo = {}
    for variable, guid in LISTAS_PROD_GUID.items():
        expr = f"@parameters('{variable} ({variable})')"
        conteo[variable] = texto.count(f'"{guid}"')
        texto = texto.replace(f'"{guid}"', f'"{expr}"')
    return texto, conteo


def asegurar_parametros(definicion: dict) -> int:
    """Declara en definition.parameters toda variable de entorno que el flujo use y no tenga (metadata.schemaName)."""
    params = definicion["properties"]["definition"]["parameters"]
    texto = json.dumps(definicion, ensure_ascii=False)
    nuevos = 0
    for nombre in VARIABLES_ENTORNO:
        clave = f"{nombre} ({nombre})"
        if clave not in params and f"parameters('{clave}')" in texto:
            params[clave] = {"defaultValue": "SIN_CONFIGURAR", "type": "String", "metadata": {"schemaName": nombre}}
            nuevos += 1
    return nuevos


def ajustar_archivo(ruta: Path, ensayo: bool) -> None:
    original = ruta.read_text(encoding="utf-8")
    texto, conteo = sustituir_guids(original)
    d = json.loads(texto)
    nuevos = asegurar_parametros(d)
    cambios = {k: v for k, v in conteo.items() if v}
    print(f"{ruta.name}: {cambios or 'sin GUID literales'} · parámetros nuevos: {nuevos}")
    if not ensayo and (cambios or nuevos):
        ruta.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ensayo", action="store_true")
    a = ap.parse_args()
    for nombre in ARCHIVOS:
        ajustar_archivo(AQUI / nombre, a.ensayo)


if __name__ == "__main__":
    main()
