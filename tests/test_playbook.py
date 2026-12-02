"""02/12/2026 · ideas del playbook «Faceless YouTube»: lista SEO en el guion y propuesta de temas con datos."""
import json

from arvis_vida import guion, tendencias


def _g(**kw):
    g = {"title": "¿A qué temperatura tienes la nevera? 5 ºC y -18 ºC", "palabra_clave": "temperatura nevera",
         "description": "La temperatura ideal de la nevera es de unos 5 grados, según el IDAE. El congelador, a menos 18.",
         "tags": ["nevera"] * 9, "comentario_fijado": "¿A cuántos grados la tienes tú?",
         "titulos_candidatos": ["¿A qué temperatura tienes la nevera? 5 ºC y -18 ºC"] + ["Título %d de la nevera" % i for i in range(9)]}
    g.update(kw)
    return g


def test_seo_completo_sin_avisos():
    assert guion.seo(_g()) == []


def test_seo_avisa_de_cada_fallo():
    av = guion.seo(_g(palabra_clave="factura luz", titulos_candidatos=["uno", "dos"], comentario_fijado="mira www.x.com", tags=[]))
    assert any("no está en el título" in a for a in av)
    assert any("primera frase" in a for a in av)
    assert any("10 títulos" in a for a in av)
    assert any("comentario_fijado" in a for a in av)
    assert any("etiquetas" in a for a in av)
    assert all(a.startswith("SEO: ") for a in av)


def test_seo_title_debe_ser_candidato():
    av = guion.seo(_g(title="¿Nevera a 5 grados? temperatura correcta"))
    assert any("uno de los «titulos_candidatos»" in a for a in av)


def test_seo_no_bloquea_guiones_antiguos():
    av = guion.seo({"title": "x", "description": "y"})
    assert av and all(a.startswith("SEO: ") for a in av)


def test_busquedas_tres_llamadas_con_claves_fijas():
    ls = tendencias.busquedas(hoy=__import__("datetime").date(2026, 12, 2))
    assert [x["key"] for x in ls] == ["temas-lh-1", "temas-lh-2", "temas-lh-3"]
    qs = {d["key"]: d["value"] for d in ls[0]["qs"]}
    assert qs["videoDuration"] == "short" and qs["regionCode"] == "ES" and qs["publishedAfter"] == "2026-09-03T00:00:00Z"


def _volcado(tmp_path):
    regs = [
        {"key": "temas-lh-1", "data": {"vidList": "a1,b2,c3,d4", "titlesList": "Truco desagüe ¦ MINECRAFT casa ¦ Tender ropa ¦ Mío",
                                         "chanList": "C1,C2,C3,%s" % tendencias.CANAL_PROPIO}},
        {"key": "temas-lh-v1", "data": {"ids": "a1,c3", "viewsList": "466038,30000", "durList": "PT20S,PT1M10S",
                                          "pubList": "2026-11-23T10:00:00Z,2026-11-01T10:00:00Z", "chanList": "C1,C3"}},
        {"key": "temas-lh-c", "data": {"ids": "C1,C3", "subsList": "3660,20000", "titlesList": "Paco ¦ Otro"}},
    ]
    p = tmp_path / "volcado.json"
    p.write_text(json.dumps([{"type": "text", "text": json.dumps(regs)}]), encoding="utf-8")
    return str(p)


def test_candidatos_filtra_fuera_de_linea_y_canal_propio(tmp_path):
    c = tendencias.candidatos(tendencias._registros(_volcado(tmp_path)))
    assert set(c) == {"a1", "c3"}


def test_tabla_calcula_ratio_y_outlier(tmp_path):
    filas = tendencias.tabla(tendencias._registros(_volcado(tmp_path)))
    f = {x["id"]: x for x in filas}
    assert f["a1"]["ratio"] == 127.3 and f["a1"]["outlier"] and f["a1"]["seg"] == 20 and f["a1"]["canal"] == "Paco"
    assert f["c3"]["ratio"] == 1.5 and not f["c3"]["outlier"]
    assert filas[0]["id"] == "a1"


def test_llamadas_detalle(tmp_path):
    c = tendencias.candidatos(tendencias._registros(_volcado(tmp_path)))
    ls = tendencias.llamadas_detalle(c)
    assert [x["key"] for x in ls] == ["temas-lh-v1", "temas-lh-c"]
    assert ls[1]["url"] == "/v3/channels"


def test_matizar_conserva_alfa_y_cambia_color():
    from PIL import Image
    from arvis_vida import motor
    im = Image.new("RGBA", (8, 8), (40, 120, 255, 0))
    im.putpixel((2, 2), (40, 120, 255, 255))
    out = motor._matizar(im, (235, 170, 40))
    assert out.getchannel("A").getpixel((2, 2)) == 255 and out.getchannel("A").getpixel((0, 0)) == 0
    r, g, b, _ = out.getpixel((2, 2))
    assert r > b   # pasa de azul a ámbar
