# AI Designer 0.31.3

Actualización acumulativa de 0.31.2, 0.31.1 y 0.31.0. No es necesario instalar versiones intermedias.

## Importación agrupada de capas QGIS

- Review → Add → Import from QGIS layer → Group with shared instructions (predeterminado).
- Una fila reúne hasta 500 partes de un mismo tipo (punto, línea o polígono) con nombre, acción e instrucción comunes. Las geometrías originales se representan por separado, con sus posiciones y huecos, sin convertir todas las partes en un solo objeto. Si se seleccionan más de 500 partes, se divide la importación automáticamente en varios grupos de hasta 500. Permanece el modo de importación individual.
- Se puede editar o eliminar un miembro concreto; modificar las propiedades del grupo; ocultar o eliminar el grupo; consultar mediciones. Las áreas solapadas se miden por unión en el resumen.
- Guardas técnicas: 40 entradas totales de Review (incluidas las áreas numeradas y selecciones individuales); 500 partes por grupo; 4.000 partes agrupadas y 64.000 vértices agrupados por composición; máximo 128 vértices por anillo/camino y 16 anillos en cada parte de polígono agrupada. Las multipartes cuentan por componente. Las guías complejas requieren simplificación geométrica y se rechazan con un mensaje cuando no caben o son inválidas.
- Cada grupo utiliza una guía G-número y color distintivo sobre todas sus geometrías. Etiquetas espaciadas y contornos independientes, sin inventar conexiones. Antes/Después muestra todos los miembros. Los polígonos conservan sus huecos.
- Se mantiene la composición de una sola imagen, Strict Area, prioridad de áreas pequeñas, máscara conjunta continua, compatibilidad con puntos, polígonos y rutas manuales, protección exacta Hard Preserve y límites de planes.
- El backend valida cada parte y envía al modelo una leyenda compacta por grupo en vez de miles de coordenadas de texto. Las geometrías completas se transportan del plugin al servidor y se representan en el PNG guía. Una llamada de generación, un crédito de imagen. El análisis AI opcional conserva su contador propio.
- Motion permite reutilizar las líneas agrupadas como rutas independientes dentro del límite previo de 100 rutas; si se supera, se indica importar un subconjunto de las líneas desde QGIS. No se modifican los recursos premium, el sistema de autorización ni el renderizado MP4.
- Catalog y licencias, límites de extensión, resoluciones, planes, API y otros servicios permanecen intactos.

## Auditoría y pruebas realizadas

- 19 pruebas unitarias superadas en QGIS 3.40.6 (Hard Preserve, Strict Area y grupos).
- Review real: importación de 50 edificios, 50 puntos, 10 rutas y 2 zonas exactas en cuatro grupos; un polígono con hueco; una entrada de 500 partes; división de 501 en 500 + 1; edición de un miembro, eliminación de otro y reutilización de esas rutas en Motion.
- Pruebas de medición, unión de huellas sin doble conteo, huecos, líneas no conectadas, máscaras locales y validación de límites; Compare dibujando grupos.
- Flujo hasta GeoTIFF georreferenciado con respuesta simulada: se comprueba una generación y restauración RGBA exacta de las zonas agrupadas Hard Preserve.
- Regresión del flujo de 40 selecciones individuales/áreas y ruta manual entre zonas, y exportación Motion MP4 H.264 720p comprobada con ffprobe.
- Backend con OpenAI y usuario simulados: acepta 500 partes, valida los tres planes, 12 solicitudes de grupo inválidas rechazadas sin generar ni descontar créditos. Continúa aceptando clientes previos.
- Instalación y reversión ensayadas sobre copias de 0.31.0, 0.31.1 y 0.31.2 con servicios simulados; scripts Python y Bash comprobados.

No se ha desplegado en producción. Pendiente comprobar las licencias y resultados de imagen reales y QGIS Windows. El modelo generativo puede omitir, desplazar o deformar objetos en una escena densa, incluso cuando las guías están correctas. Los límites de número de partes no garantizan la precisión de los objetos generados. No se promete consumo idéntico de tokens para cualquier composición; sí se conserva una sola llamada de generación y se evita ampliar el prompt con miles de coordenadas.
