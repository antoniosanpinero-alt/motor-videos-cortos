# Revisar un vídeo antes de entregarlo (autocrítica con ver_video.py)

El motor no entrega un vídeo sin haberlo "visto" antes. `ver_video.py` convierte el mp4 en algo que
Claude puede leer: fotogramas con la hora quemada (`[MM:SS]`), uno justo después de cada corte, movimiento y
volumen segundo a segundo, silencios y la voz transcrita con tiempos, todo en `linea-de-tiempo.md`.

```
uv run "<skill>/recursos/ver_video.py" "<carpeta>/VIDEO.mp4" --modo normal
```
- Deja `VIDEO_analisis/` junto al vídeo: `linea-de-tiempo.md`, `hojas/` (12 fotogramas por imagen) y `fotogramas/`.
- `--sin-voz` si el vídeo no lleva voz o hay prisa. `--modo detalle` para mirar manos, textos pequeños o fallos finos de IA.
- La 1ª vez descarga el modelo de voz (~500 MB): avísalo.
- En Windows, si `uv` no puede instalar Python dentro de la app de Claude: `set UV_PYTHON_INSTALL_DIR=%USERPROFILE%\.uv\python` y repite.

## Cómo mirar (sin saltarse pasos)
1. Lee `linea-de-tiempo.md` entero.
2. Mira **todas** las hojas en orden, como movimiento continuo: compara cada fotograma con el anterior.
3. Abre fotogramas sueltos para el primer segundo, el último, los textos y cualquier duda.
4. Cruza imagen y sonido: lo que se dice, ¿se ve a la vez? ¿Subtítulos sincronizados? ¿Los golpes de volumen caen en los cortes?
5. Cita cada fallo como `[MM:SS]`. Lo que no esté en un fotograma, no lo afirmes.

## Lista de control (vertical corto)
| Qué | Dónde mirarlo | Falla si… |
|---|---|---|
| Gancho | primer corte y movimiento de 0–2 s, fotograma del segundo 0 | el primer cambio visual llega después de 1,5 s, o el texto del gancho no se lee de un vistazo |
| Movimiento | "Tramos … quietos o solo con zoom lento" | hay **cualquier tramo de 3 s o más** quieto o con zoom lento (las fotos con zoom no venden) |
| Ritmo | duración media de plano | planos de más de 3–4 s sin cambio |
| Guion | compara plano a plano con el guion (y el guion de rodaje si existe) | aparece algo que no estaba en la lista cerrada, o falta un plano |
| Errores de IA | fotogramas en detalle | manos raras, texto deformado, el producto cambia de forma/color entre planos, caras que se derriten |
| Textos | fotogramas | tapados por la interfaz (15 % de abajo y franja derecha), cortados, poco contraste, faltas |
| Voz y subtítulos | voz transcrita vs subtítulos | desincronizados o con palabras distintas; voz tapada por la música |
| Audio | volumen y silencios | silencios no buscados, saltos bruscos, nada que marque los cortes |
| Final | últimos 3 s | sin llamada a la acción clara o cortado de golpe |

## Qué hacer con el resultado
1. Nota de 0 a 10 y lista de fallos (`[MM:SS]` · qué pasa · arreglo concreto en el guion, el prompt o el clip).
2. Si la nota es menor de 7 o hay un fallo de guion o de movimiento: arregla el guion y vuelve a montar.
   Repite como mucho **2 vueltas**; si sigue sin llegar, entrega igualmente y explica qué falta y por qué
   (p. ej. "necesita clips IA en las escenas 2 y 3").
3. Al entregar, dile al usuario la nota final y los 3 cambios que más subirían el vídeo. No escondas fallos.
4. Borra `VIDEO_analisis/` al terminar si el usuario no lo quiere guardar (pesa varios MB).

## Analizar vídeos de referencia
`ver_video.py` también sirve para referencias (más detalle que `virales.py analizar`: movimiento y volumen por segundo
y fotogramas cada pocos décimas). Pásale directamente el enlace (YouTube, TikTok, Instagram): lo descarga solo a 1080p con sonido.
Saca la estructura plano a plano y la receta replicable; copia estructuras, nunca contenido.

## Límites
- Algo que dure menos de ~0,5 s puede caer entre dos fotogramas: usa `--modo detalle` si importa.
- No "oye" la música: la deduce del volumen. No reconoce canciones ni voces.
- Si el usuario tiene Gemini, puede pasarle el mismo vídeo como segunda opinión (Gemini oye la música).
