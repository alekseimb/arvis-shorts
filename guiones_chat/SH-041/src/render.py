"""Visuales + montaje del Short (1080x1920, 30 fps). Gráficos propios en estilo «volumen 3D suave» de ARVIS
(azul noche + cian + lima), sin capturas de iOS, logotipos ni marcas. Cortes cada 1–4 s, zoom suave, subtítulos
quemados en zona segura con la palabra activa resaltada.
Uso: python3 render.py <carpeta_proyecto>  → video_mudo.mp4 + plano.json + stills/"""
import json
import math
import os
import subprocess
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, "/home/claude/arvis-shorts")
from arvis_lifehacks.montaje import fuente  # noqa: E402

W, H, FPS, SS = 1080, 1920, 30, 2
CX = 510                      # eje central desplazado a la izquierda (botones de Shorts a la derecha)
PROY = sys.argv[1]
TM = json.load(open(os.path.join(PROY, "tiempos.json")))
DUR = TM["duracion"]
PAL = TM["palabras"]

COL = {"bg0": (7, 11, 24), "bg1": (16, 27, 54), "cian": (0, 224, 255), "lima": (176, 255, 46), "blanco": (240, 245, 252),
       "gris": (148, 160, 182), "rojo": (255, 84, 84), "verde": (52, 199, 89), "panel0": (36, 46, 72), "panel1": (22, 29, 48)}


def F(tam, peso=800):
    return fuente("Inter.ttf", tam, peso)


def tw(seg, pref, n=0):
    """Instante (s) en que empieza la n-ésima palabra del segmento que empieza por `pref`."""
    c = 0
    for w in PAL:
        if w["seg"] == seg and w["w"].strip("«»,.;:¿?").lower().startswith(pref.lower()):
            if c == n:
                return w["t0"]
            c += 1
    raise KeyError((seg, pref))


def seg(sid):
    return next(s for s in TM["segmentos"] if s["id"] == sid)


# ----------------------------------------------------------------------------- utilidades
def cl(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def eo(x):
    x = cl(x)
    return 1 - (1 - x) ** 3


def eback(x, s=1.9):
    x = cl(x)
    return 1 + (s + 1) * (x - 1) ** 3 + s * (x - 1) ** 2


def mezcla(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(len(a)))


def grad_rgba(w, h, top, bot):
    g = np.linspace(0, 1, h)[:, None, None]
    arr = np.array(top, float)[None, None, :] * (1 - g) + np.array(bot, float)[None, None, :] * g
    arr = np.broadcast_to(arr, (h, w, 3)).astype(np.uint8)
    return Image.fromarray(arr, "RGB").convert("RGBA")


def con_mascara(img, mask):
    img = img.copy()
    img.putalpha(mask)
    return img


def brillo(mask, fuerza=70, alto=0.45):
    """Capa de brillo superior (volumen suave) recortada por la máscara."""
    w, h = mask.size
    a = np.clip(1 - np.arange(h) / (h * alto), 0, 1)[:, None] * fuerza
    a = (np.broadcast_to(a, (h, w)) * (np.asarray(mask) / 255.0)).astype(np.uint8)
    capa = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    capa.putalpha(Image.fromarray(a, "L"))
    return capa


def abajo(img):
    return img.resize((img.width // SS, img.height // SS), Image.LANCZOS)


def sombra(sp, blur=20, off=(0, 16), op=150):
    pad = blur * 3
    w, h = sp.size
    out = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    a = sp.split()[3].point(lambda v: v * op // 255)
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    sh.putalpha(a)
    out.alpha_composite(sh, (pad + off[0], pad + off[1]))
    out = out.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(sp, (pad, pad))
    return out


def resplandor(sp, color, blur=26, op=170):
    pad = blur * 3
    w, h = sp.size
    out = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    a = sp.split()[3].point(lambda v: v * op // 255)
    g = Image.new("RGBA", (w, h), color + (255,))
    g.putalpha(a)
    out.alpha_composite(g, (pad, pad))
    out = out.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(sp, (pad, pad))
    return out


def poner(capa, sp, cx, cy, esc=1.0, alfa=1.0):
    if sp is None or esc <= 0.01 or alfa <= 0.01:
        return
    if abs(esc - 1) > 0.002:
        sp = sp.resize((max(1, int(sp.width * esc)), max(1, int(sp.height * esc))), Image.BILINEAR)
    if alfa < 0.999:
        sp = sp.copy()
        sp.putalpha(sp.split()[3].point(lambda v: int(v * alfa)))
    x, y = int(round(cx - sp.width / 2)), int(round(cy - sp.height / 2))
    sx0, sy0 = max(0, -x), max(0, -y)
    dx0, dy0 = max(0, x), max(0, y)
    w = min(sp.width - sx0, W - dx0)
    h = min(sp.height - sy0, H - dy0)
    if w > 0 and h > 0:
        capa.alpha_composite(sp.crop((sx0, sy0, sx0 + w, sy0 + h)), (dx0, dy0))


def texto(s, tam, peso=850, color=COL["blanco"], max_w=860, borde=0, borde_col=(0, 0, 0), inter=1.12, alinear="c"):
    f = F(tam, peso)
    d0 = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    lineas, cur = [], ""
    for p in s.split():
        prueba = (cur + " " + p).strip()
        if cur and d0.textlength(prueba, font=f) > max_w:
            lineas.append(cur)
            cur = p
        else:
            cur = prueba
    lineas.append(cur)
    anchos = [d0.textlength(x, font=f) for x in lineas]
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * inter)
    w = int(max(anchos)) + 2 * borde + 8
    h = lh * len(lineas) + 2 * borde + 8
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, (ln, a) in enumerate(zip(lineas, anchos)):
        x = (w - a) / 2 if alinear == "c" else borde + 4
        d.text((x, borde + 4 + i * lh), ln, font=f, fill=color, stroke_width=borde, stroke_fill=borde_col)
    return im


# ----------------------------------------------------------------------------- piezas (volumen 3D suave)
def panel(w, h, r, top=COL["panel0"], bot=COL["panel1"], borde=None, bw=3, fuerza=55):
    W2, H2 = w * SS, h * SS
    m = Image.new("L", (W2, H2), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, W2 - 1, H2 - 1], r * SS, fill=255)
    im = con_mascara(grad_rgba(W2, H2, top, bot), m)
    im.alpha_composite(brillo(m, fuerza, 0.5))
    if borde:
        ImageDraw.Draw(im).rounded_rectangle([bw * SS // 2, bw * SS // 2, W2 - 1 - bw * SS // 2, H2 - 1 - bw * SS // 2],
                                             r * SS, outline=borde, width=bw * SS)
    return abajo(im)


def bateria(nivel, color, w=560, h=280):
    W2, H2 = w * SS, h * SS
    nub = int(W2 * 0.06)
    cuerpo = W2 - nub - 8
    im = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    m = Image.new("L", (cuerpo, H2), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, cuerpo - 1, H2 - 1], int(H2 * 0.22), fill=255)
    caja = con_mascara(grad_rgba(cuerpo, H2, (58, 70, 98), (24, 31, 52)), m)
    caja.alpha_composite(brillo(m, 60, 0.5))
    im.alpha_composite(caja, (0, 0))
    ImageDraw.Draw(im).rounded_rectangle([nub // 3 + cuerpo, int(H2 * 0.32), W2 - 1, int(H2 * 0.68)], nub // 2,
                                         fill=(170, 182, 204, 255))
    pad = int(H2 * 0.11)
    iw = int((cuerpo - 2 * pad) * cl(nivel))
    if iw > 4:
        ih = H2 - 2 * pad
        mi = Image.new("L", (iw, ih), 0)
        ImageDraw.Draw(mi).rounded_rectangle([0, 0, iw - 1, ih - 1], int(ih * 0.18), fill=255)
        rel = con_mascara(grad_rgba(iw, ih, mezcla(color, (255, 255, 255), 0.25), mezcla(color, (0, 0, 0), 0.25)), mi)
        rel.alpha_composite(brillo(mi, 80, 0.45))
        im.alpha_composite(rel, (pad, pad))
    ImageDraw.Draw(im).rounded_rectangle([3, 3, cuerpo - 4, H2 - 4], int(H2 * 0.22), outline=(205, 214, 230, 255), width=6 * SS)
    return abajo(im)


def engranaje(tam=200):
    S2 = tam * SS
    c = S2 / 2
    pts = []
    n = 9
    for i in range(n * 4):
        ang = 2 * math.pi * i / (n * 4)
        r = S2 * (0.48 if (i % 4) in (0, 1) else 0.38)
        pts.append((c + r * math.cos(ang), c + r * math.sin(ang)))
    m = Image.new("L", (S2, S2), 0)
    d = ImageDraw.Draw(m)
    d.polygon(pts, fill=255)
    d.ellipse([c - S2 * 0.15, c - S2 * 0.15, c + S2 * 0.15, c + S2 * 0.15], fill=0)
    im = con_mascara(grad_rgba(S2, S2, (205, 212, 226), (112, 122, 142)), m)
    im.alpha_composite(brillo(m, 70, 0.5))
    return abajo(im)


def chincheta(tam=220):
    S2 = tam * SS
    m = Image.new("L", (S2, S2), 0)
    d = ImageDraw.Draw(m)
    r = S2 * 0.32
    cx, cy = S2 / 2, S2 * 0.36
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    d.polygon([(cx - r * 0.86, cy + r * 0.5), (cx + r * 0.86, cy + r * 0.5), (cx, S2 * 0.97)], fill=255)
    d.ellipse([cx - r * 0.42, cy - r * 0.42, cx + r * 0.42, cy + r * 0.42], fill=0)
    im = con_mascara(grad_rgba(S2, S2, (90, 170, 255), (20, 90, 220)), m)
    im.alpha_composite(brillo(m, 80, 0.45))
    return abajo(im)


def teclado(w=560, h=300):
    W2, H2 = w * SS, h * SS
    m = Image.new("L", (W2, H2), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, W2 - 1, H2 - 1], int(H2 * 0.12), fill=255)
    im = con_mascara(grad_rgba(W2, H2, (70, 82, 110), (34, 42, 64)), m)
    d = ImageDraw.Draw(im)
    filas = [10, 9, 7]
    pad = W2 * 0.04
    kh = (H2 - pad * 2) / 4.6
    for fi, n in enumerate(filas):
        kw = (W2 - 2 * pad) / 10
        x0 = (W2 - n * kw) / 2
        y = pad + fi * kh * 1.12
        for k in range(n):
            d.rounded_rectangle([x0 + k * kw + 5 * SS, y, x0 + (k + 1) * kw - 5 * SS, y + kh], 8 * SS, fill=(214, 222, 236, 255))
    y = pad + 3 * kh * 1.12
    d.rounded_rectangle([W2 * 0.27, y, W2 * 0.73, y + kh], 8 * SS, fill=(214, 222, 236, 255))
    im.alpha_composite(brillo(m, 40, 0.4))
    return abajo(im)


def interruptor(k, w=176, h=104):
    W2, H2 = w * SS, h * SS
    im = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    m = Image.new("L", (W2, H2), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, W2 - 1, H2 - 1], H2 // 2, fill=255)
    col = mezcla((96, 104, 122), COL["verde"], k)
    pista = con_mascara(grad_rgba(W2, H2, mezcla(col, (255, 255, 255), 0.12), mezcla(col, (0, 0, 0), 0.18)), m)
    im.alpha_composite(pista)
    r = H2 * 0.42
    cx = H2 / 2 + (W2 - H2) * k
    sh = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([cx - r, H2 / 2 - r + 6 * SS, cx + r, H2 / 2 + r + 6 * SS], fill=(0, 0, 0, 110))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6 * SS)))
    ImageDraw.Draw(im).ellipse([cx - r, H2 / 2 - r, cx + r, H2 / 2 + r], fill=(250, 251, 253, 255))
    return abajo(im)


def icono_app(color, glifo, tam=104):
    S2 = tam * SS
    m = Image.new("L", (S2, S2), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, S2 - 1, S2 - 1], int(S2 * 0.24), fill=255)
    im = con_mascara(grad_rgba(S2, S2, mezcla(color, (255, 255, 255), 0.2), mezcla(color, (0, 0, 0), 0.2)), m)
    d = ImageDraw.Draw(im)
    c, r = S2 / 2, S2 * 0.24
    blanco = (255, 255, 255, 240)
    if glifo == "circulo":
        d.ellipse([c - r, c - r, c + r, c + r], fill=blanco)
    elif glifo == "triangulo":
        d.polygon([(c - r, c + r * 0.8), (c + r, c + r * 0.8), (c, c - r)], fill=blanco)
    elif glifo == "cuadro":
        d.rounded_rectangle([c - r, c - r, c + r, c + r], int(r * 0.3), fill=blanco)
    elif glifo == "burbuja":
        d.rounded_rectangle([c - r * 1.1, c - r * 0.9, c + r * 1.1, c + r * 0.6], int(r * 0.4), fill=blanco)
        d.polygon([(c - r * 0.6, c + r * 0.5), (c - r * 0.1, c + r * 0.5), (c - r * 0.8, c + r * 1.1)], fill=blanco)
    im.alpha_composite(brillo(m, 60, 0.45))
    return abajo(im)


def insignia(tipo, tam=110):
    S2 = tam * SS
    m = Image.new("L", (S2, S2), 0)
    ImageDraw.Draw(m).ellipse([0, 0, S2 - 1, S2 - 1], fill=255)
    col = {"ok": COL["lima"], "no": COL["rojo"], "num": COL["cian"]}[tipo if tipo in ("ok", "no") else "num"]
    im = con_mascara(grad_rgba(S2, S2, mezcla(col, (255, 255, 255), 0.25), mezcla(col, (0, 0, 0), 0.22)), m)
    im.alpha_composite(brillo(m, 70, 0.5))
    d = ImageDraw.Draw(im)
    lw = int(S2 * 0.1)
    if tipo == "ok":
        d.line([(S2 * 0.27, S2 * 0.52), (S2 * 0.44, S2 * 0.68), (S2 * 0.74, S2 * 0.34)], fill=(14, 30, 10, 255), width=lw, joint="curve")
    elif tipo == "no":
        d.line([(S2 * 0.32, S2 * 0.32), (S2 * 0.68, S2 * 0.68)], fill=(255, 255, 255, 255), width=lw)
        d.line([(S2 * 0.68, S2 * 0.32), (S2 * 0.32, S2 * 0.68)], fill=(255, 255, 255, 255), width=lw)
    else:
        f = F(int(S2 * 0.6), 900)
        d.text((S2 / 2, S2 / 2 + S2 * 0.02), tipo, font=f, fill=(6, 22, 34, 255), anchor="mm")
    return abajo(im)


def flecha(tam=56, color=COL["cian"]):
    S2 = tam * SS
    im = Image.new("RGBA", (S2, S2), (0, 0, 0, 0))
    ImageDraw.Draw(im).line([(S2 * 0.2, S2 * 0.35), (S2 * 0.5, S2 * 0.68), (S2 * 0.8, S2 * 0.35)], fill=color + (255,),
                            width=int(S2 * 0.13), joint="curve")
    return abajo(im)


def bocadillo(w=300, h=220):
    W2, H2 = w * SS, h * SS
    m = Image.new("L", (W2, H2), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle([0, 0, W2 - 1, int(H2 * 0.78)], int(H2 * 0.2), fill=255)
    d.polygon([(W2 * 0.22, H2 * 0.7), (W2 * 0.45, H2 * 0.7), (W2 * 0.16, H2 * 0.99)], fill=255)
    im = con_mascara(grad_rgba(W2, H2, (250, 252, 255), (196, 208, 228)), m)
    d = ImageDraw.Draw(im)
    for k in range(3):
        cx = W2 * (0.3 + 0.2 * k)
        r = H2 * 0.07
        d.ellipse([cx - r, H2 * 0.39 - r, cx + r, H2 * 0.39 + r], fill=(30, 40, 66, 255))
    return abajo(im)


def chip(txt, tam=54, destacado=False, icono=None, max_w=820):
    t = texto(txt, tam, 820, COL["lima"] if destacado else COL["blanco"], max_w=max_w - (130 if icono else 60))
    iw = 96 if icono is not None else 0
    w = max(260, t.width + 70 + iw)
    h = max(116, t.height + 40)
    p = panel(w, h, 34, (48, 60, 92) if destacado else COL["panel0"], (26, 34, 58) if destacado else COL["panel1"],
              borde=COL["cian"] if destacado else (70, 84, 116), bw=4 if destacado else 2)
    if icono is not None:
        ic = icono.resize((72, int(72 * icono.height / icono.width)), Image.LANCZOS)
        p.alpha_composite(ic, (34, (h - ic.height) // 2))
    p.alpha_composite(t, (iw + (w - iw - t.width) // 2, (h - t.height) // 2))
    p = sombra(p, 18, (0, 14), 140)
    p = resplandor(p, COL["cian"], 22, 120) if destacado else p
    p.alto = h
    return p


def cabecera(num, titulo):
    b = insignia(str(num), 112)
    t = texto(titulo, 66 if len(titulo) <= 16 else 54, 900, COL["blanco"], max_w=800, borde=0)
    w = b.width + 26 + t.width
    h = max(b.height, t.height)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    im.alpha_composite(b, (0, (h - b.height) // 2))
    im.alpha_composite(t, (b.width + 26, (h - t.height) // 2))
    return sombra(im, 14, (0, 8), 150)


# ----------------------------------------------------------------------------- fondo
def fondo():
    bg = np.asarray(grad_rgba(W, H, COL["bg0"], COL["bg1"])).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    for (gx, gy, rad, col, k) in [(CX, 760, 620, COL["cian"], 0.16), (880, 1500, 520, (120, 80, 255), 0.10),
                                  (150, 260, 420, (0, 150, 255), 0.08)]:
        g = np.exp(-(((xx - gx) ** 2 + (yy - gy) ** 2) / (2 * rad ** 2)))[..., None] * k
        bg[..., :3] = bg[..., :3] * (1 - g) + np.array(col, np.float32) * g
    rng = np.random.default_rng(3)
    bg[..., :3] += rng.normal(0, 1.4, (H, W, 1))     # grano fino (evita bandas)
    return Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), "RGBA")


# ----------------------------------------------------------------------------- planos
CACHE = {}


def sp(clave, fn):
    if clave not in CACHE:
        CACHE[clave] = fn()
    return CACHE[clave]


def entra(t, t0, dur=0.28):
    return eback((t - t0) / dur)


def ruta_vertical(capa, t, pasos, y0, icono=None):
    """Chips de ruta que aparecen con la palabra; el último, destacado."""
    y = y0
    for i, (txt, ti) in enumerate(pasos):
        dest = i == len(pasos) - 1
        c = sp(("chip", txt, dest, icono is not None and i == 0), lambda: chip(txt, 54, dest, icono if i == 0 else None))
        k = entra(t, ti)
        alto = c.alto
        if k > 0:
            poner(capa, c, CX, y + alto / 2 + (1 - k) * 40, 0.86 + 0.14 * k, cl(k * 1.4))
        y += alto
        if i < len(pasos) - 1:
            f = sp("flecha", flecha)
            kf = entra(t, pasos[i + 1][1] - 0.12, 0.2)
            poner(capa, f, CX, y + 28, 1.0, cl(kf))
            y += 56


def plano_gancho_bateria(t, T0, T1):
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    u = (t - T0) / (T1 - T0)
    nivel = 0.42 - 0.32 * eo(u * 1.1)
    col = mezcla((255, 186, 60), COL["rojo"], cl(u * 1.6))
    b = bateria(nivel, col)
    b = resplandor(sombra(b, 24, (0, 20), 160), COL["rojo"], 40, int(90 + 80 * (0.5 + 0.5 * math.sin(t * 9))))
    poner(capa, b, CX, 740, 0.92 + 0.08 * eo(u * 3))
    l1 = sp("g1a", lambda: sombra(texto("TU iPHONE PIERDE", 92, 900, COL["blanco"], max_w=900), 16, (0, 10), 170))
    l2 = sp("g1b", lambda: resplandor(sombra(texto("BATERÍA", 150, 900, COL["rojo"], max_w=900), 16, (0, 10), 170), COL["rojo"], 30, 110))
    poner(capa, l1, CX, 300, 0.9 + 0.1 * eback(t / 0.25))
    poner(capa, l2, CX, 440, 0.94 + 0.06 * math.sin(t * 9) ** 2)
    fl = sp("fl_roja", lambda: flecha(90, COL["rojo"]))
    for j in range(2):
        fase = (t * 1.6 + j * 0.5) % 1.0
        poner(capa, fl, CX, 960 + fase * 90, 1.0, math.sin(math.pi * fase))
    return capa


def plano_gancho_tres(t, T0, T1):
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    tit = sp("g3tit", lambda: sombra(texto("3 AJUSTES QUE CASI NADIE REVISA", 84, 900, COL["blanco"], max_w=860), 16, (0, 10), 160))
    poner(capa, tit, CX, 300, 0.9 + 0.1 * eback((t - T0) / 0.3), cl((t - T0) / 0.15))
    iconos = [sp("eng160", lambda: engranaje(150)), sp("pin160", lambda: chincheta(160)), sp("tec", lambda: teclado(200, 108))]
    for i in range(3):
        ti = T0 + 0.18 + i * 0.22
        k = entra(t, ti)
        card = sp(("g3card", i), lambda: panel(250, 330, 40, borde=(80, 96, 130), bw=2))
        x = CX - 290 + i * 290
        y = 790 + (1 - k) * 60
        if k > 0:
            c = card.copy()
            ic = iconos[i]
            c.alpha_composite(ic, ((c.width - ic.width) // 2, 70 + (150 - ic.height) // 2))
            nb = sp(("n", i), lambda: insignia(str(i + 1), 74))
            c.alpha_composite(nb, ((c.width - nb.width) // 2, 236))
            poner(capa, sombra(c, 18, (0, 14), 150), x, y, 0.8 + 0.2 * k, cl(k * 1.5))
    return capa


def plano_ruta(num, titulo, pasos, icono_grande):
    def f(t, T0, T1):
        capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cab = sp(("cab", num), lambda: cabecera(num, titulo))
        poner(capa, cab, CX, 230, 0.9 + 0.1 * eback((t - T0) / 0.3), cl((t - T0) / 0.12))
        ig = sp(("ig", num), lambda: sombra(icono_grande(), 20, (0, 16), 150))
        poner(capa, ig, CX, 425 + 8 * math.sin(t * 2.6), 0.85 + 0.15 * eback((t - T0 - 0.05) / 0.35), cl((t - T0) / 0.2))
        ruta_vertical(capa, t, pasos, 545, None)
        return capa
    return f


APPS = [("Juego", (255, 120, 60), "triangulo", True), ("Tienda", (90, 120, 255), "cuadro", True),
        ("Mensajes", (52, 199, 89), "burbuja", False), ("Noticias", (240, 70, 110), "circulo", True)]


def plano_p1_interruptores(t, T0, T1):
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cab = sp(("cab", 1), lambda: cabecera(1, "SEGUNDO PLANO"))
    poner(capa, cab, CX, 230)
    pan = sp("p1panel", lambda: sombra(panel(840, 660, 46, borde=(80, 96, 130), bw=2), 24, (0, 18), 160))
    poner(capa, pan, CX, 790, 0.94 + 0.06 * eo((t - T0) / 0.3))
    sub = sp("p1sub", lambda: texto("Actualización en segundo plano", 40, 700, COL["gris"], max_w=760))
    poner(capa, sub, CX, 525)
    tiempos = [T0 + 0.35, T0 + 0.75, None, T0 + 1.15]
    for i, (nom, colr, gl, apagar) in enumerate(APPS):
        y = 640 + i * 140
        ic = sp(("app", i), lambda: icono_app(colr, gl, 96))
        poner(capa, ic, CX - 320, y)
        nt = sp(("appn", i), lambda: texto(nom, 50, 760, COL["blanco"], max_w=400))
        poner(capa, nt, CX - 250 + nt.width / 2, y)
        k = 1.0
        if apagar and tiempos[i] is not None:
            k = 1 - eo((t - tiempos[i]) / 0.22)
        kq = round(k * 12) / 12
        sw = sp(("sw", kq), lambda: interruptor(kq))
        poner(capa, sw, CX + 290, y)
        if i < 3:
            ln = sp("linea", lambda: Image.new("RGBA", (700, 2), (90, 104, 136, 160)))
            poner(capa, ln, CX + 20, y + 70)
    return capa


def plano_p2_opciones(t, T0, T1):
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cab = sp(("cab", 2), lambda: cabecera(2, "UBICACIÓN"))
    poner(capa, cab, CX, 230)
    t_siempre, t_cuando = tw("paso2", "Siempre"), tw("paso2", "Cuando")
    c1 = sp("op1", lambda: chip("Siempre", 66, False, None))
    k1 = entra(t, T0 + 0.05)
    tach = cl((t - t_siempre - 0.15) / 0.25)
    poner(capa, c1, CX, 610, (0.85 + 0.15 * k1) * (1 - 0.08 * tach), cl(k1 * 1.4) * (1 - 0.45 * tach))
    if tach > 0:
        no = sp("no", lambda: sombra(insignia("no", 96), 10, (0, 6), 140))
        poner(capa, no, CX + 230, 610, eback(tach / 0.9 if tach < 1 else 1))
        ln = sp("tachon", lambda: Image.new("RGBA", (380, 12), COL["rojo"] + (255,)))
        lw = int(380 * eo(tach))
        if lw > 4:
            poner(capa, ln.crop((0, 0, lw, 12)), CX - 190 + lw / 2, 610)
    k2 = entra(t, t_cuando - 0.05)
    if k2 > 0:
        fl = sp("flecha_g", lambda: flecha(84))
        poner(capa, fl, CX, 750, 1.0, cl(k2))
        c2 = sp("op2", lambda: chip("Cuando se use la app", 66, True, None))
        poner(capa, c2, CX, 900, 0.8 + 0.2 * k2, cl(k2 * 1.4))
        ok = sp("ok", lambda: sombra(insignia("ok", 104), 10, (0, 6), 140))
        poner(capa, ok, CX + 330, 830, eback(cl((t - t_cuando - 0.3) / 0.3)))
    pin = sp("pin_peq", lambda: sombra(chincheta(120), 16, (0, 12), 150))
    poner(capa, pin, CX, 420 + 6 * math.sin(t * 3), 1.0, 0.95)
    return capa


def plano_p3_oculto(t, T0, T1):
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    big = sp("tres_big", lambda: resplandor(insignia("3", 300), COL["cian"], 40, 170))
    poner(capa, big, CX, 620, 0.6 + 0.4 * eback((t - T0) / 0.3))
    tt = sp("oculto", lambda: sombra(texto("EL OCULTO", 120, 900, COL["lima"], max_w=900), 18, (0, 12), 170))
    poner(capa, tt, CX, 920, 0.7 + 0.3 * eback((t - T0 - 0.12) / 0.3), cl((t - T0 - 0.12) / 0.12))
    return capa


def plano_p3_interruptor(t, T0, T1):
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cab = sp(("cab", 3), lambda: cabecera(3, "VIBRACIÓN DEL TECLADO"))
    poner(capa, cab, CX, 230)
    t_off = tw("paso3", "vibración") + 0.2
    t_apple = tw("paso3", "propia")
    vib = 1 - cl((t - t_off) / 0.15)
    tec = sp("tec_g", lambda: sombra(teclado(560, 300), 22, (0, 18), 160))
    dx = vib * 7 * math.sin(t * 70)
    poner(capa, tec, CX + dx, 520)
    if vib > 0.02:
        ondas = sp("ondas", lambda: _ondas())
        poner(capa, ondas, CX, 520, 1.0 + 0.04 * math.sin(t * 20), vib)
    fila = sp("p3fila", lambda: sombra(panel(780, 150, 40, borde=(80, 96, 130), bw=2), 18, (0, 14), 150))
    poner(capa, fila, CX, 790)
    nt = sp("p3vib", lambda: texto("Vibración", 56, 800, COL["blanco"], max_w=400))
    poner(capa, nt, CX - 320 + nt.width / 2, 790)
    k = 1 - eo((t - t_off) / 0.22)
    kq = round(k * 12) / 12
    sw = sp(("swg", kq), lambda: interruptor(kq, 190, 112))
    poner(capa, sw, CX + 250, 790)
    ka = entra(t, t_apple - 0.1, 0.32)
    if ka > 0:
        nota = sp("nota", _nota_apple)
        poner(capa, nota, CX, 1010 + (1 - ka) * 50, 0.9 + 0.1 * ka, cl(ka * 1.4))
    return capa


def _ondas():
    S2 = 760 * SS
    im = Image.new("RGBA", (S2, 420 * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cy = 210 * SS
    for lado in (-1, 1):
        for j in range(3):
            r = (320 + 34 * j) * SS
            cx = S2 / 2
            bbox = [cx - r, cy - r * 0.62, cx + r, cy + r * 0.62]
            a0, a1 = (-25, 25) if lado == 1 else (155, 205)
            d.arc(bbox, a0, a1, fill=COL["cian"] + (230 - 60 * j,), width=9 * SS)
    return abajo(im)


def _nota_apple():
    t1 = texto("Apple lo avisa en su soporte:", 40, 700, COL["gris"], max_w=700)
    t2 = texto("puede afectar a la duración de la batería", 48, 850, COL["blanco"], max_w=700)
    w = max(t1.width, t2.width) + 80
    h = t1.height + t2.height + 64
    p = panel(w, h, 36, (54, 40, 36), (34, 24, 26), borde=(255, 170, 60), bw=3)
    p.alpha_composite(t1, ((w - t1.width) // 2, 26))
    p.alpha_composite(t2, ((w - t2.width) // 2, 30 + t1.height))
    return sombra(p, 18, (0, 14), 160)


def plano_cierre_bateria(t, T0, T1):
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    u = (t - T0) / (T1 - T0)
    nivel = 0.25 + 0.55 * eo(u * 1.4)
    b = bateria(nivel, COL["verde"], 520, 260)
    b = resplandor(sombra(b, 22, (0, 18), 160), COL["lima"], 36, 120)
    poner(capa, b, CX, 430, 0.9 + 0.1 * eback(u * 4))
    nombres = ["Segundo plano", "Ubicación", "Vibración del teclado"]
    for i, n in enumerate(nombres):
        ti = T0 + 0.3 + i * 0.35
        k = entra(t, ti)
        if k > 0:
            c = sp(("cierre", i), lambda: _fila_ok(n))
            poner(capa, c, CX + (1 - k) * 80, 700 + i * 150, 0.9 + 0.1 * k, cl(k * 1.4))
    return capa


def _fila_ok(n):
    ok = insignia("ok", 78)
    t = texto(n, 52, 800, COL["blanco"], max_w=600)
    w, h = 760, 124
    p = panel(w, h, 34, borde=(80, 96, 130), bw=2)
    p.alpha_composite(ok, (30, (h - ok.height) // 2))
    p.alpha_composite(t, (130, (h - t.height) // 2))
    return sombra(p, 16, (0, 12), 140)


def plano_cierre_pregunta(t, T0, T1):
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bo = sp("bocadillo", lambda: sombra(bocadillo(300, 220), 18, (0, 14), 160))
    poner(capa, bo, CX, 430 + 10 * math.sin(t * 3), 0.6 + 0.4 * eback((t - T0) / 0.35))
    q = sp("preg", lambda: sombra(texto("¿CUÁL TENÍAS ACTIVADO?", 92, 900, COL["lima"], max_w=880), 18, (0, 12), 170))
    poner(capa, q, CX, 700, 0.8 + 0.2 * eback((t - T0 - 0.1) / 0.3), cl((t - T0 - 0.1) / 0.12))
    for i in range(3):
        k = entra(t, T0 + 0.5 + i * 0.15)
        nb = sp(("nq", i), lambda: sombra(insignia(str(i + 1), 120), 14, (0, 10), 150))
        poner(capa, nb, CX - 200 + i * 200, 920, k)
    tc = sp("coment", lambda: texto("Dímelo en comentarios", 50, 700, COL["gris"], max_w=800))
    poner(capa, tc, CX, 1060, 1.0, cl((t - T0 - 1.0) / 0.3))
    return capa


# ----------------------------------------------------------------------------- plano de montaje
def plano():
    p1 = seg("paso1")["t0"]
    p2 = seg("paso2")["t0"]
    p3 = seg("paso3")["t0"]
    ci = seg("cierre")["t0"]
    c_ap = tw("paso1", "Apágala") - 0.08
    c_cambia = tw("paso2", "Cambia") - 0.1
    c_son = tw("paso3", "Sonidos") - 0.08
    c_quita = tw("paso3", "Quita") - 0.1
    c_cual = tw("cierre", "Cuál") - 0.1
    corte_tres = tw("gancho", "por") - 0.02
    return [
        ("gancho_bateria", 0.0, corte_tres, plano_gancho_bateria,
         "Titular «TU iPHONE PIERDE / BATERÍA» (rojo, latiendo) y batería 3D que baja de ámbar a rojo con flechas rojas de descarga"),
        ("gancho_tres", corte_tres, p1 - 0.04, plano_gancho_tres,
         "Título «3 AJUSTES QUE CASI NADIE REVISA» y tres tarjetas (engranaje, chincheta, teclado) numeradas 1-2-3 que entran en cascada"),
        ("p1_ruta", p1 - 0.04, c_ap, plano_ruta(1, "SEGUNDO PLANO", [("Ajustes", tw("paso1", "Ajustes")), ("General", tw("paso1", "General")),
                                                                ("Actualización en segundo plano", tw("paso1", "Actualización"))],
                                             lambda: engranaje(150)),
         "Cabecera «1 · SEGUNDO PLANO», engranaje y ruta Ajustes ▸ General ▸ Actualización en segundo plano: cada chip entra con su palabra"),
        ("p1_interruptores", c_ap, p2 - 0.04, plano_p1_interruptores,
         "Panel con 4 apps genéricas (Juego, Tienda, Mensajes, Noticias): se apagan Juego, Tienda y Noticias; Mensajes sigue activa"),
        ("p2_ruta", p2 - 0.04, c_cambia, plano_ruta(2, "UBICACIÓN", [("Privacidad y seguridad", tw("paso2", "Privacidad")),
                                                                    ("Localización", tw("paso2", "Localización"))],
                                                 lambda: chincheta(170)),
         "Cabecera «2 · UBICACIÓN», chincheta y ruta Privacidad y seguridad ▸ Localización"),
        ("p2_opciones", c_cambia, p3 - 0.04, plano_p2_opciones,
         "«Siempre» se tacha con una X roja; entra «Cuando se use la app» destacada con un check lima"),
        ("p3_oculto", p3 - 0.04, c_son, plano_p3_oculto,
         "Golpe de ritmo: un «3» enorme con resplandor y «EL OCULTO» en lima"),
        ("p3_ruta", c_son, c_quita, plano_ruta(3, "VIBRACIÓN DEL TECLADO", [("Sonidos y vibraciones", tw("paso3", "Sonidos")),
                                                                           ("Respuesta del teclado", tw("paso3", "Respuesta"))],
                                                lambda: teclado(270, 144)),
         "Cabecera «3 · VIBRACIÓN DEL TECLADO», teclado y ruta Sonidos y vibraciones ▸ Respuesta del teclado"),
        ("p3_interruptor", c_quita, ci - 0.04, plano_p3_interruptor,
         "Teclado vibrando con ondas cian; el interruptor «Vibración» se apaga y el teclado se queda quieto; entra la nota «Apple lo avisa en su soporte: puede afectar a la duración de la batería»"),
        ("cierre_bateria", ci - 0.04, c_cual, plano_cierre_bateria,
         "Batería verde que sube con resplandor lima y tres filas con check: Segundo plano, Ubicación, Vibración del teclado"),
        ("cierre_pregunta", c_cual, DUR + 0.01, plano_cierre_pregunta,
         "Bocadillo de comentario, «¿CUÁL TENÍAS ACTIVADO?» en lima, números 1-2-3 y «Dímelo en comentarios»"),
    ]


# ----------------------------------------------------------------------------- subtítulos
def dibujar_subs(img, t):
    b = next((b for b in TM["bloques"] if b["t0"] <= t < b["t1"]), None)
    if not b:
        return
    d = ImageDraw.Draw(img)
    f = F(78, 900)
    ws = [w["w"] for w in b["palabras"]]
    anchos = [d.textlength(x, font=f) for x in ws]
    esp = d.textlength(" ", font=f)
    lineas, cur, ac = [], [], 0
    for i, a in enumerate(anchos):
        if cur and ac + esp + a > 840:
            lineas.append(cur)
            cur, ac = [], 0
        cur.append(i)
        ac += (esp if len(cur) > 1 else 0) + a
    lineas.append(cur)
    pop = eback((t - b["t0"]) / 0.12, 1.4)
    act = max([i for i, w in enumerate(b["palabras"]) if w["t0"] - 0.02 <= t] or [0])
    y = 1228 if len(lineas) == 1 else 1190
    for ln in lineas:
        tot = sum(anchos[i] for i in ln) + esp * (len(ln) - 1)
        x = CX - tot / 2
        for i in ln:
            w = b["palabras"][i]
            activa = i == act
            col = COL["lima"] if activa else COL["blanco"]
            d.text((x, y + (1 - pop) * 14), ws[i], font=f, fill=col, stroke_width=8, stroke_fill=(0, 0, 0))
            x += anchos[i] + esp
        y += 96


# ----------------------------------------------------------------------------- render
def main():
    planos = plano()
    json.dump([{"id": p[0], "t0": round(p[1], 3), "t1": round(min(p[2], DUR), 3), "visual": p[4]} for p in planos],
              open(os.path.join(PROY, "plano.json"), "w"), ensure_ascii=False, indent=1)
    bg = fondo()
    n = int(math.ceil(DUR * FPS))
    out = os.path.join(PROY, "video_mudo.mp4")
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
                           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                           "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    stills = {round(x, 2) for x in [0.6, 2.6, 5.6, 7.9, 10.5, 13.0, 14.6, 16.8, 20.3, 23.2, 26.0]}
    os.makedirs(os.path.join(PROY, "stills"), exist_ok=True)
    for i in range(n):
        t = i / FPS
        pid, T0, T1, fn, _ = next(p for p in planos if p[1] <= t < p[2])
        capa = fn(t, T0, T1)
        u = cl((t - T0) / max(0.3, T1 - T0))
        esc = 1.0 + 0.045 * u + 0.07 * (1 - eo((t - T0) / 0.22)) * (1 if T0 > 0 else 0)
        dx = dy = 0.0
        if pid == "p3_oculto":
            sacude = max(0.0, 1 - (t - T0) / 0.5)
            dx, dy = 14 * sacude * math.sin(t * 90), 10 * sacude * math.cos(t * 77)
        M = cv2.getRotationMatrix2D((CX, 760), 0, esc)
        M[0, 2] += dx
        M[1, 2] += dy
        arr = cv2.warpAffine(np.asarray(capa), M, (W, H), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
        frame = bg.copy()
        frame.alpha_composite(Image.fromarray(arr, "RGBA"))
        dibujar_subs(frame, t)
        rgb = frame.convert("RGB")
        if round(t, 2) in stills or any(abs(t - s) < 0.5 / FPS for s in stills):
            rgb.save(os.path.join(PROY, "stills", "t%05.2f_%s.jpg" % (t, pid)), quality=88)
        ff.stdin.write(rgb.tobytes())
        if i % 90 == 0:
            print("frame", i, "/", n, pid, flush=True)
    ff.stdin.close()
    ff.wait()
    print("OK", out, n, "frames")


if __name__ == "__main__":
    main()
