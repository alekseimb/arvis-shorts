"""Voz «alex_grave» (Kokoro, 12/12/2026): configuración, tiempos de palabra y voz guardada."""
import json
import os

import numpy as np
import pytest

from arvis_lifehacks import config, recursos, voz


def test_voz_fija_es_alex_grave_con_credito():
    assert config.VOZ == "alex_grave"
    assert config.VOZ in voz.KOKORO
    cfg = voz.KOKORO["alex_grave"]
    assert cfg["mezcla"] == {"em_alex": 0.75, "im_nicola": 0.25} and cfg["velocidad"] == 1.10
    assert "Kokoro" in config.CREDITO_VOZ["alex_grave"]
    assert "rubberband" not in voz.LOCUCION          # sin cambio de tono (efecto «lata» del 13/11)
    assert set(recursos.KOKORO_ARCHIVOS) == {"kokoro-v1.0.onnx", "voices-v1.0.bin"}


def _audio_con_pausas(tramos, sr=voz.SR):
    """tramos: [(segundos de voz, segundos de silencio)] → audio sintético (ruido modulado)."""
    rng = np.random.default_rng(1)
    partes = [np.zeros(int(0.06 * sr))]
    for hab, sil in tramos:
        partes += [0.4 * rng.standard_normal(int(hab * sr)), np.zeros(int(sil * sr))]
    return np.concatenate(partes)


def test_tiempos_kokoro_anclan_la_coma_al_silencio_real():
    texto = "Primero, guárdalo en un envase cerrado y llévalo al punto limpio."
    a = _audio_con_pausas([(0.5, 0.25), (2.4, 0.0)])     # pausa real entre 0,56 y 0,81 s
    p = voz._tiempos_kokoro(texto, a, voz.SR)
    assert [x["w"] for x in p] == texto.split()
    assert all(x["t0"] < x["t1"] for x in p)
    assert all(p[i]["t1"] <= p[i + 1]["t0"] + 1e-6 for i in range(len(p) - 1))
    assert abs(p[0]["t1"] - 0.56) < 0.05 and abs(p[1]["t0"] - 0.81) < 0.05
    json.dumps(p)                                          # números normales, no np.float64


def test_tiempos_kokoro_sin_silencios_reparte_por_fonemas():
    texto = "¡Ojo! Echar el aceite por el fregadero atasca las tuberías."
    a = _audio_con_pausas([(3.0, 0.0)])
    p = voz._tiempos_kokoro(texto, a, voz.SR)
    assert len(p) == len(texto.split()) and p[-1]["t1"] <= len(a) / voz.SR + 1e-6


@pytest.mark.skipif(not os.path.exists(os.path.join(config.CACHE, "kokoro", "kokoro-v1.0.onnx.ok")),
                    reason="modelo Kokoro no descargado (se baja al producir)")
def test_sintesis_real_y_voz_guardada_identica(tmp_path):
    t = "¿Cometes este error justo después de cocinar?"
    a1, p1 = voz.sintetizar(t, "alex_grave", 0.93, cache=str(tmp_path))
    a2, p2 = voz.sintetizar(t, "alex_grave", 0.93, cache=str(tmp_path))
    assert np.array_equal(a1, a2) and p1 == p2
    assert 1.2 < len(a1) / voz.SR < 2.6                  # gancho ≤ 2,6 s (QC)
    assert len(os.listdir(tmp_path)) == 1


def test_guion_nuevo_con_voz_antigua_avisa():
    from arvis_vida import guion
    g = json.load(open(os.path.join(os.path.dirname(__file__), "..", "guiones_vida", "SH-040", "guion.json")))
    g["voice"] = "sharvard_f_animada"
    assert any(x.startswith("Voz:") for x in guion.validar(g)["avisos"])
    g["voice"] = config.VOZ
    assert not any(x.startswith("Voz:") for x in guion.validar(g)["avisos"])
