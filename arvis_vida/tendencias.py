"""ARVIS LIFEHACKS · propuesta de temas con datos (02/12/2026, idea del playbook «Faceless YouTube» aplicada por orden de Aleksei).

Busca Shorts que consiguen muchas más visitas de las normales para el tamaño de su canal («outliers») en la API de
YouTube, por Make 8260190 (sin claves en el código; 2 créditos por llamada; claves fijas en el almacén 238309).

Flujo en el chat («ARVIS, propón temas»):
  1. python3 -m arvis_vida.tendencias busquedas ["consulta" …]   → 3 llamadas de búsqueda (claves temas-lh-1…3)
  2. data-store-records_list 238309 → guarda el JSON (o usa el archivo que da la herramienta)
  3. python3 -m arvis_vida.tendencias candidatos <volcado.json>  → filtra y da 2 llamadas de vídeos y 1 de canales
  4. data-store-records_list 238309 otra vez
  5. python3 -m arvis_vida.tendencias tabla <volcado.json>       → ranking de outliers (vistas / suscriptores)
ARVIS agrupa el ranking en 5 temas de la línea «de la vida», con una fuente oficial probable, y Aleksei elige.
Nunca se copian guiones, títulos ni imágenes de otros canales: solo se usa el TEMA como señal de interés.
"""
import datetime as dt
import json
import re
import sys

CANAL_PROPIO = "UC01n95p_Zd8vaWHl9HV-vxQ"
CONSULTAS = ["trucos de casa", "trucos limpieza hogar", "ahorrar luz casa"]
# Fuera de la línea «de la vida» (juegos, deporte, belleza, manualidades, humor, otros países, ventas…)
FUERA = re.compile(
    r"minecraft|roblox|gta|f[úu]tbol|neymar|mu[ñn]eca|manualidades|craft|\bart\b|pringle|cabello|hair|belleza|\bpiel\b|outfit|"
    r"yoy[óo]|perro|disfra|chiste|viejito|pap[áa] quiso|colombia|m[ée]xic|argentin|mini ?split|latinosenusa|\bcoche\b|"
    r"placas solares|panel(es)? solar|negocio|asado|esposo|aburrido|cosas que todos|refri\b|heladera|lavarropas|estufa|"
    r"mercadona|coca[- ]?cola|pepsi", re.I)
SEP_TITULOS = " ¦ "
MIN_VISTAS, MIN_RATIO, MAX_SEG = 20000, 3.0, 180   # 180 s = duración máxima de un Short


def _llamada(url, clave, qs):
    return {"url": url, "method": "GET", "key": clave, "qs": [{"key": k, "value": str(v)} for k, v in qs]}


def busquedas(consultas=None, hoy=None, dias=90):
    hoy = hoy or dt.date.today()
    desde = (hoy - dt.timedelta(days=dias)).strftime("%Y-%m-%dT00:00:00Z")
    out = []
    for i, q in enumerate((consultas or CONSULTAS)[:3], 1):
        out.append(_llamada("/v3/search", "temas-lh-%d" % i, [
            ("part", "snippet"), ("q", q), ("type", "video"), ("videoDuration", "short"), ("regionCode", "ES"),
            ("relevanceLanguage", "es"), ("order", "viewCount"), ("publishedAfter", desde), ("maxResults", 50)]))
    return out


def _registros(ruta):
    """Acepta el JSON de data-store-records_list tal cual o el archivo que guarda la herramienta ([{type, text}])."""
    raw = json.load(open(ruta, encoding="utf-8"))
    if isinstance(raw, list) and raw and isinstance(raw[0], dict) and raw[0].get("type") == "text":
        raw = json.loads(raw[0]["text"])
    return {r["key"]: r.get("data", {}) for r in raw}


def _lista(d, campo, sep=","):
    v = d.get(campo) or ""
    return v.split(sep) if v else []


def candidatos(regs):
    vistos = {}
    for i in (1, 2, 3):
        d = regs.get("temas-lh-%d" % i)
        if not d:
            continue
        vids, tits, chs = _lista(d, "vidList"), _lista(d, "titlesList", SEP_TITULOS), _lista(d, "chanList")
        if not (len(vids) == len(tits) == len(chs)):
            continue  # un título con «¦» descuadra la lista: se descarta esa búsqueda
        for v, t, c in zip(vids, tits, chs):
            if v and v not in vistos and c != CANAL_PROPIO and not FUERA.search(t):
                vistos[v] = {"t": t.strip(), "c": c, "q": i}
    return vistos


def llamadas_detalle(cands):
    ids = list(cands)[:100]
    canales = sorted({x["c"] for x in cands.values()})[:50]
    out = [_llamada("/v3/videos", "temas-lh-v%d" % (n + 1), [("part", "statistics,snippet,contentDetails"),
                                                               ("id", ",".join(ids[n * 50:(n + 1) * 50]))])
           for n in range((len(ids) + 49) // 50)]
    if canales:
        out.append(_llamada("/v3/channels", "temas-lh-c", [("part", "statistics,snippet"), ("id", ",".join(canales))]))
    return out


def _seg(iso):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", iso or "")
    return None if not m else int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)


def tabla(regs, cands=None, min_vistas=MIN_VISTAS, min_ratio=MIN_RATIO, max_seg=MAX_SEG):
    cands = cands if cands is not None else candidatos(regs)
    stats = {}
    for k in ("temas-lh-v1", "temas-lh-v2"):
        d = regs.get(k) or {}
        ids, vw, du, pb, ch = (_lista(d, c) for c in ("ids", "viewsList", "durList", "pubList", "chanList"))
        for i, v in enumerate(ids):
            stats[v] = {"vistas": int(vw[i] or 0) if i < len(vw) else 0, "seg": _seg(du[i] if i < len(du) else ""),
                        "fecha": (pb[i] if i < len(pb) else "")[:10], "canal_id": ch[i] if i < len(ch) else ""}
    c = regs.get("temas-lh-c") or {}
    cids, subs, nombres = _lista(c, "ids"), _lista(c, "subsList"), _lista(c, "titlesList", SEP_TITULOS)
    canal = {cid: {"subs": int(subs[i]) if i < len(subs) and subs[i] else None,
                   "nombre": nombres[i] if len(nombres) == len(cids) else ""} for i, cid in enumerate(cids)}
    filas = []
    for v, x in cands.items():
        s = stats.get(v)
        if not s:
            continue
        ch = canal.get(s["canal_id"] or x["c"], {})
        sub = ch.get("subs")
        ratio = round(s["vistas"] / sub, 1) if sub else None
        fila = {"id": v, "titulo": x["t"], "vistas": s["vistas"], "suscriptores": sub, "ratio": ratio, "seg": s["seg"],
                "fecha": s["fecha"], "canal": ch.get("nombre", ""), "url": "https://youtube.com/shorts/" + v}
        fila["outlier"] = bool(ratio and ratio >= min_ratio and s["vistas"] >= min_vistas and (s["seg"] or 0) <= max_seg)
        filas.append(fila)
    filas.sort(key=lambda f: (not f["outlier"], -(f["ratio"] or 0)))
    return filas


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    cmd = argv[0]
    if cmd == "busquedas":
        print(json.dumps(busquedas(argv[1:] or None), ensure_ascii=False))
    elif cmd == "candidatos":
        cands = candidatos(_registros(argv[1]))
        print(json.dumps({"candidatos": len(cands), "llamadas": llamadas_detalle(cands)}, ensure_ascii=False))
    elif cmd == "tabla":
        filas = tabla(_registros(argv[1]))
        out = [f for f in filas if f["outlier"]][:int(argv[2]) if len(argv) > 2 else 15]
        print(json.dumps({"outliers": len([f for f in filas if f["outlier"]]), "analizados": len(filas), "top": out},
                         ensure_ascii=False, indent=0))
    else:
        print("órdenes: busquedas · candidatos <volcado> · tabla <volcado> [n]")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
