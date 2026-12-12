# Imágenes de medallas y coloreado frontend

## Iconos actuales

`MedalArt.vue` usa los 19 iconos de `front_end/public/assets/medal-marks/`. Dieciocho son máscaras blancas. Las variantes sin bandera muestran el símbolo calado en un círculo. La medalla de vinculación de cuentas conserva los logotipos de ambos sitios en una imagen a todo color.

Las medallas de Precisión de Tres Niveles usan azul, las de iniciación usan verde azulado y las anuales usan dorado. La medalla de antigüedad usa bronce, plata u oro según su umbral. El premio anual de 2026 por puntos acumulados combina una copa con asas y una cabeza de caballo que mira hacia la izquierda. En el premio al mejor tiempo en una edición, la cabeza mira hacia la derecha y la crin se funde con una bandera a cuadros. El año se muestra por separado.

Las medallas de habilidad de una sola dificultad llevan entre una y tres estrellas del mismo color que el icono. Se aplica el color elegido para el umbral o, en su defecto, el de su rango de puntuación. Los colores predeterminados se ajustan al tema claro u oscuro. El número del umbral usa el color del texto.

`medalAppearance.ts` agrupa 241 umbrales de 24 medallas de habilidad de una sola dificultad. Los umbrales usan las unidades enteras del backend. Los nombres accesibles incluyen el título, el umbral y el rango de color.

El catálogo público y el resumen de cada jugador incluyen ambos premios anuales. En **Todas las medallas**, los premios pendientes se muestran atenuados. **Medallas ganadas** y las medallas fijadas muestran los premios que ya se han otorgado.

## Archivo de las medallas de acabado metálico

Las imágenes originales se guardan en `front_end/src/assets/medal-templates/`. El script `front_end/scripts/build_medal_art.py` genera las imágenes WebP de acabado metálico en `front_end/public/assets/medals/`. Sus direcciones públicas se conservan. Cada serie comparte un fondo entre sus dificultades y colores.

### Plantillas y generación

La versión de acabado metálico usa 17 PNG transparentes y sin borde de la versión v3. El generador conserva el canal alfa y escala las imágenes según el lienzo o los límites de transparencia. Ocho series de habilidad mantienen el lienzo original para conservar la posición de las insignias secundarias y las estrellas. Los fondos se exportan en WebP de 128×128 con `quality=50`, `alpha_quality=45` y `method=6`.

Tres recursos originales independientes por dificultad se encuentran en `front_end/src/assets/medal-overlays/difficulty/`, manteniendo el cuadro común, y se exportan como `difficulty/b.webp`, `i.webp`, `e.webp`, cada una de 64×64. Para principiante con una estrella, intermedio con dos estrellas y avanzado con tres estrellas, una estrella arriba y dos abajo. No se permiten recortes por bordes coloreados por grupo, ni se puede erróneamente marcar una finalización de tres niveles como avanzado.

Los archivos de origen de los premios anuales están en `medal-templates/weekly-annual/`. Incluyen 24 figuras del zodiaco y cuatro capas compartidas. El script compone las dos imágenes de acabado metálico de 2026 que indica `ANNUAL_RELEASES`.

El script codifica las imágenes y verifica el presupuesto en un directorio temporal antes de actualizar los archivos publicados. Las especificaciones y los valores de la curva metálica se conservan en `coloring.json` y `approved-material.json` de `medal-templates/`. La versión antigua aplicaba la curva a la figura principal y mostraba las insignias y las estrellas en capas independientes.

## Coloración personalizada

El archivo `medalPalette.ts` gestiona la configuración y validación por versión, mientras que `medalPaletteStore.ts` gestiona las preferencias reactivas del usuario actual y su almacenamiento local. Se prioriza el ajuste personalizado por `code + stage`, y luego se usa el color por rango de desempeño definido. No se modifican las condiciones de otorgamiento, los datos del jugador ni los ajustes de otros usuarios.

El componente `MedalPaletteSettings.vue` se reutiliza en la página de medallas y en la página de configuración, ofrece un selector de cinco niveles, vista inmediata en HEX, vista previa por dificultad de cada serie, cobertura por umbral individual, restauración a valores predeterminados, importación y exportación en JSON. Un importación fallida no sobrescribe la configuración actual; se muestra claramente si no se puede guardar de forma persistente. Todos los puntos de acceso se comparten con `MedalArt.vue`, sin solicitar resúmenes completos por jugador en los mensajes de nombre.

## Presupuesto y caché de los recursos

- Cada fondo gráfico no supera los 8 KiB, y cada estrella no supera los 2 KiB.
- Todas las imágenes de ambas versiones suman como máximo 160 KiB. Cada conjunto admite hasta 44 KiB para seis fondos.
- Las direcciones de los iconos anuales actuales usan `v=2`. Los demás iconos actuales y las estrellas usan `v=1`. Al modificar un recurso con la misma ruta, actualiza su versión.

## Verificación y compilación de los recursos

```powershell
python front_end/scripts/build_medal_art.py
python -m unittest discover -s front_end/scripts -p test_medal_art.py
cd front_end
npm run vitest -- run src/services/medalAppearance.test.ts src/services/medalPalette.test.ts src/services/medalService.test.ts
npm run build:openms
```

Las comprobaciones del frontend para solicitudes de incorporación y el flujo de publicación ejecutan las pruebas de transparencia, dimensiones, inventario y presupuesto de los recursos.
