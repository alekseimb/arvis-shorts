# ARVIS VIDA · fondos con Krea AI (rama `krea`, 13/12/2026)

Módulo **opcional** que permite usar escenarios de fondo pintados con Krea AI (servidor MCP oficial `https://api.krea.ai/mcp`).
Krea solo aporta los fondos; guion, voz, música, subtítulos, cámara, QC 22/22, rúbrica ≥ 85 y publicación (Make 8260243)
no cambian. Si falta una imagen o algo falla, el motor usa el escenario SVG de siempre.

**Estado:** rama `krea`, **sin fusionar** en `vida`. La tarea programada «ARVIS LIFEHACKS» no la usa y no tiene el conector
de Krea: no puede gastar unidades.

## Reglas
- **Solo el plan gratis**, conectado por **OAuth** (100 unidades al día). **Nunca** token de API (se cobra de un saldo de API
  de pago), compras, packs ni suscripciones. Si algo exige pagar, se usa el escenario SVG.
- **Solo unidades GRATIS.** La cuenta tiene además 100 unidades compradas (13/12/2026): no se tocan. Antes de generar,
  `get_balance` y `krea puede <coste> --libres <compute_units.free>`. Comprobado: Krea gasta primero las gratis (100 → 91 → 82).
- **Herramientas de Krea permitidas:** `get_balance`, `list_models`, `get_model_schema`, `generate_image` (siempre antes con
  `preflight: true`), `get_job`, `cancel_job` (los trabajos cancelados no se cobran). Nada de vídeo, 3D, audio, agente, bots,
  node apps, Ad Studio, Drama Studio, Motion ni `show_plans_and_packs`.
- **Modelo:** `krea/krea-2/medium`, 9:16, 1K, semilla 4242, referencia de estilo = `despensa_krea_01` (fuerza 0,35).
  Costes medidos con preflight el 13/12: Krea 2 Medium **9**, Krea 2 Turbo 2, Krea 3 ~17,8 (2K ~35,6). 1K basta porque el
  motor desenfoca el fondo.
- **Tope diario** (día UTC): 90 unidades y 5 imágenes (`arvis_vida/krea.py`, no se puede subir desde el estado).
- **Estilo fijo** (`krea.ESTILO`, versión `krea-fondos-1`): volumen 3D suave, pastel, sin personas, texto ni marcas, no
  realista. Así casa con los aparatos de ARVIS y no es contenido sintético realista (Make declara `containsSyntheticMedia: false`).
- **Biblioteca reutilizable** (`activos_ia/fondos/`): cada fondo se genera una vez y se reutiliza. Da coherencia y ahorra unidades.
- **Licencia:** confirmar en los términos de Krea que el plan gratis permite uso comercial **antes de monetizar** Shorts con estos fondos.

## En el guion
```json
{"beat": "tutorial", "fondo": "cocina", "fondo_ia": "cocina_krea_01",
 "fondo_ia_desc": "a small cozy kitchen with a window, countertop across the lower third", ...}
```
- `fondo` (SVG) sigue siendo obligatorio: es el respaldo.
- `fondo_ia`: nombre en la biblioteca (a-z, 0-9, _). Si aún no existe, el validador da un **aviso** (no un error) y se monta con el SVG.
- `fondo_ia_desc` (opcional): qué debe verse. Si no está, se usa la descripción por defecto del escenario SVG.

## Flujo (agente en el chat)
```bash
python3 -m arvis_vida.krea plan guiones_vida/SH-0NN/guion.json   # fondos que faltan + prompt + presupuesto de hoy
#   Krea · generate_image {model, input del plan, preflight: true} → coste en unidades, no crea trabajo
#   Krea · get_balance → compute_units.free
python3 -m arvis_vida.krea puede <unidades> --libres <free>      # ¿cabe en el tope de hoy y en las unidades gratis?
#   Krea · generate_image (igual, sin preflight) → get_job hasta terminar → descargar la imagen de gen.krea.ai
#   (plan B si gen.krea.ai no está permitido: abrir la URL en un navegador, clic para tamaño natural, captura PNG
#    con Inicio y con Fin, y `python3 -m arvis_vida.krea unir arriba.png abajo.png 768 1376 /tmp/img.png`)
python3 -m arvis_vida.krea importar cocina_krea_01 /tmp/img.png --job <id> --unidades <n> --prompt "<prompt>"
python3 -m arvis_vida.krea hoja                                  # revisar la biblioteca (/tmp/krea_biblioteca.jpg)
python3 -m arvis_vida.producir guiones_vida/SH-0NN/guion.json --out out/SH-0NN --publicados titulos.json
```
Si un trabajo falla: `python3 -m arvis_vida.krea registrar '{"job": "…", "unidades": 0, "estado": "fallido"}'`.

## Pruebas (13/12/2026)
- `pytest tests/test_vida.py tests/test_ops.py tests/test_sonda.py tests/test_v5.py tests/test_krea.py` → 44 correctas (34 de antes + 10 nuevas).
- Biblioteca: `despensa_krea_01` y `cocina_krea_01` (Krea 2 Medium, 9 unidades cada una, 18 en total, de las gratis).
- **Piloto SH-043 con fondos de Krea** en 4 de 7 escenas: QC 22/22, sonda sin graves, retención 87, 27,7 s. La versión SVG
  del mismo guion también da 22/22. No se ha subido a YouTube.
- Sin `fondo_ia`, el fondo es idéntico píxel a píxel al de antes.

## Pendiente (lo hace Aleksei)
1. Terminar la conexión de Krea en claude.ai (OAuth, espacio del plan gratis) y limitar sus herramientas a las permitidas.
2. Permitir **`gen.krea.ai`** (de ahí se descargan las imágenes) en Ajustes › Capacidades. El 13/12 seguía dando 403 en
   esta sesión, tanto en la nube como en el PC; puede que el cambio solo valga para sesiones nuevas. Mientras tanto, plan B
   con el navegador (arriba).
3. Confirmar la licencia comercial del plan gratis.

## Al fusionar en `vida` (solo con el sí de Aleksei)
- Cambia `huella_motor` (este módulo forma parte del motor). Un Short aprobado con la huella antigua pedirá el sí otra vez
  (el modo C ya lo gestiona). Mejor fusionar cuando no haya Shorts en fase 5 o 6.
- Dar Krea a la tarea programada es un cambio de la tarea: también requiere su sí.
