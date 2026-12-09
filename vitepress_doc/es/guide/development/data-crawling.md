---
title: "Guía de extracción de datos - Open Minesweeper"
description: "Estrategia completa y sincronización incremental para la extracción de datos de repeticiones públicas, así como descarga y descompresión de archivos de repeticiones y acuerdos sobre límites de interfaz."
---

# Guía de extracción de datos

## Extracción de datos de repeticiones

Este documento explica cómo obtener datos estructurados de repeticiones públicas, así como cómo descargar y descomprimir los archivos de repeticiones. Se puede usar una solicitud GET anónima para acceder a los siguientes interfaces. Las definiciones de campos se basan en la documentación automática generada por Ninja del API.

Ambas estrategias se aplican según el contexto: para crear el primer conjunto de datos local o para sincronizar posteriormente:

- **Extracción completa**: usar `infobulk` para obtener resúmenes, y obtener métricas detalladas según necesidad mediante `detailbulk`.
- **Extracción incremental (recomendada)**: usar `updates` para obtener los cambios desde un cursor y actualizar los campos de análisis de esas repeticiones mediante `staticdetailbatch`.

### Acuerdos sobre interfaces y solicitudes

Las interfaces devuelven JSON y sus rutas no llevan barra final. `updates` devuelve un objeto `{next_since, items}`; `updates/latest` también incluye el índice de separación `since_index`; las demás interfaces de datos de la tabla devuelven arrays.

Los navegadores pueden acceder a estas interfaces públicas mediante solicitudes GET anónimas desde cualquier origen, sin incluir credenciales de dominio cruzado. El CORS en producción está gestionado por Nginx mediante una lista blanca de APIs públicas existente, permitiendo solo solicitudes GET de dominio cruzado; las solicitudes preflight siguen usando OPTIONS; otros APIs no se abren así.

| Interfaces | Parámetros | Límite por solicitud | Contenido devuelto | Valor aproximado de la respuesta completa (JSON / gzip) | Límite actual |
| --- | --- | --- | --- | --- | --- |
| `GET /api/video/infobulk` | `first`、`count` | 2000 IDs consecutivos | Resumen de la repeticion, incluyendo jugador, estado, hora de subida y métricas principales | 453 KiB / 62 KiB | Una vez por segundo por IP |
| `GET /api/video/detailbulk` | `first`、`count` | 500 IDs consecutivos | Datos más detallados del video, incluyendo clics, estadísticas de partida y tamaño de archivo, etc. | 252 KiB / 40 KiB | Una vez por segundo por IP |
| `GET /api/video/abstractbulk` | `first`、`count` | 10000 IDs consecutivos | `id`、`player`、`upload_time`、`state` | 825 KiB / 86 KiB | Una vez por 2 segundos por IP |
| `GET /api/video/staticdetailbatch` | `ids`, números enteros positivos separados por comas | 100 IDs | Campos estables extraídos del archivo de video, incluyendo software, dificultad, tiempo, clics, estadísticas de partida y identificadores internos, etc. | 48 KiB / 7.2 KiB | Cinco veces por segundo por IP |
| `GET /api/video/updates` (recomendada para incrementos) | `since`, marca de tiempo Unix en milisegundos | Todos los cambios conservados, sin paginación ni truncamiento | `{next_since, items}`; cada elemento incluye `id` y los metadatos disponibles `player`, `upload_time`, `state` y `ongoing_tournament`; si se eliminó la repetición o faltan sus metadatos, solo incluye `id` | Depende del número de cambios | Una vez cada 2 segundos por IP |
| `GET /api/video/updates/latest` | `since` (opcional, valor predeterminado 0) | Las 1000 modificaciones más recientes, incluidas las eliminaciones | `{next_since, items, since_index}`, en orden de modificación descendente; los primeros `since_index` elementos tienen `updated_at >= since` y el resto son anteriores | Depende del número de elementos | Cinco veces por segundo por IP |

Tamaño de respuesta calculado a partir de un snapshot de datos locales públicos, campos actuales y nivel de compresión gzip de Django (nivel 6), asumiendo que se devuelven todos los registros completos, sin incluir encabezados HTTP; `1 KiB = 1024` bytes. El cliente debe enviar `Accept-Encoding: gzip`, y la distribución de datos afecta la tasa real de compresión.

Los límites de las interfaces por intervalos y de campos de análisis se calcularon para un acceso secuencial de aproximadamente **0.5 Mb/s** de gzip por IP: 62.5 KB/s, o unos 61 KiB/s. Según las muestras de lotes completos de la tabla, llamar continuamente a `abstractbulk`, `infobulk`, `detailbulk` y `staticdetailbatch` consume aproximadamente 0.35, 0.51, 0.33 y 0.29 Mb/s, respectivamente. El tamaño de `updates` depende del número de cambios conservados. Cada interfaz aplica la frecuencia de solicitudes indicada en la tabla; el ancho de banda real varía según la respuesta.

El rango de IDs de los tres primeros servicios es `[first, first + count)`:

- El valor de `first` debe ser al menos 1; el valor de `count` debe estar entre 1 y el límite correspondiente del servicio, y si supera el límite se truncará.
- No se devuelven videos inexistente o no públicos, ni se completan con registros posteriores. Al iniciar sesión como jugador o administrador, estos servicios solo devuelven videos públicos; `abstractbulk` no incluye el campo `ongoing_tournament`.
- La siguiente página usa `first += count`, donde `count` debe ser el valor real utilizado en esta solicitud, no más allá del límite. No se debe avanzar según el número de registros devueltos o el ID máximo devuelto, de lo contrario podría producirse una solicitud repetida o una omisión de intervalos.

La tarea de extracción debe tener previamente definidos los IDs de inicio y fin para esta ronda, y la última carga debe reducirse en `count` para evitar salir del rango de tareas. Estos interfaces no devuelven el total de la página, el ID máximo ni el cursor de actualización. Un array vacío solo indica que en este rango actualmente no hay grabaciones públicas disponibles; no debe considerarse como indicio de finalización de la escaneo.

Se recomienda realizar peticiones secuenciales: esperar al menos 2 segundos tras cada respuesta de `updates` o `abstractbulk`, y al menos 1 segundo para `infobulk` y `detailbulk`; `staticdetailbatch` puede programarse con intervalos de 0.25 segundos. Ante un 429, un 503 o una petición fallida, reintentar un número limitado de veces conservando el intervalo o cursor actual, sin tratar el fallo como una respuesta vacía. La unidad de `timems` es milisegundos; los valores `null` deben conservarse como desconocidos y no convertirse en 0.

### Extracción completa: infobulk y detailbulk

Al crear un conjunto de datos local por primera vez o al necesitar reconstruir completamente los datos, se deben leer por rangos de IDs consecutivos:

1. Antes de empezar, pedir `/api/video/updates/latest` y guardar su `next_since` como punto de partida para la sincronización posterior. Sus 1000 elementos no sustituyen la extracción completa.
2. Dividir en intervalos de hasta 2000 IDs, obtener mediante `infobulk` los índices y resúmenes de las grabaciones y guardarlos por `id`.
3. Si se necesitan datos detallados como clics o estadísticas de situación, dividir en intervalos de hasta 500 IDs y completar los registros locales mediante `detailbulk`.
4. Registrar el progreso solo después de guardar correctamente cada lote; al terminar, iniciar la sincronización incremental desde el cursor guardado en el primer paso.

Ejemplo de petición:

```http
GET /api/video/updates/latest

GET /api/video/infobulk?first=1&count=2000
GET /api/video/infobulk?first=2001&count=2000

GET /api/video/detailbulk?first=1&count=500
GET /api/video/detailbulk?first=501&count=500
```

Si el conjunto de datos objetivo siempre requiere indicadores detallados, se puede crear directamente el conjunto usando `detailbulk` con un rango de 500 IDs, sin necesidad de obtener previamente el resumen de la misma carga. Los conjuntos de campos de diferentes interfaces y los nombres de campos de identificación dentro de las grabaciones no son idénticos; deben adaptarse según la especificación real del esquema local.

Al descargar una instantánea de datos públicos para el entorno de prueba local, se puede utilizar el `dangerzone.download_public_data` existente. Los puntos de entrada y el modo de retransmisión interrumpida se describen en [Instantánea de datos públicos local ](./management-commands.md#本地公开数据快照).

### Extracción incremental: updates y staticdetailbatch

Una vez exista un conjunto de datos local, se recomienda usar `/api/video/updates?since=...` para obtener los cambios sin recorrer todos los IDs históricos en cada ronda. `since` es el último cursor del servidor procesado correctamente, expresado en milisegundos Unix; no se calcula con el reloj del cliente.

1. Pedir `updates` y leer `next_since` e `items`. Los elementos están ordenados por modificación ascendente, con un solo cambio final por ID en cada respuesta; no incluyen un campo `updated_at` individual.
2. Primero eliminar los registros locales y la caché de análisis de todos los IDs modificados; después reconstruir las repeticiones cuyos metadatos y detalles sigan disponibles. Los elementos que solo contienen `id` también deben invalidar los datos locales anteriores.
3. Obtener datos de análisis nuevos mediante `staticdetailbatch`, en lotes de hasta 100 IDs modificados únicos, y combinarlos con `player`, `upload_time`, `state` y los demás metadatos disponibles. Las repeticiones eliminadas no aparecen en la respuesta de detalles y se omiten al reconstruir. Un nuevo análisis o un cambio de identificadores también publica cambios: no basta con completar IDs nuevos o campos faltantes ni con reutilizar la caché anterior.
4. Guardar `next_since` como cursor para la siguiente petición solo después de procesar y guardar todo el lote. Si falla, conservar el cursor anterior y sobrescribir por ID al reintentar.

Ejemplo de petición:

```http
GET /api/video/updates?since=1735689600000

GET /api/video/staticdetailbatch?ids=42,105
```

Ejemplo de respuesta incremental:

```json
{
  "next_since": 1735689601000,
  "items": [
    { "id": 42, "player": 7, "upload_time": "2025-01-01T00:00:00Z", "state": "c", "ongoing_tournament": false },
    { "id": 105 }
  ]
}
```

La siguiente petición usa `since=1735689601000`. **El límite `since` es inclusivo: un mismo ID puede aparecer en varias peticiones. Hay que eliminar primero los registros anteriores y reconstruirlos por ID, sin añadir duplicados.** Aunque `items` sea `[]`, se debe continuar con el `next_since` devuelto por el servidor. Que un ID no aparezca en una respuesta incremental no significa que se haya eliminado.

Las respuestas de `staticdetailbatch` se relacionan por `id`, no por posición. Los IDs inexistentes o sin acceso se omiten; su visibilidad puede cambiar entre peticiones, por lo que pueden marcarse como no disponibles. Una petición fallida no demuestra que falte un ID y no debe marcarse como completada.

#### Ventana de retención y comprobación completa

`updates` conserva los cambios de las últimas 24 horas y, como mínimo, las 1000 modificaciones más recientes, incluidas las eliminaciones. Puede conservar cambios más antiguos si hay poca actividad, pero no se debe depender de ello para ampliar el intervalo de sincronización. Si la extracción completa tarda mucho, seguir consultando y guardando los cambios durante el proceso y aplicarlos al terminar.

El índice es temporal y registra cambios en la medida de lo posible: no garantiza recuperar modificaciones anteriores a su puesta en marcha, a un vaciado o a un fallo de caché. Tras más de 24 horas sin sincronizar, con un cursor desconocido o para comprobar el conjunto público actual, realizar una comprobación completa. Las 1000 entradas de `updates/latest` tampoco recuperan todo el historial.

Para esa comprobación, recorrer `abstractbulk` en intervalos de hasta 10000 IDs y completar los campos de análisis según sea necesario. Solo en intervalos procesados correctamente se pueden marcar como no visibles los IDs locales que ya no se devuelven. Las modificaciones de grabaciones no públicas no aparecen en el índice, por lo que una respuesta incremental no permite verificar todo el conjunto público. Recorrer únicamente IDs posteriores al máximo local tampoco verifica cambios antiguos de revisión, pertenencia o visibilidad.

Si cambia la definición o el cálculo de los campos de análisis, reconstruir los datos locales afectados; no se debe suponer que todas las repeticiones antiguas recibirán una nueva notificación de cambio.

### Descargar archivos de grabación

Ambos interfaces de archivo solo requieren el ID de la grabación, sin necesidad de incluir el tipo de software ni la extensión:

| Interfaces | Respuesta | Límite por IP |
| --- | --- | --- |
| `GET /api/video/preview?id=123`（Recomendado） | Los archivos actualmente almacenados; los videos comprimidos devuelven MSRC, que se descomprime en el cliente, mientras que los videos no comprimidos devuelven el archivo original | 20 veces por minuto |
| `GET /api/video/download/123` | El archivo original descomprimido del backend, que se puede guardar directamente | 5 veces por minuto |

**Se recomienda descargar mediante preview y luego usar [MSRC](https://github.com/putianyi889/MSRC) en el cliente para descomprimirlo** para reducir la cantidad de datos transferidos y el costo de descompresión del servidor. Procedimiento detallado:

1. Haz una solicitud a `/api/video/preview?id=123` y lee los bytes de respuesta y la cabecera `X-Replay-Container-Version`.
2. Si la versión del contenedor es `0`, la respuesta ya es el video original y no es necesario descomprimirlo; si es un número positivo, se utiliza el interfaz de descompresión de Python o JavaScript de MSRC para recuperar los bytes originales. El algoritmo y la versión específicos se identifican automáticamente por MSRC a partir de la cabecera del archivo, sin necesidad de especificar según el tipo de software o de realizar una selección manual.
3. Obtén el nombre del archivo desde `Content-Disposition`. El nombre del archivo en MSRC es el nombre original del archivo con la extensión `.msrc`; tras descomprimirlo, se elimina la extensión final `.msrc` y se guarda con el nombre original del archivo. Ambas cabeceras permiten lectura de origen cruzado.

Se recomienda descargar de forma secuencial; tras cada respuesta de preview, espera al menos 3 segundos. Solo se debe usar download cuando sea necesario que el servidor proporcione directamente el video original: se descomprime en la solicitud y siempre devuelve una versión del contenedor `0` y el nombre original del archivo, con un límite de tráfico más estricto, y se debe esperar al menos 12 segundos tras cada respuesta.

La estructura del resumen del video, los indicadores detallados, el tamaño original del archivo (`file_size`) y el hash original del contenido no cambian debido a la compresión de almacenamiento. Los analizadores y los reproductores del sitio guardan directamente el video original ya cargado y descompresionado mediante preview, sin realizar una llamada adicional a download. Los clientes que llaman directamente a preview deben manejar ambos estados de almacenamiento; los llamadores de download siempre reciben el video original. Los interfaces de descarga de paquetes completos o individuales de partidos han sido eliminados.
