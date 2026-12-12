# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10", "imageio-ffmpeg"]
# ///
"""
Busca y descarga imágenes y vídeos LIBRES DE DERECHOS para ilustrar cada escena.
Lo hace este programa, no Claude navegando: así se gastan muy pocos tokens.

    uv run imagenes.py guion  guion.json            (rellena todas las escenas que tengan "buscar")
    uv run imagenes.py guion  guion.json --rehacer 1,5   (vuelve a buscar solo esas escenas)
    uv run imagenes.py buscar "venus planet" carpeta [--video] [--fuentes nasa,wikimedia]

guion  -> para cada escena con "buscar" y sin imagen/vídeo propio, busca, elige la mejor
          candidata, la descarga en medios/ y escribe guion.listo.json (el que se monta),
          creditos.txt (autor y licencia de cada cosa) y hoja-escenas.jpg (una miniatura por
          escena para revisarlo todo de un vistazo).
buscar -> descarga hasta 6 candidatas en <carpeta>/ y hace hoja.jpg numerada, para elegir a mano.

Fuentes (todas gratis):
  pexels     fotos y vídeos de stock. Necesita una clave gratis en la variable PEXELS_API_KEY.
  wikimedia  Wikimedia Commons (fotos libres, sin clave).
  openverse  buscador de imágenes Creative Commons (sin clave; limita si se le pide mucho).
  nasa       archivo de la NASA (fotos y vídeos del espacio, dominio público, sin clave).
Por defecto se prueban en ese orden; la que falle o no tenga resultados se salta.
En una escena se puede cambiar con "fuentes": ["nasa"].
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

UA = "MotorVideosCortos/0.2 (motor de Claude; uso personal)"
FUENTES_DEFECTO = ["pexels", "wikimedia", "openverse", "nasa"]
REHACER: set[int] = set()  # escenas que se vuelven a buscar aunque ya tengan medio (--rehacer 1,5)
LICENCIAS_OK = {"cc0", "pdm", "by", "by-sa", "public domain", "cc by", "cc by-sa", "cc-by", "cc-by-sa"}


def pedir(url: str, headers: dict | None = None, timeout: int = 25) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def pedir_json(url: str, headers: dict | None = None):
    return json.loads(pedir(url, headers))


def limpiar_html(t: str) -> str:
    return re.sub(r"<[^>]+>", "", t or "").strip()


# ----------------------------------------------------------------- fuentes
# Cada fuente devuelve una lista de dicts:
# {tipo: imagen|video, url, ancho, alto, titulo, autor, licencia, pagina, fuente}

def de_pexels(q: str, video: bool, n: int):
    clave = os.environ.get("PEXELS_API_KEY")
    if not clave:
        return []
    qs = urllib.parse.urlencode({"query": q, "per_page": n, "orientation": "portrait"})
    h = {"Authorization": clave}
    if video:
        d = pedir_json(f"https://api.pexels.com/videos/search?{qs}", h)
        out = []
        for v in d.get("videos", []):
            fs = sorted((f for f in v["video_files"] if f.get("height")), key=lambda f: abs(f["height"] - 1920))
            if fs:
                out.append({"tipo": "video", "url": fs[0]["link"], "ancho": fs[0]["width"], "alto": fs[0]["height"],
                            "titulo": q, "autor": v["user"]["name"], "licencia": "Licencia Pexels",
                            "pagina": v["url"], "fuente": "pexels", "duracion": v.get("duration")})
        return out
    d = pedir_json(f"https://api.pexels.com/v1/search?{qs}", h)
    return [{"tipo": "imagen", "url": p["src"]["large2x"], "ancho": p["width"], "alto": p["height"],
             "titulo": p.get("alt") or q, "autor": p["photographer"], "licencia": "Licencia Pexels",
             "pagina": p["url"], "fuente": "pexels"} for p in d.get("photos", [])]


def de_wikimedia(q: str, video: bool, n: int):
    if video:
        return []
    qs = urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": f"{q} filetype:bitmap", "gsrnamespace": 6,
        "gsrlimit": n * 2, "prop": "imageinfo", "iiprop": "url|size|extmetadata", "iiurlwidth": 1600,
        "format": "json"})
    d = pedir_json(f"https://commons.wikimedia.org/w/api.php?{qs}")
    out = []
    for p in sorted(d.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0)):
        ii = p["imageinfo"][0]
        m = ii.get("extmetadata", {})
        lic = (m.get("LicenseShortName", {}).get("value") or "").strip()
        if not any(k in lic.lower() for k in ("cc0", "public domain", "cc by", "cc-by", "pd")):
            continue
        out.append({"tipo": "imagen", "url": ii.get("thumburl") or ii["url"], "ancho": ii["width"],
                    "alto": ii["height"], "titulo": p["title"].replace("File:", ""),
                    "autor": limpiar_html(m.get("Artist", {}).get("value", "")) or "Wikimedia Commons",
                    "licencia": lic, "pagina": ii.get("descriptionurl", ""), "fuente": "wikimedia"})
    return out[:n]


def de_openverse(q: str, video: bool, n: int):
    if video:
        return []
    qs = urllib.parse.urlencode({"q": q, "page_size": n, "license_type": "commercial", "mature": "false"})
    d = pedir_json(f"https://api.openverse.org/v1/images/?{qs}")
    out = []
    for r in d.get("results", []):
        lic = f"CC {r['license'].upper()} {r.get('license_version') or ''}".strip()
        out.append({"tipo": "imagen", "url": r["url"], "ancho": r.get("width") or 0, "alto": r.get("height") or 0,
                    "titulo": r.get("title") or q, "autor": r.get("creator") or "desconocido",
                    "licencia": lic, "pagina": r.get("foreign_landing_url", ""), "fuente": "openverse"})
    return out


def de_nasa(q: str, video: bool, n: int):
    qs = urllib.parse.urlencode({"q": q, "media_type": "video" if video else "image"})
    d = pedir_json(f"https://images-api.nasa.gov/search?{qs}")
    out = []
    for it in d["collection"]["items"][: n * 2]:
        meta = it["data"][0]
        if video:
            try:
                arch = pedir_json(it["href"].replace("http://", "https://"))
            except Exception:
                continue
            mp4 = [a for a in arch if a.endswith(".mp4")]
            elegido = next((a for a in mp4 if "~mobile" in a), None) or next((a for a in mp4 if "~small" in a), None) \
                or next((a for a in mp4 if "~medium" in a), None)
            if not elegido:
                continue
            url = elegido
        else:
            # la imagen "~large" o "~orig" a partir de la miniatura
            base = it["links"][0]["href"]
            m = re.search(r"~(thumb|small|medium|large|orig)", base)
            alternativas = [base.replace(m.group(0), f"~{t}") for t in ("large", "orig", "medium")] if m else []
            url = alternativas[0] if alternativas else base
        out.append({"tipo": "video" if video else "imagen", "url": url.replace("http://", "https://"),
                    "ancho": 0, "alto": 0, "titulo": meta.get("title", q),
                    "autor": meta.get("photographer") or meta.get("center") or "NASA",
                    "licencia": "Dominio público (NASA). Sin respaldo de la NASA.",
                    "pagina": f"https://images.nasa.gov/details/{meta.get('nasa_id', '')}", "fuente": "nasa",
                    "alternativas": [] if video else [x.replace("http://", "https://") for x in alternativas[1:] + [base]]})
        if len(out) >= n:
            break
    return out


FUENTES = {"pexels": de_pexels, "wikimedia": de_wikimedia, "openverse": de_openverse, "nasa": de_nasa}


def buscar(q: str, video: bool = False, n: int = 6, fuentes: list[str] | None = None):
    for f in fuentes or FUENTES_DEFECTO:
        try:
            res = FUENTES[f](q, video, n)
        except Exception as ex:
            print(f"  · {f}: no responde ({type(ex).__name__}), pruebo la siguiente")
            continue
        if res:
            return res
    return []


# ----------------------------------------------------------------- descargas y hojas
def descargar(c: dict, destino: Path) -> Path | None:
    ext = ".mp4" if c["tipo"] == "video" else ".jpg"
    ruta = destino.with_suffix(ext)
    datos = None
    for url in [c["url"]] + c.get("alternativas", []):
        try:
            datos = pedir(url, timeout=90)
            break
        except Exception:
            continue
    if datos is None:
        print("  · no se pudo descargar")
        return None
    if c["tipo"] == "imagen":
        try:
            from io import BytesIO
            im = ImageOps.exif_transpose(Image.open(BytesIO(datos))).convert("RGB")
            c["ancho"], c["alto"] = im.size
            if im.width < 500 or im.height < 500:
                return None  # demasiado pequeña para 1080x1920
            im.thumbnail((2200, 2200))
            im.save(ruta, quality=92)
        except Exception:
            return None
    else:
        ruta.write_bytes(datos)
    return ruta


def miniatura(ruta: Path) -> Image.Image:
    if ruta.suffix == ".mp4":
        import subprocess
        import imageio_ffmpeg  # noqa: F401  (solo si hay vídeo)
        tmp = ruta.with_suffix(".mini.jpg")
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(ruta), "-ss", "1",
                        "-frames:v", "1", str(tmp)], check=False)
        im = Image.open(tmp) if tmp.exists() else Image.new("RGB", (270, 480), (40, 40, 40))
    else:
        im = Image.open(ruta)
    return ImageOps.fit(im.convert("RGB"), (270, 480))


def hoja(rutas: list[tuple[str, Path | None]], salida: Path):
    cols = min(6, max(1, len(rutas)))
    filas = (len(rutas) + cols - 1) // cols
    h = Image.new("RGB", (cols * 270, filas * 480), (20, 20, 20))
    d = ImageDraw.Draw(h)
    try:
        f = ImageFont.truetype(str(Path(__file__).parent / "fuentes" / "Anton-Regular.ttf"), 44)
    except Exception:
        f = ImageFont.load_default()
    for i, (etq, r) in enumerate(rutas):
        x, y = (i % cols) * 270, (i // cols) * 480
        if r:
            h.paste(miniatura(r), (x, y))
        else:
            d.text((x + 20, y + 200), "SIN\nRESULTADO", font=f, fill=(255, 80, 80))
        d.rectangle([x, y, x + 80, y + 56], fill=(0, 0, 0))
        d.text((x + 10, y + 4), etq, font=f, fill=(255, 221, 0))
    h.save(salida, quality=85)


def puntuar(c: dict) -> float:
    # preferimos vertical y grande; las que no dan tamaño, neutras
    if not c.get("ancho") or not c.get("alto"):
        return 1.0
    ratio = c["alto"] / c["ancho"]
    return min(c["ancho"] * c["alto"], 4e6) / 4e6 + (0.5 if ratio > 1.2 else 0.0)


# ----------------------------------------------------------------- órdenes
def orden_guion(ruta: Path):
    guion = json.loads(ruta.read_text(encoding="utf-8"))
    raiz = ruta.parent
    medios = raiz / "medios"
    medios.mkdir(exist_ok=True)
    creditos, mini = [], []
    for i, e in enumerate(guion["escenas"], 1):
        if e.get("imagen") or e.get("video"):
            mini.append((str(i), raiz / (e.get("imagen") or e.get("video"))))
            continue
        q = e.get("buscar")
        if not q:
            mini.append((str(i), None))
            continue
        quiere_video = bool(e.get("buscar_video"))
        previo = medios / f"escena{i:02d}.json"
        if previo.exists() and i not in REHACER:
            c = json.loads(previo.read_text(encoding="utf-8"))
            if (raiz / c["archivo"]).exists():  # ya buscada antes: se reutiliza sin gastar nada
                e[c["tipo"]] = c["archivo"]
                if c["tipo"] == "imagen" and "movimiento" not in e:
                    e["movimiento"] = ["zoom_in", "izquierda", "zoom_out", "derecha"][i % 4]
                creditos.append(c["credito"])
                mini.append((str(i), raiz / c["archivo"]))
                continue
        print(f"Escena {i}: buscando «{q}»{' (vídeo)' if quiere_video else ''}...")
        cands = buscar(q, quiere_video, 5, e.get("fuentes") or guion.get("fuentes"))
        if not cands and len(q.split()) > 2:  # búsqueda demasiado concreta: se prueba más corta
            cands = buscar(" ".join(q.split()[:2]), quiere_video, 5, e.get("fuentes") or guion.get("fuentes"))
        if not cands and quiere_video:
            cands = buscar(q, False, 5, e.get("fuentes") or guion.get("fuentes"))
        elegido = None
        for c in sorted(cands, key=puntuar, reverse=True):
            r = descargar(c, medios / f"escena{i:02d}")
            if r:
                elegido = (c, r)
                break
            time.sleep(0.3)
        if not elegido:
            print("  · sin resultado: la escena usará fondo generado")
            mini.append((str(i), None))
            continue
        c, r = elegido
        e[c["tipo"]] = str(r.relative_to(raiz)).replace("\\", "/")
        if c["tipo"] == "imagen" and "movimiento" not in e:
            e["movimiento"] = ["zoom_in", "izquierda", "zoom_out", "derecha"][i % 4]
        credito = f"Escena {i}: «{c['titulo']}» · {c['autor']} · {c['licencia']} · {c['pagina']}"
        creditos.append(credito)
        previo.write_text(json.dumps({"tipo": c["tipo"], "archivo": e[c["tipo"]], "credito": credito},
                                     ensure_ascii=False), encoding="utf-8")
        mini.append((str(i), r))
        time.sleep(0.5)  # sin prisas: las fuentes gratis limitan a quien pide mucho
    listo = ruta.with_name(ruta.stem + ".listo.json")
    listo.write_text(json.dumps(guion, ensure_ascii=False, indent=2), encoding="utf-8")
    (raiz / "creditos.txt").write_text(
        "Créditos de imágenes y vídeos (pon los que pidan atribución en la descripción del vídeo):\n"
        + "\n".join(creditos) + "\n", encoding="utf-8")
    hoja(mini, raiz / "hoja-escenas.jpg")
    print(f"LISTO: {listo.name}, creditos.txt y hoja-escenas.jpg (revisa la hoja antes de montar)")


def orden_buscar(q: str, carpeta: Path, video: bool, fuentes: list[str] | None):
    carpeta.mkdir(parents=True, exist_ok=True)
    cands = buscar(q, video, 6, fuentes)
    filas, info = [], []
    for k, c in enumerate(cands, 1):
        r = descargar(c, carpeta / f"candidata{k}")
        filas.append((str(k), r))
        info.append({**c, "archivo": r.name if r else None})
    (carpeta / "candidatas.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    if filas:
        hoja(filas, carpeta / "hoja.jpg")
    print(f"{len(filas)} candidatas en {carpeta}/ (hoja.jpg, candidatas.json)")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    fuentes = None
    if "--fuentes" in a:
        i = a.index("--fuentes")
        fuentes = a[i + 1].split(",")
        del a[i:i + 2]
    if "--rehacer" in a:
        i = a.index("--rehacer")
        REHACER.update(int(x) for x in a[i + 1].split(","))
        del a[i:i + 2]
    video = "--video" in a
    a = [x for x in a if x != "--video"]
    if a[0] == "guion":
        orden_guion(Path(a[1]).resolve())
    elif a[0] == "buscar":
        orden_buscar(a[1], Path(a[2]), video, fuentes)
    else:
        sys.exit(__doc__)
