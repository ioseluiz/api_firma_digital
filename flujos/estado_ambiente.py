"""Comprueba de un vistazo que un ambiente quedó entero: los flujos encendidos y con la definición
esperada, y la app publicada. Solo lee; no cambia nada.

Nació de dos incidentes que costaron caro:

  - 2026-12-14: un `pac solution import` del paquete de la app repuso los seis flujos de producción con
    una definición vieja. Nadie lo notó hasta que la fecha dejó de estamparse.
  - 2026-12-17: tras `subir_flujo.py --activar`, Dataverse decía `statecode=1` pero el portal mostraba F02
    **Off**; el gerente aprobó dos solicitudes y no corrió nada.

Por eso: `statecode` es necesario pero **no suficiente**. Este script comprueba el estado Y busca un
marcador dentro del `clientdata` vivo de cada flujo, y además avisa de cuándo fue la última ejecución —
si un flujo encendido lleva mucho sin ejecutarse puede estar en el estado desincronizado del 17-dic.
La confirmación final sigue siendo abrir el flujo en make.powerautomate.com y ver «Status: On».

Uso:
    python flujos/estado_ambiente.py                 # IN_DevTest (DATAVERSE_URL sin definir)
    python flujos/estado_ambiente.py --prod
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataverse import Dataverse  # noqa: E402

PROD = "https://org5f846991.crm.dynamics.com"

# Flujo -> (marcador que debe estar en el clientdata, desde qué cambio). None = sin marcador que exigir.
ESPERADO = {
    "FIRMA F01": None,
    "FIRMA F02": ("Textos_JSON", "nombre y marcas, 2026-12-23"),
    "FIRMA F03": None,
    "FIRMA F04": ("Motivo_Cancelacion", "anulación con motivo, 2026-12-24"),
    "FIRMA F05": None,
    "FIRMA F07": None,
    "FIRMA F08": None,
}


def main(argv):
    prod = "--prod" in argv
    dv = Dataverse(PROD) if prod else Dataverse()
    print("=== %s" % ("IN_Prod" if prod else "IN_DevTest"))
    flujos = dv.get("workflows?$select=workflowid,name,statecode,statuscode,modifiedon,clientdata"
                    "&$filter=startswith(name,'FIRMA%20F')")["value"]
    problemas = []
    vistos = set()
    for w in sorted(flujos, key=lambda x: x["name"]):
        pref = w["name"][:9]
        encendido = w["statecode"] == 1
        # En DevTest conviven las copias apagadas de cpitti: solo se exige una encendida por flujo.
        if not encendido and pref in {f["name"][:9] for f in flujos if f["statecode"] == 1}:
            continue
        vistos.add(pref)
        cd = w.get("clientdata") or ""
        marca = ESPERADO.get(pref)
        falta = marca and marca[0] not in cd
        runs = dv.get("flowruns?$select=starttime,status&$filter=_workflow_value%20eq%20" +
                      w["workflowid"] + "&$orderby=starttime%20desc&$top=1")["value"]
        ult = runs[0]["starttime"][:16].replace("T", " ") + " " + runs[0]["status"] if runs else "sin ejecuciones"
        print("  %-32s %-3s  %s  ult.ejec %s%s" % (
            w["name"][:32], "ON" if encendido else "OFF", w["modifiedon"][:10], ult,
            "" if not marca else ("  | %s: %s" % (marca[0], "ok" if not falta else "FALTA"))))
        if not encendido:
            problemas.append("%s esta APAGADO" % w["name"])
        if falta:
            problemas.append("%s no tiene la definicion de %s" % (w["name"], marca[1]))
    for pref in ESPERADO:
        if pref not in vistos:
            problemas.append("%s no existe en este ambiente" % pref)

    for a in dv.get("canvasapps?$select=displayname,appversion,lastpublishtime,status")["value"]:
        if (a.get("displayname") or "") == "INI Firma":
            print("  APP INI Firma  v%s  publicada %s  %s" % (
                a.get("appversion"), (a.get("lastpublishtime") or "")[:19], a.get("status")))

    print()
    if problemas:
        print("PROBLEMAS (%d):" % len(problemas))
        for p in problemas:
            print("  - " + p)
        return 1
    print("Todos los flujos encendidos y con la definicion esperada.")
    print("Recordatorio: confirmar «Status: On» en make.powerautomate.com; Dataverse no basta (17-dic).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
