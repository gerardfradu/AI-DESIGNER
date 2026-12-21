# AI Designer 0.31.1 · Strict Area

Actualización de la 0.31.0. Instala el servidor 0.31.1 antes de instalar el ZIP QGIS. Las licencias, límites de planes, precios, API keys, Catalog, Motion, Before/After y Hard Preserve conservan su funcionamiento. No hay nuevas dependencias, segmentación ni peticiones de IA.

## Qué cambia

- Si se seleccionan varias áreas numeradas, Review usa siempre Strict Area. La superficie menor obtiene prioridad en cualquier intersección. En caso de igual superficie, gana el número de área mayor. Las zonas exteriores tienen huecos reales donde existen otras áreas. El id y el color se conservan al editar cada selección.
- Las instrucciones son editables por área (hasta 400 caracteres); una geometría multipart tiene una única instrucción. Se permite editar sus partes y anillos desde el menú Edit. Un fragmento superior a 400 caracteres se debe resumir en Review.
- Review avisa del solapamiento y muestra las superficies asignadas. Si dos áreas coinciden por completo y una pierde toda su superficie, hay que corregir o eliminar esa área para poder generar. Hard Preserve se aplica después del reparto y prevalece sobre cualquier edición. Edit marked shapes only sigue permitiendo una máscara más restringida.
- El plugin genera una máscara individual por región y combina sus píxeles exclusivos para obtener una sola máscara final. Se comprueba que ningún píxel extra quede editable y que las regiones activas contengan píxeles a la resolución seleccionada. No se realizan generaciones por separado.
- Las guías temporales diferencian las áreas con colores y etiquetas A1, A2, A3, etc. Se trazan exteriores, huecos y todas las partes. Los datos del servidor incluyen el identificador de área, sus instrucciones confirmadas, los anillos efectivos y un punto interior. Las coordenadas de guía se simplifican si es necesario (hasta 128 vértices por anillo y 2,048 en conjunto); si se supera el límite, se pide simplificar la geometría. La máscara y el dibujo usan geometrías exactas.
- El servidor prioriza los briefs confirmados de Review frente al prompt general, excluye áreas ausentes de la lista y pide cumplir cada instrucción dentro de su región. Se mantiene una sola petición de generación con n=1. Se conserva la inspección de imagen opcional y su cuota independiente. El coste real en tokens puede variar por las instrucciones geométricas adicionales.
- El comparador muestra los anillos y colores de las regiones efectivas. Los recursos y endpoints de Motion se mantienen. El backend sigue aceptando el contrato de la 0.31.0.
- El instalador solo actualiza designer_images.py y realiza backup completo antes de reiniciar el servicio. Ahora muestra mensajes mientras guarda la aplicación.

## Prueba recomendada en QGIS

1. Guarda un área general y dos polígonos pequeños en su interior. Comprueba los números en el gestor.
2. Usa un prompt como:
   Area 1: Create a Mediterranean park with trees and paths.
   Area 2: Create a parking lot with marked spaces.
   Area 3: Create a playground with swings and blue flooring.
3. En Review comprueba que el contorno general tiene huecos y que las áreas interiores tienen su propio color y su propia instrucción. Si hay una asignación incorrecta del texto, corrígela antes de generar.
4. Escoge Manual only en la preparación del diseño para probar sin inspección adicional.
5. Genera una imagen y comprueba su georreferenciación, los usos dentro de cada zona y el contador de imágenes. Prueba también invertir el orden de los polígonos, áreas sin solapamiento y Hard Preserve.

## Validación efectuada

- QGIS 3.40.6 Linux en modo sin pantalla. Seis pruebas de asignación de áreas, solapamiento parcial y completo, huecos, multipartes, eliminación y Hard Preserve. Máscaras raster comprobadas píxel a píxel en geometrías de prueba.
- Review de tres áreas disjuntas y tres áreas anidadas, con edición de instrucción y punto manual. Flujo completo hasta GeoTIFF usando respuesta de generación simulada.
- FastAPI con SQLite temporal y OpenAI simulado. Una generación y un crédito; rechazo de geometrías mal formadas; compatibilidad con el contrato anterior.
- Cinco tests existentes de Hard Preserve y MP4 H.264 real a 720p/24 FPS.
- Pendiente: QGIS Windows, integración Polar y servidor real, generación real y precisión semántica. La máscara impide cambios fuera de las superficies conjuntas, pero no puede identificar usos en el interior de la imagen generada. El modelo puede colocar un objeto equivocado en una región o conservar rasgos de las guías. El plugin no promete exactitud semántica total con una sola generación.
