# /// script
# requires-python = ">=3.10"
# dependencies = ["yt-dlp", "faster-whisper", "pillow>=10", "imageio-ffmpeg"]
# ///
"""
Buscador y analizador de vídeos virales para los motores de vídeo.

    uv run virales.py buscar "datos curiosos espacio" [--max 15]
    uv run virales.py analizar <enlace o archivo.mp4> <carpeta-destino> [--sin-voz]

buscar   -> lista vídeos cortos (<= 90 s) ordenados por visitas (YouTube Shorts, donde
            se resuben muchos virales de TikTok; también acepta enlaces de TikTok/Instagram
            en 'analizar').
analizar -> descarga el vídeo SOLO para estudiarlo, detecta los cortes de plano, saca un
            fotograma por plano y 6 del gancho (primeros 3 s), transcribe lo que se dice con
            tiempos y lo deja todo en <carpeta-destino>/ (analisis.md + fotogramas/).
            Nunca se vuelve a publicar ese vídeo: es material de estudio.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image


def ffmpeg_exe() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def fmt(n) -> str:
    if not n:
        return "?"
    n = int(n)
    for div, suf in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if n >= div:
            return f"{n / div:.1f}{suf}"
    return str(n)


# ----------------------------------------------------------------- buscar
def buscar(consulta: str, maximo: int = 15):
    import yt_dlp

    opts = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist", "skip_download": True}
    res = []
    with yt_dlp.YoutubeDL(opts) as ydl:
        for q in (f"ytsearch40:{consulta}", f"ytsearch40:{consulta} #shorts"):
            try:
                info = ydl.extract_info(q, download=False)
            except Exception as ex:
                print(f"(aviso) búsqueda fallida: {ex}", file=sys.stderr)
                continue
            for e in info.get("entries") or []:
                if not e:
                    continue
                dur = e.get("duration") or 0
                if dur and dur > 90:
                    continue
                url = e.get("url") or ""
                if "shorts" not in url and dur == 0:
                    continue
                res.append({
                    "titulo": e.get("title", ""),
                    "visitas": e.get("view_count") or 0,
                    "duracion": dur,
                    "canal": e.get("channel") or e.get("uploader") or "",
                    "url": url if url.startswith("http") else f"https://www.youtube.com/shorts/{e.get('id')}",
                })
    vistos, unicos = set(), []
    for r in sorted(res, key=lambda r: r["visitas"], reverse=True):
        if r["url"] in vistos:
            continue
        vistos.add(r["url"])
        unicos.append(r)
    unicos = unicos[:maximo]
    if not unicos:
        print("SIN RESULTADOS. Prueba otras palabras (en inglés suele haber más).")
        return
    print(f"{'#':>2}  {'visitas':>8}  {'seg':>4}  título  ->  enlace")
    for i, r in enumerate(unicos, 1):
        print(f"{i:>2}  {fmt(r['visitas']):>8}  {int(r['duracion'] or 0):>4}  {r['titulo'][:70]}  ->  {r['url']}")
    print("\nJSON:" + json.dumps(unicos, ensure_ascii=False))


# ----------------------------------------------------------------- analizar
def descargar(origen: str, carpeta: Path) -> tuple[Path, dict]:
    p = Path(origen)
    if p.exists():
        return p, {"title": p.stem}
    import yt_dlp

    opts = {
        "quiet": True,
        "no_warnings": True,
        "outtmpl": str(carpeta / "video.%(ext)s"),
        "format": "best[ext=mp4][height<=1280]/best[height<=1280]/best",
        "ffmpeg_location": ffmpeg_exe(),
        "noplaylist": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(origen, download=True)
        ruta = Path(ydl.prepare_filename(info))
    datos = {k: info.get(k) for k in ("title", "description", "uploader", "view_count", "like_count",
                                       "comment_count", "duration", "webpage_url", "upload_date")}
    return ruta, datos


def cortes(video: Path, umbral: float = 0.18) -> list[float]:
    r = subprocess.run(
        [ffmpeg_exe(), "-hide_banner", "-i", str(video), "-vf", f"select='gt(scene,{umbral})',showinfo",
         "-an", "-f", "null", "-"],
        capture_output=True, text=True, errors="ignore",
    )
    tiempos = [float(m) for m in re.findall(r"pts_time:([0-9.]+)", r.stderr)]
    limpio = []
    for t in tiempos:
        if not limpio or t - limpio[-1] > 0.35:
            limpio.append(round(t, 2))
    return limpio


def duracion(video: Path) -> float:
    r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(video)], capture_output=True, text=True, errors="ignore")
    m = re.search(r"Duration: (\d+):(\d+):([0-9.]+)", r.stderr)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0


def fotograma(video: Path, t: float, destino: Path):
    subprocess.run([ffmpeg_exe(), "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video),
                    "-frames:v", "1", "-vf", "scale=-2:640", str(destino)], check=False)


def hoja(imagenes: list[Path], etiquetas: list[str], destino: Path, por_fila: int = 6):
    ims = [Image.open(i).convert("RGB") for i in imagenes if i.exists()]
    if not ims:
        return
    h = 480
    ims = [im.resize((int(im.width * h / im.height), h)) for im in ims]
    w = max(im.width for im in ims)
    filas = (len(ims) + por_fila - 1) // por_fila
    from PIL import ImageDraw

    lienzo = Image.new("RGB", (w * min(por_fila, len(ims)), (h + 36) * filas), (20, 20, 20))
    d = ImageDraw.Draw(lienzo)
    for i, (im, et) in enumerate(zip(ims, etiquetas)):
        x, y = (i % por_fila) * w, (i // por_fila) * (h + 36)
        lienzo.paste(im, (x, y + 36))
        d.text((x + 8, y + 8), et, fill=(255, 221, 0))
    lienzo.save(destino, quality=85)


def transcribir(video: Path) -> list[dict]:
    from faster_whisper import WhisperModel

    modelo = WhisperModel("small", device="cpu", compute_type="int8")
    segmentos, info = modelo.transcribe(str(video), word_timestamps=False, vad_filter=True)
    return [{"ini": round(s.start, 2), "fin": round(s.end, 2), "texto": s.text.strip()} for s in segmentos], info.language


def analizar(origen: str, carpeta: Path, con_voz: bool = True):
    carpeta.mkdir(parents=True, exist_ok=True)
    fot = carpeta / "fotogramas"
    fot.mkdir(exist_ok=True)
    print("Descargando para estudiarlo...")
    video, meta = descargar(origen, carpeta)
    dur = duracion(video)
    cs = cortes(video)
    planos = [0.0] + cs
    print(f"{dur:.1f} s, {len(planos)} planos")

    # fotogramas: 6 del gancho + 1 por plano (en su mitad)
    gancho = []
    for i, t in enumerate([0.1, 0.5, 1.0, 1.5, 2.2, 3.0]):
        if t < dur:
            d = fot / f"gancho_{i}_{t:.1f}s.jpg"
            fotograma(video, t, d)
            gancho.append((d, f"{t:.1f}s"))
    por_plano = []
    for i, ini in enumerate(planos):
        fin = planos[i + 1] if i + 1 < len(planos) else dur
        mid = ini + (fin - ini) / 2
        d = fot / f"plano_{i + 1:02d}_{ini:.1f}s.jpg"
        fotograma(video, mid, d)
        por_plano.append((d, f"P{i + 1} {ini:.1f}-{fin:.1f}s"))
    hoja([g[0] for g in gancho], [g[1] for g in gancho], carpeta / "hoja-gancho.jpg")
    hoja([p[0] for p in por_plano], [p[1] for p in por_plano], carpeta / "hoja-planos.jpg")

    texto, idioma = [], "?"
    if con_voz:
        print("Transcribiendo (la primera vez descarga el modelo, ~500 MB)...")
        try:
            texto, idioma = transcribir(video)
        except Exception as ex:
            print(f"(aviso) no se pudo transcribir: {ex}")

    # resumen para que Claude lo estudie
    lin = [f"# Análisis: {meta.get('title') or origen}", ""]
    lin.append(f"- Enlace: {meta.get('webpage_url') or origen}")
    lin.append(f"- Visitas: {fmt(meta.get('view_count'))} · Me gusta: {fmt(meta.get('like_count'))} · Comentarios: {fmt(meta.get('comment_count'))}")
    lin.append(f"- Duración: {dur:.1f} s · Planos: {len(planos)} · Duración media de plano: {dur / max(1, len(planos)):.1f} s · Idioma: {idioma}")
    if meta.get("description"):
        lin.append(f"- Descripción original: {meta['description'][:400]!r}")
    lin += ["", "## Planos (mira hoja-planos.jpg y fotogramas/)", "| # | desde | hasta | se dice |", "|---|---|---|---|"]
    for i, ini in enumerate(planos):
        fin = planos[i + 1] if i + 1 < len(planos) else dur
        dicho = " ".join(s["texto"] for s in texto if s["ini"] < fin and s["fin"] > ini)
        lin.append(f"| {i + 1} | {ini:.1f} | {fin:.1f} | {dicho} |")
    lin += ["", "## Transcripción con tiempos"]
    lin += [f"- [{s['ini']:.1f}–{s['fin']:.1f}] {s['texto']}" for s in texto] or ["(sin voz o sin transcribir)"]
    lin += ["", "## Gancho (primeros 3 s): mira hoja-gancho.jpg", ""]
    (carpeta / "analisis.md").write_text("\n".join(lin), encoding="utf-8")
    (carpeta / "analisis.json").write_text(json.dumps(
        {"meta": meta, "duracion": dur, "planos": planos, "transcripcion": texto}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print(f"LISTO: {carpeta / 'analisis.md'}")


for _s in (sys.stdout, sys.stderr):  # la consola de Windows no siempre entiende tildes y símbolos
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "buscar":
        mx = 15
        if "--max" in a:
            mx = int(a[a.index("--max") + 1])
            a = [x for i, x in enumerate(a) if x != "--max" and (i == 0 or a[i - 1] != "--max")]
        buscar(" ".join(a[1:]), mx)
    elif len(a) >= 3 and a[0] == "analizar":
        analizar(a[1], Path(a[2]), con_voz="--sin-voz" not in a)
    else:
        print(__doc__)
        sys.exit(1)
