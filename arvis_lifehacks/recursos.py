"""Recursos libres descargados de GitHub (la red disponible en las tareas de ARVIS).

Reutiliza la caché del motor v4 (~/.cache/arvis_expedientes): voz Piper es_ES-davefx-medium (CC0)
y fuentes de google/fonts (SIL OFL 1.1).
"""
import os
import subprocess
import tarfile

from .config import CACHE

FUENTES = {
    "Inter.ttf": "ofl/inter/Inter%5Bopsz,wght%5D.ttf",
    "JetBrainsMono.ttf": "ofl/jetbrainsmono/JetBrainsMono%5Bwght%5D.ttf",
    "BebasNeue.ttf": "ofl/bebasneue/BebasNeue-Regular.ttf",
    "Oswald.ttf": "ofl/oswald/Oswald%5Bwght%5D.ttf",
}
MODELOS_VOZ = {   # voces Piper es_ES publicadas en GitHub (sherpa-onnx, release tts-models)
    "davefx": "es_ES-davefx-medium",        # CC0
    "sharvard": "es_ES-sharvard-medium",    # CC BY 3.0 (corpus Sharvard, Universidad de Edimburgo): crédito obligatorio
    "carlfm": "es_ES-carlfm-x_low",         # dominio público (MODEL_CARD), 16 kHz
}
VOZ_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-%s.tar.bz2"
# Kokoro-82M v1.0 (pesos Apache-2.0) en el formato ONNX de kokoro-onnx (MIT), publicados en GitHub.
# Voz «alex_grave» elegida por Aleksei el 12/12/2026. Se comprueba el sha256 para no usar una descarga cortada.
KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_ARCHIVOS = {
    "kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}


def _bajar(url, dest, intentos=3):
    if os.path.exists(dest) and os.path.getsize(dest) > 1000:
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    err = None
    for _ in range(intentos):
        r = subprocess.run(["curl", "-sSL", "--fail", "-m", "300", "-o", dest + ".part", url], capture_output=True, text=True)
        if r.returncode == 0 and os.path.getsize(dest + ".part") > 1000:
            os.replace(dest + ".part", dest)
            return dest
        err = r.stderr
    raise RuntimeError("No se pudo descargar %s: %s" % (url, err))


def fuente(nombre):
    return _bajar("https://raw.githubusercontent.com/google/fonts/main/" + FUENTES[nombre], os.path.join(CACHE, "fonts", nombre))


def modelo_voz(nombre="sharvard"):
    m = MODELOS_VOZ[nombre]
    d = os.path.join(CACHE, "voice")
    onnx = os.path.join(d, "vits-piper-" + m, m + ".onnx")
    if os.path.exists(onnx):
        return onnx
    arc = _bajar(VOZ_URL % m, os.path.join(d, nombre + ".tar.bz2"))
    with tarfile.open(arc) as t:
        m = [x for x in t.getmembers() if x.name.endswith((".onnx", ".onnx.json", "MODEL_CARD"))]
        t.extractall(d, members=m, filter="data")
    return onnx


def _sha256(ruta):
    import hashlib
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def modelo_kokoro():
    """Devuelve (modelo .onnx, voces .bin) de Kokoro; los descarga de GitHub la primera vez (~354 MB)."""
    d = os.path.join(CACHE, "kokoro")
    rutas = []
    for nombre, sha in KOKORO_ARCHIVOS.items():
        ruta = os.path.join(d, nombre)
        ok = os.path.join(d, nombre + ".ok")
        if not os.path.exists(ok):
            if os.path.exists(ruta):
                os.remove(ruta)
            _bajar(KOKORO_URL + nombre, ruta)
            if _sha256(ruta) != sha:
                os.remove(ruta)
                raise RuntimeError("Descarga de %s incompleta o distinta (sha256)" % nombre)
            open(ok, "w").close()
        rutas.append(ruta)
    return tuple(rutas)


def preparar():
    for f in FUENTES:
        fuente(f)
    modelo_voz("sharvard")
    return CACHE


if __name__ == "__main__":
    print(preparar())
