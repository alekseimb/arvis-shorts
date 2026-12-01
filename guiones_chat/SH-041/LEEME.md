# SH-041 · «3 ajustes del iPhone que te roban batería» (01/12/2026)

Producido en el chat del Proyecto ARVIS con un motor propio (no `arvis_vida`), por orden de Aleksei (T-006).
Subido en PRIVADO sin franja el 01/12/2026 (YouTube NwUNI3AYQh8). Sin MP4 aquí (nunca se guardan vídeos en el repo).

Volver a montarlo igual (la voz está en `voz_cache/`, así que sale idéntica):
```
python3 src/voz_subs.py <carpeta> 1.0     # voz + tiempos + SRT/ASS (usa voz_cache)
python3 src/render.py <carpeta>           # vídeo mudo 1080x1920 30 fps
python3 src/mezcla.py <carpeta>           # música −25 LU, efectos, −14 LUFS, short_final.mp4 y versión Make
```
Necesita el clon de este repo en /home/claude/arvis-shorts (voz, música y fuentes de arvis_lifehacks), piper-tts y opencv-python-headless.
