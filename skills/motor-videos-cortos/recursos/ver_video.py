# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "pillow>=10.1",
#   "imageio-ffmpeg>=0.5",
#   "faster-whisper>=1.0",
#   "numpy",
#   "yt-dlp",
# ]
# ///
"""
ver_video.py — prepara un vídeo para que Claude lo "vea" como lo hace Gemini.

Saca fotogramas con la hora marcada encima, detecta cada corte de plano,
mide el volumen segundo a segundo, transcribe la voz con tiempos y lo junta
todo en una línea de tiempo (linea-de-tiempo.md) + hojas de contacto.

Uso:
    uv run ver_video.py VIDEO_O_ENLACE [--modo rapido|normal|detalle] [--salida CARPETA]
                              [--sin-voz] [--idioma es] [--modelo small]
"""
import argparse, json, math, os, re, shutil, subprocess, sys

for _f in (sys.stdout, sys.stderr):
    try:
        _f.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# ---------- utilidades ----------

def ffmpeg_bin():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        b = shutil.which("ffmpeg")
        if not b:
            sys.exit("No encuentro ffmpeg. Ejecuta con: uv run ver_video.py ...")
        return b

FF = None

def run(args):
    p = subprocess.run([FF, "-hide_banner", "-nostdin"] + args,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.stderr

def ts(t):
    m, s = divmod(max(t, 0), 60)
    return f"{int(m):02d}:{s:04.1f}"

def fuente(tam):
    for f in ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf",
              "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
        if os.path.exists(f):
            return ImageFont.truetype(f, tam)
    return ImageFont.load_default(size=tam)

# ---------- 1. información del vídeo ----------

def info(video):
    err = run(["-i", str(video)])
    d = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    dur = int(d[1]) * 3600 + int(d[2]) * 60 + float(d[3]) if d else 0.0
    v = re.search(r"Video: .*?(\d{2,5})x(\d{2,5})", err)
    fps = re.search(r"([\d.]+) fps", err)
    return {
        "duracion": round(dur, 2),
        "ancho": int(v[1]) if v else 0, "alto": int(v[2]) if v else 0,
        "fps": float(fps[1]) if fps else 0,
        "tiene_audio": "Audio:" in err,
    }

# ---------- 2. cortes de plano ----------

def cortes(video, umbral):
    err = run(["-i", str(video), "-an", "-vf",
               f"scale=320:-2,select='gt(scene,{umbral})',showinfo", "-f", "null", "-"])
    return [round(float(x), 2) for x in re.findall(r"pts_time:([\d.]+)", err)]

def movimiento_por_segundo(video, dur):
    """Cuánto cambia la imagen cada segundo (0 = foto fija, >0.1 = mucho movimiento)."""
    err = run(["-i", str(video), "-an", "-vf",
               "scale=160:-2,fps=6,select='gte(scene,0)',metadata=print", "-f", "null", "-"])
    pts = re.findall(r"pts_time:([\d.]+)[\s\S]*?lavfi\.scene_score=([\d.]+)", err)
    seg = {}
    for t, sc in pts:
        seg.setdefault(int(float(t)), []).append(float(sc))
    return [{"s": k, "mov": round(sum(v) / len(v), 3)} for k, v in sorted(seg.items()) if k <= dur]

# ---------- 3. fotogramas ----------

def estampar(ruta, etiqueta, lado):
    im = Image.open(ruta).convert("RGB")
    im.thumbnail((lado, lado))
    d = ImageDraw.Draw(im)
    f = fuente(max(16, im.width // 18))
    x0, y0, x1, y1 = d.textbbox((0, 0), etiqueta, font=f)
    pad = 6
    d.rectangle([0, 0, x1 - x0 + pad * 2, y1 - y0 + pad * 2], fill=(0, 0, 0))
    d.text((pad - x0, pad - y0), etiqueta, font=f, fill=(255, 230, 0))
    im.save(ruta, quality=88)

def sacar_fotogramas(video, dur, intervalo, lista_cortes, carpeta, lado, maximo):
    carpeta.mkdir(parents=True, exist_ok=True)
    tiempos = set()
    t = min(0.2, dur / 2)
    while t < dur:
        tiempos.add(round(t, 2)); t += intervalo
    for c in lista_cortes:                     # justo después de cada corte
        if c + 0.15 < dur:
            tiempos.add(round(c + 0.15, 2))
    if dur > 0.5:
        tiempos.add(round(dur - 0.3, 2))       # último fotograma (el final importa)
    tiempos = sorted(tiempos)
    if len(tiempos) > maximo:
        # Reparto justo: como mucho la mitad para cortes y el resto repartido por todo el vídeo,
        # para que nunca queden huecos largos sin imagen.
        corte_t = sorted({round(c + 0.15, 2) for c in lista_cortes if c + 0.15 < dur})
        max_cortes = maximo // 2
        if len(corte_t) > max_cortes:
            paso = len(corte_t) / max_cortes
            corte_t = [corte_t[int(i * paso)] for i in range(max_cortes)]
        n_reg = maximo - len(corte_t)
        reg = [round(min(0.2, dur / 2) + i * (dur - 0.5) / max(n_reg - 1, 1), 2) for i in range(n_reg)]
        tiempos = sorted(set(reg) | set(corte_t))
        lista_cortes = [t - 0.15 for t in corte_t]
    fotos = []
    corte_t = {round(c + 0.15, 2) for c in lista_cortes}
    for i, t in enumerate(tiempos, 1):
        ruta = carpeta / f"f{i:04d}_{ts(t).replace(':', 'm').replace('.', 's')}.jpg"
        run(["-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1", "-q:v", "3", "-y", str(ruta)])
        if not ruta.exists():
            continue
        etiqueta = f"[{ts(t)}]" + ("  CORTE" if t in corte_t else "")
        estampar(ruta, etiqueta, lado)
        fotos.append({"t": t, "archivo": ruta.name, "tras_corte": t in corte_t})
    return fotos

def hojas_contacto(fotos, carpeta_fotos, carpeta_hojas, por_hoja=12, cols=4):
    carpeta_hojas.mkdir(parents=True, exist_ok=True)
    hojas = []
    grupos = [fotos[n:n + por_hoja] for n in range(0, len(fotos), por_hoja)]
    if len(grupos) > 1 and len(grupos[-1]) <= 4:      # no dejar una hoja casi vacía
        ultimo = grupos.pop()
        grupos[-1] = grupos[-1] + ultimo
    for grupo in grupos:
        ims = [Image.open(carpeta_fotos / f["archivo"]) for f in grupo]
        w = 360
        celdas = [im.resize((w, int(im.height * w / im.width))) for im in ims]
        h = max(c.height for c in celdas)
        filas = math.ceil(len(celdas) / cols)
        hoja = Image.new("RGB", (cols * w + (cols + 1) * 6, filas * h + (filas + 1) * 6), (40, 40, 40))
        for i, c in enumerate(celdas):
            hoja.paste(c, (6 + (i % cols) * (w + 6), 6 + (i // cols) * (h + 6)))
        nombre = f"hoja{len(hojas) + 1:02d}_{ts(grupo[0]['t']).replace(':','m')}-{ts(grupo[-1]['t']).replace(':','m')}.jpg"
        hoja.save(carpeta_hojas / nombre, quality=85)
        hojas.append({"archivo": nombre, "desde": grupo[0]["t"], "hasta": grupo[-1]["t"]})
    return hojas

# ---------- 4. audio: volumen, silencios, voz ----------

def volumen_por_segundo(video, dur):
    err = run(["-i", str(video), "-vn", "-af",
               "ebur128=metadata=1,ametadata=print:key=lavfi.r128.M", "-f", "null", "-"])
    pts = re.findall(r"pts_time:([\d.]+)\s*\n?.*?lavfi\.r128\.M=(-?[\d.]+|-inf|nan)", err)
    seg = {}
    for t, m in pts:
        s = int(float(t))
        v = -70.0 if m in ("-inf", "nan") else max(float(m), -70.0)
        seg.setdefault(s, []).append(v)
    return [{"s": s, "lufs": round(max(v), 1)} for s, v in sorted(seg.items()) if s <= dur]

def silencios(video):
    err = run(["-i", str(video), "-vn", "-af", "silencedetect=noise=-40dB:d=0.4", "-f", "null", "-"])
    ini = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", err)]
    fin = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    return [{"desde": round(a, 2), "hasta": round(b, 2)} for a, b in zip(ini, fin)]

def audio_wav(video, destino):
    """Saca el audio a WAV 16 kHz mono con ffmpeg (evita depender de PyAV)."""
    run(["-i", str(video), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "-y", str(destino)])
    return destino.exists() and destino.stat().st_size > 1000

def transcribir(video, idioma, modelo, carpeta):
    try:
        import numpy as np, wave
        from faster_whisper import WhisperModel
    except Exception as e:
        return None, f"faster-whisper no disponible ({e})"
    try:
        wav = carpeta / "audio16k.wav"
        if not audio_wav(video, wav):
            return None, "no se pudo extraer el audio"
        with wave.open(str(wav), "rb") as w:
            datos = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        m = WhisperModel(modelo, device="cpu", compute_type="int8")
        segs, inf = m.transcribe(datos, language=idioma or None, vad_filter=True,
                                 word_timestamps=True)
        out = []
        for s in segs:
            out.append({"desde": round(s.start, 2), "hasta": round(s.end, 2), "texto": s.text.strip(),
                        "palabras": [{"t": round(w.start, 2), "w": w.word.strip()} for w in (s.words or [])]})
        wav.unlink(missing_ok=True)
        prob = float(getattr(inf, "language_probability", 0) or 0)
        if idioma:
            return out, f"idioma fijado: {idioma}"
        nota = f"idioma detectado: {inf.language} (prob. {prob:.2f})"
        if prob < 0.8:
            nota += " · idioma dudoso: revisa o usa --idioma"
        return out, nota
    except Exception as e:
        return None, f"no se pudo transcribir ({type(e).__name__}: {e})"

# ---------- 5. línea de tiempo ----------

def linea_de_tiempo(meta, lista_cortes, fotos, hojas, vol, sil, voz, nota_voz, mov):
    dur = meta["duracion"]
    planos = [0.0] + lista_cortes + [dur]
    duraciones = [round(b - a, 2) for a, b in zip(planos, planos[1:]) if b - a > 0.05]
    L = []
    L.append(f"# Línea de tiempo: {meta['video']}\n")
    L.append(f"- Duración: {ts(dur)} ({dur} s) · {meta['ancho']}x{meta['alto']} · {meta['fps']} fps · "
             f"{'vertical' if meta['alto'] > meta['ancho'] else 'horizontal'}")
    L.append(f"- Planos: {len(duraciones)} · cortes: {len(lista_cortes)} · "
             f"duración media de plano: {round(sum(duraciones)/max(len(duraciones),1), 2)} s · "
             f"más largo: {max(duraciones) if duraciones else 0} s")
    if dur:
        L.append(f"- Cortes por minuto: {round(len(lista_cortes) / dur * 60, 1)}")
    primer = lista_cortes[0] if lista_cortes else dur
    L.append(f"- Primer corte en: {ts(primer)} (si el gancho dura >3 s sin cambio visual, ojo)")
    L.append(f"- Fotogramas: {len(fotos)} en `fotogramas/` · hojas de contacto: {len(hojas)} en `hojas/`")
    L.append(f"- Voz: {nota_voz}")
    if vol:
        vals = [v["lufs"] for v in vol if v["lufs"] > -69]
        if vals:
            L.append(f"- Volumen (LUFS momentáneo): mín {min(vals)} · máx {max(vals)} · "
                     f"medio {round(sum(vals)/len(vals),1)}")
    if mov:
        quietos = [m["s"] for m in mov if m["mov"] < 0.01]
        L.append(f"- Movimiento medio: {round(sum(m['mov'] for m in mov)/len(mov),3)} "
                 f"(0 = foto fija; <0,01 = quieto o zoom lento tipo foto; >0,02 = movimiento real) · segundos quietos o con zoom lento: {len(quietos)} de {len(mov)}")
        tramos, ini = [], None
        for i, sg in enumerate(quietos):
            if ini is None: ini = sg
            if i + 1 == len(quietos) or quietos[i + 1] != sg + 1:
                if sg - ini >= 2: tramos.append(f"{ts(ini)}–{ts(sg + 1)}")
                ini = None
        if tramos:
            L.append(f"- ⚠ Tramos de 3 s o más quietos o solo con zoom lento: {', '.join(tramos)}")
    L.append("\n## Hojas de contacto (leer en orden)\n")
    for h in hojas:
        L.append(f"- `hojas/{h['archivo']}` → {ts(h['desde'])} a {ts(h['hasta'])}")
    L.append("\n## Planos\n")
    for i, (a, b) in enumerate(zip(planos, planos[1:]), 1):
        if b - a > 0.05:
            L.append(f"- Plano {i}: {ts(a)} → {ts(b)} ({round(b-a,2)} s)")
    # eventos fusionados
    ev = []
    for c in lista_cortes:
        ev.append((c, 0, f"🎬 CORTE DE PLANO"))
    for f in fotos:
        ev.append((f["t"], 1, f"🖼 `fotogramas/{f['archivo']}`"))
    for s in (voz or []):
        ev.append((s["desde"], 2, f"🗣 \"{s['texto']}\" (hasta {ts(s['hasta'])})"))
    for s in sil:
        ev.append((s["desde"], 3, f"🔇 silencio hasta {ts(s['hasta'])}"))
    # picos y caídas bruscas de volumen
    for a, b in zip(vol, vol[1:]):
        if b["lufs"] - a["lufs"] >= 8:
            ev.append((b["s"], 4, f"🔊 sube el volumen {a['lufs']}→{b['lufs']} LUFS (golpe/música/efecto)"))
        elif a["lufs"] - b["lufs"] >= 8:
            ev.append((b["s"], 4, f"🔉 baja el volumen {a['lufs']}→{b['lufs']} LUFS"))
    ev.sort(key=lambda e: (e[0], e[1]))
    L.append("\n## Línea de tiempo combinada (imagen + sonido)\n")
    for t, _, txt in ev:
        L.append(f"[{ts(t)}] {txt}")
    if mov:
        L.append("\n## Movimiento segundo a segundo (0 = imagen fija)\n")
        L.append(" ".join(f"{m['s']}s:{m['mov']}" for m in mov))
    if vol:
        L.append("\n## Volumen segundo a segundo (LUFS, más alto = más fuerte; < -50 ≈ silencio)\n")
        L.append(" ".join(f"{v['s']}s:{v['lufs']}" for v in vol))
    return "\n".join(L) + "\n"

# ---------- 0. descargar enlaces ----------

def descargar(url, carpeta):
    """Baja un enlace (YouTube, TikTok, Instagram…) a 1080p como máximo, con sonido, en mp4."""
    import yt_dlp
    carpeta.mkdir(parents=True, exist_ok=True)
    opciones = {
        "outtmpl": str(carpeta / "%(id)s.%(ext)s"),
        "format": "bv*+ba/b",
        "format_sort": ["res:1080", "ext:mp4:m4a"],
        "merge_output_format": "mp4",
        "ffmpeg_location": FF,
        "noplaylist": True,
        "quiet": True, "no_warnings": True,
    }
    with yt_dlp.YoutubeDL(opciones) as y:
        inf = y.extract_info(url, download=True)
        ruta = Path(y.prepare_filename(inf)).with_suffix(".mp4")
    if not ruta.exists():
        sys.exit(f"No se pudo descargar: {url}")
    return ruta

# ---------- main ----------

MODOS = {  # intervalo base (s) según duración, lado de imagen, máximo de fotogramas
    "rapido":  {"lado": 640,  "max": 60,  "dens": 0.5},
    "normal":  {"lado": 768,  "max": 120, "dens": 1.0},
    "detalle": {"lado": 1024, "max": 240, "dens": 2.0},
}

def main():
    global FF
    ap = argparse.ArgumentParser(description="Prepara un vídeo para que Claude lo analice.")
    ap.add_argument("video")
    ap.add_argument("--modo", choices=MODOS, default="normal")
    ap.add_argument("--salida")
    ap.add_argument("--sin-voz", action="store_true")
    ap.add_argument("--idioma", default=None, help="es, en, ... (si no se indica, se detecta solo)")
    ap.add_argument("--modelo", default="small")
    ap.add_argument("--umbral-corte", type=float, default=0.30)
    a = ap.parse_args()

    FF = ffmpeg_bin()
    if re.match(r"https?://", a.video):
        print("[0/5] Descargando el enlace (máx. 1080p, con sonido)…")
        destino = Path(a.salida).parent if a.salida else Path.cwd() / "referencias"
        video = descargar(a.video, destino).resolve()
        print(f"      → {video}")
    else:
        video = Path(a.video).resolve()
    if not video.exists():
        sys.exit(f"No existe: {video}")
    salida = Path(a.salida) if a.salida else video.parent / f"{video.stem}_analisis"
    if salida.exists():
        shutil.rmtree(salida)
    salida.mkdir(parents=True)
    m = MODOS[a.modo]

    meta = info(video); meta["video"] = video.name
    dur = meta["duracion"]
    print(f"[1/5] {video.name}: {ts(dur)}, {meta['ancho']}x{meta['alto']}")

    # densidad: cortos muy densos, largos más espaciados
    if dur <= 20:    base = 0.5
    elif dur <= 90:  base = 1.0
    elif dur <= 300: base = 2.0
    elif dur <= 1200: base = 5.0
    else:            base = 10.0
    intervalo = max(0.25, base / m["dens"])
    if dur / intervalo > m["max"]:
        intervalo = dur / m["max"]

    print("[2/5] Buscando cortes de plano…")
    lc = cortes(video, a.umbral_corte)
    print(f"      {len(lc)} cortes")

    print(f"[3/5] Sacando fotogramas (uno cada {round(intervalo,2)} s + uno tras cada corte)…")
    fotos = sacar_fotogramas(video, dur, intervalo, lc, salida / "fotogramas", m["lado"], m["max"])
    hojas = hojas_contacto(fotos, salida / "fotogramas", salida / "hojas")
    mov = movimiento_por_segundo(video, dur)
    print(f"      {len(fotos)} fotogramas, {len(hojas)} hojas")

    vol, sil, voz, nota = [], [], None, "sin pista de audio"
    if meta["tiene_audio"]:
        print("[4/5] Midiendo volumen y silencios…")
        vol = volumen_por_segundo(video, dur)
        sil = silencios(video)
        if a.sin_voz:
            nota = "transcripción desactivada (--sin-voz)"
        else:
            print(f"      Transcribiendo voz (whisper {a.modelo}, la 1ª vez descarga el modelo)…")
            voz, nota = transcribir(video, a.idioma, a.modelo, salida)
            if voz is not None:
                nota = f"{len(voz)} frases · {nota}" if voz else f"no se detecta voz · {nota}"
    print("[5/5] Escribiendo línea de tiempo…")
    md = linea_de_tiempo(meta, lc, fotos, hojas, vol, sil, voz, nota, mov)
    (salida / "linea-de-tiempo.md").write_text(md, encoding="utf-8")
    (salida / "datos.json").write_text(json.dumps({
        "meta": meta, "cortes": lc, "fotogramas": fotos, "hojas": hojas,
        "volumen": vol, "movimiento": mov, "silencios": sil, "voz": voz}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nLISTO → {salida / 'linea-de-tiempo.md'}")

if __name__ == "__main__":
    main()
