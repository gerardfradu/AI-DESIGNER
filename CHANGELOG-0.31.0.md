# AI Designer 0.31.0 · Candidata de prueba

Instala primero el backend 0.31.0. En QGIS abre Complementos > Administrar e instalar complementos > Instalar a partir de ZIP. Reinicia QGIS.

## Varias áreas en una composición

1. Activa el modo de imagen. Selecciona de 2 a 24 entidades poligonales de una capa y pulsa Save selection. Elige Number separately by feature ID para numerarlas por FID ascendente. También puedes usar áreas guardadas previamente o fusionar la selección.
2. Usa la numeración visible en el gestor. Ejemplo de prompt recomendado en tres líneas.

   Área 1: crea un parque mediterráneo con sombra.
   Área 2: instala un parque infantil con suelo azul.
   Área 3: conserva el pavimento y añade un banco de madera.

3. Comprueba Multiple areas · one image, la lista de áreas y la extensión conjunta. Se conservan los límites del plan y el máximo de 500 m por lado. Las zonas muy separadas pueden reducir el detalle. Con Manual only evitas la inspección opcional que usa una petición IA.
4. En Review revisa y corrige el campo de cada área. El análisis local por patrones reconoce referencias numeradas en español e inglés. En textos ambiguos puede asignar mal una frase. Si un fragmento supera 180 caracteres se usa el prompt general y el campo queda disponible para resumirlo. El prompt original admite 2.000 caracteres.
5. Cada componente poligonal ocupa una fila. El máximo de 24 selecciones incluye áreas, detecciones y elementos manuales. Las guías complejas se simplifican a 128 vértices. La máscara base usa el contorno original. En solapamientos, revisa las instrucciones para evitar conflictos. Ocultar una fila solo cambia la vista. Eliminar un área la quita de la unión editable salvo la parte compartida con otras áreas.

## Precisión espacial

- Los números A1, A2 y siguientes identifican zonas. Las marcas azules son guías temporales de objetos. El servidor recibe el centro explícito de cada punto, los vértices de líneas y polígonos, la acción y su instrucción. Las guías manuales tienen prioridad sobre la detección. La acción Add sigue usando Transform en el contrato heredado.
- Para un parque completo con banco marcado, deja Edit marked shapes only desactivado. Para modificar únicamente un lugar concreto, activa esa opción y marca el banco con Point y Add. Ajusta Radius para delimitar el espacio de intervención. La salida se recorta a la unión de las selecciones manuales o importadas de edición. Las líneas usan el corredor interno, sin selector de anchura. Hard Preserve sigue protegiendo los píxeles originales.
- Una petición de generación conjunta. El modelo puede desplazar objetos, curvar caminos o conservar rastros de una marca dentro de la máscara. El recorte limita el área de cambio, sin garantizar el contenido generado. No hay segmentación ni embeddings.

## Motion y vídeo

- Add Route → marcar inicio, vértices y destino → Configure route → Save Route → Play. Doble clic para editar. More agrupa puntos de inicio y fin, inversión, duplicado, sesiones, exportación vectorial y configuración de FFmpeg. Import from layer permite reutilizar líneas. Play valida la composición y obtiene los recursos del servidor cuando procede.
- Tras Play, usa Export MP4 y elige el nombre de salida. Selecciona resolución, FPS y calidad. El vídeo se genera localmente sin marcas de edición, se decodifica y después sustituye el destino. Se conserva la orientación de la imagen. Si falta FFmpeg con libx264, instala una distribución compatible y reinicia QGIS. En Windows puedes configurar ffmpeg.exe en More → Configure FFmpeg. El ejecutable no está incluido.

## Comprobaciones

QGIS 3.40.6 Linux en modo sin pantalla, tres polígonos de prueba, Review con instrucción editada y centro de punto, exportación GeoTIFF con fuente sintética y respuesta simulada, máscara restringida, cinco pruebas de Hard Preserve, MP4 real H.264 de un segundo a 720p y 24 FPS con recurso local de prueba y cancelación. Prueba del contrato con FastAPI, SQLite temporal y respuesta simulada. No se conectó con Contabo, Polar ni OpenAI. Pendientes Windows, QGIS 3.44, generación real, calidad espacial, carga elevada y vídeo 1080p y 4K. Catalog, comparador y licencias conservan su código previo. No se ha realizado una prueba integral de esas funciones.
