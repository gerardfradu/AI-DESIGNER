# AI Designer 0.31.4 — Precisión geométrica

Versión acumulativa de 0.31.3. Requiere el servidor 0.31.4 (actualización directa desde 0.31.0–0.31.3).

## Cambios

- Guías visuales reforzadas y confinadas a la geometría: mayor contraste, color de superficie más intenso, límites interiores de contraste, ID y resumen literal del uso cuando hay espacio. Las zonas pequeñas reciben mayor opacidad. Las guías son temporales y no deben aparecer en la imagen final.
- Polígonos manuales y agrupados: color y borde dentro de la huella; los rótulos individuales se sitúan en el interior real, incluso en polígonos cóncavos.
- Líneas: trazo central con contraste, extremos identificados y rótulo desplazado del centro de la línea; sin curvar segmentos deliberadamente. El grosor del símbolo no es la anchura del camino.
- Puntos: centro de cruz y punto central de alto contraste; su tamaño no representa las dimensiones físicas del objeto.
- Protección del PNG guía: después del dibujo se restauran exactamente los RGB de todos los píxeles opacos de la máscara binaria existente, incluido el borde de pequeñas zonas Hard Preserve. Se usan vistas de memoria y bloques de 64 filas para limitar la memoria adicional.
- Presupuesto espacial calculado en el backend desde los anillos validados: superficie aproximada neta de huecos, extents E-O y N-S y fracción del encuadre, longitud de rutas y rangos compactos por agrupación. Son medidas orientativas para el modelo, no límites exactos en texto.
- Prioridad de extensión frente a ubicación aproximada. Si un parking no cabe, reducir plazas y mantener pavimento, coches y viales de maniobra dentro de su huella. Evitar la retención de usos incompatibles en regiones vecinas transformadas. Los accesos compartidos no justifican expandir instalaciones. Reforzar las mismas reglas para polígonos personalizados, edificios, espacios de juego, líneas y puntos.
- No se cambia el contrato cliente-servidor, la máscara combinada, el sistema de créditos, los planes ni las resoluciones. Se mantiene una generación de imagen, sin nuevas dependencias, sin segmentación ni llamadas de IA adicionales. Las medidas y reglas adicionales pueden añadir algunos tokens de entrada.
- Sin cambios en Catalog, licencias, Motion, Compare, Hard Preserve posterior a generación, selección/importación de capas, mediciones, límite de 40 entradas y 500 partes por grupo, ni recursos premium. El backend sigue aceptando solicitudes de clientes anteriores.

## Validación

- 23 pruebas unitarias en QGIS 3.40.6: regiones, grupos, protección, nuevo contraste, geometría de referencia, rutas, centros, huecos, restauración RGB en tamaño impar y 4K.
- Flujos de Review reales en QGIS con 40 áreas, importación de 500 y división de 501 partes, edición de miembros, puntos, líneas, Before/After y GeoTIFF. Se simuló la respuesta de imagen externa para comprobar que se conserva la georreferenciación y Hard Preserve.
- Backend simulado: presupuesto de 400 m² para el ejemplo parque/playground/parking, descuento de un único crédito, compatibilidad Free/Pro/Pro Plus, validación de agrupaciones y solicitudes inválidas sin débito. El resultado semántico de OpenAI no se ha probado.
- MP4 720p H.264 verificado con ffprobe. Instalación/reversión ensayadas sobre copias de 0.31.0, 0.31.1, 0.31.2 y 0.31.3 con servicios simulados.

La máscara sigue limitando la edición total, no clasifica los píxeles del resultado por tipo de uso. La 0.31.4 refuerza las señales de control espacial; no puede garantizar matemáticamente que el modelo respete cada uso dentro de su región en una sola generación. Pendiente comprobar Contabo, Polar y resultados reales en QGIS Windows.
