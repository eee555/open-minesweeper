---
title: Torneos personalizados - Open Minesweeper
description: Inscripción, exportación, resultados JSON y premios de los torneos personalizados.
---

# Torneos personalizados

Los jugadores definen las reglas. El sitio recoge repeticiones y muestra los resultados enviados por el organizador; **no calcula automáticamente los resultados ni los puestos**.

## Solicitud e inscripción

Selecciona «Organizar un torneo» en la lista de torneos. La solicitud requiere aprobación administrativa; cada organizador puede tener solo una pendiente. Se exige la misma [identificación](./tournament.md) que para subir repeticiones.

Los nombres y descripciones del torneo, los nombres de jugadores externos y los títulos de las columnas deben superar la revisión de texto.

**Los nombres, descripciones y traducciones, el horario, la forma de inscripción, la duración personal, el acceso anticipado a los datos y la compatibilidad con Arbiter/AVF solo se pueden editar mientras se espera la aprobación; después quedan congelados.** El idioma predeterminado del editor solo se usa durante la edición, validación y vista previa; no se guarda como idioma de visualización del torneo. Las traducciones vacías se omiten.

- **Horario fijo**: permite inscribirse antes del inicio. Todos comparten un identificador, visible al comenzar el horario personal.
- **Horario personal**: la inscripción durante el torneo inicia el tiempo inmediatamente. Se entrega un identificador personal y el horario termina, como máximo, al cierre del torneo.

Volver a inscribirse no amplía el horario ni cambia el identificador. Arbiter/AVF está desactivado por defecto; el organizador puede activarlo en la solicitud. Si se permite AVF, hay que registrar un identificador Arbiter dentro del horario personal; de lo contrario, estas repeticiones no pueden participar. La admisión usa la **hora de subida**, no la hora final de la repetición.

## Datos y resultados

La opción de leer datos antes del cierre solo autoriza al organizador: **no publica resultados ni repeticiones**. Sin ella, debe esperar al final. Tras los premios, cualquiera puede exportar datos. Una exportación fallida debe reiniciarse desde el principio.

1. Define y guarda las columnas en «Visualización de resultados». `key` identifica la propiedad del JSON y `label` solo es el título visible. Tipos: video, boolean, date, string y number.
2. Descarga la plantilla JSON, rellénala fuera del sitio e impórtala. Compara los datos importados con los resultados guardados en paralelo y alterna ambas vistas entre tabla y JSON.
3. Guarda los resultados importados. La importación no guarda automáticamente; un error detiene el proceso y el reintento omite las filas ya guardadas. Las filas ausentes no borran resultados.

Cada fila exige `rank`, `rank_score` y `row_data`. El puesto permite empates y saltos; la puntuación original `rank_score` se usa para repartir puntos y es independiente del puesto. Quienes no tengan resultados enviados aparecen al final y no reciben puntos. Cada guardado sustituye los tres campos.

Los valores vacíos pueden omitirse o ser `null`. Las fechas deben incluir zona horaria. Las celdas numéricas usan `{value, text}` para ordenar y mostrar; las de video usan `{id, text}`. Los títulos admiten 20 caracteres y el texto de cada celda 40.

Cambiar las columnas **no transforma ni limpia los resultados existentes**. El organizador debe corregirlos y volver a importarlos.

## Participantes manuales y premios

Los participantes manuales permiten incorporar registros de otras plataformas o vías de participación, así como datos de torneos pasados. Solo se pueden añadir al terminar todo el torneo y antes de premiar, sin tareas de premios en espera o en ejecución. El organizador proporciona un identificador y un horario completamente dentro del torneo. Los resultados se guardan por separado en «Visualización de resultados».

Los usuarios se vinculan a una cuenta existente mediante su ID. Los jugadores externos no tienen cuenta en este sitio y usan `user_id: null` y `display_name`, un nombre único en el torneo y sensible a mayúsculas. Repetir un alta conserva los datos existentes. Solo se puede eliminar una inscripción **sin repeticiones de torneo**, al menos cinco minutos después de finalizar su horario personal y sin premios pendientes o en ejecución; después se permite volver a inscribirse según las reglas.

La administración fija un presupuesto de puntos, inicialmente cero. Cada participante recibe `presupuesto × puntuación original ÷ suma de puntuaciones originales`, redondeado hacia arriba. Los externos ocupan una parte, pero no reciben puntos en una cuenta. El redondeo puede superar el presupuesto; con suma cero o sin participantes se permite premiar sin repartir puntos.

Al cerrar, el organizador revisa los resultados guardados y confirma los premios. Los datos importados sin guardar no cuentan. La ejecución comienza como mínimo una hora después de confirmar; durante la espera y la ejecución no se puede modificar, pero sí consultar los datos. **Los resultados y participantes quedan congelados; no se permite descalificar después.** La administración puede ajustar el presupuesto y corregir los puntos.

El cierre no publica las repeticiones: se publican tras premiar, salvo otras restricciones de torneo. Solo la administración puede cancelar un torneo personalizado; uno aprobado no puede cancelarse desde una hora antes del inicio hasta el cierre.
