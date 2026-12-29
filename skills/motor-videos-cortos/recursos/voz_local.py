# /// script
# requires-python = ">=3.10,<3.15"
# dependencies = ["kokoro-onnx>=0.7,<0.8", "numpy"]
# ///
"""
Voz de reserva: se genera en el propio ordenador, sin internet ni cuentas.
La usan los otros programas del motor cuando la voz online no responde (o si el guion lo pide).
Usa el modelo libre Kokoro (licencia Apache 2.0). La primera vez descarga unos 120 MB.

    uv run voz_local.py lote.json

lote.json: {"voz": "es-ES-AlvaroNeural", "velocidad": "+8%", "frases": [{"texto": "...", "wav": "ruta.wav"}]}
Escribe cada wav (44100 Hz, mono) y, al lado, ruta.json con las palabras y sus tiempos [{"t","d","w"}].
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
import wave
from pathlib import Path

import numpy as np

CARPETA = Path.home() / ".motores-video" / "voz"
BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
ARCHIVOS = {"kokoro-v1.0.int8.onnx": 92361271, "voices-v1.0.bin": 28214398}  # nombre: bytes
SR = 44100
PAUSAS = {",": 0.12, ";": 0.2, ":": 0.2, ".": 0.32, "!": 0.32, "?": 0.32, "…": 0.35}

# idioma: (código de pronunciación, voz de chico, voz de chica)
VOCES = {
    "es": ("es", "em_alex", "ef_dora"),
    "en": ("en-us", "am_michael", "af_heart"),
    "it": ("it", "im_nicola", "if_sara"),
    "pt": ("pt-br", "pm_alex", "pf_dora"),
    "fr": ("fr-fr", "ff_siwis", "ff_siwis"),
}
CHICAS = {"elvira", "ximena", "dalia", "elena", "salome", "catalina", "camila", "paloma", "ava", "aria", "jenny",
          "emma", "michelle", "ana", "sonia", "libby", "elsa", "isabella", "francisca", "thalita", "raquel", "denise",
          "eloise", "vivienne"}


def descargar():
    CARPETA.mkdir(parents=True, exist_ok=True)
    for nombre, tam in ARCHIVOS.items():
        ruta = CARPETA / nombre
        if ruta.exists() and ruta.stat().st_size == tam:
            continue
        print(f"Descargando la voz local ({tam // 1_000_000} MB, solo la primera vez)...", flush=True)
        parcial = ruta.with_suffix(".parcial")
        with urllib.request.urlopen(BASE + nombre, timeout=60) as r, open(parcial, "wb") as f:
            while trozo := r.read(1 << 20):
                f.write(trozo)
        if parcial.stat().st_size != tam:
            parcial.unlink()
            sys.exit("ERROR: la descarga de la voz local se cortó. Repite.")
        parcial.replace(ruta)


def elegir_voz(pedida: str):
    """Acepta un nombre de Kokoro (em_alex) o uno de Edge (es-ES-AlvaroNeural) y busca el equivalente."""
    if re.fullmatch(r"[a-z][mf]_[a-z]+", pedida):
        idioma = {"e": "es", "a": "en-us", "b": "en-gb", "i": "it", "p": "pt-br", "f": "fr-fr"}.get(pedida[0], "es")
        return idioma, pedida
    codigo, chico, chica = VOCES.get(pedida[:2].lower(), VOCES["es"])
    nombre = pedida.split("-")[-1].lower().replace("multilingual", "").replace("neural", "")
    if pedida.lower().startswith("es-") and not pedida.lower().startswith("es-es"):
        codigo = "es-419"  # acento latino
    return codigo, chica if nombre in CHICAS else chico


def trozos(texto: str) -> list[str]:
    return [t for t in re.split(r"(?<=[,;:.!?…])\s+", texto.strip()) if re.search(r"\w", t)]


def peso(palabra: str) -> float:
    """Cuánto se tarda en decirla, a ojo: por letras; los números escritos en cifras cuentan más."""
    return 1.2 + sum(3.5 if c.isdigit() else 1 for c in palabra if c.isalnum())


def decir(k, texto: str, voz: str, idioma: str, velocidad: float):
    audio, palabras, t = [], [], 0.0
    for trozo in trozos(texto):
        a, sr = k.create(trozo, voice=voz, speed=velocidad, lang=idioma, trim=True)
        a = np.asarray(a, np.float32)
        a = np.interp(np.arange(0, len(a), sr / SR), np.arange(len(a)), a).astype(np.float32)
        ws = trozo.split()
        total, dur, x = sum(map(peso, ws)), len(a) / SR, t
        for w in ws:
            d = dur * peso(w) / total
            palabras.append({"t": round(x, 3), "d": round(d, 3), "w": w})
            x += d
        silencio = np.zeros(int(PAUSAS.get(trozo[-1], 0.08) * SR), np.float32)
        audio += [a, silencio]
        t += dur + len(silencio) / SR
    if not audio:
        return np.zeros(int(0.2 * SR), np.float32), []
    return np.concatenate(audio[:-1]), palabras


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    lote = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    descargar()
    from kokoro_onnx import Kokoro

    k = Kokoro(str(CARPETA / "kokoro-v1.0.int8.onnx"), str(CARPETA / "voices-v1.0.bin"))
    idioma, voz = elegir_voz(lote.get("voz") or "es-ES-AlvaroNeural")
    m = re.search(r"-?\d+", str(lote.get("velocidad") or "0"))
    velocidad = min(1.5, max(0.7, 1 + int(m.group()) / 100)) if m else 1.0
    for f in lote["frases"]:
        a, palabras = decir(k, f["texto"], voz, idioma, velocidad)
        pico = float(np.abs(a).max()) or 1.0
        a = a * (0.89 / pico)
        with wave.open(f["wav"], "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((a * 32767).astype(np.int16).tobytes())
        Path(f["wav"]).with_suffix(".json").write_text(json.dumps(palabras, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    main()
