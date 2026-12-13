"""ARVIS VIDA · fondos pintados con Krea AI (módulo OPCIONAL, rama `krea`, 13/12/2026).

Krea solo pinta ESCENARIOS DE FONDO. Guion, voz, música, subtítulos, cámara, QC y publicación siguen igual.
Si falta la imagen, o este módulo falla, el motor usa el escenario SVG de siempre (clave «fondo»): nunca es una dependencia.

Reglas (orden de Aleksei del 13/12/2026, «Integración Krea AI»):
- Solo el plan GRATIS de Krea, conectado por OAuth (unidades diarias). Nunca token de API (se cobra de un saldo de pago),
  nunca compras, packs ni suscripciones. Si algo pide pagar: no se hace y se busca la alternativa gratis (el SVG).
- Herramientas de Krea permitidas: get_balance, list_models, get_model_schema, generate_image (SIEMPRE antes con
  preflight: true), get_job y cancel_job. Solo se gastan unidades GRATIS: las compradas no se tocan nunca. Nada de vídeo, 3D, audio, mejora de vídeo, agente, bots ni node apps.
- Tope: TOPE_UNIDADES y TOPE_IMAGENES por día (día UTC). Cada imagen se presupuesta con preflight y se anota aquí.
- Estilo no realista (volumen 3D suave, como los aparatos de ARVIS), sin personas, sin texto, sin marcas: no es contenido
  sintético realista, así que no cambia la declaración de Make 8260243.
- Cada fondo se genera UNA vez y se reutiliza (biblioteca): da coherencia visual entre Shorts y ahorra unidades.
- Calidad antes que cantidad: un fondo entra en la biblioteca solo si se ve bien en la hoja de revisión.

Flujo para el agente (chat o tarea programada; la parte mecánica la hace este módulo):
  1. python3 -m arvis_vida.krea plan guiones_vida/SH-0NN/guion.json   → fondos que faltan, con su prompt y el presupuesto
  2. Krea · generate_image con el «input» del plan y preflight: true  → coste en unidades (no crea trabajo)
  3. Krea · get_balance; python3 -m arvis_vida.krea puede <unidades> --libres <compute_units.free> → ok / motivo
  4. Krea · generate_image (mismo modelo y prompt) → get_job hasta terminar → descargar la imagen
  5. python3 -m arvis_vida.krea importar <nombre> <archivo> --job <id> --modelo <m> --unidades <n>
  6. python3 -m arvis_vida.krea hoja                                    → revisar la biblioteca antes de montar
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys

from PIL import Image

from . import fondos

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIBLIOTECA = os.environ.get("ARVIS_KREA_BIBLIOTECA") or os.path.join(RAIZ, "activos_ia", "fondos")   # la variable solo para pruebas
USO = os.path.join(RAIZ, "estado", "krea_uso.json")

TOPE_UNIDADES = 90            # de las 100 diarias del plan gratis: deja margen para errores de redondeo del presupuesto
TOPE_IMAGENES = 5             # calidad antes que cantidad
# Costes medidos con preflight el 13/12/2026 (9:16, 1K): Krea 2 Medium 9 · Krea 2 Turbo 2 · Krea 3 ~17,8 (2K: ~35,6).
# 1K basta: el motor desenfoca el fondo (profundidad de campo) y lo escala a 1242×2208.
MODELO = "krea/krea-2/medium"  # id MCP (sin el prefijo «image/» de la API REST); «expressive illustrations», 9 unidades
MODELOS_PERMITIDOS = ("krea/krea-2/medium", "krea/krea-2/medium-turbo", "krea/krea-3", "krea/krea-2/large")
SEMILLA = 4242                # misma semilla en toda la serie: coherencia
# Referencia de estilo: el primer fondo aprobado (despensa_krea_01, 13/12/2026). Krea la lee desde su propio servidor.
REFERENCIA_ESTILO = {"url": "https://gen.krea.ai/images/provenance/14cf382a-7fb4-4636-a6af-932c60b696a2/0-7412543694e8.png",
                     "strength": 0.35}
HERRAMIENTAS_PERMITIDAS = ("get_balance", "list_models", "get_model_schema", "generate_image", "get_job", "cancel_job")
ESTILO_VERSION = "krea-fondos-1"
NOMBRE_OK = re.compile(r"^[a-z0-9_]{3,40}$")

ESTILO = ("vertical 9:16 background plate for a short video, soft 3D clay render, rounded shapes, smooth matte materials, "
          "soft pastel palette, soft global illumination, gentle depth of field, tidy and cozy, eye-level view, "
          "a clear empty countertop or floor across the lower 40 percent and empty space in the center for objects, "
          "no people, no hands, no text, no letters, no logos, no brands, stylized illustration, not photorealistic")
NEGATIVO = ("people, person, hands, face, text, letters, words, numbers, logo, watermark, signature, brand, "
            "photorealistic, photo, clutter, dark, scary, blurry objects in the center")

# Descripción por defecto de cada escenario SVG (la encimera / el suelo por debajo de y≈0,60, como en fondos.py)
DESCRIPCIONES = {
    "cocina": "a small cozy kitchen, cabinets and a window with daylight in the background, countertop across the lower third",
    "lavadero": "a bright laundry room, shelves and a washing machine area in the background, counter across the lower third",
    "bano": "a clean bathroom with soft tiles, mirror in the background, sink counter across the lower third",
    "salon": "a cozy living room, sofa and plant in the background, low wooden table across the lower third",
    "dormitorio": "a calm bedroom, bed and lamp in the background, nightstand surface across the lower third",
    "despensa": "a pantry with wooden shelves and jars in the background, shelf surface across the lower third",
    "estudio": "a minimal studio backdrop, soft gradient wall, simple rounded floor platform in the lower third",
}


# ------------------------------------------------------------------ biblioteca
def _rutas(nombre):
    return os.path.join(BIBLIOTECA, nombre + ".jpg"), os.path.join(BIBLIOTECA, nombre + ".json")


def existe(nombre):
    """True si el fondo está en la biblioteca (acepta None o nombres inválidos: devuelve False)."""
    if not isinstance(nombre, str) or not NOMBRE_OK.match(nombre):
        return False
    return os.path.exists(_rutas(nombre)[0])


def biblioteca():
    if not os.path.isdir(BIBLIOTECA):
        return []
    res = []
    for f in sorted(os.listdir(BIBLIOTECA)):
        if f.endswith(".json"):
            try:
                m = json.load(open(os.path.join(BIBLIOTECA, f), encoding="utf-8"))
            except Exception:
                continue
            if existe(m.get("nombre")):
                res.append(m)
    return res


def _cubrir(img, w, h):
    """Recorta al centro para la proporción w:h y escala a w×h (sin deformar)."""
    iw, ih = img.size
    r = w / h
    if iw / ih > r:
        nw = int(round(ih * r))
        img = img.crop(((iw - nw) // 2, 0, (iw - nw) // 2 + nw, ih))
    else:
        nh = int(round(iw / r))
        img = img.crop((0, (ih - nh) // 2, iw, (ih - nh) // 2 + nh))
    return img.resize((w, h), Image.LANCZOS)


def importar(nombre, archivo, job=None, modelo=MODELO, unidades=None, prompt=None, descripcion=None):
    """Normaliza la imagen descargada de Krea (RGB, 1242×2208 como los escenarios SVG) y la guarda con sus datos."""
    if not NOMBRE_OK.match(nombre or ""):
        raise ValueError("nombre no válido «%s» (a-z, 0-9 y _; 3-40 caracteres)" % nombre)
    if modelo not in MODELOS_PERMITIDOS:
        raise ValueError("modelo no permitido «%s»" % modelo)
    img = Image.open(archivo).convert("RGB")
    if min(img.size) < 512:
        raise ValueError("imagen demasiado pequeña (%dx%d)" % img.size)
    aviso = None
    if abs(img.size[0] / img.size[1] - fondos.BW / fondos.BH) > 0.08:
        aviso = "la imagen no es vertical 9:16 (%dx%d): se ha recortado al centro" % img.size
    img = _cubrir(img, fondos.BW, fondos.BH)
    os.makedirs(BIBLIOTECA, exist_ok=True)
    jpg, meta = _rutas(nombre)
    img.save(jpg + ".part.jpg", quality=90, optimize=False)
    os.replace(jpg + ".part.jpg", jpg)
    datos = {
        "nombre": nombre, "archivo": os.path.relpath(jpg, RAIZ), "sha256": hashlib.sha256(open(jpg, "rb").read()).hexdigest(),
        "origen": "Krea AI · plan gratis por OAuth", "modelo": modelo, "job": job, "unidades": unidades,
        "prompt": prompt, "descripcion": descripcion, "estilo": ESTILO_VERSION,
        "fecha": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "licencia": "pendiente de confirmar en los términos de Krea antes de monetizar (README_KREA.md)",
    }
    json.dump(datos, open(meta, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if job and unidades is not None and not any(t.get("job") == job for t in _uso()["trabajos"]):
        registrar({"job": job, "modelo": modelo, "unidades": unidades, "nombre": nombre, "estado": "ok"})
    return {"ok": True, "fondo": datos["archivo"], "aviso": aviso}


_CAPA = {}


def _capa_legibilidad():
    """Las mismas capas que llevan los escenarios SVG (viñeta y degradados arriba/abajo para el título y los
    subtítulos): así un fondo de Krea se ve como de la misma familia y el texto se sigue leyendo."""
    if "c" not in _CAPA:
        from . import activos
        _CAPA["c"] = activos.svg_a_png(fondos._svg(""), fondos.BW, fondos.BH)
    return _CAPA["c"]


def fondo(nombre):
    """Image RGB de 1242×2208 lista para el motor (lanza excepción si no existe: el motor cae al SVG)."""
    img = Image.open(_rutas(nombre)[0]).convert("RGB")
    if img.size != (fondos.BW, fondos.BH):
        img = _cubrir(img, fondos.BW, fondos.BH)
    base = img.convert("RGBA")
    base.alpha_composite(_capa_legibilidad())
    return base.convert("RGB")


def resolver(escena, semilla=0):
    """Fondo de una escena: el de Krea si está en la biblioteca; si no (o si falla), el escenario SVG de siempre.
    Devuelve (Image RGB, clave de caché)."""
    ia = escena.get("fondo_ia")
    if existe(ia):
        try:
            return fondo(ia), ("ia", ia)
        except Exception as ex:  # imagen dañada: nunca bloquea el montaje
            print("AVISO krea: fondo «%s» no se pudo usar (%s); se usa el SVG" % (ia, str(ex)[:80]), file=sys.stderr)
    nombre = escena.get("fondo", "estudio")
    return fondos.fondo(nombre, semilla), (nombre, semilla)


def unir_capturas(arriba, abajo, ancho, alto, destino):
    """Plan B si el entorno no puede descargar de gen.krea.ai: abrir la imagen en un navegador a tamaño natural (clic),
    capturar en PNG arriba (Inicio) y abajo (Fin) y unirlas. Comprueba que el solape coincide píxel a píxel."""
    import numpy as np
    t = np.asarray(Image.open(arriba).convert("RGB")).astype(int)
    b = np.asarray(Image.open(abajo).convert("RGB")).astype(int)
    fondo_pag = t[t.shape[0] // 2, 2]
    cols = np.where(np.abs(t[t.shape[0] // 2] - fondo_pag).sum(1) > 6)[0]
    x0 = int(cols.min())
    vh = t.shape[0]
    off = alto - vh
    if off < 0 or off > vh:
        raise ValueError("la imagen debe caber en dos capturas (alto %d, ventana %d)" % (alto, vh))
    dif = float(np.abs(t[off:vh, x0:x0 + ancho] - b[0:vh - off, x0:x0 + ancho]).mean())
    if dif > 1.0:
        raise ValueError("las capturas no encajan (diferencia %.2f): repite con la imagen a tamaño natural" % dif)
    out = np.zeros((alto, ancho, 3), np.uint8)
    out[:vh] = t[:, x0:x0 + ancho]
    out[vh:] = b[vh - off:, x0:x0 + ancho]
    Image.fromarray(out).save(destino)
    return {"ok": True, "archivo": destino, "x0": x0, "solape_diferencia": dif}


# ------------------------------------------------------------------ prompts
def prompt(descripcion):
    return "%s. %s" % (descripcion.strip().rstrip("."), ESTILO)


def entrada(descripcion, modelo=MODELO):
    """«input» listo para Krea · generate_image (primero con preflight: true)."""
    if modelo.startswith("krea/krea-2"):
        return {"prompt": prompt(descripcion), "aspect_ratio": "9:16", "resolution": "1K", "seed": SEMILLA,
                "creativity": "low", "image_style_references": [dict(REFERENCIA_ESTILO)]}
    return {"prompt": prompt(descripcion), "negative_prompt": NEGATIVO, "aspect_ratio": "9:16", "resolution": "1K",
            "seed": SEMILLA, "image_urls": [REFERENCIA_ESTILO["url"]]}


def descripcion_de(escena):
    return (escena.get("fondo_ia_desc") or DESCRIPCIONES.get(escena.get("fondo", "estudio")) or DESCRIPCIONES["estudio"]).strip()


# ------------------------------------------------------------------ consumo de unidades
def _hoy():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")


def _uso():
    try:
        u = json.load(open(USO, encoding="utf-8"))
    except Exception:
        u = {}
    u.setdefault("tope_unidades", TOPE_UNIDADES)
    u.setdefault("tope_imagenes", TOPE_IMAGENES)
    u.setdefault("trabajos", [])
    return u


def _guardar_uso(u):
    os.makedirs(os.path.dirname(USO), exist_ok=True)
    u["trabajos"] = u["trabajos"][-200:]          # el estado del repo es público y pequeño: solo lo reciente
    json.dump(u, open(USO + ".part", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(USO + ".part", USO)


def restante(dia=None):
    u = _uso()
    dia = dia or _hoy()
    hoy = [t for t in u["trabajos"] if t.get("dia") == dia and t.get("estado") != "cancelado"]
    gastadas = sum(float(t.get("unidades") or 0) for t in hoy)
    return {"dia_utc": dia, "unidades": round(min(u["tope_unidades"], TOPE_UNIDADES) - gastadas, 2),
            "imagenes": min(u["tope_imagenes"], TOPE_IMAGENES) - len(hoy), "gastadas_hoy": round(gastadas, 2)}


def puede(unidades, libres=None):
    """¿Cabe una imagen de este coste (el de preflight) en el tope de hoy? «libres» = compute_units.free de get_balance:
    las unidades COMPRADAS nunca se gastan, así que si las gratis no llegan, no se genera."""
    try:
        unidades = float(unidades)
    except (TypeError, ValueError):
        return False, "coste desconocido: haz antes generate_image con preflight: true"
    if libres is None:
        return False, "falta el saldo gratis: llama a get_balance y pasa compute_units.free (--libres)"
    if float(libres) < unidades:
        return False, "no quedan unidades GRATIS suficientes (%.1f < %.1f): las compradas no se tocan" % (float(libres), unidades)
    r = restante()
    if unidades <= 0:
        return True, "sin coste según el presupuesto"
    if r["imagenes"] <= 0:
        return False, "tope de %d imágenes hoy (día UTC %s)" % (TOPE_IMAGENES, r["dia_utc"])
    if unidades > r["unidades"]:
        return False, "no cabe: %.1f unidades y quedan %.1f hoy" % (unidades, r["unidades"])
    return True, "cabe: quedarán %.1f unidades y %d imágenes" % (r["unidades"] - unidades, r["imagenes"] - 1)


def registrar(trabajo):
    """Anota un trabajo de Krea: {job, modelo, unidades, nombre, estado: ok|fallido|cancelado}."""
    u = _uso()
    t = dict(trabajo)
    t.setdefault("dia", _hoy())
    t.setdefault("hora", dt.datetime.now(dt.timezone.utc).strftime("%H:%M"))
    u["trabajos"].append(t)
    _guardar_uso(u)
    return restante(t["dia"])


# ------------------------------------------------------------------ plan para un guion
def plan(guion):
    g = json.load(open(guion, encoding="utf-8")) if isinstance(guion, str) else guion
    vistos, listos, faltan = set(), [], []
    for i, e in enumerate(g.get("escenas", [])):
        n = e.get("fondo_ia")
        if not n or n in vistos:
            continue
        vistos.add(n)
        if not NOMBRE_OK.match(n):
            faltan.append({"escena": i + 1, "nombre": n, "error": "nombre no válido"})
        elif existe(n):
            listos.append(n)
        else:
            d = descripcion_de(e)
            faltan.append({"escena": i + 1, "nombre": n, "descripcion": d, "respaldo_svg": e.get("fondo", "estudio"),
                           "modelo": MODELO, "input": entrada(d)})
    r = restante()
    return {"guion": g.get("id"), "listos": listos, "faltan": faltan, "presupuesto_hoy": r,
            "se_pueden_generar_hoy": max(0, min(len(faltan), r["imagenes"])),
            "nota": "Si un fondo no se genera hoy, el Short se monta igual con su escenario SVG («respaldo_svg»)."}


def hoja(destino="/tmp/krea_biblioteca.jpg"):
    items = biblioteca()
    if not items:
        return {"ok": False, "motivo": "biblioteca vacía"}
    w, h = 270, 480
    cols = min(6, len(items))
    filas = (len(items) + cols - 1) // cols
    from PIL import ImageDraw
    s = Image.new("RGB", (cols * w, filas * (h + 22)), (20, 20, 20))
    d = ImageDraw.Draw(s)
    for i, m in enumerate(items):
        x, y = (i % cols) * w, (i // cols) * (h + 22)
        s.paste(fondo(m["nombre"]).resize((w, h)), (x, y + 22))
        d.text((x + 4, y + 5), m["nombre"], fill=(255, 230, 0))
    s.save(destino, quality=85)
    return {"ok": True, "hoja": destino, "fondos": len(items)}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="arvis_vida.krea", description="Fondos de Krea para ARVIS VIDA (opcional, solo plan gratis)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan").add_argument("guion")
    pu = sub.add_parser("puede")
    pu.add_argument("unidades")
    pu.add_argument("--libres", type=float, help="compute_units.free de get_balance (obligatorio)")
    sub.add_parser("restante")
    r = sub.add_parser("registrar")
    r.add_argument("json", help='{"job": "…", "modelo": "…", "unidades": 18, "nombre": "…", "estado": "ok|fallido|cancelado"}')
    i = sub.add_parser("importar")
    i.add_argument("nombre")
    i.add_argument("archivo")
    i.add_argument("--job")
    i.add_argument("--modelo", default=MODELO)
    i.add_argument("--unidades", type=float)
    i.add_argument("--prompt")
    i.add_argument("--descripcion")
    p = sub.add_parser("prompt")
    p.add_argument("descripcion")
    u = sub.add_parser("unir")
    for x in ("arriba", "abajo"):
        u.add_argument(x)
    u.add_argument("ancho", type=int)
    u.add_argument("alto", type=int)
    u.add_argument("destino")
    sub.add_parser("biblioteca")
    sub.add_parser("hoja")
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        out = plan(a.guion)
    elif a.cmd == "puede":
        ok, motivo = puede(a.unidades, a.libres)
        out = {"ok": ok, "motivo": motivo}
    elif a.cmd == "restante":
        out = restante()
    elif a.cmd == "registrar":
        out = registrar(json.loads(a.json))
    elif a.cmd == "importar":
        out = importar(a.nombre, a.archivo, a.job, a.modelo, a.unidades, a.prompt, a.descripcion)
    elif a.cmd == "prompt":
        out = {"modelo": MODELO, "input": entrada(a.descripcion)}
    elif a.cmd == "unir":
        out = unir_capturas(a.arriba, a.abajo, a.ancho, a.alto, a.destino)
    elif a.cmd == "biblioteca":
        out = biblioteca()
    else:
        out = hoja()
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if not (isinstance(out, dict) and out.get("ok") is False) else 1


if __name__ == "__main__":
    sys.exit(main())
