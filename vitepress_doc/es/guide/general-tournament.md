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

1. Edita columnas y resultados en «Visualización de resultados», o rellena e importa la plantilla descargada. Ambos usan un solo borrador. El JSON exige `tournament_id`, `row_type` y `results`. `key` identifica la celda y `label` su título. Tipos: video, boolean, date, string y number.
2. Usa los diálogos para editar columnas, puestos, puntuaciones originales y celdas, y compara con los resultados guardados. La identidad y los puntos calculados son de solo lectura.
3. Guarda el borrador: primero se envían las columnas modificadas y después los resultados, fila por fila; las columnas sin cambios no se envían. Importar o editar no guarda automáticamente. Un error detiene el proceso sin deshacer los pasos completados. Los jugadores ausentes no se eliminan.

Cada fila exige `rank`, `rank_score` y `row_data`. El puesto permite empates y saltos; la puntuación original `rank_score` se usa para repartir puntos y es independiente del puesto. Quienes no tengan resultados enviados aparecen al final y no reciben puntos. Cada guardado sustituye los tres campos.

```json
{
  "tournament_id": 42,
  "row_type": [{"key": "total", "label": "Total", "type": "number"}],
  "results": [
    {
      "user_id": 123,
      "rank": 1,
      "rank_score": 10,
      "row_data": {"total": {"value": 12.5, "text": "12.500"}}
    }
  ]
}
```

Los valores vacíos pueden omitirse o ser `null`. Las fechas deben incluir zona horaria. Las celdas numéricas usan `{value, text}` para ordenar y mostrar; las de video usan `{id, text}`. Los títulos admiten 20 caracteres y el texto de cada celda 40.

Cambiar un `key` traslada sus celdas solo en el **borrador actual**, sin migrar otros registros guardados. Cambiar el tipo conserva los valores, que deben superar la validación del nuevo tipo antes de guardar. Cambiar el título o el orden no altera las celdas. **Eliminar una columna solo borra sus celdas del borrador actual. Al guardar solo se actualizan las filas enviadas; los jugadores omitidos conservan sus datos guardados.**

## Participantes manuales y premios

Los participantes manuales permiten incorporar registros de otras plataformas o vías de participación, así como datos de torneos pasados. Solo se pueden añadir al terminar todo el torneo y antes de premiar, sin tareas de premios en espera o en ejecución. El organizador proporciona un identificador y un horario completamente dentro del torneo. Los resultados se guardan por separado en «Visualización de resultados».

Los usuarios se vinculan a una cuenta existente mediante su ID. Los jugadores externos no tienen cuenta en este sitio y usan `user_id: null` y `display_name`, un nombre único en el torneo y sensible a mayúsculas. Repetir un alta conserva los datos existentes. Solo se puede eliminar una inscripción **sin repeticiones de torneo**, al menos cinco minutos después de finalizar su horario personal y sin premios pendientes o en ejecución; después se permite volver a inscribirse según las reglas.

La administración fija un presupuesto de puntos, inicialmente cero. Cada participante recibe `presupuesto × puntuación original ÷ suma de puntuaciones originales`, redondeado hacia arriba. Los externos ocupan una parte, pero no reciben puntos en una cuenta. El redondeo puede superar el presupuesto; con suma cero o sin participantes se permite premiar sin repartir puntos.

Al cerrar, el organizador revisa los resultados guardados y confirma los premios. Los datos importados sin guardar no cuentan. La ejecución comienza como mínimo una hora después de confirmar; durante la espera y la ejecución no se puede modificar, pero sí consultar los datos. **Los resultados y participantes quedan congelados; no se permite descalificar después.** La administración puede ajustar el presupuesto y corregir los puntos.

El cierre no publica las repeticiones: se publican tras premiar, salvo otras restricciones de torneo. Solo la administración puede cancelar un torneo personalizado; uno aprobado no puede cancelarse desde una hora antes del inicio hasta el cierre.
