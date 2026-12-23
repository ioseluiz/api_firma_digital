"""Pruebas de las funciones HTTP llamándolas directamente con azure.functions.HttpRequest."""

import base64
import json

import azure.functions as func
import pymupdf


def peticion(cuerpo, ruta="v1/firmar", metodo="POST", headers=None) -> func.HttpRequest:
    datos = json.dumps(cuerpo).encode("utf-8") if not isinstance(cuerpo, (bytes, bytearray)) else cuerpo
    return func.HttpRequest(
        method=metodo, url=f"http://localhost/api/{ruta}", body=datos,
        headers=headers or {"Content-Type": "application/json"},
    )


def cuerpo_valido(pdf: bytes, **extra) -> dict:
    c = {
        "solicitud_id": 123,
        "codigo": "FIRMA-2026-000123",
        "pdf_base64": base64.b64encode(pdf).decode("ascii"),
        "firmante": {"nombre": "Ing. Juan Pérez", "cargo": "Gerente", "email": "jperez@pancanal.com", "imagen_id": "gerente.png"},
        "fecha_firma": "2026-11-18T14:05:12",
        "posicion": {"pagina": 0, "x_mm": 120, "y_mm": 40, "ancho_mm": 50, "ancla_texto": ""},
        "sello": {"texto": True, "codigo_verificacion": True},
    }
    c.update(extra)
    return c


def test_salud_ok(app_local):
    resp = app_local.salud.build().get_user_function()(peticion(b"", "v1/salud", "GET"))
    assert resp.status_code == 200
    datos = json.loads(resp.get_body())
    assert datos["ok"] is True and datos["origen_imagenes"] == "local" and datos["imagen_por_defecto_ok"] is True


def test_salud_sin_imagen_por_defecto_responde_503(app_local, monkeypatch):
    monkeypatch.setenv("FIRMAS_IMAGEN_POR_DEFECTO", "no-existe.png")
    resp = app_local.salud.build().get_user_function()(peticion(b"", "v1/salud", "GET"))
    assert resp.status_code == 503


def test_firmar_ok(app_local, pdf_con_ancla):
    req = peticion(cuerpo_valido(pdf_con_ancla, posicion={"pagina": 0, "ancla_texto": "Firma del Gerente:"}),
                   headers={"Content-Type": "application/json", "X-Correlation-Id": "corr-1"})
    resp = app_local.firmar.build().get_user_function()(req)
    assert resp.status_code == 200, resp.get_body()
    assert resp.headers["X-Correlation-Id"] == "corr-1"
    datos = json.loads(resp.get_body())
    assert datos["ok"] is True
    assert datos["codigo"] == "FIRMA-2026-000123"
    assert datos["paginas"] == 3 and datos["pagina_firmada"] == 3 and datos["ancla_encontrada"] is True
    assert set(datos["firma_mm"]) == {"x", "y", "ancho", "alto"} and 0 < datos["firma_mm"]["x"] < 210 and datos["firma_mm"]["ancho"] > 0
    assert len(datos["sha256"]) == 64 and len(datos["codigo_verificacion"]) == 12
    pdf = base64.b64decode(datos["pdf_firmado_base64"])
    doc = pymupdf.open(stream=pdf, filetype="pdf")
    assert len(doc[2].get_images()) == 1
    assert "Ing. Juan Pérez" in doc[2].get_text()


def test_firmar_peticion_minima_solo_imagen(app_local, pdf_1_pagina):
    """Sin nombre, sin cargo, sin sello: lo mínimo que el flujo necesita mandar."""
    minima = {
        "solicitud_id": 1, "codigo": "FIRMA-2026-000001",
        "pdf_base64": base64.b64encode(pdf_1_pagina).decode("ascii"),
        "firmante": {"imagen_id": "gerente.png"},
        "fecha_firma": "2026-11-18T14:05:12",
    }
    texto_antes = pymupdf.open(stream=pdf_1_pagina, filetype="pdf")[0].get_text()
    resp = app_local.firmar.build().get_user_function()(peticion(minima))
    assert resp.status_code == 200, resp.get_body()
    datos = json.loads(resp.get_body())
    page = pymupdf.open(stream=base64.b64decode(datos["pdf_firmado_base64"]), filetype="pdf")[0]
    assert len(page.get_images()) == 1
    assert page.get_text() == texto_antes
    assert datos["firmante"] == ""


def test_firmar_devuelve_pdf_binario_si_se_pide_por_accept(app_local, pdf_con_ancla):
    req = peticion(cuerpo_valido(pdf_con_ancla, posicion={"ancla_texto": "Firma del Gerente:"}),
                   headers={"Content-Type": "application/json", "Accept": "application/pdf"})
    resp = app_local.firmar.build().get_user_function()(req)
    assert resp.status_code == 200
    assert resp.mimetype == "application/pdf"
    cuerpo = resp.get_body()
    assert cuerpo.startswith(b"%PDF")
    assert resp.headers["X-Sha256"] == __import__("hashlib").sha256(cuerpo).hexdigest()
    assert resp.headers["X-Pagina-Firmada"] == "3" and resp.headers["X-Ancla-Encontrada"] == "true"
    assert 'FIRMA-2026-000123_firmado.pdf' in resp.headers["Content-Disposition"]
    assert len(pymupdf.open(stream=cuerpo, filetype="pdf")[2].get_images()) == 1


def test_errores_siguen_siendo_json_aunque_se_pida_pdf(app_local, pdf_1_pagina):
    c = cuerpo_valido(pdf_1_pagina)
    c["firmante"]["imagen_id"] = "nadie.png"
    req = peticion(c, headers={"Content-Type": "application/json", "Accept": "application/pdf"})
    resp = app_local.firmar.build().get_user_function()(req)
    assert resp.status_code == 404
    assert json.loads(resp.get_body())["error"] == "imagen_no_encontrada"


def test_firmar_acepta_objeto_de_contenido_de_power_automate(app_local, pdf_1_pagina):
    """`{"$content-type": ..., "$content": ...}` es lo que produce interpolar contentBytes en un flujo."""
    c = cuerpo_valido(pdf_1_pagina)
    c["pdf_base64"] = {"$content-type": "application/pdf", "$content": base64.b64encode(pdf_1_pagina).decode("ascii")}
    resp = app_local.firmar.build().get_user_function()(peticion(c))
    assert resp.status_code == 200, resp.get_body()


def test_firmar_acepta_data_uri_y_saltos_de_linea(app_local, pdf_1_pagina):
    b64 = base64.b64encode(pdf_1_pagina).decode("ascii")
    con_saltos = "\n".join(b64[i:i + 76] for i in range(0, len(b64), 76))
    for valor in (f"data:application/pdf;base64,{b64}", con_saltos, f"  {b64}  "):
        resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_1_pagina, pdf_base64=valor)))
        assert resp.status_code == 200, resp.get_body()


def test_firmar_acepta_base64_doble(app_local, pdf_1_pagina):
    """`base64(triggerBody()?['file']?['contentBytes'])` en el desencadenador manual codifica dos veces."""
    b64 = base64.b64encode(pdf_1_pagina).decode("ascii")
    doble = base64.b64encode(b64.encode("ascii")).decode("ascii")
    con_saltos = base64.b64encode("\r\n".join(b64[i:i + 76] for i in range(0, len(b64), 76)).encode("ascii")).decode("ascii")
    for valor in (doble, con_saltos):
        resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_1_pagina, pdf_base64=valor)))
        assert resp.status_code == 200, resp.get_body()
        datos = json.loads(resp.get_body())
        assert base64.b64decode(datos["pdf_firmado_base64"]).startswith(b"%PDF")


def test_firmar_acepta_base64_del_objeto_binario(app_local, pdf_1_pagina):
    """`base64(contentBytes)` sobre el objeto binario puede codificar su JSON `{"$content-type", "$content"}`."""
    b64 = base64.b64encode(pdf_1_pagina).decode("ascii")
    objeto = json.dumps({"$content-type": "application/octet-stream", "$content": b64})
    valor = base64.b64encode(objeto.encode("utf-8")).decode("ascii")
    resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_1_pagina, pdf_base64=valor)))
    assert resp.status_code == 200, resp.get_body()
    assert base64.b64decode(json.loads(resp.get_body())["pdf_firmado_base64"]).startswith(b"%PDF")


def test_firmar_base64_de_objeto_sin_content_es_pdf_invalido(app_local, pdf_1_pagina):
    valor = base64.b64encode(b'{"nombre": "x.pdf"}').decode("ascii")
    resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_1_pagina, pdf_base64=valor)))
    assert resp.status_code == 400
    assert json.loads(resp.get_body())["error"] == "pdf_invalido"


def test_firmar_base64_doble_con_interior_roto_es_pdf_invalido(app_local, pdf_1_pagina):
    interior = "JVBERi0xLjcN%%%roto%%%"
    valor = base64.b64encode(interior.encode("ascii")).decode("ascii")
    resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_1_pagina, pdf_base64=valor)))
    assert resp.status_code == 400
    assert json.loads(resp.get_body())["error"] == "pdf_invalido"


def test_firmar_pdf_decodificado_explica_el_error(app_local, pdf_1_pagina):
    """Interpolar `contentBytes` en una cadena de Power Automate manda el PDF decodificado (empieza por %PDF)."""
    crudo = pdf_1_pagina.decode("utf-8", errors="replace")
    resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_1_pagina, pdf_base64=crudo)))
    assert resp.status_code == 400
    datos = json.loads(resp.get_body())
    assert datos["error"] == "peticion_invalida"
    assert "base64(" in datos["mensaje"]


def test_firmar_objeto_sin_content_es_peticion_invalida(app_local, pdf_1_pagina):
    resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_1_pagina, pdf_base64={"nombre": "x.pdf"})))
    assert resp.status_code == 400
    assert json.loads(resp.get_body())["error"] == "peticion_invalida"


def test_firmar_cuerpo_no_json(app_local):
    req = peticion(b"esto no es json")
    resp = app_local.firmar.build().get_user_function()(req)
    assert resp.status_code == 400
    assert json.loads(resp.get_body())["error"] == "peticion_invalida"


def test_firmar_campos_faltantes(app_local):
    resp = app_local.firmar.build().get_user_function()(peticion({"codigo": "X"}))
    assert resp.status_code == 400
    datos = json.loads(resp.get_body())
    assert datos["error"] == "peticion_invalida"
    assert "pdf_base64" in datos["mensaje"] and "firmante" in datos["mensaje"]


def test_firmar_fecha_invalida(app_local, pdf_1_pagina):
    resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_1_pagina, fecha_firma="ayer")))
    assert resp.status_code == 400
    assert "fecha_firma" in json.loads(resp.get_body())["mensaje"]


def test_firmar_base64_invalido(app_local, pdf_1_pagina):
    resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_1_pagina, pdf_base64="%%%no-base64%%%")))
    assert resp.status_code == 400
    assert json.loads(resp.get_body())["error"] == "pdf_invalido"


def test_firmar_pdf_cifrado(app_local, pdf_cifrado):
    resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_cifrado)))
    assert resp.status_code == 400
    assert json.loads(resp.get_body())["error"] == "pdf_invalido"


def test_firmar_con_texto_posicionado_devuelve_textos_mm(app_local, pdf_con_ancla):
    req = peticion(cuerpo_valido(pdf_con_ancla, textos=[{"texto": "01/12/2026", "pagina": 2, "x_pct": 40, "y_pct": 90, "lienzo": "880x600"}]),
                   headers={"Content-Type": "application/json"})
    resp = app_local.firmar.build().get_user_function()(req)
    assert resp.status_code == 200, resp.get_body()
    datos = json.loads(resp.get_body())
    assert datos["textos_mm"] and datos["textos_mm"][0]["pagina"] == 2
    pdf = base64.b64decode(datos["pdf_firmado_base64"])
    import pymupdf
    doc = pymupdf.open(stream=pdf, filetype="pdf")
    assert "01/12/2026" in doc[1].get_text() and "01/12/2026" not in doc[0].get_text()


def test_firmar_sin_textos_responde_lista_vacia(app_local, pdf_1_pagina):
    resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_1_pagina), headers={"Content-Type": "application/json"}))
    assert resp.status_code == 200 and json.loads(resp.get_body())["textos_mm"] == []


def test_firmar_texto_invalido_responde_400(app_local, pdf_1_pagina):
    resp = app_local.firmar.build().get_user_function()(
        peticion(cuerpo_valido(pdf_1_pagina, textos=[{"texto": "x", "x_pct": 10, "y_pct": 10, "tamano_pt": 50}]), headers={"Content-Type": "application/json"}))
    assert resp.status_code == 400


def test_firmar_pagina_fuera_de_rango(app_local, pdf_1_pagina):
    resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_1_pagina, posicion={"pagina": 9})))
    assert resp.status_code == 400
    assert json.loads(resp.get_body())["error"] == "pagina_fuera_de_rango"


def test_firmar_imagen_no_encontrada(app_local, pdf_1_pagina):
    c = cuerpo_valido(pdf_1_pagina)
    c["firmante"]["imagen_id"] = "suplente.png"
    resp = app_local.firmar.build().get_user_function()(peticion(c))
    assert resp.status_code == 404
    assert json.loads(resp.get_body())["error"] == "imagen_no_encontrada"


def test_firmar_imagen_id_con_ruta_se_rechaza(app_local, pdf_1_pagina):
    c = cuerpo_valido(pdf_1_pagina)
    c["firmante"]["imagen_id"] = "../gerente.png"
    resp = app_local.firmar.build().get_user_function()(peticion(c))
    assert resp.status_code == 400  # lo para el modelo (patrón), antes de tocar disco


def test_firmar_ancla_ausente_modo_error(app_local, pdf_1_pagina):
    c = cuerpo_valido(pdf_1_pagina, posicion={"ancla_texto": "No existe", "si_no_hay_ancla": "error"})
    resp = app_local.firmar.build().get_user_function()(peticion(c))
    assert resp.status_code == 422
    assert json.loads(resp.get_body())["error"] == "ancla_no_encontrada"


def test_firmar_pdf_demasiado_grande(app_local, pdf_1_pagina, monkeypatch):
    monkeypatch.setenv("FIRMA_MAX_PDF_MB", "0")
    resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_1_pagina)))
    assert resp.status_code == 413
    assert json.loads(resp.get_body())["error"] == "pdf_demasiado_grande"


def test_texto_del_sello_configurable(app_local, pdf_1_pagina, monkeypatch):
    monkeypatch.setenv("FIRMA_TEXTO_SELLO", "Aprobado por {nombre} el {fecha} [{codigo}/{verif}]")
    resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_1_pagina)))
    datos = json.loads(resp.get_body())
    doc = pymupdf.open(stream=base64.b64decode(datos["pdf_firmado_base64"]), filetype="pdf")
    assert "Aprobado por Ing. Juan Pérez el 18/11/2026 14:05" in doc[0].get_text()


def test_firmar_con_imagen_base64_manda_sobre_imagen_id(app_local, pdf_1_pagina, imagen_firma):
    c = cuerpo_valido(pdf_1_pagina)
    c["firmante"] = {"imagen_id": "nadie.png", "imagen_base64": base64.b64encode(imagen_firma).decode("ascii")}
    resp = app_local.firmar.build().get_user_function()(peticion(c))
    assert resp.status_code == 200, resp.get_body()


def test_firmar_imagen_base64_que_no_es_imagen(app_local, pdf_1_pagina):
    c = cuerpo_valido(pdf_1_pagina)
    c["firmante"] = {"imagen_base64": base64.b64encode(b"hola").decode("ascii")}
    resp = app_local.firmar.build().get_user_function()(peticion(c))
    assert resp.status_code == 400 and b"PNG o JPEG" in resp.get_body()


def test_firmar_sin_ninguna_imagen(app_local, pdf_1_pagina):
    c = cuerpo_valido(pdf_1_pagina)
    c["firmante"] = {"nombre": "x"}
    resp = app_local.firmar.build().get_user_function()(peticion(c))
    assert resp.status_code == 400


def test_firmar_con_firmas_devuelve_firmas_mm(app_local, pdf_con_ancla):
    firmas = [{"pagina": 1, "x_pct": 50, "y_pct": 90, "lienzo": "880x600"}, {"pagina": 3, "x_pct": 50, "y_pct": 90, "ancho_mm": 30}]
    req = peticion(cuerpo_valido(pdf_con_ancla, firmas=firmas, textos=[{"texto": "16/12/2026", "pagina": 1, "x_pct": 50, "y_pct": 95}]),
                   headers={"Content-Type": "application/json"})
    resp = app_local.firmar.build().get_user_function()(req)
    assert resp.status_code == 200, resp.get_body()
    datos = json.loads(resp.get_body())
    assert [m["pagina"] for m in datos["firmas_mm"]] == [1, 3] and datos["pagina_firmada"] == 1
    assert datos["firma_mm"]["ancho"] == 50.0 and datos["firmas_mm"][1]["ancho"] == 30.0
    doc = pymupdf.open(stream=base64.b64decode(datos["pdf_firmado_base64"]), filetype="pdf")
    assert [len(doc[i].get_images()) for i in range(3)] == [1, 0, 1]
    assert "16/12/2026" in doc[0].get_text()


def test_firmar_sin_firmas_responde_lista_vacia(app_local, pdf_1_pagina):
    resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_1_pagina), headers={"Content-Type": "application/json"}))
    assert resp.status_code == 200 and json.loads(resp.get_body())["firmas_mm"] == []


def test_firmar_mas_de_100_firmas_responde_400(app_local, pdf_1_pagina):
    firmas = [{"pagina": 1, "x_pct": 50, "y_pct": 50}] * 101
    resp = app_local.firmar.build().get_user_function()(peticion(cuerpo_valido(pdf_1_pagina, firmas=firmas), headers={"Content-Type": "application/json"}))
    assert resp.status_code == 400


def test_firmar_con_nombre_y_marcas_por_clic(app_local, pdf_con_ancla):
    """0.8.0 de punta a punta por HTTP: nombre en dos páginas y casillas mezclando ✓ y X.

    Cubre el mapeo de `simbolo` en function_app: sin él, las marcas saldrían como texto en Helvetica.
    """
    textos = [
        {"texto": "01/12/2026", "pagina": 1, "x_pct": 70, "y_pct": 90, "tamano_pt": 10, "tipo": "fecha"},
        {"texto": "Ing. Juan Pérez", "pagina": 1, "x_pct": 30, "y_pct": 85, "tamano_pt": 12, "tipo": "nombre"},
        {"texto": "Ing. Juan Pérez", "pagina": 2, "x_pct": 30, "y_pct": 85, "tamano_pt": 12, "tipo": "nombre"},
        {"texto": "✓", "pagina": 2, "x_pct": 20, "y_pct": 40, "tamano_pt": 9, "simbolo": "gancho", "tipo": "marca"},
        {"texto": "X", "pagina": 2, "x_pct": 25, "y_pct": 40, "tamano_pt": 9, "simbolo": "equis", "tipo": "marca"},
        {"texto": "✓", "pagina": 2, "x_pct": 30, "y_pct": 40, "tamano_pt": 40, "simbolo": "gancho", "tipo": "marca"},
    ]
    req = peticion(cuerpo_valido(pdf_con_ancla, textos=textos), headers={"Content-Type": "application/json"})
    resp = app_local.firmar.build().get_user_function()(req)
    assert resp.status_code == 200, resp.get_body()
    datos = json.loads(resp.get_body())
    assert len(datos["textos_mm"]) == 6
    assert [m["pagina"] for m in datos["textos_mm"]] == [1, 1, 2, 2, 2, 2]
    # El tamaño llega: la marca de 40 pt es mucho mayor que las de 9 pt.
    assert datos["textos_mm"][5]["alto"] > 3 * datos["textos_mm"][3]["alto"]
    doc = pymupdf.open(stream=base64.b64decode(datos["pdf_firmado_base64"]), filetype="pdf")
    assert "Ing. Juan Pérez" in doc[1].get_text()
    fuentes = " ".join(str(f) for f in doc[1].get_fonts())
    assert "ZapfDingbats" in fuentes, "las marcas deben dibujarse con el dingbat, no con Helvetica"


def test_firmar_simbolo_desconocido_responde_400(app_local, pdf_1_pagina):
    resp = app_local.firmar.build().get_user_function()(
        peticion(cuerpo_valido(pdf_1_pagina, textos=[{"texto": "x", "x_pct": 10, "y_pct": 10, "simbolo": "cruz"}]),
                 headers={"Content-Type": "application/json"}))
    assert resp.status_code == 400


def test_firmar_con_firmar_false_devuelve_pdf_sin_firma(app_local, pdf_con_ancla):
    c = cuerpo_valido(pdf_con_ancla, firmar=False, textos=[
        {"texto": "Ing. Juan Pérez", "pagina": 1, "x_pct": 30, "y_pct": 85, "tamano_pt": 12, "tipo": "nombre"},
        {"texto": "✓", "pagina": 1, "x_pct": 20, "y_pct": 40, "tamano_pt": 9, "simbolo": "gancho", "tipo": "marca"},
    ])
    resp = app_local.firmar.build().get_user_function()(peticion(c, headers={"Content-Type": "application/json"}))
    assert resp.status_code == 200, resp.get_body()
    datos = json.loads(resp.get_body())
    assert datos["pagina_firmada"] == 0 and datos["firma_mm"] is None and datos["firmas_mm"] == []
    assert len(datos["textos_mm"]) == 2
    doc = pymupdf.open(stream=base64.b64decode(datos["pdf_firmado_base64"]), filetype="pdf")
    assert all(len(doc[i].get_images()) == 0 for i in range(doc.page_count))
    assert "Ing. Juan Pérez" in doc[0].get_text()


def test_firmar_sin_imagen_y_sin_firmar_false_responde_400(app_local, pdf_1_pagina):
    c = cuerpo_valido(pdf_1_pagina)
    c["firmante"] = {"nombre": "Ing. Juan Pérez"}
    resp = app_local.firmar.build().get_user_function()(peticion(c, headers={"Content-Type": "application/json"}))
    assert resp.status_code == 400
