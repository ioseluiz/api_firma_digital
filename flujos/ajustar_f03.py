"""Ajusta FIRMA F03 (Rechazar) para no duplicar el correo al solicitante.

Desde 2026-11-24 la app del gerente puede enviar el correo de rechazo en el momento, desde el buzón
del propio gerente, y marca la columna `Correo_Rechazo_Enviado = Sí` en la misma escritura del
`Patch` que fija `Acción = Rechazar`. Cuando eso pasó, F03 NO debe volver a enviarlo.

Este script envuelve la acción `Correo_solicitante` del F03 en una condición
`Avisar_solicitante` que solo envía si `not(coalesce(body/Correo_Rechazo_Enviado, false))`, y
reengancha `Correo_gerente` a esa condición. Es idempotente: si la condición ya existe, no hace nada.

Uso:
    python flujos/ajustar_f03.py          # reescribe flujos/FIRMA_F03_Rechazar.json
    python flujos/ajustar_f03.py --subir  # además lo sube y activa (via subir_flujo.py)
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ARCHIVO = AQUI / "FIRMA_F03_Rechazar.json"
COND = "Avisar_solicitante"
EXPR = {
    "not": {
        "equals": [
            "@equals(coalesce(triggerOutputs()?['body/Correo_Rechazo_Enviado'],false),true)",
            True,
        ]
    }
}


def ajustar(defi: dict) -> bool:
    """Devuelve True si cambió algo."""
    then = defi["properties"]["definition"]["actions"]["Try"]["actions"]["Validar_rechazo"]["actions"]
    if COND in then:
        return False  # ya ajustado
    if "Correo_solicitante" not in then:
        raise SystemExit("No encuentro 'Correo_solicitante' en Validar_rechazo; ¿cambió el F03?")

    correo = then.pop("Correo_solicitante")
    runafter_previo = correo.get("runAfter", {})
    correo["runAfter"] = {}  # dentro de la condición no depende de nada

    then[COND] = {
        "type": "If",
        "expression": EXPR,
        "runAfter": runafter_previo,
        "actions": {"Correo_solicitante": correo},
    }
    # Correo_gerente dependía de Correo_solicitante; ahora depende de la condición (que siempre acaba).
    if "Correo_gerente" in then:
        ra = then["Correo_gerente"].get("runAfter", {})
        if "Correo_solicitante" in ra:
            estados = ra.pop("Correo_solicitante")
            ra[COND] = estados
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--subir", action="store_true", help="tras reescribir, sube y activa el flujo")
    args = ap.parse_args()

    defi = json.loads(ARCHIVO.read_text(encoding="utf-8"))
    cambio = ajustar(defi)
    if cambio:
        ARCHIVO.write_text(json.dumps(defi, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"OK: {ARCHIVO.name} ajustado (condición '{COND}' añadida).")
    else:
        print(f"Sin cambios: '{COND}' ya existe en {ARCHIVO.name}.")

    if args.subir:
        cmd = [sys.executable, str(AQUI / "subir_flujo.py"), "--flujo", str(ARCHIVO), "--si", "--activar"]
        print("Ejecutando:", " ".join(cmd))
        subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
