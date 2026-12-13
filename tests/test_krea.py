"""Pruebas del módulo OPCIONAL de fondos de Krea (rama `krea`). Sin red ni unidades: usan imágenes sintéticas."""
import copy
import json
import os

import numpy as np
import pytest
from PIL import Image

from arvis_vida import fondos, guion, krea

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
G = json.load(open(os.path.join(RAIZ, "guiones_vida", "SH-027", "guion.json"), encoding="utf-8"))


@pytest.fixture(autouse=True)
def aislado(tmp_path, monkeypatch):
    monkeypatch.setattr(krea, "BIBLIOTECA", str(tmp_path / "biblioteca"))
    monkeypatch.setattr(krea, "USO", str(tmp_path / "krea_uso.json"))
    return tmp_path


def _imagen(tmp_path, w=1024, h=1792, color=(200, 170, 140)):
    p = str(tmp_path / ("src_%dx%d.png" % (w, h)))
    im = Image.new("RGB", (w, h), color)
    im.paste((90, 140, 160), (0, int(h * 0.62), w, h))      # «encimera» en el tercio inferior
    im.save(p)
    return p


def test_sin_fondo_ia_es_identico_al_svg():
    img, k = krea.resolver({"fondo": "cocina"}, 1)
    assert k == ("cocina", 1)
    assert np.array_equal(np.asarray(img), np.asarray(fondos.fondo("cocina", 1)))


def test_fondo_ia_inexistente_cae_al_svg():
    img, k = krea.resolver({"fondo": "lavadero", "fondo_ia": "lavadero_krea_01"}, 0)
    assert k == ("lavadero", 0)
    assert img.size == (fondos.BW, fondos.BH)


def test_importar_normaliza_y_el_motor_lo_usa(aislado):
    r = krea.importar("cocina_krea_01", _imagen(aislado), job="job-1", unidades=18, prompt="p")
    assert r["ok"] and r["aviso"] is None
    assert Image.open(os.path.join(krea.BIBLIOTECA, "cocina_krea_01.jpg")).size == (fondos.BW, fondos.BH)
    meta = json.load(open(os.path.join(krea.BIBLIOTECA, "cocina_krea_01.json"), encoding="utf-8"))
    assert meta["modelo"] == krea.MODELO and meta["estilo"] == krea.ESTILO_VERSION and len(meta["sha256"]) == 64
    img, k = krea.resolver({"fondo": "cocina", "fondo_ia": "cocina_krea_01"}, 0)
    assert k == ("ia", "cocina_krea_01") and img.size == (fondos.BW, fondos.BH)
    a = np.asarray(img).astype(float)
    assert a[:200].mean() < a[900:1100].mean()                # capa de legibilidad: arriba más oscuro para el título
    assert krea.restante()["gastadas_hoy"] == 18             # importar anota el trabajo una sola vez
    krea.importar("cocina_krea_01", _imagen(aislado), job="job-1", unidades=18)
    assert krea.restante()["gastadas_hoy"] == 18


def test_horizontal_se_recorta_con_aviso(aislado):
    r = krea.importar("salon_krea_01", _imagen(aislado, 1600, 900))
    assert "9:16" in r["aviso"]
    assert Image.open(os.path.join(krea.BIBLIOTECA, "salon_krea_01.jpg")).size == (fondos.BW, fondos.BH)


def test_nombres_modelos_y_tamanos_no_validos(aislado):
    with pytest.raises(ValueError):
        krea.importar("Cocina Bonita", _imagen(aislado))
    with pytest.raises(ValueError):
        krea.importar("cocina_video", _imagen(aislado), modelo="google/veo-3.1")
    with pytest.raises(ValueError):
        krea.importar("cocina_mini", _imagen(aislado, 300, 500))
    assert not krea.existe(None) and not krea.existe("../secretos")


def test_tope_diario_de_unidades_e_imagenes():
    assert krea.puede(None, 100)[0] is False                 # sin presupuesto (preflight) no se genera
    assert krea.puede(9)[0] is False                         # sin saldo gratis consultado no se genera
    assert krea.puede(9, 5)[0] is False                      # las unidades compradas no se tocan
    for i in range(4):
        krea.registrar({"job": "j%d" % i, "modelo": krea.MODELO, "unidades": 18, "nombre": "f%d" % i, "estado": "ok"})
    assert krea.puede(18, 100)[0] is True                    # 72 + 18 = 90
    assert krea.puede(19, 100)[0] is False
    krea.registrar({"job": "j4", "modelo": krea.MODELO, "unidades": 18, "nombre": "f4", "estado": "ok"})
    ok, motivo = krea.puede(1, 100)
    assert not ok and "imágenes" in motivo


def test_cancelados_no_cuentan_y_el_tope_no_se_puede_subir():
    krea.registrar({"job": "c1", "unidades": 18, "estado": "cancelado"})
    assert krea.restante()["gastadas_hoy"] == 0
    u = json.load(open(krea.USO, encoding="utf-8"))
    u["tope_unidades"] = 5000
    json.dump(u, open(krea.USO, "w", encoding="utf-8"))
    assert krea.restante()["unidades"] == krea.TOPE_UNIDADES


def test_plan_lista_lo_que_falta_con_estilo_fijo(aislado):
    g = copy.deepcopy(G)
    g["escenas"][0]["fondo_ia"] = "lavadero_krea_01"
    g["escenas"][1]["fondo_ia"] = "lavadero_krea_01"         # repetido: se pide una sola vez (reutilización)
    g["escenas"][2]["fondo_ia"] = "cocina_krea_01"
    krea.importar("cocina_krea_01", _imagen(aislado))
    p = krea.plan(g)
    assert p["listos"] == ["cocina_krea_01"]
    assert [f["nombre"] for f in p["faltan"]] == ["lavadero_krea_01"]
    f = p["faltan"][0]
    assert krea.ESTILO in f["input"]["prompt"] and f["respaldo_svg"] == g["escenas"][0]["fondo"]
    assert f["input"]["aspect_ratio"] == "9:16" and f["input"]["seed"] == krea.SEMILLA
    assert f["input"]["image_style_references"][0]["url"] == krea.REFERENCIA_ESTILO["url"]


def test_validador_del_guion(aislado):
    g = copy.deepcopy(G)
    g["escenas"][0]["fondo_ia"] = "lavadero_krea_99"
    r = guion.validar(g)
    assert r["ok"] and any("fondo_ia" in a for a in r["avisos"])   # falta la imagen: aviso, no error
    g["escenas"][0]["fondo_ia"] = "Lavadero!"
    assert any("fondo_ia" in e for e in guion.validar(g)["errores"])


def test_fotograma_con_fondo_de_krea(aislado, tmp_path):
    from arvis_vida.motor import Motor
    krea.importar("lavadero_krea_01", _imagen(aislado, color=(230, 120, 160)))
    g = copy.deepcopy(G)
    g["escenas"] = g["escenas"][:2]
    g["escenas"][0]["fondo_ia"] = "lavadero_krea_01"
    m = Motor(g, str(tmp_path / "out"))
    m.preparar_audio()
    m.preparar_escenas()
    con = np.asarray(m.fotograma(0.5)).astype(float)
    g2 = copy.deepcopy(g)
    del g2["escenas"][0]["fondo_ia"]
    m2 = Motor(g2, str(tmp_path / "out2"))
    m2.preparar_audio()
    m2.preparar_escenas()
    sin = np.asarray(m2.fotograma(0.5)).astype(float)
    assert con.shape == (1920, 1080, 3) and con.mean() > 40
    assert np.abs(con - sin).mean() > 5                      # el fondo de Krea se ve en el fotograma
