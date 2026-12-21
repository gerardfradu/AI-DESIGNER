# AI Designer 0.31.5 · Bienvenida, límites y control espacial

Versión acumulativa de 0.31.4. Puede instalarse directamente desde 0.31.3 tras actualizar Contabo con el paquete 0.31.5. Consulta CHANGELOG-0.31.4.md para el detalle de la mejora de precisión.

## Selecciones y planes

- Validación compartida entre el guardado de áreas y la generación de imágenes: Free/Polar Trial admite 50 × 50 m y 2.500 m²; Pro y Pro Plus admiten 500 × 500 m y 250.000 m² (25 ha). Se comprueba cada dimensión de la extensión envolvente y la superficie real de la unión, en el CRS métrico del diseño. Se conservan las tolerancias numéricas de la versión anterior.
- El aviso se muestra al finalizar un dibujo (la herramienta guarda automáticamente), pulsar Save selection, Save current as, importar polígonos o activar varios. Las selecciones inválidas no sobrescriben el área anterior ni se añaden al gestor. Las áreas históricas de un proyecto no se eliminan por cambiar de plan; para activar o guardar de nuevo un área incompatible se solicita reducirla.
- La unión de áreas debe caber dentro de la extensión del plan, incluso cuando los polígonos están separados. Esto no sustituye los límites técnicos de Review para entradas y geometrías agrupadas. La colocación libre del Catalog no requiere una selección de diseño.
- El límite del plan aparece en Selections. No se realizan llamadas a servicios para verificar la superficie.

## Inicio y chat

- La primera página de bienvenida mantiene sus imágenes, textos, diseño y botones.
- Start editing abre directamente el chat: desaparecen la página Choose your agent y la pantalla de vista previa separada. Tres mensajes diferenciados con iconos explican Catalog, Pro y Motion, también después de Clear chat.
- La activación de Polar está integrada en el chat y sincronizada con Settings. La barra de herramientas y el compositor se habilitan con una licencia válida. El usuario sin licencia puede navegar por Catalog, pero no importar, editar ni arrastrar objetos.
- El botón Full instructions y la ayuda abren instrucciones ampliadas sobre áreas, módulos, Review, Hard Preserve, Before/After, Motion, FFmpeg y créditos. La interfaz se mantiene en inglés.

## Motion

- Eliminados el campo de prompt de animación y Apply prompt, incluido su intérprete local. Se conserva el flujo de recorrido manual: Add Route, inicio/centros/fin, Configure route, Save Route, edición, importación vectorial, reproducción y exportación.
- Las instrucciones breves de la lista facilitan la edición y el uso de Play y Export MP4. Los recursos Artistic y Realistic siguen sujetos a autorización y se alojan en Contabo. No se alteran la licencia, animación ni generación de vídeo local.

## Cambios acumulados de 0.31.4

- Guías espaciales más visibles y estrictas: contraste dentro de superficies, identificadores, huellas y puntos de anclaje; medidas aproximadas transmitidas al modelo utilizando geometrías ya validadas.
- Para un parking, las plazas, coches, viales de maniobra y pavimento dedicado deben permanecer dentro de su región. Se solicita reducir su capacidad en lugar de ampliarlo; el acceso compartido puede conectar con las otras áreas.
- La máscara combinada, prioridad de regiones pequeñas, Hard Preserve, agrupación vectorial (hasta 500 partes por grupo, 4.000 agrupadas y 40 entradas en total), mediciones y Compare se conservan.
- Una única generación, sin segmentación, embeddings ni nuevas dependencias. Las medidas y reglas de la 0.31.4 pueden añadir algunos tokens de entrada. Las guías mejoran la precisión, pero el modelo de imagen todavía puede incumplir semánticamente la huella de un uso; no es una garantía de contención pixel a pixel del aparcamiento.

## Validación

- QGIS 3.40.6: 29 pruebas unitarias, incluyendo seis nuevas de límites, más flujo real de panel: intro → chat, tres mensajes, vista Catalog no autorizada, activación y cambio de plan simulados, 4K solo Pro Plus, rechazo de áreas demasiado grandes manuales/de capa/combinadas/en CRS geográfico sin alterar el estado anterior, 40 polígonos numerados y Motion sin prompt.
- Review real: importación de 50 edificios, 50 puntos, 10 caminos y dos Hard Preserve; 500/501 partes agrupadas y recuperación de guías. Pruebas de máscara, píxeles exactos, geometría, contadores y compatibilidad de clientes anteriores.
- MP4 H.264 de 720p/24 FPS exportado y validado con ffprobe en Linux, usando FFmpeg y sprites de prueba. Verificación en Windows pendiente.
- Backend: pruebas sin llamadas reales a OpenAI o Polar, incluida una asignación de parking de 400 m². Instalación desde 0.31.3 y reversión ensayadas sobre un directorio temporal con servicios simulados. El módulo de generación es idéntico al de 0.31.4.
- No se ha modificado Contabo en producción. No se ha obtenido una nueva imagen real del modelo de OpenAI en esta auditoría; falta la comprobación en el entorno del usuario.
