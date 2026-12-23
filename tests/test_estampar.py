import hashlib

import pymupdf
import pytest

from firma.errores import AnclaNoEncontrada, PaginaFueraDeRango, PdfInvalido
from firma.estampar import PT_POR_MM, ParametrosEstampado, codigo_verificacion, estampar

CODIGO = "FIRMA-2026-000123"


def params(**kw) -> ParametrosEstampado:
    base = dict(codigo=CODIGO, firmante_nombre="Ing. Juan Pérez", firmante_cargo="Gerente de la División de Ingeniería")
    base.update(kw)
    return ParametrosEstampado(**base)


def con_sello(**kw) -> ParametrosEstampado:
    """Las pruebas del sello lo piden explícitamente: por defecto el servicio no escribe texto."""
    return params(sello_texto=True, **kw)


def abrir(b: bytes) -> pymupdf.Document:
    return pymupdf.open(stream=b, filetype="pdf")


def test_firma_en_ultima_pagina_por_defecto(pdf_50_paginas, imagen_firma, fecha):
    r = estampar(pdf_50_paginas, imagen_firma, params(fecha_firma=fecha))
    assert r.paginas == 50
    assert r.pagina_firmada == 50
    assert r.ancla_encontrada is None
    doc = abrir(r.pdf)
    assert doc.page_count == 50
    assert len(doc[49].get_images()) == 1, "la imagen va en la última página"
    assert all(len(doc[i].get_images()) == 0 for i in range(49)), "ninguna otra página se toca"


def test_por_defecto_solo_la_imagen_plana_sin_texto_ni_anotaciones(pdf_1_pagina, imagen_firma, fecha):
    texto_antes = abrir(pdf_1_pagina)[0].get_text()
    r = estampar(pdf_1_pagina, imagen_firma, ParametrosEstampado(codigo=CODIGO, fecha_firma=fecha))
    page = abrir(r.pdf)[0]
    assert page.get_text() == texto_antes, "no se añade ningún texto"
    assert len(page.get_images()) == 1, "la imagen está en el contenido de la página (XObject)"
    assert len(list(page.annots())) == 0, "no es una anotación: no se puede quitar desde un visor"
    assert len(list(page.widgets())) == 0, "tampoco es un campo de formulario"


def test_sello_contiene_nombre_fecha_codigo_y_verificacion(pdf_1_pagina, imagen_firma, fecha):
    r = estampar(pdf_1_pagina, imagen_firma, con_sello(fecha_firma=fecha))
    page = abrir(r.pdf)[0]
    texto = page.get_text()
    assert "Ing. Juan Pérez" in texto
    assert "Gerente de la División de Ingeniería" in texto
    assert "18/11/2026 14:05" in texto
    assert CODIGO in texto
    assert r.codigo_verificacion in texto
    assert len(r.codigo_verificacion) == 12


def test_posicion_fija_en_mm_desde_abajo_izquierda(pdf_1_pagina, imagen_firma, fecha):
    r = estampar(pdf_1_pagina, imagen_firma, params(fecha_firma=fecha, x_mm=30, y_mm=50, ancho_mm=60))
    page = abrir(r.pdf)[0]
    x0, y0, x1, y1 = r.rect_firma
    assert x0 == pytest.approx(30 * PT_POR_MM, abs=0.5)
    assert page.rect.height - y1 == pytest.approx(50 * PT_POR_MM, abs=0.5)
    assert x1 - x0 == pytest.approx(60 * PT_POR_MM, abs=0.5)
    # imagen 3:1 → alto = ancho / 3
    assert y1 - y0 == pytest.approx(20 * PT_POR_MM, abs=0.5)
    rects = page.get_image_rects(page.get_images()[0][0])
    assert rects and rects[0].x0 == pytest.approx(x0, abs=1.0)


def test_pagina_explicita(pdf_50_paginas, imagen_firma, fecha):
    r = estampar(pdf_50_paginas, imagen_firma, params(fecha_firma=fecha, pagina=7))
    assert r.pagina_firmada == 7
    doc = abrir(r.pdf)
    assert len(doc[6].get_images()) == 1
    assert len(doc[49].get_images()) == 0


def test_pagina_fuera_de_rango(pdf_1_pagina, imagen_firma, fecha):
    with pytest.raises(PaginaFueraDeRango):
        estampar(pdf_1_pagina, imagen_firma, params(fecha_firma=fecha, pagina=2))


def test_pdf_cifrado_se_rechaza(pdf_cifrado, imagen_firma, fecha):
    with pytest.raises(PdfInvalido, match="cifrado"):
        estampar(pdf_cifrado, imagen_firma, params(fecha_firma=fecha))


def test_no_pdf_se_rechaza(imagen_firma, fecha):
    with pytest.raises(PdfInvalido):
        estampar(b"hola, no soy un pdf", imagen_firma, params(fecha_firma=fecha))
    with pytest.raises(PdfInvalido):
        estampar(b"%PDF-1.7 pero truncado y roto", imagen_firma, params(fecha_firma=fecha))


def test_ancla_centra_la_firma_sobre_el_texto(pdf_con_ancla, imagen_firma, fecha):
    r = estampar(pdf_con_ancla, imagen_firma, params(fecha_firma=fecha, ancla_texto="Firma del Gerente:"))
    assert r.ancla_encontrada is True
    assert r.pagina_firmada == 3
    page = abrir(r.pdf)[2]
    ancla = page.search_for("Firma del Gerente:")[0]
    x0, y0, x1, y1 = r.rect_firma
    assert (x0 + x1) / 2 == pytest.approx((ancla.x0 + ancla.x1) / 2, abs=0.5), "centrada sobre el ancla"
    assert y1 == pytest.approx(ancla.y0 + 2, abs=0.5), "apoyada sobre el ancla"


def test_ancla_alineada_a_la_izquierda(pdf_con_ancla, imagen_firma, fecha):
    r = estampar(pdf_con_ancla, imagen_firma,
                 params(fecha_firma=fecha, ancla_texto="Firma del Gerente:", ancla_alineacion="izquierda"))
    ancla = abrir(r.pdf)[2].search_for("Firma del Gerente:")[0]
    assert r.rect_firma[0] == pytest.approx(ancla.x0, abs=0.5)


def test_con_ancla_el_sello_no_pisa_el_texto_del_ancla(pdf_con_ancla, imagen_firma, fecha):
    r = estampar(pdf_con_ancla, imagen_firma, con_sello(fecha_firma=fecha, ancla_texto="Firma del Gerente:"))
    page = abrir(r.pdf)[2]
    ancla = page.search_for("Firma del Gerente:")[0]
    sello = page.search_for(CODIGO)[0]
    assert sello.y0 >= ancla.y1 - 0.5, "el sello empieza debajo del texto del ancla"


def _memo_con_bloque_de_firma() -> bytes:
    """Página con el bloque típico: línea, nombre en negrita y cargo debajo."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Memorando de prueba.", fontsize=11, fontname="helv")
    page.insert_text((72, 680), "Atentamente,", fontsize=10, fontname="helv")
    page.insert_text((72, 740), "______________________________", fontsize=10, fontname="helv")
    page.insert_text((72, 755), "Ing. Juan Pérez", fontsize=10, fontname="hebo")
    page.insert_text((72, 768), "Gerente, División de Ingeniería", fontsize=9, fontname="helv")
    return doc.tobytes()


def test_el_sello_no_pisa_el_cargo_debajo_del_nombre(imagen_firma, fecha):
    pdf = _memo_con_bloque_de_firma()
    palabras_antes = [pymupdf.Rect(w[:4]) for w in abrir(pdf)[0].get_text("words")]
    r = estampar(pdf, imagen_firma, con_sello(fecha_firma=fecha, ancla_texto="Ing. Juan Pérez", ancho_mm=45))
    page = abrir(r.pdf)[0]
    sello = page.search_for(CODIGO)[0]
    cargo = page.search_for("Gerente, División de Ingeniería")[0]
    assert sello.y0 >= cargo.y1 - 0.5, "el sello va debajo del cargo, no encima"
    # Y en general: ninguna palabra que ya existía se solapa con la línea del sello.
    assert not [w for w in palabras_antes if w.intersects(sello)]


def test_sello_encima_si_no_hay_sitio_abajo(imagen_firma, fecha):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Documento.", fontsize=11, fontname="helv")
    r = estampar(doc.tobytes(), imagen_firma, con_sello(fecha_firma=fecha, x_mm=30, y_mm=4, ancho_mm=50))
    page = abrir(r.pdf)[0]
    sello = page.search_for(CODIGO)[0]
    assert sello.y1 <= r.rect_firma[1] + 0.5, "sin espacio abajo, el sello va encima de la firma"


def test_sello_sin_nombre_ni_cargo(pdf_1_pagina, imagen_firma, fecha):
    r = estampar(pdf_1_pagina, imagen_firma, ParametrosEstampado(codigo=CODIGO, fecha_firma=fecha, sello_texto=True))
    texto = abrir(r.pdf)[0].get_text()
    assert "Firmado electrónicamente · 18/11/2026 14:05" in texto
    assert " por " not in texto


def test_ancla_ausente_usa_posicion_fija_por_defecto(pdf_1_pagina, imagen_firma, fecha):
    r = estampar(pdf_1_pagina, imagen_firma, params(fecha_firma=fecha, ancla_texto="No existe", x_mm=100, y_mm=30))
    assert r.ancla_encontrada is False
    assert r.rect_firma[0] == pytest.approx(100 * PT_POR_MM, abs=0.5)


def test_ancla_ausente_con_modo_error(pdf_1_pagina, imagen_firma, fecha):
    with pytest.raises(AnclaNoEncontrada):
        estampar(pdf_1_pagina, imagen_firma, params(fecha_firma=fecha, ancla_texto="No existe", si_no_hay_ancla="error"))


def test_apaisado_queda_dentro_de_la_pagina(pdf_apaisado, imagen_firma, fecha):
    r = estampar(pdf_apaisado, imagen_firma, params(fecha_firma=fecha, x_mm=280, y_mm=0, ancho_mm=80))
    page = abrir(r.pdf)[1]
    assert page.rect.width > page.rect.height
    x0, y0, x1, y1 = r.rect_firma
    assert x1 <= page.rect.x1 and y1 <= page.rect.y1 and x0 >= 0 and y0 >= 0, "se desplaza para no salirse"


def test_hash_del_archivo_final_y_codigo_de_verificacion(pdf_1_pagina, imagen_firma, fecha):
    r = estampar(pdf_1_pagina, imagen_firma, params(fecha_firma=fecha))
    assert r.sha256 == hashlib.sha256(r.pdf).hexdigest()
    assert r.codigo_verificacion == codigo_verificacion(pdf_1_pagina, CODIGO, fecha)
    # Determinista respecto al original; cambia si cambia el código o la fecha.
    assert codigo_verificacion(pdf_1_pagina, "OTRO", fecha) != r.codigo_verificacion


def test_sin_sello_aunque_haya_nombre(pdf_1_pagina, imagen_firma, fecha):
    r = estampar(pdf_1_pagina, imagen_firma, params(fecha_firma=fecha))
    page = abrir(r.pdf)[0]
    assert CODIGO not in page.get_text() and "Juan" not in page.get_text()
    assert len(page.get_images()) == 1


def test_sello_sin_codigo_de_verificacion(pdf_1_pagina, imagen_firma, fecha):
    r = estampar(pdf_1_pagina, imagen_firma, con_sello(fecha_firma=fecha, sello_codigo=False))
    texto = abrir(r.pdf)[0].get_text()
    assert "Verif." not in texto
    assert CODIGO in texto


def test_metadatos_llevan_el_codigo(pdf_1_pagina, imagen_firma, fecha):
    r = estampar(pdf_1_pagina, imagen_firma, params(fecha_firma=fecha))
    assert CODIGO in abrir(r.pdf).metadata["keywords"]


def test_imagen_invalida(pdf_1_pagina, fecha):
    with pytest.raises(PdfInvalido, match="imagen"):
        estampar(pdf_1_pagina, b"no soy una imagen", params(fecha_firma=fecha))


def test_posicion_por_porcentaje_centra_la_firma_y_manda_sobre_el_ancla(pdf_con_ancla, imagen_firma, fecha):
    import pymupdf

    from firma.estampar import PT_POR_MM, ParametrosEstampado, estampar

    p = ParametrosEstampado(codigo="X-1", fecha_firma=fecha, pagina=0, ancho_mm=50, x_pct=50, y_pct=25,
                            ancla_texto="Firma del Gerente:")
    r = estampar(pdf_con_ancla, imagen_firma, p)
    assert r.ancla_encontrada is None  # el clic manda; el ancla ni se busca
    x0, y0, x1, y1 = r.rect_firma
    page = pymupdf.open(stream=r.pdf, filetype="pdf")[r.pagina_firmada - 1]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    assert abs(cx - page.rect.width * 0.50) < 1 and abs(cy - page.rect.height * 0.25) < 1
    assert abs((x1 - x0) - 50 * PT_POR_MM) < 0.5


def test_posicion_por_porcentaje_en_el_borde_se_queda_dentro(pdf_1_pagina, imagen_firma, fecha):
    import pymupdf

    from firma.estampar import ParametrosEstampado, estampar

    r = estampar(pdf_1_pagina, imagen_firma, ParametrosEstampado(codigo="X-1", fecha_firma=fecha, x_pct=100, y_pct=100))
    page = pymupdf.open(stream=r.pdf, filetype="pdf")[0]
    x0, y0, x1, y1 = r.rect_firma
    assert x1 <= page.rect.width and y1 <= page.rect.height and x0 >= 0 and y0 >= 0


def test_texto_posicionado_se_centra_en_el_punto_de_su_pagina(pdf_con_ancla, imagen_firma, fecha):
    from firma.estampar import TextoParams

    t = TextoParams(texto="01/12/2026", pagina=2, x_pct=30, y_pct=80, tamano_pt=10)
    r = estampar(pdf_con_ancla, imagen_firma, params(fecha_firma=fecha, textos=(t,)))
    doc = abrir(r.pdf)
    assert r.pagina_firmada == 3                      # la firma sigue en la última página
    assert "01/12/2026" in doc[1].get_text() and "01/12/2026" not in doc[0].get_text() and "01/12/2026" not in doc[2].get_text()
    (m,) = r.textos_mm
    assert m["pagina"] == 2
    page = doc[1]
    cx = (m["x"] + m["ancho"] / 2) * PT_POR_MM
    cy = (m["y"] + m["alto"] / 2) * PT_POR_MM
    assert abs(cx - page.rect.width * 0.30) < 1 and abs(cy - page.rect.height * 0.80) < 1


def test_texto_posicionado_pagina_cero_es_la_ultima_y_fuera_de_rango_falla(pdf_con_ancla, imagen_firma, fecha):
    from firma.estampar import TextoParams

    r = estampar(pdf_con_ancla, imagen_firma, params(fecha_firma=fecha, textos=(TextoParams(texto="hoy", pagina=0, x_pct=50, y_pct=50),)))
    assert r.textos_mm[0]["pagina"] == 3
    with pytest.raises(PaginaFueraDeRango):
        estampar(pdf_con_ancla, imagen_firma, params(fecha_firma=fecha, textos=(TextoParams(texto="hoy", pagina=9, x_pct=50, y_pct=50),)))


def test_texto_posicionado_en_el_borde_queda_dentro_y_con_lienzo(pdf_1_pagina, imagen_firma, fecha):
    from firma.estampar import TextoParams

    r = estampar(pdf_1_pagina, imagen_firma, params(fecha_firma=fecha, textos=(
        TextoParams(texto="31/12/2026", pagina=1, x_pct=100, y_pct=0, lienzo=(880.0, 600.0)),)))
    page = abrir(r.pdf)[0]
    m = r.textos_mm[0]
    assert m["x"] >= 0 and m["y"] >= 0
    assert (m["x"] + m["ancho"]) * PT_POR_MM <= page.rect.width + 0.5
    assert "31/12/2026" in page.get_text()


def test_lienzo_convierte_el_clic_a_porcentaje_de_pagina():
    from firma.estampar import pct_lienzo_a_pagina, rect_pagina_en_lienzo

    # Carta (612x792 pt) en un lienzo 880x640: cabe por alto; queda centrada con margen a los lados.
    r = rect_pagina_en_lienzo(612, 792, 880, 640)
    assert abs(r.height - 640) < 1e-6 and abs(r.width - 612 * 640 / 792) < 1e-6
    assert abs((r.x0 + r.x1) / 2 - 440) < 1e-6
    # El centro del lienzo es el centro de la página.
    cx, cy = pct_lienzo_a_pagina(50, 50, 612, 792, (880, 640))
    assert abs(cx - 50) < 1e-9 and abs(cy - 50) < 1e-9
    # El borde izquierdo de la página dibujada equivale a x=0 %.
    x, y = pct_lienzo_a_pagina(r.x0 / 880 * 100, 0, 612, 792, (880, 640))
    assert abs(x) < 1e-6 and abs(y) < 1e-6
    # Un clic en el margen gris se recorta al borde.
    assert pct_lienzo_a_pagina(0, 50, 612, 792, (880, 640))[0] == 0.0
    # Apaisada en un lienzo más alto que ella: cabe por ancho y se centra verticalmente.
    r2 = rect_pagina_en_lienzo(792, 612, 1000, 900)
    assert abs(r2.width - 1000) < 1e-6 and abs((r2.y0 + r2.y1) / 2 - 450) < 1e-6


def test_posicion_por_porcentaje_con_lienzo(pdf_1_pagina, imagen_firma, fecha):
    import pymupdf

    from firma.estampar import ParametrosEstampado, estampar, rect_pagina_en_lienzo

    page = pymupdf.open(stream=pdf_1_pagina, filetype="pdf")[0]
    r_l = rect_pagina_en_lienzo(page.rect.width, page.rect.height, 880, 640)
    # Clic en el punto del lienzo que corresponde al 25 % / 75 % de la página.
    x_pct = (r_l.x0 + r_l.width * 0.25) / 880 * 100
    y_pct = (r_l.y0 + r_l.height * 0.75) / 640 * 100
    r = estampar(pdf_1_pagina, imagen_firma, ParametrosEstampado(codigo="X-1", fecha_firma=fecha, x_pct=x_pct, y_pct=y_pct, lienzo=(880, 640)))
    x0, y0, x1, y1 = r.rect_firma
    assert abs((x0 + x1) / 2 - page.rect.width * 0.25) < 1 and abs((y0 + y1) / 2 - page.rect.height * 0.75) < 1


def test_modelo_texto_posicionado_valida_campos():
    import pydantic

    from firma.modelos import FirmaRequest, TextoPosicionado

    assert TextoPosicionado(texto="01/12/2026", x_pct=10, y_pct=20).tamano_pt == 10.0
    with pytest.raises(pydantic.ValidationError):
        TextoPosicionado(texto="01/12/2026", x_pct=10, y_pct=20, tamano_pt=50)
    with pytest.raises(pydantic.ValidationError):
        TextoPosicionado(texto="", x_pct=10, y_pct=20)
    with pytest.raises(pydantic.ValidationError):
        TextoPosicionado(texto="x", x_pct=10, y_pct=20, lienzo="880 x 600")
    assert "textos" in FirmaRequest.model_fields


def test_modelo_posicion_valida_lienzo():
    import pytest as _pt

    from firma.modelos import Posicion, lienzo_a_tupla

    assert Posicion(lienzo="880x640").lienzo == "880x640" and lienzo_a_tupla("880x640") == (880.0, 640.0)
    assert lienzo_a_tupla(None) is None and Posicion().lienzo is None
    with _pt.raises(Exception):
        Posicion(lienzo="880 x 640")


# --- Varias firmas por documento (0.7.0): una por página marcada ---------------------------------------------------

def test_firmas_multiples_una_por_pagina(pdf_50_paginas, imagen_firma, fecha):
    from firma.estampar import FirmaParams

    firmas = (FirmaParams(pagina=1, x_pct=50, y_pct=90), FirmaParams(pagina=2, x_pct=30, y_pct=80, ancho_mm=40),
              FirmaParams(pagina=4, x_pct=70, y_pct=20, lienzo=(880.0, 600.0)))
    r = estampar(pdf_50_paginas, imagen_firma, params(fecha_firma=fecha, firmas=firmas))
    doc = abrir(r.pdf)
    assert [len(doc[i].get_images()) for i in range(5)] == [1, 1, 0, 1, 0], "imagen en p1, p2 y p4; ninguna en p3 ni p5"
    assert all(len(doc[i].get_images()) == 0 for i in range(5, 50))
    assert r.pagina_firmada == 1 and r.ancla_encontrada is None
    assert [m["pagina"] for m in r.firmas_mm] == [1, 2, 4]
    assert r.firmas_mm[1]["ancho"] == 40.0 and r.firmas_mm[0]["ancho"] == 50.0
    page = doc[1]
    m = r.firmas_mm[1]
    cx = (m["x"] + m["ancho"] / 2) * PT_POR_MM
    cy = (m["y"] + m["alto"] / 2) * PT_POR_MM
    assert abs(cx - page.rect.width * 0.30) < 1 and abs(cy - page.rect.height * 0.80) < 1
    # rect_firma / firma_mm describen la primera firma (centrada al 50 % de la página 1)
    assert abs((r.rect_firma[0] + r.rect_firma[2]) / 2 - doc[0].rect.width * 0.50) < 1


def test_firmas_vacias_usa_posicion_como_siempre(pdf_con_ancla, imagen_firma, fecha):
    r = estampar(pdf_con_ancla, imagen_firma, params(fecha_firma=fecha, firmas=()))
    assert r.pagina_firmada == 3 and r.firmas_mm == ()


def test_firmas_pagina_cero_es_la_ultima_y_fuera_de_rango_falla(pdf_con_ancla, imagen_firma, fecha):
    from firma.estampar import FirmaParams

    r = estampar(pdf_con_ancla, imagen_firma, params(fecha_firma=fecha, firmas=(FirmaParams(pagina=0, x_pct=50, y_pct=50),)))
    assert r.firmas_mm[0]["pagina"] == 3 and r.pagina_firmada == 3
    with pytest.raises(PaginaFueraDeRango):
        estampar(pdf_con_ancla, imagen_firma, params(fecha_firma=fecha, firmas=(FirmaParams(pagina=9, x_pct=50, y_pct=50),)))


def test_firmas_con_sello_junto_a_la_primera_y_borde_dentro(pdf_con_ancla, imagen_firma, fecha):
    from firma.estampar import FirmaParams

    firmas = (FirmaParams(pagina=2, x_pct=100, y_pct=100), FirmaParams(pagina=3, x_pct=0, y_pct=0))
    r = estampar(pdf_con_ancla, imagen_firma, con_sello(fecha_firma=fecha, firmas=firmas))
    doc = abrir(r.pdf)
    assert "Firmado electrónicamente" in doc[1].get_text() and "Firmado electrónicamente" not in doc[2].get_text()
    for m, page in zip(r.firmas_mm, (doc[1], doc[2])):
        assert m["x"] >= 0 and m["y"] >= 0
        assert (m["x"] + m["ancho"]) * PT_POR_MM <= page.rect.width + 0.5
        assert (m["y"] + m["alto"]) * PT_POR_MM <= page.rect.height + 0.5


def test_modelo_firma_posicionada_valida_campos():
    import pytest as _pt

    from firma.modelos import FirmaPosicionada, FirmaRequest

    f = FirmaPosicionada(x_pct=10, y_pct=20)
    assert f.pagina == 0 and f.ancho_mm == 50.0 and f.lienzo is None
    with _pt.raises(Exception):
        FirmaPosicionada(x_pct=10)                      # y_pct obligatorio
    with _pt.raises(Exception):
        FirmaPosicionada(x_pct=10, y_pct=20, ancho_mm=500)
    assert "firmas" in FirmaRequest.model_fields
    assert FirmaRequest.model_fields["firmas"].metadata[0].max_length == 100
    assert FirmaRequest.model_fields["textos"].metadata[0].max_length == 100


# --- Marcas de casilla (✓ / X) estampadas por clic, 0.8.0 ---------------------------------------------


def _centro_tinta(page: pymupdf.Page, centro_pt: tuple[float, float], lado_pt: float = 60.0) -> tuple[float, float]:
    """Centro del rectángulo de tinta dentro de un recorte alrededor de `centro_pt`, en puntos de página.

    Se rasteriza solo el recorte (no la página entera) para que la prueba corra en milisegundos.
    """
    cx, cy = centro_pt
    clip = pymupdf.Rect(cx - lado_pt, cy - lado_pt, cx + lado_pt, cy + lado_pt)
    zoom = 6
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, colorspace=pymupdf.csGRAY)
    datos = pix.samples
    xs, ys = [], []
    for fila in range(pix.height):
        base = fila * pix.stride
        for col in range(pix.width):
            if datos[base + col] < 128:
                xs.append(col)
                ys.append(fila)
    assert xs, "no se encontró tinta en el recorte"
    return (clip.x0 + (min(xs) + max(xs) + 1) / 2 / zoom,
            clip.y0 + (min(ys) + max(ys) + 1) / 2 / zoom)


@pytest.mark.parametrize("simbolo", ["gancho", "equis"])
@pytest.mark.parametrize("tamano_pt", [6, 12, 48])
def test_marca_centrada_en_el_clic(pdf_1_pagina, imagen_firma, fecha, simbolo, tamano_pt):
    """La TINTA del glifo cae sobre el punto marcado, no la caja del tipo de letra.

    Es lo que permite que el ganchito encaje en una casilla de formulario. Tolerancia: 0,5 mm.
    """
    from firma.estampar import TextoParams

    t = TextoParams(texto="marca", pagina=1, x_pct=40, y_pct=30, tamano_pt=tamano_pt, simbolo=simbolo)
    r = estampar(pdf_1_pagina, imagen_firma, params(fecha_firma=fecha, textos=(t,)))
    page = abrir(r.pdf)[0]
    pedido = (page.rect.width * 0.40, page.rect.height * 0.30)
    tx, ty = _centro_tinta(page, pedido)
    assert abs(tx - pedido[0]) / PT_POR_MM < 0.5
    assert abs(ty - pedido[1]) / PT_POR_MM < 0.5
    # Y el rectángulo devuelto describe esa tinta, no una caja de línea base.
    (m,) = r.textos_mm
    assert abs((m["x"] + m["ancho"] / 2) * PT_POR_MM - pedido[0]) < 0.5
    assert abs((m["y"] + m["alto"] / 2) * PT_POR_MM - pedido[1]) < 0.5


def test_marca_crece_con_el_tamano_y_cabe_en_una_casilla(pdf_1_pagina, imagen_firma, fecha):
    """El deslizante de la app sirve para «que encaje»: 8 pt entra en una casilla de 4 mm, 16 pt no."""
    from firma.estampar import TextoParams

    def alto_mm(pt):
        t = TextoParams(texto="marca", pagina=1, x_pct=50, y_pct=50, tamano_pt=pt, simbolo="gancho")
        return estampar(pdf_1_pagina, imagen_firma, params(fecha_firma=fecha, textos=(t,))).textos_mm[0]["alto"]

    a8, a12, a16 = alto_mm(8), alto_mm(12), alto_mm(16)
    assert a8 < a12 < a16
    assert a8 < 4.0 <= a16, "8 pt cabe en una casilla de 4 mm y 16 pt la desborda"


def test_marca_grande_en_el_borde_no_se_sale_de_la_pagina(pdf_1_pagina, imagen_firma, fecha):
    from firma.estampar import TextoParams

    t = TextoParams(texto="marca", pagina=1, x_pct=100, y_pct=100, tamano_pt=48, simbolo="equis")
    r = estampar(pdf_1_pagina, imagen_firma, params(fecha_firma=fecha, textos=(t,)))
    page = abrir(r.pdf)[0]
    m = r.textos_mm[0]
    assert m["x"] >= 0 and m["y"] >= 0
    assert (m["x"] + m["ancho"]) * PT_POR_MM <= page.rect.width + 0.5
    assert (m["y"] + m["alto"]) * PT_POR_MM <= page.rect.height + 0.5


def test_fecha_nombre_y_marcas_conviven_en_una_sola_peticion(pdf_con_ancla, imagen_firma, fecha):
    """El caso del gerente: firma + fecha + nombre en dos páginas + seis casillas mezclando ✓ y X."""
    from firma.estampar import FirmaParams, TextoParams

    textos = (
        TextoParams(texto="01/12/2026", pagina=1, x_pct=70, y_pct=90, tamano_pt=10),
        TextoParams(texto="Ing. Juan Pérez", pagina=1, x_pct=30, y_pct=85, tamano_pt=12),
        TextoParams(texto="Ing. Juan Pérez", pagina=2, x_pct=30, y_pct=85, tamano_pt=12),
    ) + tuple(
        TextoParams(texto="X" if i % 2 else "✓", pagina=2, x_pct=20 + i * 5, y_pct=40,
                    tamano_pt=9, simbolo="equis" if i % 2 else "gancho")
        for i in range(6)
    )
    firmas = (FirmaParams(pagina=1, x_pct=50, y_pct=80), FirmaParams(pagina=3, x_pct=50, y_pct=80))
    r = estampar(pdf_con_ancla, imagen_firma, params(fecha_firma=fecha, firmas=firmas, textos=textos))
    assert len(r.textos_mm) == 9 and len(r.firmas_mm) == 2
    assert [m["pagina"] for m in r.textos_mm] == [1, 1, 2] + [2] * 6
    doc = abrir(r.pdf)
    assert "01/12/2026" in doc[0].get_text()
    assert doc[1].get_text().count("Ing. Juan Pérez") == 1
    assert len(doc[0].get_images()) == 1 and len(doc[2].get_images()) == 1
    assert len(doc[1].get_images()) == 0, "la página 2 solo lleva nombre y marcas"


def test_sin_simbolo_el_texto_sigue_en_helvetica(pdf_1_pagina, imagen_firma, fecha):
    """Regresión: la fecha (y cualquier texto de antes de 0.8.0) no cambia de fuente ni de caja."""
    from firma.estampar import TextoParams

    t = TextoParams(texto="01/12/2026", pagina=1, x_pct=50, y_pct=50, tamano_pt=10)
    r = estampar(pdf_1_pagina, imagen_firma, params(fecha_firma=fecha, textos=(t,)))
    page = abrir(r.pdf)[0]
    assert "01/12/2026" in page.get_text()
    assert "ZapfDingbats" not in str(page.get_fonts())
    (m,) = r.textos_mm
    assert abs(m["alto"] - 10 * 1.5 / PT_POR_MM) < 0.2, "la caja del texto no cambió"


def test_modelo_texto_posicionado_acepta_simbolo_y_tipo():
    from firma.modelos import TextoPosicionado

    t = TextoPosicionado(texto="x", x_pct=10, y_pct=20)
    assert t.simbolo == "" and t.tipo == "" and t.tamano_pt == 10.0
    assert TextoPosicionado(texto="✓", x_pct=1, y_pct=1, simbolo="gancho", tipo="marca", tamano_pt=48).tamano_pt == 48
    with pytest.raises(Exception):
        TextoPosicionado(texto="x", x_pct=1, y_pct=1, simbolo="cruz")      # solo gancho | equis
    with pytest.raises(Exception):
        TextoPosicionado(texto="x", x_pct=1, y_pct=1, tamano_pt=49)        # tope 48 pt
    with pytest.raises(Exception):
        TextoPosicionado(texto="x", x_pct=1, y_pct=1, tamano_pt=5)         # mínimo 6 pt


def test_documento_sin_firma_solo_estampa_textos_y_marcas(pdf_con_ancla, imagen_firma, fecha):
    """Formulario en el que el gerente solo marca casillas y escribe su nombre: no debe aparecer firma."""
    from firma.estampar import TextoParams

    textos = (TextoParams(texto="Ing. Juan Pérez", pagina=1, x_pct=30, y_pct=85, tamano_pt=12),
              TextoParams(texto="✓", pagina=1, x_pct=20, y_pct=40, tamano_pt=9, simbolo="gancho"))
    r = estampar(pdf_con_ancla, imagen_firma, con_sello(fecha_firma=fecha, firmar=False, textos=textos))
    doc = abrir(r.pdf)
    assert all(len(doc[i].get_images()) == 0 for i in range(doc.page_count)), "no debe haber ninguna imagen"
    assert "Firmado electrónicamente" not in doc[0].get_text(), "el sello va debajo de la firma: tampoco se escribe"
    assert r.pagina_firmada == 0 and r.firmas_mm == ()
    assert len(r.textos_mm) == 2 and "Ing. Juan Pérez" in doc[0].get_text()
    # El código de verificación se sigue calculando: identifica el documento aunque no lleve firma.
    assert len(r.codigo_verificacion) == 12


def test_sin_firma_no_hace_falta_imagen(pdf_1_pagina):
    """Un gerente que todavía no subió su firma puede marcar casillas. Con firmar=true sigue siendo obligatoria."""
    from firma.modelos import FirmaRequest

    base = dict(solicitud_id=1, codigo="FIRMA-2026-000123", pdf_base64="JVBERi0=",
                firmante={"nombre": "Ing. Juan Pérez"}, fecha_firma="2026-12-23T10:00:00")
    assert FirmaRequest(firmar=False, **base).firmar is False
    with pytest.raises(Exception, match="imagen_id"):
        FirmaRequest(**base)
    assert pdf_1_pagina            # fixture usada solo para mantener la firma de la prueba homogénea
