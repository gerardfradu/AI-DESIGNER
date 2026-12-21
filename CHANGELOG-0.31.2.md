# AI Designer 0.31.2

Actualización acumulativa sobre 0.31.1. El servidor admite actualización directa desde 0.31.0 y 0.31.1.

## Review y zonas

- Hasta 40 selecciones en una generación, en cualquier plan. Las áreas numeradas, selecciones manuales y elementos importados cuentan en ese mismo total.
- El límite se aplica a la interfaz, guardado de áreas, importación vectorial, guías y validación del cliente y backend.
- Indicador de selecciones utilizadas sobre 40. Las sugerencias automáticas que no caben no sustituyen selecciones ya guardadas.
- Hasta 40 componentes de una zona multipart y 40 colores para distinguir áreas. Se mantienen los otros límites de complejidad geométrica y del prompt de usuario (2.000 caracteres).
- Strict Area de 0.31.1 conserva las instrucciones particulares de cada zona y resuelve las superposiciones asignando cada superficie a una zona prioritaria. Las zonas pequeñas interiores tienen prioridad. En los empates, gana la zona numerada posterior.
- Las instrucciones del generador solicitan una composición continua: los límites internos no deben producir cercas, huecos, discontinuidades ni costuras artificiales. Una ruta manual puede pasar por diferentes zonas editables.
- La máscara combinada conserva la unión de zonas editables, sin introducir franjas de píxeles sin asignación en los límites internos. La corrección no amplía la zona editable y respeta las protecciones. Si la cobertura rasterizada contiene un hueco de asignación importante en vez de una discrepancia de borde, se detiene antes de generar.

## Compatibilidad y consumo

- Mantiene una generación por solicitud, contadores y planes existentes. No añade llamadas de IA, embeddings ni dependencias. El volumen de texto e instrucciones de entrada puede crecer cuando se utilizan más selecciones.
- Sin cambios en Catalog, validación de licencias, Motion, Compare, Hard Preserve ni otros servicios.
- Contabo conserva configuración, credenciales, contabilidad, recursos y Nginx. El instalador solo reemplaza designer_images.py tras verificar la versión base, crear copia de seguridad y comprobar el servicio.

## Validación

- 14 pruebas unitarias (Hard Preserve y zonas estrictas).
- QGIS 3.40.6: guardado/importación de 40 polígonos, Review con 40 áreas numeradas, 39 áreas más una ruta dibujada que cruza varias zonas, rechazo de la selección 41 y serialización del contrato.
- Backend con OpenAI y licencias simulados: los tres planes admiten 40 selecciones; 41, geometrías inválidas y prompts superiores a 2.000 caracteres se rechazan sin generar ni descontar un crédito; se acepta el formato anterior y se descuenta una sola imagen por generación simulada.
- Instalación y reversión ensayadas con servicios simulados sobre copias de las versiones 0.31.0 y 0.31.1.

No se ha actualizado el servidor de producción. Pendiente validación con Polar real, generación OpenAI real y QGIS del usuario en Windows. Las guías y máscaras mejoran el control espacial, pero no garantizan la obediencia semántica exacta del modelo a cada objeto.

También se ha probado el flujo completo de generación de tres zonas y un punto manual hasta GeoTIFF georreferenciado con respuesta de imagen simulada. La exportación Motion produjo un MP4 H.264 de 1280 × 720, verificado mediante ffprobe.
