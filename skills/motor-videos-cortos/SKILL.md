---
name: motor-videos-cortos
description: Crea vídeos cortos verticales (9:16) pensados para hacerse virales en TikTok, Instagram Reels y YouTube Shorts, sobre cualquier tema y sin grabar nada ni salir en cámara. Elige un formato viral probado (lista, dato curioso, historia, mito o realidad, pregunta), escribe el guion con gancho, pone voz en off IA gratis, subtítulos palabra a palabra, textos animados y fondos animados generados por código, y deja el texto de publicación con hashtags. Úsala cuando pidan "hazme un short/reel/tiktok de…", "vídeo corto viral sobre…", "vídeos para mi canal de curiosidades", "contenido sin mostrar la cara", "serie de vídeos cortos". Para anuncios de un producto en TikTok Shop usa el motor TikTok Shop.
---

# Motor vídeos cortos

## Qué hace
Convierte un tema en uno o varios vídeos verticales de 20 a 60 s listos para subir: gancho en los 2 primeros segundos, voz en off, subtítulos palabra a palabra, textos animados, barra de progreso y un cierre que invita a comentar o seguir. **Cada escena enseña lo que se está diciendo:** si el usuario no tiene fotos o clips, el motor los busca solo en bancos libres de derechos (NASA, Wikimedia Commons, Openverse y, con clave gratis, Pexels) y los anima (zoom, paneo, giro lento). Si una escena no encuentra nada, usa un fondo animado generado con código. Cuesta 0 €.

Habla con el usuario en su idioma (por defecto, español de España), con frases cortas y sin tecnicismos.

## 0. Preparar el ordenador (solo la primera vez)
Necesita **uv**, un programa pequeño que descarga solo Python, ffmpeg y lo demás. Comprueba `uv --version`. Si no está, explícale qué es en una frase y, con su permiso, instálalo:
- Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
- Mac o Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`

Luego: `uv run "<ruta de esta skill>/recursos/motor.py" comprobar` → tiene que acabar en `TODO LISTO`.

> Montar el vídeo exige ejecutar comandos (Claude Code o Cowork). En un chat sin acceso al ordenador, entrega solo guiones y textos y explica cómo montarlo después.

## 1. Entrevista (un solo mensaje; no repitas lo que ya te haya dado)
1. **Tema o nicho** del canal (curiosidades, historia, deporte, motivación, terror, finanzas personales, ciencia, su negocio…) y, si lo tiene, un tema concreto para este vídeo.
2. **Cuántos vídeos** (por defecto 3, cada uno con gancho y formato distintos).
3. **Formato** (si no lo sabe, elígelo tú con `recursos/formatos.md`).
4. **Voz:** chico, chica o sin voz. Idioma y acento.
5. **Material propio (opcional):** fotos o clips suyos con derechos. Si no tiene, fondos generados.
6. **¿Busco virales** de su nicho para copiar gancho y estructura? (Recomiéndalo la primera vez.)

## 2. Investigar
- **Datos:** todo dato que salga en el vídeo tiene que ser verdad. Si tienes búsqueda web, comprueba cada cifra en al menos una fuente fiable; si no puedes comprobarla, no la uses o dilo como "se calcula que…". Nunca inventes datos, citas ni estudios.
- **Virales (si dijo que sí):**
  ```
  uv run "<skill>/recursos/virales.py" buscar "<nicho> shorts"
  uv run "<skill>/recursos/virales.py" analizar "<enlace>" "<proyecto>/referencias/ref-1"
  ```
  Mira las hojas de fotogramas, saca gancho, estructura, ritmo y cierre. Se copia la **estructura**, nunca el contenido, la voz ni las imágenes de otro.
  Para la referencia que más te guste, pásala también por `ver_video.py` (ver `recursos/revisar-video.md`): da movimiento y volumen segundo a segundo, útil para copiar el ritmo.

## 3. Guion
Lee `recursos/formatos.md` y escribe `guion-N.json` siguiendo `recursos/plantilla-guion.json`:
- Escena 1 = **gancho** (estilo `gancho`, posición `centro`, ≤ 2,5 s, ≤ 10 palabras).
- Cada escena = una idea. Locuciones cortas (8–20 palabras). Ritmo ≈ 2,6 palabras por segundo.
- Cambia de fondo o paleta cada 1–2 escenas para que haya movimiento visual.
- Estilos de texto: `gancho`, `numero` (#1, 2/5), `dato` (cifra clave), `pregunta`, `normal`, `cta`, `aviso`.
- Cierre: pregunta para comentarios o "sígueme para la parte 2", y si se puede, una frase que enlace con el principio (bucle).
- Duración total: 20–45 s (hasta 60 s solo para historias).

Enséñale al usuario el guion en texto (gancho + locución por escenas) **antes de montar**, y cambia lo que pida.

## 4. Imágenes de cada escena (gasta pocos tokens)
No busques imágenes tú navegando: lo hace `imagenes.py`.
1. En cada escena del guion que no tenga `imagen`/`video` propio, escribe `"buscar": "<2-4 palabras EN INGLÉS de lo que se ve>"` (p. ej. `"Venus planet"`, `"Saturn Cassini"`, `"ancient Rome forum"`). Para clip en movimiento añade `"buscar_video": true`. Espacio y ciencia: `"fuentes": ["nasa", "wikimedia", "openverse"]`.
2. Ejecuta: `uv run "<skill>/recursos/imagenes.py" guion guion-1.json`
3. **Obligatorio antes de montar:** abre `hoja-escenas.jpg` y repasa escena por escena, empezando por las que el programa marca como DUDOSA. El buscador solo lee títulos: a veces trae algo que comparte una palabra y no tiene nada que ver (pides "Kennedy" y sale el Centro Kennedy). Apunta para cada una qué se ve y si es lo que dice la voz. No vale si es otra persona, un mapa, un gráfico, un dibujo, tiene texto incrustado o está borrosa. Cambia su `buscar` (nombre propio + qué es + año: `"John F. Kennedy Rice University 1962"`, `"Saturn V launch"`) y repite solo esas: `... guion guion-1.json --rehacer 3,5`. Vuelve a mirar la hoja. No montes con ninguna foto equivocada.
   **Personas concretas:** nunca pongas el nombre de alguien sobre la foto de otro. Si tras 2 intentos no sale esa persona, enseña otra cosa cierta (su cohete, el lugar, un objeto) y quita el nombre del rótulo.
4. Si un vídeo encontrado empieza con títulos, pon `"desde": <segundo>` en la escena.
5. Se monta `guion-1.listo.json` (el que genera el programa). Los créditos quedan en `creditos.txt`.

Si una escena no sale con `--rehacer`, saca 6 candidatas y elige: `uv run "<skill>/recursos/imagenes.py" buscar "Saturn" candidatas/saturno --fuentes nasa`, mira `hoja.jpg` y pon la elegida como `"imagen": "candidatas/saturno/candidata1.jpg"` (el crédito se apunta solo).

Las fotos llenan la pantalla (recortan los lados); si se corta algo importante, `"ajuste": "completo"`. Las que duran casi 3 s o más cambian solas de encuadre cada 2 s; para dejarlas en un solo plano, `"cortes": false`.

Movimientos para fotos: `zoom_in`, `zoom_out`, `izquierda`, `derecha`, `arriba`, `abajo`, `zoom_fuerte`, `girar` (planetas y objetos redondos). Vídeos: `"ajuste": "completo"` (por defecto, se ve entero) o `"llenar"` (recorta los lados).
**Pexels** (personas, ciudades, comida, deporte…) necesita una clave gratis del usuario (pexels.com/api) en la variable `PEXELS_API_KEY`. Si el tema no es espacio, ciencia o historia, recomiéndasela **antes** de buscar: sin ella solo quedan Wikimedia y Openverse, y Openverse admite unas 10 búsquedas al día. Si te la da, guárdala como variable de entorno de su usuario (Windows: `setx PEXELS_API_KEY <clave>`) y no la repitas en el chat.

## 5. Montar
```
uv run "<skill>/recursos/motor.py" portada guion-1.listo.json   (prueba rápida de la primera escena)
uv run "<skill>/recursos/motor.py" crear guion-1.listo.json
```
Para ver los fondos disponibles: `uv run "<skill>/recursos/motor.py" fondos muestra-fondos`.
Un vídeo de 40 s tarda 1–3 minutos.

## 5b. Revisar antes de entregar (obligatorio)
Mira el vídeo entero con `ver_video.py` y la lista de control de `recursos/revisar-video.md`:
```
uv run "<skill>/recursos/ver_video.py" "<proyecto>/<salida del guion>.mp4"
```
Lee `linea-de-tiempo.md` y **todas** las hojas. Si sale algún tramo de 3 s o más quieto o con zoom lento, el gancho tarda más de 1,5 s en cambiar o falla el guion, corrige el guion (escenas más cortas, `zoom_fuerte`/`girar`, otro fondo o clip) y vuelve a montar. Como mucho 2 vueltas. Al entregar, di la nota (0–10) y los 3 cambios que más lo mejorarían.

## 6. Entregar
Para cada vídeo: el mp4, la portada y un `publicar.txt` con título/descripción (1–2 líneas con gancho), 3–5 hashtags del nicho y la hora recomendada para publicar. Recuerda al usuario:
- Marcar el vídeo como **contenido generado con IA** cuando la voz sea sintética (TikTok, YouTube e Instagram lo piden).
- Créditos: copia en la descripción los de `creditos.txt` que lo pidan (licencias CC BY). Las de la NASA no lo exigen, pero no puede parecer que la NASA respalda el vídeo.
- Música: solo la de la biblioteca de la propia app o una con derechos. El motor no trae música, pero mezcla la tuya: `"musica": "cancion.mp3"` (se baja sola cuando habla la voz). Efectos de sonido incluidos; se quitan con `"efectos": false`.

## Si algo falla
- Prueba sin voz (solo subtítulos): `"voz": {"activar": false}`.
- **La voz online no responde:** no hay que hacer nada, el motor pasa solo a la voz local (`voz_local.py`, modelo libre Kokoro; 120 MB la primera vez). Para usarla siempre (sin internet o con licencia clara para negocios): `"voz": {"proveedor": "local"}`. Voces: em_alex (chico), ef_dora (chica) en español. Avisa al usuario de qué voz se ha usado.
- Texto que se sale o queda pequeño: acorta la frase (máximo ~8 palabras por texto en pantalla).
- Un clip o foto no carga: revisa la ruta (relativa a la carpeta del guion).

## Con qué herramientas funciona
Cuéntaselo al usuario la primera vez, marcando lo que ya tiene. Nada es obligatorio salvo la primera.

| Herramienta | Coste | Qué gana |
|---|---|---|
| Claude Code (o Cowork) | Plan de pago de Claude | Imprescindible: monta el vídeo |
| Pexels (clave) | Gratis | Fotos y clips de personas, ciudades, comida, deporte |
| vidIQ (conector) | Gratis con límite / de pago | Ver qué temas y ganchos ya funcionan en su nicho |
| Canva (conector) | Gratis / de pago | Retocar la portada |
| Motor de vídeos largos y motor TikTok Shop | Aparte | Vídeos para YouTube y anuncios de producto |
