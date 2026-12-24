"""F04 Cancelar: registrar el MOTIVO de la cancelación (2026-12-24).

Hasta ahora F04 anotaba solo «Cancelado desde <estado>». A partir de la app nueva, cancelar exige un motivo
(mínimo 10 caracteres) que viaja en la columna `Motivo_Cancelacion` de `FIRMA_Solicitudes`; este ajuste lo
lleva a los dos sitios donde queda constancia:

  1. `Bitacora_cancelado` → `item/Detalle`, para que la auditoría diga POR QUÉ se anuló.
  2. `Correo_gerente` → una fila más en la tabla del correo, junto a «Cancelada por».

No se toca nada más: ni la autorización (`Es_autorizado`), ni los destinatarios, ni el disparador.

F04 no tiene generador (es línea base exportada el 2026-11-23 y ajustada por script, como F03/F05), así que
se edita el JSON con reemplazos literales de conteo exacto, idempotentes y con ensayo en seco, según la
regla de `api-ini-firma/CLAUDE.md`.

Uso:
    python flujos/ajustar_f04.py --ensayo      # no escribe; solo dice si las anclas casan
    python flujos/ajustar_f04.py
    python flujos/validar_parametros.py flujos/FIRMA_F04_Cancelar.json      # cero hallazgos
    python flujos/subir_flujo.py --flujo flujos/FIRMA_F04_Cancelar.json --si --activar
"""
import io
import sys
from pathlib import Path

RUTA = Path(__file__).resolve().parent / "FIRMA_F04_Cancelar.json"

# El motivo, recortado: la bitácora es de una línea y el correo tampoco necesita más.
MOTIVO = "coalesce(triggerOutputs()?['body/Motivo_Cancelacion'], '(sin motivo)')"

# --- 1. bitácora -------------------------------------------------------------------------------------
BIT_VIEJO = ('"item/Detalle": "@concat(\'Cancelado desde \', '
             'triggerOutputs()?[\'body/Estado/Value\'])"')
BIT_NUEVO = ('"item/Detalle": "@concat(\'Cancelado desde \', '
             'triggerOutputs()?[\'body/Estado/Value\'], \' \\u00b7 motivo: \', %s)"' % MOTIVO)

# --- 2. correo al gerente ----------------------------------------------------------------------------
# Se añade una fila a la tabla HTML justo después de «Cancelada por»; el ancla es el cierre de esa fila.
FILA_VIEJA = ("<td style=\\\"padding:6px 8px;background:#f3f6f9;width:170px;font-weight:600\\\">Cancelada por</td>"
              "<td style=\\\"padding:6px 8px\\\">@{triggerOutputs()?['body/Editor/DisplayName']}</td></tr>")
FILA_NUEVA = (FILA_VIEJA +
              "<tr><td style=\\\"padding:6px 8px;background:#f3f6f9;width:170px;font-weight:600\\\">Motivo</td>"
              "<td style=\\\"padding:6px 8px\\\">@{%s}</td></tr>" % MOTIVO)


def rep(s, a, b, n=1):
    assert s.count(a) == n, ("ancla no encontrada o repetida", a[:80], s.count(a))
    return s.replace(a, b)


def main(argv):
    ensayo = "--ensayo" in argv
    s = io.open(RUTA, encoding="utf-8").read()
    if "Motivo_Cancelacion" in s:
        print("ya aplicado")
        return 0
    s = rep(s, BIT_VIEJO, BIT_NUEVO)
    s = rep(s, FILA_VIEJA, FILA_NUEVA)
    if ensayo:
        print("anclas OK (no se ha escrito nada)")
        return 0
    io.open(RUTA, "w", encoding="utf-8", newline="\n").write(s)
    print("FIRMA_F04_Cancelar.json: motivo de cancelación en la bitácora y en el correo")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
