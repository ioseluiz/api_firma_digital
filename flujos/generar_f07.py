"""Genera flujos/FIRMA_F07_Respaldo_correos.json: el respaldo del correo de documento firmado.

Desde 2026-11-24 el correo de «documento firmado» lo envía la app del gerente, desde el buzón del
propio gerente, en cuanto detecta la solicitud en Firmado (columna Correo_Firmado_Pendiente). Si el
gerente cerró la app antes de que saliera, este flujo (recurrencia cada hora) lo respalda: toma las
solicitudes Firmadas con Correo_Firmado_Pendiente = Sí y Fecha_Firma de hace más de 4 h, y envía el
correo al solicitante con los PDF firmados adjuntos (los baja de SharePoint con la conexión del
flujo, que sí puede). Si el total supera 18 MB, envía solo enlaces.

Reclamo primero (evita duplicar con la app o con otra ejecución): marca Correo_Firmado_Pendiente = No
y Correo_Firmado_Enviado_Por = <token de ejecución>, relee la fila y solo envía si el token quedó
puesto (si otro proceso reclamó antes, lo salta).

Convenciones iguales a F01/F02/F05 (comun.py). Conexiones embedded (SharePoint + Office 365).
Primera subida:  python flujos/generar_f07.py && python flujos/subir_flujo.py --crear flujos/FIRMA_F07_Respaldo_correos.json --si --activar
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DESTINO = AQUI / "FIRMA_F07_Respaldo_correos.json"
sys.path.insert(0, str(AQUI))
from comun import (  # noqa: E402
    APP_URL, LISTA_BITACORA, LISTA_DOCUMENTOS, LISTA_ROLES, LISTA_SOLICITUDES, MODO, PIE, SITIO, SOPORTE,
    append_array, compose, condicion, correo, despues, fijar_variable, flujo, foreach, incrementar,
    ok, query, sp, variable_inicial,
)

LIMITE_BYTES = 18 * 1024 * 1024  # 18 MB: por encima, correo solo con enlaces

# Token de reclamo único por solicitud dentro de esta ejecución.
TOKEN_EXPR = "concat('F07-', workflow()?['run']?['name'], '-', items('Cada_solicitud')?['ID'])"
TOKEN = "@{" + TOKEN_EXPR + "}"          # forma interpolada: valor de campo en el PatchItem
SOL_ID = "items('Cada_solicitud')?['ID']"
SOL_TITULO = "@{items('Cada_solicitud')?['Title']}"


def append_string(nombre: str, valor, run_after=None) -> dict:
    return {"type": "AppendToStringVariable", "inputs": {"name": nombre, "value": valor}, "runAfter": run_after or {}}


def recurrencia_horaria() -> dict:
    return {
        "Cada_hora": {
            "type": "Recurrence",
            "recurrence": {"frequency": "Hour", "interval": 1, "timeZone": "SA Pacific Standard Time"},
        }
    }


def destinatario() -> str:
    return ("@{if(equals(" + MODO + ",'SI'), " + SOPORTE +
            ", coalesce(items('Cada_solicitud')?['Solicitante'], " + SOPORTE + "))}")


def copia() -> str:
    return ("@{if(equals(" + MODO + ",'SI'), '', "
            "coalesce(first(body('Filtrar_Secretaria'))?['Email'], ''))}")


def cuerpo_correo(con_adjuntos: bool) -> str:
    aviso = ("Se adjuntan los documentos firmados." if con_adjuntos else
             "Los documentos firmados pesan demasiado para adjuntarlos; use los enlaces de descarga de la tabla.")
    return (
        '<div style="font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#1f2937;max-width:640px">\n'
        '<div style="background:#00539B;color:#fff;padding:14px 18px;font-size:16px;font-weight:600">Documento firmado</div>\n'
        '<div style="padding:16px 18px;border:1px solid #d6dde6;border-top:0">\n'
        '<p style="margin:0 0 12px">La solicitud <b>@{coalesce(items(\'Cada_solicitud\')?[\'Codigo\'],items(\'Cada_solicitud\')?[\'Title\'])}</b> '
        'quedó firmada. ' + aviso + '</p>\n'
        '<table style="border-collapse:collapse;width:100%">\n'
        '<tr><th style="padding:6px 8px;background:#e8eef5;text-align:left">Documento</th>'
        '<th style="padding:6px 8px;background:#e8eef5;text-align:left">Verificación</th>'
        '<th style="padding:6px 8px;background:#e8eef5;text-align:left">Descargar</th></tr>\n'
        "@{variables('FilasCorreo')}\n"
        '</table>\n'
        '<p style="margin:12px 0 0;color:#6b7280;font-size:12px">Enviado en nombre del gerente por el sistema (respaldo automático).</p>\n'
        + PIE + '\n</div></div>'
    )


def fila_documento() -> str:
    """Una fila HTML por documento firmado, acumulada en la variable FilasCorreo."""
    return (
        "@{concat('<tr><td style=\"padding:6px 8px\">', coalesce(items('Cada_firmado')?['Title'],''), "
        "'</td><td style=\"padding:6px 8px\">', coalesce(items('Cada_firmado')?['Codigo_Verificacion'],'—'), "
        "'</td><td style=\"padding:6px 8px\"><a href=\"', coalesce(items('Cada_firmado')?['Url_Visor'],''), "
        "'\">Descargar PDF</a></td></tr>')}"
    )


def construir() -> dict:
    # --- bucle interno: por cada documento firmado, bajarlo y acumular adjunto + fila
    cada_firmado = {
        "Ruta_firmado": compose(
            "@replace(coalesce(items('Cada_firmado')?['Url_Firmado'],''), "
            "parameters('ini_FIRMA_SitioUrl (ini_FIRMA_SitioUrl)'), '')"),
        "Obtener_firmado": sp("GetFileContentByPath", {
            "dataset": SITIO, "path": "@outputs('Ruta_firmado')", "inferContentType": True},
            ok("Ruta_firmado")),
        "Sumar_bytes": incrementar("BytesTotal",
                                   "@int(coalesce(items('Cada_firmado')?['Bytes_Firmado'],0))",  # type: ignore[arg-type]
                                   ok("Obtener_firmado")),
        "Agregar_adjunto": append_array("Adjuntos", {
            "Name": "@{coalesce(items('Cada_firmado')?['Title'],'documento.pdf')}",
            "ContentBytes": "@body('Obtener_firmado')?['$content']"},
            ok("Sumar_bytes")),
        "Agregar_fila": append_string("FilasCorreo", fila_documento(), ok("Agregar_adjunto")),
    }

    # --- envío: con adjuntos (<=18 MB) o solo enlaces (>18 MB)
    enviar = condicion(
        {"greater": ["@variables('BytesTotal')", LIMITE_BYTES]},
        # entonces: pesa demasiado -> solo enlaces
        {"Correo_enlaces": correo(
            destinatario(),
            "@{if(equals(" + MODO + ",'SI'),'[PRUEBA] ','')}Documento firmado: " + SOL_TITULO,
            cuerpo_correo(con_adjuntos=False), cc=copia())},
        # si no: adjuntar los PDF
        {"Correo_adjuntos": correo(
            destinatario(),
            "@{if(equals(" + MODO + ",'SI'),'[PRUEBA] ','')}Documento firmado: " + SOL_TITULO,
            cuerpo_correo(con_adjuntos=True), cc=copia(),
            adjuntos="@variables('Adjuntos')")},
        ok("Cada_firmado"))

    # --- marcar enviado + bitácora (tras el If de envío)
    marcar = sp("PatchItem", {
        "dataset": SITIO, "table": LISTA_SOLICITUDES, "id": "@" + SOL_ID,
        "item/Title": SOL_TITULO,
        "item/Correo_Firmado_Enviado_Por": "@{concat('respaldo automático (F07) — ', coalesce(first(body('Filtrar_Gerente'))?['Email'],''))}",
        "item/Correo_Firmado_Fecha": "@utcNow()"},
        ok("Enviar_correo"))
    bita = sp("PostItem", {
        "dataset": SITIO, "table": LISTA_BITACORA,
        "item/Title": "Correo de firmado (respaldo)", "item/Solicitud_ID_Num": "@" + SOL_ID,
        "item/Codigo": "@{items('Cada_solicitud')?['Codigo']}",
        "item/Evento": "Correo de firmado (respaldo)",
        "item/Actor_Email": "@{coalesce(first(body('Filtrar_Gerente'))?['Email'],'sistema')}",
        "item/Detalle": "@{concat('Respaldo a las 4 h. Documentos adjuntos: ', string(length(variables('Adjuntos'))), ' · bytes: ', string(variables('BytesTotal')))}",
        "item/Fecha": "@utcNow()"},
        ok("Marcar_enviado"))

    # --- rama "gané el reclamo": preparar, bajar firmados, enviar, marcar
    gane_then = {
        "Reiniciar_adjuntos": fijar_variable("Adjuntos", []),
        "Reiniciar_bytes": fijar_variable("BytesTotal", 0, ok("Reiniciar_adjuntos")),
        "Reiniciar_filas": fijar_variable("FilasCorreo", "", ok("Reiniciar_bytes")),
        "Firmados": sp("GetItems", {
            "dataset": SITIO, "table": LISTA_DOCUMENTOS,
            "$filter": "Solicitud_ID_Num eq @{items('Cada_solicitud')?['ID']} and Estado_Doc eq 'Firmado'",
            "$orderby": "Orden asc", "$top": 50},
            ok("Reiniciar_filas")),
        "Cada_firmado": foreach("@body('Firmados')?['value']", cada_firmado, ok("Firmados")),
        "Enviar_correo": enviar,
        "Marcar_enviado": marcar,
        "Bitacora_respaldo": bita,
    }

    # --- por cada solicitud: reclamar, releer, y si gané, enviar
    cada_solicitud = {
        "Reclamar": sp("PatchItem", {
            "dataset": SITIO, "table": LISTA_SOLICITUDES, "id": "@" + SOL_ID,
            "item/Title": SOL_TITULO,
            "item/Correo_Firmado_Pendiente": False,
            "item/Correo_Firmado_Enviado_Por": TOKEN}),
        "Releer": sp("GetItems", {
            "dataset": SITIO, "table": LISTA_SOLICITUDES,
            "$filter": "ID eq @{items('Cada_solicitud')?['ID']}", "$top": 1},
            ok("Reclamar")),
        "Gane_el_reclamo": condicion(
            # GetItems devuelve {value:[...]}: sin ?['value'] «first» recibe un objeto y el flujo falla.
            {"equals": ["@coalesce(first(body('Releer')?['value'])?['Correo_Firmado_Enviado_Por'],'')",
                        "@" + TOKEN_EXPR]},
            gane_then, None, ok("Releer")),
    }

    triggers = recurrencia_horaria()
    actions = {
        "Iniciar_adjuntos": variable_inicial("Adjuntos", "array", []),
        "Iniciar_bytes": variable_inicial("BytesTotal", "integer", 0, ok("Iniciar_adjuntos")),
        "Iniciar_filas": variable_inicial("FilasCorreo", "string", "", ok("Iniciar_bytes")),
        "Leer_roles": sp("GetItems", {"dataset": SITIO, "table": LISTA_ROLES, "$filter": "Activo eq 1",
                                      "$orderby": "Title", "$top": 50}, ok("Iniciar_filas")),
        "Filtrar_Gerente": query("@body('Leer_roles')?['value']", "@equals(item()?['Title'],'Gerente')", ok("Leer_roles")),
        "Filtrar_Secretaria": query("@body('Leer_roles')?['value']", "@equals(item()?['Title'],'Secretaria')", ok("Leer_roles")),
        "Pendientes": sp("GetItems", {
            "dataset": SITIO, "table": LISTA_SOLICITUDES,
            # La fecha va entre comillas simples y sin fracción de segundo: sin comillas SharePoint devuelve
            # BadRequest «Creating query failed» (comprobado 2026-11-25).
            "$filter": "Estado eq 'Firmado' and Correo_Firmado_Pendiente eq 1 and Fecha_Firma lt '@{formatDateTime(addHours(utcNow(),-4),'yyyy-MM-ddTHH:mm:ssZ')}'",
            "$orderby": "Fecha_Firma asc", "$top": 50},
            ok("Filtrar_Gerente", "Filtrar_Secretaria")),
        "Cada_solicitud": foreach("@body('Pendientes')?['value']", cada_solicitud, ok("Pendientes")),
    }
    return flujo("FIRMA F07 · Respaldo de correos", triggers, actions)


if __name__ == "__main__":
    d = construir()
    DESTINO.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"escrito {DESTINO.name}: {len(d['properties']['definition']['actions'])} acciones de primer nivel")
