"""Voz en off (Piper, voz ARVIS «sharvard_f_animada») + tiempos por palabra + SRT/ASS.
Uso: python3 voz_subs.py <carpeta_proyecto> [ritmo]"""
import json
import os
import sys

import numpy as np
from scipy.io import wavfile

sys.path.insert(0, "/home/claude/arvis-shorts")
from arvis_lifehacks import voz  # noqa: E402
from arvis_lifehacks.config import SR  # noqa: E402

PROY = sys.argv[1]
RITMO = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
PRESET = "sharvard_f_animada"

# (id, texto en pantalla, texto para la voz). Mismo número de palabras en los dos.
SEGMENTOS = [
    ("gancho", "Tu iPhone pierde batería por tres ajustes que casi nadie revisa.",
               "Tu áifon pierde batería por tres ajustes que casi nadie revisa."),
    ("paso1", "Uno: Ajustes, General, Actualización en segundo plano. Apágala en las apps que no necesitas.",
              "Uno: Ajustes, General, Actualización en segundo plano. Apágala en las aps que no necesitas."),
    ("paso2", "Dos: Privacidad y seguridad, Localización. Cambia «Siempre» por «Cuando se use la app».",
              "Dos: Privacidad y seguridad, Localización. Cambia «Siempre» por «Cuando se use la ap»."),
    ("paso3", "Tres, el oculto: Sonidos y vibraciones, Respuesta del teclado. Quita la vibración; la propia Apple avisa de que afecta a la batería.",
              "Tres, el oculto: Sonidos y vibraciones, Respuesta del teclado. Quita la vibración; la propia Ápel avisa de que afecta a la batería."),
    ("cierre", "Tres ajustes, y tu batería aguanta más. ¿Cuál de los tres tenías activado?",
               "Tres ajustes, y tu batería aguanta más. ¿Cuál de los tres tenías activado?"),
]
PRE = 0.05       # silencio inicial
HUECO = 0.14     # entre bloques (sin pausas muertas)
COLA = 0.95      # final (la pregunta se queda en pantalla)


def ts(t, sep=","):
    ms = int(round(t * 1000))
    return "%02d:%02d:%02d%s%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, sep, ms % 1000)


def ts_ass(t):
    cs = int(round(t * 100))
    return "%d:%02d:%02d.%02d" % (cs // 360000, cs // 6000 % 60, cs // 100 % 60, cs % 100)


def main():
    cache = os.path.join(PROY, "voz_cache")
    piezas, palabras, segs = [np.zeros(int(PRE * SR))], [], []
    t = PRE
    for sid, disp, tts in SEGMENTOS:
        a, ws = voz.sintetizar(tts, PRESET, RITMO, cache=cache)
        dw = disp.split()
        assert len(dw) == len(ws), (sid, len(dw), len(ws), [w["w"] for w in ws])
        for w, d in zip(ws, dw):
            palabras.append({"w": d, "t0": round(t + w["t0"], 3), "t1": round(t + w["t1"], 3), "seg": sid})
        d = len(a) / SR
        segs.append({"id": sid, "t0": round(t, 3), "t1": round(t + d, 3), "texto": disp})
        piezas += [a, np.zeros(int(HUECO * SR))]
        t += d + HUECO
    piezas[-1] = np.zeros(int(COLA * SR))
    audio = np.concatenate(piezas).astype(np.float32)
    dur = len(audio) / SR
    wavfile.write(os.path.join(PROY, "audio", "voz.wav"), SR, audio)

    # bloques de subtítulos (2–3 palabras, corte en puntuación)
    bloques, cur = [], []
    for p in palabras:
        if cur and (len(cur) >= 3 or cur[-1]["w"][-1] in ".,:;?!»" or cur[-1]["seg"] != p["seg"]
                    or len(" ".join(x["w"] for x in cur + [p])) > 24):
            bloques.append(cur)
            cur = []
        cur.append(p)
    bloques.append(cur)
    # palabra suelta al final de frase → se une al anterior si cabe
    i = 1
    while i < len(bloques):
        b, prev = bloques[i], bloques[i - 1]
        if len(b) == 1 and prev[-1]["w"][-1] not in ".,:;?!»" and prev[-1]["seg"] == b[0]["seg"] \
                and len(" ".join(x["w"] for x in prev + b)) <= 32:
            prev.extend(bloques.pop(i))
            continue
        i += 1
    blq = []
    for k, b in enumerate(bloques):
        t0 = b[0]["t0"]
        t1 = bloques[k + 1][0]["t0"] if k + 1 < len(bloques) and bloques[k + 1][0]["t0"] - b[-1]["t1"] < 0.35 else b[-1]["t1"] + 0.12
        blq.append({"t0": round(t0, 3), "t1": round(t1, 3), "palabras": b})

    with open(os.path.join(PROY, "subtitulos.srt"), "w", encoding="utf-8") as f:
        for k, b in enumerate(blq, 1):
            f.write("%d\n%s --> %s\n%s\n\n" % (k, ts(b["t0"]), ts(b["t1"]), " ".join(x["w"] for x in b["palabras"])))
    # ASS con resaltado activo palabra a palabra (karaoke \k)
    cab = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 0\n\n"
           "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
           "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
           "Style: Shorts,Inter,78,&H002EFFB0,&H00FAF3EE,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,2,5,90,150,0,1\n\n"
           "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    with open(os.path.join(PROY, "subtitulos.ass"), "w", encoding="utf-8") as f:
        f.write(cab)
        for b in blq:
            partes, prev = [], b["t0"]
            for w in b["palabras"]:
                partes.append("{\\k%d}%s" % (max(1, round((w["t1"] - prev) * 100)), w["w"]))
                prev = w["t1"]
            f.write("Dialogue: 0,%s,%s,Shorts,,0,0,0,,{\\pos(510,1265)}%s\n" % (ts_ass(b["t0"]), ts_ass(b["t1"]), " ".join(partes)))

    json.dump({"duracion": round(dur, 3), "preset": PRESET, "ritmo": RITMO, "segmentos": segs, "palabras": palabras,
               "bloques": blq}, open(os.path.join(PROY, "tiempos.json"), "w"), ensure_ascii=False, indent=1)
    print("duración %.2f s" % dur)
    for s in segs:
        print(s["id"], s["t0"], s["t1"], round(s["t1"] - s["t0"], 2))
    print(len(blq), "bloques de subtítulos")


if __name__ == "__main__":
    main()
