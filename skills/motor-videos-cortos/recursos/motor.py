# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10", "numpy", "edge-tts>=7", "imageio-ffmpeg"]
# ///
"""
Motor vídeos cortos: monta un vídeo vertical 1080x1920 (TikTok, Reels, Shorts) a partir
de un guion.json. Funciona sin material: si una escena no trae imagen ni vídeo, se pinta
un fondo animado generado por código (degradado, partículas, rejilla o grano).

Uso (con uv, que instala Python y todo lo demás solo):
    uv run motor.py comprobar
    uv run motor.py voces [es|en]
    uv run motor.py crear  ruta/al/guion.json
    uv run motor.py portada ruta/al/guion.json
    uv run motor.py fondos  carpeta-destino      (muestra de los fondos generados)

Formato del guion: ver plantilla-guion.json en esta misma carpeta.
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

AQUI = Path(__file__).resolve().parent
FUENTES = AQUI / "fuentes"
W, H, FPS = 1080, 1920, 30
SR = 44100

# Zonas seguras de TikTok: arriba la barra, a la derecha los botones, abajo la descripción.
SEGURA_X0, SEGURA_X1 = 70, 930
POS_Y = {"arriba": 300, "centro": 820, "abajo": 1060}
SUBS_Y = 1300

ROJO_TT = (254, 44, 85)
CIAN_TT = (37, 244, 238)
AMARILLO = (255, 221, 0)

PALETAS = {
    # nombre: (color 1, color 2, color de acento)
    "noche": ((12, 14, 38), (58, 18, 92), (255, 221, 0)),
    "fuego": ((40, 6, 6), (196, 52, 18), (255, 236, 160)),
    "oceano": ((2, 24, 48), (0, 120, 140), (120, 255, 230)),
    "bosque": ((6, 28, 18), (40, 96, 52), (230, 255, 150)),
    "neon": ((10, 4, 24), (120, 0, 120), (37, 244, 238)),
    "papel": ((236, 228, 212), (206, 192, 166), (200, 40, 40)),
    "misterio": ((4, 4, 6), (30, 34, 44), (220, 30, 40)),
    "dinero": ((4, 22, 12), (10, 70, 40), (255, 210, 60)),
}


# ----------------------------------------------------------------- utilidades
def ffmpeg_exe() -> str:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        exe = shutil.which("ffmpeg")
        if not exe:
            sys.exit("ERROR: no encuentro ffmpeg. Ejecuta 'uv run motor.py comprobar'.")
        return exe


def fuente(nombre: str, tam: int, peso: str | None = None) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FUENTES / nombre), tam)
    if peso:
        try:
            f.set_variation_by_name(peso)
        except Exception:
            pass
    return f


def quitar_emojis(t: str) -> str:
    # Las fuentes no traen emojis: se quitan para que no salgan cuadrados vacíos.
    return re.sub(r"[\U0001F000-\U0001FAFF☀-➿️‍]", "", t).strip()


def ease_out_back(x: float) -> float:
    c1, c3 = 1.70158, 2.70158
    x = min(max(x, 0.0), 1.0)
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def ease_in_out(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 0.5 - 0.5 * math.cos(math.pi * x)


def leer_wav(ruta: Path) -> np.ndarray:
    with wave.open(str(ruta), "rb") as w:
        n = w.getnframes()
        datos = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768
        ch = w.getnchannels()
    if ch == 2:
        datos = datos.reshape(-1, 2).mean(axis=1)
    return datos


def a_wav(origen: Path, destino: Path):
    subprocess.run(
        [ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(origen), "-ac", "1", "-ar", str(SR), str(destino)],
        check=True,
    )


# ----------------------------------------------------------------- voz (gratis, Microsoft Edge)
async def _tts(texto: str, voz: str, velocidad: str, mp3: Path):
    import edge_tts

    com = edge_tts.Communicate(texto, voz, rate=velocidad, boundary="WordBoundary")
    palabras = []
    with open(mp3, "wb") as f:
        async for trozo in com.stream():
            if trozo["type"] == "audio":
                f.write(trozo["data"])
            elif trozo["type"] == "WordBoundary":
                palabras.append(
                    {"t": trozo["offset"] / 1e7, "d": trozo["duration"] / 1e7, "w": trozo["text"]}
                )
    return palabras


def generar_voz(texto: str, voz: str, velocidad: str, carpeta: Path, nombre: str):
    mp3 = carpeta / f"{nombre}.mp3"
    wav = carpeta / f"{nombre}.wav"
    palabras = asyncio.run(_tts(texto, voz, velocidad, mp3))
    a_wav(mp3, wav)
    audio = leer_wav(wav)
    if not palabras:  # reparto uniforme si el servicio no da tiempos
        ws = texto.split()
        dur = len(audio) / SR
        palabras = [{"t": i * dur / len(ws), "d": dur / len(ws), "w": w} for i, w in enumerate(ws)]
    return audio, palabras


def voz_local(frases: list[dict], cfg: dict, carpeta: Path) -> None:
    """Voz hecha en este ordenador (voz_local.py). frases = [{"texto", "wav"}]; deja al lado un .json con los tiempos."""
    lote = carpeta / "lote-voz.json"
    lote.write_text(json.dumps({"voz": cfg.get("voz"), "velocidad": cfg.get("velocidad", "+8%"), "frases": frases},
                               ensure_ascii=False), encoding="utf-8")
    uv = os.environ.get("UV") or shutil.which("uv")
    if not uv:
        sys.exit("ERROR: no encuentro uv para generar la voz local. Lanza este programa con 'uv run'.")
    if subprocess.run([uv, "run", "-q", str(AQUI / "voz_local.py"), str(lote)]).returncode != 0:
        sys.exit("ERROR: tampoco se pudo generar la voz local. Revisa internet (la primera vez descarga 120 MB) o monta sin voz.")


def generar_voces(textos: dict[int, str], cfg: dict, carpeta: Path) -> dict[int, tuple]:
    """Voz de todas las escenas. Si la online falla en alguna, se hacen TODAS con la local para que no cambie de voz a mitad."""
    if cfg.get("proveedor", "edge") != "local":
        try:
            return {i: generar_voz(t, cfg.get("voz", "es-ES-AlvaroNeural"), cfg.get("velocidad", "+8%"), carpeta, f"voz{i}")
                    for i, t in textos.items()}
        except Exception as ex:
            print(f"AVISO: la voz online no responde ({type(ex).__name__}). Uso la voz local de reserva.", flush=True)
    frases = [{"texto": t, "wav": str(carpeta / f"voz{i}.wav")} for i, t in textos.items()]
    voz_local(frases, cfg, carpeta)
    return {i: (leer_wav(carpeta / f"voz{i}.wav"), json.loads((carpeta / f"voz{i}.json").read_text(encoding="utf-8")))
            for i in textos}


async def _listar_voces(idioma: str):
    import edge_tts

    voces = await edge_tts.list_voices()
    for v in voces:
        if v["Locale"].lower().startswith(idioma.lower()):
            print(f'{v["ShortName"]:32} {v["Gender"]:7} {v["Locale"]}')


# ----------------------------------------------------------------- imágenes
def cargar_imagen(ruta: Path) -> Image.Image:
    im = Image.open(ruta)
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        fondo = Image.new("RGBA", im.size, (255, 255, 255, 255))
        fondo.alpha_composite(im)
        im = fondo
    return im.convert("RGB")


def cubrir(im: Image.Image, w: int, h: int) -> Image.Image:
    return ImageOps.fit(im, (w, h), Image.LANCZOS)


def lienzo_escena(im: Image.Image, margen: float, ajuste: str = "llenar") -> Image.Image:
    """Foto en vertical. "llenar" ocupa toda la pantalla (recorta los lados);
    "completo" la enseña entera, centrada sobre su propio fondo desenfocado."""
    cw, ch = int(W * margen), int(H * margen)
    ratio = im.height / im.width
    if ratio > 1.45 or (ajuste == "llenar" and im.height >= 700):
        return cubrir(im, cw, ch)
    fondo = cubrir(im, cw // 4, ch // 4).filter(ImageFilter.GaussianBlur(18)).resize((cw, ch), Image.BILINEAR)
    fondo = Image.blend(fondo, Image.new("RGB", fondo.size, (0, 0, 0)), 0.35)
    ancho = int(cw * 0.78)
    alto = int(ancho * ratio)
    if alto > ch * 0.62:
        alto = int(ch * 0.62)
        ancho = int(alto / ratio)
    prod = im.resize((ancho, alto), Image.LANCZOS)
    # esquinas redondeadas y sombra suave
    masc = Image.new("L", prod.size, 0)
    ImageDraw.Draw(masc).rounded_rectangle([0, 0, ancho, alto], radius=int(ancho * 0.04), fill=255)
    sombra = Image.new("L", (ancho + 120, alto + 120), 0)
    ImageDraw.Draw(sombra).rounded_rectangle([60, 70, ancho + 60, alto + 70], radius=40, fill=150)
    sombra = sombra.filter(ImageFilter.GaussianBlur(30))
    x, y = (cw - ancho) // 2, int(ch * 0.47 - alto / 2)
    fondo.paste((0, 0, 0), (x - 60, y - 60), sombra)
    fondo.paste(prod, (x, y), masc)
    return fondo


MOVIMIENTOS = {
    #            zoom ini, zoom fin, dx ini, dx fin, dy ini, dy fin  (dx/dy en fracción del sobrante)
    "zoom_in": (1.00, 1.10, 0, 0, 0, 0),
    "zoom_out": (1.10, 1.00, 0, 0, 0, 0),
    "izquierda": (1.08, 1.08, 0.5, -0.5, 0, 0),
    "derecha": (1.08, 1.08, -0.5, 0.5, 0, 0),
    "arriba": (1.08, 1.08, 0, 0, 0.5, -0.5),
    "abajo": (1.08, 1.08, 0, 0, -0.5, 0.5),
    "quieto": (1.02, 1.02, 0, 0, 0, 0),
    "zoom_fuerte": (1.00, 1.30, 0, 0, 0, 0),
}
MARGEN = 1.12
DETALLE = 1.4  # el lienzo se guarda más grande para poder acercarse sin que se vea borroso


def fotograma_imagen(lienzo: Image.Image, mov: str, p: float, golpe: float) -> Image.Image:
    if mov == "girar":
        # giro lento (planetas, objetos redondos): zoom suficiente para que no se vean esquinas
        img = fotograma_imagen(lienzo, "zoom_in", p, golpe)
        ang = -4 * ease_in_out(p)
        img = img.rotate(ang, resample=Image.BILINEAR)
        z = 1.22
        vw, vh = W / z, H / z
        return img.resize((W, H), Image.BILINEAR, box=((W - vw) / 2, (H - vh) / 2, (W + vw) / 2, (H + vh) / 2))
    z0, z1, x0, x1, y0, y1 = MOVIMIENTOS.get(mov, MOVIMIENTOS["zoom_in"])
    e = ease_in_out(p)
    z = (z0 + (z1 - z0) * e) * (1 + 0.06 * golpe)
    cw, ch = lienzo.size
    esc = cw / (W * MARGEN)
    vw, vh = W / z * esc, H / z * esc  # ventana en píxeles del lienzo (el lienzo mide MARGEN veces la pantalla)
    libre_x, libre_y = cw - vw, ch - vh
    cx = cw / 2 + (x0 + (x1 - x0) * e) * libre_x * 0.5
    cy = ch / 2 + (y0 + (y1 - y0) * e) * libre_y * 0.5
    caja = (cx - vw / 2, cy - vh / 2, cx + vw / 2, cy + vh / 2)
    return lienzo.resize((W, H), Image.BILINEAR, box=caja)


# Una foto quieta más de 2-3 s aburre: se trocea en planos con encuadres distintos, como si hubiera varias cámaras.
#              zoom, dx, dy (fracción del sobrante)
REENCUADRES = [(1.40, -0.45, -0.35), (1.18, 0.35, 0.20), (1.55, 0.30, -0.25), (1.28, -0.30, 0.30)]
SEG_PLANO = 1.9  # segundos por plano


def planos_de(e: dict, guion: dict) -> int:
    if e["lienzo"] is None or e.get("movimiento") == "quieto" or not e.get("cortes", guion.get("cortes_auto", True)):
        return 1
    return max(1, round(e["dur"] / SEG_PLANO)) if e["dur"] >= 2.8 else 1


def fotograma_reencuadre(lienzo: Image.Image, k: int, p: float, golpe: float) -> Image.Image:
    z, dx, dy = REENCUADRES[(k - 1) % len(REENCUADRES)]
    z *= (1 + 0.07 * p) * (1 + 0.06 * golpe)
    cw, ch = lienzo.size
    esc = cw / (W * MARGEN)
    vw, vh = W / z * esc, H / z * esc
    cx = cw / 2 + dx * (cw - vw) * 0.5
    cy = ch / 2 + dy * (ch - vh) * 0.5
    return lienzo.resize((W, H), Image.BILINEAR, box=(cx - vw / 2, cy - vh / 2, cx + vw / 2, cy + vh / 2))


def hex_a_rgb(c) -> tuple:
    if isinstance(c, (list, tuple)):
        return tuple(int(v) for v in c[:3])
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


class FondoGenerado:
    """Fondo animado hecho con código (0 €, sin material del usuario).
    tipos: degradado, particulas, rejilla, grano. Se ven distintos con cada paleta."""

    def __init__(self, cfg: dict | str | None, semilla: int = 0):
        if isinstance(cfg, str):
            cfg = {"tipo": cfg}
        cfg = cfg or {}
        self.tipo = cfg.get("tipo", "particulas")
        pal = PALETAS.get(cfg.get("paleta", "noche"), PALETAS["noche"])
        cols = cfg.get("colores")
        self.c1 = np.array(hex_a_rgb(cols[0]) if cols else pal[0], np.float32)
        self.c2 = np.array(hex_a_rgb(cols[1]) if cols and len(cols) > 1 else pal[1], np.float32)
        self.acento = hex_a_rgb(cols[2]) if cols and len(cols) > 2 else pal[2]
        rng = np.random.default_rng(semilla + 7)
        # se calcula a media resolución y se escala: 4 veces más rápido y no se nota en un fondo
        self.w, self.h = W // 2, H // 2
        yy, xx = np.mgrid[0:self.h, 0:self.w].astype(np.float32)
        self.xx, self.yy = xx / self.w, yy / self.h
        self.part = rng.random((70, 4)).astype(np.float32)  # x, y, tamaño, velocidad
        self.grano = [rng.integers(-14, 15, (self.h, self.w, 1)).astype(np.float32) for _ in range(4)]

    def fotograma(self, t: float) -> Image.Image:
        # degradado diagonal que "respira" y gira despacio
        ang = 0.6 + 0.25 * math.sin(t * 0.35)
        m = (self.xx * math.cos(ang) + self.yy * math.sin(ang)) / (abs(math.cos(ang)) + abs(math.sin(ang)))
        m = m + 0.08 * np.sin(self.xx * 6 + t * 0.9) * np.cos(self.yy * 4 - t * 0.6)
        m = np.clip(m, 0, 1)[..., None]
        img = self.c1 * (1 - m) + self.c2 * m
        # viñeta
        d = np.sqrt((self.xx - 0.5) ** 2 + ((self.yy - 0.5) * 1.2) ** 2)
        img *= (1 - 0.55 * np.clip(d * 1.25, 0, 1) ** 2)[..., None]
        if self.tipo in ("grano", "particulas", "rejilla"):
            img = img + self.grano[int(t * 12) % 4] * (0.6 if self.tipo != "grano" else 1.3)
        im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB").resize((W, H), Image.BILINEAR)
        if self.tipo == "particulas":
            capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            dr = ImageDraw.Draw(capa)
            for x, y, tam, vel in self.part:
                py = (y - t * (0.02 + 0.05 * vel)) % 1.0
                px = x + 0.015 * math.sin(t * (0.5 + vel) + y * 10)
                r = 3 + tam * 10
                a = int(60 + 120 * (0.5 + 0.5 * math.sin(t * 2 + x * 20)))
                dr.ellipse([px * W - r, py * H - r, px * W + r, py * H + r], fill=self.acento + (a,))
            capa = capa.filter(ImageFilter.GaussianBlur(2))
            im.paste(capa, (0, 0), capa)
        elif self.tipo == "rejilla":
            capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            dr = ImageDraw.Draw(capa)
            paso = 120
            off = (t * 40) % paso
            for x in range(-paso, W + paso, paso):
                dr.line([(x + off, 0), (x + off, H)], fill=self.acento + (40,), width=2)
            for y in range(-paso, H + paso, paso):
                dr.line([(0, y + off), (W, y + off)], fill=self.acento + (40,), width=2)
            im.paste(capa, (0, 0), capa)
        return im


class LectorVideo:
    """Lee un clip del comprador fotograma a fotograma, ya recortado a 1080x1920."""

    def __init__(self, ruta: Path, desde: float = 0.0, ajuste: str = "completo"):
        if ajuste == "llenar":  # recorta los lados para llenar la pantalla
            vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}"
        else:  # se ve el plano entero; si es horizontal, va sobre una copia desenfocada
            vf = (f"split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                  f"boxblur=24:2,eq=brightness=-0.12[fondo];[b]scale={W}:-2[frente];"
                  f"[fondo][frente]overlay=(W-w)/2:(H-h)/2-80,fps={FPS}")
        self.p = subprocess.Popen(
            [ffmpeg_exe(), "-loglevel", "error", "-stream_loop", "-1", "-ss", str(desde), "-i", str(ruta), "-filter_complex", vf,
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            stdout=subprocess.PIPE,
        )
        self.ultimo = Image.new("RGB", (W, H))

    def siguiente(self) -> Image.Image:
        datos = self.p.stdout.read(W * H * 3)
        if len(datos) == W * H * 3:
            self.ultimo = Image.frombytes("RGB", (W, H), datos)
        return self.ultimo

    def cerrar(self):
        try:
            self.p.kill()
        except Exception:
            pass


# ----------------------------------------------------------------- textos
def partir(texto: str, f: ImageFont.FreeTypeFont, ancho_max: int) -> list[str]:
    lineas, actual = [], ""
    for pal in texto.split():
        prueba = (actual + " " + pal).strip()
        if f.getlength(prueba) <= ancho_max or not actual:
            actual = prueba
        else:
            lineas.append(actual)
            actual = pal
    if actual:
        lineas.append(actual)
    return lineas


def caja_texto(texto: str, estilo: str) -> Image.Image:
    """Devuelve una imagen RGBA con el texto ya maquetado."""
    texto = quitar_emojis(texto)
    ancho_max = SEGURA_X1 - SEGURA_X0
    if estilo == "gancho":
        texto = texto.upper()
        tam = 118
        while True:
            f = fuente("Anton-Regular.ttf", tam)
            lineas = partir(texto, f, ancho_max)
            if (len(lineas) <= 3 and all(f.getlength(l) <= ancho_max for l in lineas)) or tam <= 54:
                break
            tam -= 8
        alto_l = int(tam * 1.12)
        img = Image.new("RGBA", (ancho_max + 40, alto_l * len(lineas) + 40), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for i, l in enumerate(lineas):
            lw = f.getlength(l)
            x = (img.width - lw) / 2
            y = 20 + i * alto_l
            d.text((x + 6, y + 6), l, font=f, fill=(0, 0, 0, 160))
            d.text((x, y), l, font=f, fill=(255, 255, 255, 255), stroke_width=7, stroke_fill=(0, 0, 0, 255))
        return img

    if estilo == "numero":
        # contador gigante de las listas: "#3", "3/5", "Nº 1"
        # con más texto ("#2 Saturno") la letra baja hasta que cabe, en dos líneas como mucho
        tam = 300
        while True:
            f = fuente("Anton-Regular.ttf", tam)
            lineas = partir(texto, f, ancho_max - 20)
            if (len(lineas) <= 2 and tam * len(lineas) <= 320 and all(f.getlength(l) <= ancho_max - 20 for l in lineas)) or tam <= 60:
                break
            tam -= 10
        alto_l = int(tam * 1.14)
        img = Image.new("RGBA", (int(max(f.getlength(l) for l in lineas)) + 80, alto_l * len(lineas) + 40), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for i, l in enumerate(lineas):
            x, y = (img.width - f.getlength(l)) / 2, 20 + i * alto_l
            d.text((x + 8, y + 8), l, font=f, fill=(0, 0, 0, 150))
            d.text((x, y), l, font=f, fill=AMARILLO + (255,), stroke_width=10, stroke_fill=(0, 0, 0, 255))
        return img

    colores = {
        "normal": ((255, 255, 255, 255), (12, 12, 12, 255)),
        "dato": (AMARILLO + (255,), (12, 12, 12, 255)),
        "precio": (AMARILLO + (255,), (12, 12, 12, 255)),
        "pregunta": (CIAN_TT + (255,), (12, 12, 12, 255)),
        "cta": (ROJO_TT + (255,), (255, 255, 255, 255)),
        "aviso": ((12, 12, 12, 230), (255, 255, 255, 255)),
    }
    fondo, color = colores.get(estilo, colores["normal"])
    tam = {"precio": 92, "dato": 84, "pregunta": 80, "cta": 76}.get(estilo, 70)
    while True:
        f = fuente("Montserrat.ttf", tam, "ExtraBold")
        lineas = partir(texto, f, ancho_max - 80)
        if all(f.getlength(l) <= ancho_max - 80 for l in lineas) or tam <= 40:
            break
        tam -= 4
    alto_l = int(tam * 1.25)
    pad_x, pad_y = 34, 20
    anchos = [f.getlength(l) for l in lineas]
    img = Image.new("RGBA", (int(max(anchos)) + pad_x * 2 + 20, alto_l * len(lineas) + pad_y * 2 + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # cajas por línea, como el texto nativo de TikTok
    for i, (l, lw) in enumerate(zip(lineas, anchos)):
        x = (img.width - lw) / 2
        y = 10 + pad_y + i * alto_l
        d.rounded_rectangle([x - pad_x, y - pad_y * 0.6, x + lw + pad_x, y + alto_l - pad_y * 0.2 + 4],
                            radius=22, fill=fondo)
    for i, (l, lw) in enumerate(zip(lineas, anchos)):
        x = (img.width - lw) / 2
        y = 10 + pad_y + i * alto_l
        d.text((x, y), l, font=f, fill=color)
    return img


def pegar_animado(base: Image.Image, capa: Image.Image, cy: int, t: float, estilo: str):
    """Entrada con rebote (0,35 s). El CTA además late."""
    entrada = ease_out_back(t / 0.35)
    escala = 0.6 + 0.4 * entrada
    if estilo == "cta" and t > 0.35:
        escala *= 1 + 0.04 * math.sin((t - 0.35) * 2 * math.pi * 1.6)
    if t < 0.35:
        alfa = min(1.0, t / 0.15)
    else:
        alfa = 1.0
    w, h = max(1, int(capa.width * escala)), max(1, int(capa.height * escala))
    c = capa.resize((w, h), Image.BILINEAR)
    if alfa < 1:
        a = c.getchannel("A").point(lambda v: int(v * alfa))
        c.putalpha(a)
    x = (SEGURA_X0 + SEGURA_X1) // 2 - w // 2
    base.paste(c, (x, int(cy - h / 2)), c)


class Subtitulos:
    """Subtítulos palabra a palabra (grupos de 3, la palabra que suena en amarillo)."""

    def __init__(self, palabras: list[dict]):
        self.grupos = []
        grupo = []
        for p in palabras:
            grupo.append(p)
            if len(grupo) == 3 or re.search(r"[.,!?;:]$", p["w"]):
                self.grupos.append(grupo)
                grupo = []
        if grupo:
            self.grupos.append(grupo)
        self.f = fuente("Montserrat.ttf", 76, "Black")
        self.cache = {}

    def dibujar(self, base: Image.Image, t: float):
        for gi, g in enumerate(self.grupos):
            ini = g[0]["t"]
            fin = self.grupos[gi + 1][0]["t"] if gi + 1 < len(self.grupos) else g[-1]["t"] + g[-1]["d"] + 0.3
            if ini <= t < fin:
                activa = 0
                for i, p in enumerate(g):
                    if t >= p["t"]:
                        activa = i
                clave = (gi, activa)
                if clave not in self.cache:
                    self.cache[clave] = self._render(g, activa)
                img = self.cache[clave]
                pop = ease_out_back((t - ini) / 0.18)
                esc = 0.85 + 0.15 * pop
                img2 = img.resize((max(1, int(img.width * esc)), max(1, int(img.height * esc))), Image.BILINEAR)
                x = (SEGURA_X0 + SEGURA_X1) // 2 - img2.width // 2
                base.paste(img2, (x, SUBS_Y - img2.height // 2), img2)
                return

    def _render(self, g, activa):
        pals = [quitar_emojis(p["w"]).upper().rstrip(".,;:") for p in g]
        esp = self.f.getlength(" ")
        anchos = [self.f.getlength(p) for p in pals]
        total = sum(anchos) + esp * (len(pals) - 1)
        f = self.f
        if total > SEGURA_X1 - SEGURA_X0:
            f = fuente("Montserrat.ttf", int(76 * (SEGURA_X1 - SEGURA_X0) / total), "Black")
            esp = f.getlength(" ")
            anchos = [f.getlength(p) for p in pals]
            total = sum(anchos) + esp * (len(pals) - 1)
        img = Image.new("RGBA", (int(total) + 40, 130), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        x = 20
        for i, (p, aw) in enumerate(zip(pals, anchos)):
            color = AMARILLO if i == activa else (255, 255, 255)
            d.text((x, 20), p, font=f, fill=color + (255,), stroke_width=8, stroke_fill=(0, 0, 0, 255))
            x += aw + esp
        return img


# ----------------------------------------------------------------- efectos de sonido (hechos con código, sin derechos)
def _env(n, ataque, caida):
    t = np.linspace(0, 1, n)
    return np.minimum(t / max(ataque, 1e-3), 1) * np.exp(-t * caida)


def sfx_whoosh(dur=0.38):
    n = int(dur * SR)
    rng = np.random.default_rng(7)
    ruido = rng.standard_normal(n).astype(np.float32)
    # filtro paso bajo que se abre y se cierra: suena a "fiu"
    salida = np.zeros(n, dtype=np.float32)
    acc = 0.0
    corte = 0.02 + 0.25 * np.sin(np.linspace(0, np.pi, n)) ** 2
    for i in range(n):
        acc += corte[i] * (ruido[i] - acc)
        salida[i] = acc
    t = np.linspace(0, 1, n)
    return (salida * np.sin(np.pi * t) ** 1.5 * 0.9).astype(np.float32)


def sfx_pop(dur=0.09):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 900 * np.exp(-t * 25) + 250
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 45) * 0.5).astype(np.float32)


def sfx_ding(dur=0.7):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.sin(2 * np.pi * 1318.5 * t) + 0.6 * np.sin(2 * np.pi * 1760 * t) + 0.3 * np.sin(2 * np.pi * 2637 * t)
    return (s * np.exp(-t * 6) * 0.25).astype(np.float32)


def poner(pista: np.ndarray, sonido: np.ndarray, t: float, vol: float = 1.0):
    a = max(0, int(t * SR))
    seg = sonido[: max(0, len(pista) - a)]
    pista[a:a + len(seg)] += seg * vol

# ----------------------------------------------------------------- montaje
def crear(ruta_guion: Path, solo_portada: bool = False):
    guion = json.loads(ruta_guion.read_text(encoding="utf-8"))
    raiz = ruta_guion.parent
    salida = raiz / guion.get("salida", "video.mp4")
    voz_cfg = guion.get("voz") or {}
    usar_voz = bool(voz_cfg.get("activar", True)) and any(e.get("locucion") for e in guion["escenas"])
    usar_subs = guion.get("subtitulos", True) and any(e.get("locucion") for e in guion["escenas"])
    tmp = Path(tempfile.mkdtemp(prefix="corto_"))

    # 1. Voz por escena -> duración real de cada escena
    # (la portada no necesita voz: así sale al momento)
    escenas = []
    textos = {i: e["locucion"] for i, e in enumerate(guion["escenas"]) if e.get("locucion")}
    voces = generar_voces(textos, voz_cfg, tmp) if usar_voz and not solo_portada else {}
    for i, e in enumerate(guion["escenas"]):
        audio, palabras = voces.get(i, (None, []))
        if audio is None and usar_subs and e.get("locucion"):
            # sin voz: subtítulos a ritmo de lectura (2,6 palabras/s)
            ws = e["locucion"].split()
            palabras = [{"t": k / 2.6, "d": 1 / 2.6, "w": w} for k, w in enumerate(ws)]
            e = {**e, "duracion": max(float(e.get("duracion", 2.5)), len(ws) / 2.6 + 0.4)}
        dur_voz = len(audio) / SR + 0.25 if audio is not None else 0
        dur = max(float(e.get("duracion", 2.5)), dur_voz)
        escenas.append({**e, "audio": audio, "palabras": palabras, "dur": dur})
        if solo_portada:
            break

    # 2. Preparar escenas (lienzos, textos, subtítulos)
    inicio = 0.0
    for e in escenas:
        e["ini"] = inicio
        inicio += e["dur"]
        e["fondo_gen"] = None
        if e.get("video"):
            e["lienzo"] = None
        elif e.get("imagen"):
            e["lienzo"] = lienzo_escena(cargar_imagen(raiz / e["imagen"]), MARGEN * DETALLE, e.get("ajuste", "llenar"))
        else:
            e["lienzo"] = None
            e["fondo_gen"] = FondoGenerado(e.get("fondo", guion.get("fondo")), semilla=len(escenas))
        e["capa"] = caja_texto(e["texto"], e.get("estilo", "normal")) if e.get("texto") else None
        e["subs"] = Subtitulos(e["palabras"]) if usar_subs and e["palabras"] else None
    total = inicio

    if solo_portada:
        e = escenas[0]
        if e["fondo_gen"]:
            img = e["fondo_gen"].fotograma(1.0)
        else:
            img = fotograma_imagen(e["lienzo"], "quieto", 0, 0) if e["lienzo"] else LectorVideo(raiz / e["video"]).siguiente()
        if e["capa"]:
            pegar_animado(img, e["capa"], POS_Y.get(e.get("posicion", "arriba"), 300), 1.0, e.get("estilo", "normal"))
        destino = salida.with_name(salida.stem + "-portada.jpg")
        img.save(destino, quality=92)
        print(f"PORTADA: {destino}")
        return

    # 3. Vídeo: fotogramas por tubería a ffmpeg
    video_tmp = tmp / "video.mp4"
    enc = subprocess.Popen(
        [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "21",
         "-pix_fmt", "yuv420p", str(video_tmp)],
        stdin=subprocess.PIPE,
    )
    n_total = int(round(total * FPS))
    print(f"Montando {len(escenas)} escenas, {total:.1f} s ({n_total} fotogramas)...")
    for idx, e in enumerate(escenas):
        n = int(round((e["ini"] + e["dur"]) * FPS)) - int(round(e["ini"] * FPS))
        lector = LectorVideo(raiz / e["video"], float(e.get("desde", 0)), e.get("ajuste", "completo")) if e.get("video") else None
        planos = planos_de(e, guion)
        n_plano = n / planos
        for k in range(n):
            t = k / FPS
            p = k / max(1, n - 1)
            golpe = max(0.0, 1 - t / 0.22) if idx > 0 else 0.0  # pequeño "punch" en cada corte
            if lector:
                img = lector.siguiente()
                if golpe > 0:
                    z = 1 + 0.06 * ease_in_out(golpe)
                    vw, vh = W / z, H / z
                    img = img.resize((W, H), Image.BILINEAR, box=((W - vw) / 2, (H - vh) / 2, (W + vw) / 2, (H + vh) / 2))
            elif e["fondo_gen"]:
                img = e["fondo_gen"].fotograma(e["ini"] + t)
            else:
                pl = min(planos - 1, int(k / n_plano))
                pp = (k - pl * n_plano) / max(1, n_plano - 1)
                if pl == 0:
                    img = fotograma_imagen(e["lienzo"], e.get("movimiento", "zoom_in"), min(1.0, pp), ease_in_out(golpe))
                else:
                    g = max(0.0, 1 - (k - pl * n_plano) / FPS / 0.18)
                    img = fotograma_reencuadre(e["lienzo"], pl, min(1.0, pp), ease_in_out(g))
            if e["capa"]:
                retardo = float(e.get("texto_retardo", 0.1))
                if t >= retardo:
                    pegar_animado(img, e["capa"], POS_Y.get(e.get("posicion", "arriba"), 300), t - retardo,
                                  e.get("estilo", "normal"))
            if e["subs"]:
                e["subs"].dibujar(img, t - 0.12)
            if guion.get("barra_progreso", True):
                # barra fina abajo: retiene porque se ve cuánto falta
                frac = (e["ini"] + t) / total
                ImageDraw.Draw(img).rectangle([0, H - 14, int(W * frac), H], fill=AMARILLO)
            enc.stdin.write(img.tobytes())
        if lector:
            lector.cerrar()
        print(f"  escena {idx + 1}/{len(escenas)} lista")
    enc.stdin.close()
    enc.wait()

    # 4. Audio: voz colocada en cada escena + música con bajada automática bajo la voz
    pista = np.zeros(int(total * SR) + SR, dtype=np.float32)
    voz_env = np.zeros_like(pista)
    for e in escenas:
        if e["audio"] is not None:
            a = int((e["ini"] + 0.12) * SR)
            seg = e["audio"][: len(pista) - a]
            pista[a:a + len(seg)] += seg
            voz_env[a:a + len(seg)] = 1.0
    if guion.get("efectos", True):
        whoosh, pop, ding = sfx_whoosh(), sfx_pop(), sfx_ding()
        for idx, e in enumerate(escenas):
            if idx > 0:
                poner(pista, whoosh, e["ini"] - 0.2, 0.45)
            if e["capa"] is not None:
                fuerte = e.get("estilo") in ("dato", "numero")
                poner(pista, ding if fuerte else pop, e["ini"] + float(e.get("texto_retardo", 0.1)), 0.5)
    musica = guion.get("musica")
    if musica:
        mwav = tmp / "musica.wav"
        a_wav(raiz / musica, mwav)
        m = leer_wav(mwav)
        reps = int(np.ceil(len(pista) / len(m)))
        m = np.tile(m, reps)[: len(pista)]
        vol = float(guion.get("volumen_musica", 0.22))
        # bajada suave de la música mientras se habla
        k = int(0.15 * SR)
        suav = np.convolve(voz_env, np.ones(k) / k, mode="same")
        ganancia = vol * (1 - 0.6 * suav)
        fade = np.ones_like(m)
        nf = int(1.2 * SR)
        fade[-nf:] = np.linspace(1, 0, nf)
        pista += m * ganancia * fade
    pico = np.abs(pista).max() if len(pista) else 0
    if pico > 0.98:
        pista *= 0.98 / pico
    audio_wav = tmp / "audio.wav"
    with wave.open(str(audio_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((pista * 32767).astype(np.int16).tobytes())

    # 5. Unir vídeo + audio
    subprocess.run(
        [ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(video_tmp), "-i", str(audio_wav),
         "-c:v", "copy", *(["-af", "loudnorm=I=-14:TP=-1.5:LRA=11"] if pico > 0.01 else []),  # volumen de redes
         "-ar", str(SR), "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(salida)],
        check=True,
    )
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"LISTO: {salida}  ({total:.1f} s, 1080x1920)")


def comprobar():
    print("Python", sys.version.split()[0])
    print("ffmpeg:", ffmpeg_exe())
    for f in ["Anton-Regular.ttf", "Montserrat.ttf"]:
        print("fuente", f, "OK" if (FUENTES / f).exists() else "FALTA")
    with tempfile.TemporaryDirectory() as d:
        try:
            generar_voz("Hola", "es-ES-AlvaroNeural", "+0%", Path(d), "p")
            print("voz online: OK")
        except Exception as ex:
            print(f"voz online: no responde ({type(ex).__name__}). No pasa nada: se usará la voz local (descarga 120 MB la primera vez).")
    print("TODO LISTO")


for _s in (sys.stdout, sys.stderr):  # la consola de Windows no siempre entiende tildes y símbolos
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    orden = sys.argv[1]
    if orden == "comprobar":
        comprobar()
    elif orden == "voces":
        asyncio.run(_listar_voces(sys.argv[2] if len(sys.argv) > 2 else "es"))
    elif orden == "crear":
        crear(Path(sys.argv[2]).resolve())
    elif orden == "portada":
        crear(Path(sys.argv[2]).resolve(), solo_portada=True)
    elif orden == "fondos":
        destino = Path(sys.argv[2] if len(sys.argv) > 2 else "muestra-fondos")
        destino.mkdir(parents=True, exist_ok=True)
        for pal in PALETAS:
            for tipo in ("degradado", "particulas", "rejilla", "grano"):
                FondoGenerado({"tipo": tipo, "paleta": pal}).fotograma(2.0).resize((270, 480)).save(
                    destino / f"{pal}-{tipo}.jpg", quality=85)
        print(f"Muestras en {destino}/ (paleta-tipo.jpg)")
    else:
        print(__doc__)
        sys.exit(1)
