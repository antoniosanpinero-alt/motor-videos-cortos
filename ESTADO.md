# Estado: motor-videos-cortos (prototipo)

**Versión:** 0.2.0 · **Estado:** prototipo listo para revisar · **Última noche:** 12 dic 2026

## Noche del 12 dic: v0.2 (lo que pidió Antonio el 11 dic)
- **Cada escena muestra lo que se dice.** Nuevo `recursos/imagenes.py`: Claude pone en el guion `"buscar": "Venus planet"` por escena, el programa busca en bancos libres (Pexels con clave gratis del usuario, Wikimedia, Openverse, NASA), descarga la mejor, guarda créditos y hace UNA hoja de miniaturas. Repetir solo las escenas malas con `--rehacer 3,5` (las demás se reutilizan). Así se gastan muy pocos tokens.
- Motor: vídeos horizontales encajados en vertical sobre fondo desenfocado (`ajuste`), movimientos nuevos `girar` y `zoom_fuerte`.
- Prueba `pruebas/espacio-v2/`: mismo guion con imágenes y vídeo reales de la NASA (Venus, el Sol, púlsar, Saturno, la Tierra, galaxia). Vídeo grande: carpeta del proyecto `motor-videos-cortos/prueba-espacio-v2-con-imagenes.mp4`. Primera búsqueda: 2 de 8 escenas malas (un cohete en vez de Venus, una infografía con texto); corregidas cambiando la búsqueda, como lo hará el motor.
- Desde la nube Wikimedia y Openverse dieron "demasiadas peticiones" (IP compartida); en un PC normal no debería pasar. La NASA funcionó perfecta.

## Qué falta
1. Probar en tu PC con voz real.
2. Para temas que no son del espacio (historia, deporte, personas…) lo mejor es Pexels: el comprador se saca una clave gratis en pexels.com/api. El motor le guía.
3. Ideas v0.3: recortar el objeto de la foto y ponerlo sobre fondo animado; textos que señalen partes de la imagen.

## Preguntas para Antonio
1. ¿Así ya es lo que tenías en la cabeza?
2. Cuando lo apruebes, crea el repo privado `motor-videos-cortos` y lo muevo allí.

## Pedido de Antonio (11 dic) para la v0.2 (HECHO)
- La v0.1 es "fondo + subtítulos": no se ve nada de lo que se explica. **Cada escena tiene que mostrar lo que se dice** (si se habla de Venus girando, se ve Venus girando).
- Fuente de las imágenes: **buscarlas en la web**, en bancos libres de derechos (Wikimedia Commons, NASA, Openverse; ya permitidos en la red de la nube). Las fotos/clips propios del usuario, si los da, van primero.
- **Ahorrar tokens:** que lo haga un script (`recursos/imagenes.py buscar "<palabras>"` por escena, descarga la mejor candidata y guarda autor/licencia en `creditos.txt`), no Claude navegando. Claude solo escribe en el guion `"buscar": "venus planet rotation"` por escena y mira UNA hoja de miniaturas para validar.
- Dar vida a las fotos fijas: Ken Burns, recorte del objeto con fondo animado, rotación lenta si es un planeta/objeto redondo, etc. Si hay vídeo libre (NASA tiene), usarlo.
- Atribución obligatoria en la descripción cuando la licencia la pida (CC BY). Nada de imágenes con copyright cogidas de Google.
- Rehacer la prueba del espacio con imágenes reales y comparar.

## Qué hice la primera noche
- Estructura completa de plugin (copiada de `plantilla-motor/`), skill `motor-videos-cortos` con entrevista, investigación, guion, montaje y entrega.
- Motor de vídeo (`recursos/motor.py`) a partir del del motor de anuncios TikTok, con lo nuevo para vídeos virales:
  - **Fondos animados generados por código** (degradado, partículas, rejilla, grano × 8 paletas): no hace falta ningún material. `motor.py fondos <carpeta>` saca muestras.
  - Estilos de texto nuevos: `numero` (#1 gigante), `dato`, `pregunta`; CTA para seguir/comentar.
  - **Barra de progreso** abajo (retiene: se ve cuánto falta).
  - Modo prueba sin voz (`sin_voz_si_falla`) con subtítulos a ritmo de habla.
- `recursos/formatos.md`: 7 formatos virales, ganchos y reglas de retención. Regla dura: los datos se comprueban, nada inventado.
- (1 ene 2027) Quitado el buscador/analizador de vídeos ajenos: las plataformas de cobro no admiten descargadores. No volver a meterlo.

## Prueba
`pruebas/espacio/`: "4 datos del espacio que te van a romper la cabeza" (40 s). Vista previa pequeña en el repo; el vídeo a tamaño real en la carpeta del proyecto `motor-videos-cortos/prueba-espacio-sin-voz.mp4`.
**Sin voz:** desde la nube el servicio de voz gratis (Microsoft Edge) está bloqueado. La voz hay que probarla en tu PC.

## Qué falta
1. Probarlo en tu PC con voz real (`uv run motor.py crear guion.json` en `pruebas/espacio/`).
2. Música: el motor no trae; se añade en la app al publicar.
3. Ideas para v0.2: plantillas de serie (misma estética para todo un canal), escenas con imágenes de bancos libres (Pexels necesita cuenta/clave del comprador), efecto "máquina de escribir" en historias.

## Preguntas para Antonio
1. ¿Te gusta el aspecto de los fondos generados o prefieres que el motor tire más de fotos/clips del usuario?
2. ¿Duración por defecto? Ahora 20–45 s.
3. Cuando lo apruebes, crea el repo privado `motor-videos-cortos` y lo muevo allí.
