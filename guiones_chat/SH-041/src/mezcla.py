"""Mezcla: voz + música propia de ARVIS (−25 LU respecto a la voz, con ducking) + efectos en cortes e interruptores,
normalización a −14 LUFS y montaje final. Uso: python3 mezcla.py <carpeta_proyecto>"""
import json
import os
import re
import subprocess
import sys

import numpy as np
from scipy.io import wavfile

sys.path.insert(0, "/home/claude/arvis-shorts")
from arvis_lifehacks import musica  # noqa: E402
from arvis_lifehacks.config import SR  # noqa: E402
from arvis_lifehacks.montaje import normalizar, comprimir_make  # noqa: E402

PROY = sys.argv[1]
A = os.path.join(PROY, "audio")
TM = json.load(open(os.path.join(PROY, "tiempos.json")))
PL = json.load(open(os.path.join(PROY, "plano.json")))
DUR = TM["duracion"]
REL_MUSICA = -25.0


def lufs(ruta):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", ruta, "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m else None


def tw(seg, pref):
    for w in TM["palabras"]:
        if w["seg"] == seg and w["w"].strip("«»,.;:¿?").lower().startswith(pref.lower()):
            return w["t0"]
    raise KeyError(pref)


def main():
    voz = wavfile.read(os.path.join(A, "voz.wav"))[1].astype(np.float64)
    n = int(DUR * SR)
    v = np.zeros(n)
    v[:min(n, len(voz))] = voz[:n]

    m = musica.base(DUR, semilla=41, bpm=116)
    m = m[:n] if len(m) >= n else np.pad(m, (0, n - len(m)))
    env = np.convolve(np.abs(v), np.ones(int(0.12 * SR)) / int(0.12 * SR), mode="same")
    duck = np.where(env > 0.02, 10 ** (-6 / 20), 1.0)
    duck = np.convolve(duck, np.ones(int(0.2 * SR)) / int(0.2 * SR), mode="same")
    m = m * duck

    # efectos: whoosh en los cambios de bloque, pop en los demás cortes, clic en interruptores, ding en los checks
    efectos = []
    bloques = {"gancho_tres", "p1_ruta", "p2_ruta", "p3_oculto", "cierre_bateria"}
    for p in PL[1:]:
        efectos.append((p["t0"] - 0.12, "whoosh" if p["id"] in bloques else "pop"))
    p1 = next(p for p in PL if p["id"] == "p1_interruptores")["t0"]
    efectos += [(p1 + 0.35, "clic"), (p1 + 0.75, "clic"), (p1 + 1.15, "clic")]
    efectos += [(tw("paso3", "vibración") + 0.2, "clic"), (tw("paso2", "Cuando") + 0.3, "ding"),
                (next(p for p in PL if p["id"] == "cierre_pregunta")["t0"] + 0.1, "ding")]
    fx = np.zeros(n)
    rng = np.random.default_rng(48)
    for t, tipo in efectos:
        e = musica.efecto(tipo, rng) * (0.45 if tipo in ("whoosh", "ding") else 0.6)
        a = int(t * SR)
        if 0 <= a < n:
            fx[a:a + len(e)] += e[:n - a]

    wavfile.write(os.path.join(A, "stem_voz.wav"), SR, v.astype(np.float32))
    wavfile.write(os.path.join(A, "stem_musica_tmp.wav"), SR, m.astype(np.float32))
    lv, lm = lufs(os.path.join(A, "stem_voz.wav")), lufs(os.path.join(A, "stem_musica_tmp.wav"))
    g = 10 ** ((lv + REL_MUSICA - lm) / 20)
    m *= g
    wavfile.write(os.path.join(A, "stem_musica.wav"), SR, m.astype(np.float32))
    wavfile.write(os.path.join(A, "stem_efectos.wav"), SR, fx.astype(np.float32))
    lm2 = lufs(os.path.join(A, "stem_musica.wav"))

    mez = v + m + fx
    pico = np.max(np.abs(mez)) or 1
    if pico > 0.98:
        mez = mez / pico * 0.98
    wavfile.write(os.path.join(A, "mezcla_bruta.wav"), SR, np.stack([mez, mez], 1).astype(np.float32))
    normalizar(os.path.join(A, "mezcla_bruta.wav"), os.path.join(A, "mezcla_final.wav"), -14.0, -1.5)
    lf = lufs(os.path.join(A, "mezcla_final.wav"))

    final = os.path.join(PROY, "short_final.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(PROY, "video_mudo.mp4"),
                    "-i", os.path.join(A, "mezcla_final.wav"), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", "-movflags", "+faststart", final], check=True)
    make = os.path.join(PROY, "short_final_make.mp4")
    comprimir_make(final, make, DUR, audio_wav=os.path.join(A, "mezcla_final.wav"))
    info = {"lufs_voz_stem": lv, "lufs_musica_stem": lm2, "musica_vs_voz_LU": round(lm2 - lv, 2), "lufs_final": lf,
            "efectos": [(round(t, 2), k) for t, k in efectos],
            "mb_final": round(os.path.getsize(final) / 1048576, 2), "mb_make": round(os.path.getsize(make) / 1048576, 2)}
    json.dump(info, open(os.path.join(A, "mezcla.json"), "w"), indent=1)
    print(json.dumps(info, indent=1))


if __name__ == "__main__":
    main()
