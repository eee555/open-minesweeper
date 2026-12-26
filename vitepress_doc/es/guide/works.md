---
title: "Creaciones de la comunidad - Open Minesweeper"
description: "Cómo publicar contenido de Bilibili, artículos de Zhihu, entradas de Saolei.wang, repositorios de GitHub o Gists y cómo funcionan la revisión, los rubíes y la popularidad."
---

# Creaciones de la comunidad

[Abrir la página de creaciones](https://openms.top/#/works)

La página **Creaciones** reúne vídeos y artículos de Bilibili, artículos de Zhihu, publicaciones de Saolei.wang, repositorios de GitHub y Gists sobre Buscaminas. **Solo aparecen las creaciones aprobadas**. Por defecto se ordenan por **Fecha de envío**, de más reciente a más antigua. El botón de tres líneas junto al encabezado de fecha alterna entre **Fecha de envío** y **Fecha de publicación**; las fechas de la columna cambian también. Haz clic en **Popularidad actual** o **Total de Me gusta** para ordenar por esos valores. Puedes filtrar por tipo e idioma y desplazarte hacia abajo para cargar más. Cambiar el orden o los filtros reinicia la lista; no hay navegación por número de página. El icono junto al título indica la plataforma. Al pulsar el título de un vídeo de Bilibili se abre una vista previa aquí. Los demás títulos abren el enlace original.

El filtro de idioma ofrece chino, inglés, español y otros. «Otros» incluye los idiomas escritos por los usuarios y las creaciones sin idioma indicado; limpia el filtro para ver todos los idiomas.

Antes de enviar una creación:

- [Vincula y verifica](./account-links.md) tu cuenta en la plataforma de origen.
- Cada enlace solo se puede enviar una vez, incluso si se rechaza.
- No puedes retirar por tu cuenta una creación aprobada.
- Las creaciones pendientes y rechazadas están ocultas en **Creaciones**, pero cualquiera puede verlas en tu perfil y en la base de datos.

## Enviar una creación

Pulsa **Enviar** en la esquina superior derecha, elige plataforma y tipo e introduce el **ID de la creación**. Puedes elegir chino, inglés o español, o escribir otro idioma. GitHub usa inglés por defecto; Bilibili, Saolei.wang y Zhihu usan chino. Tu elección explícita tiene prioridad. Puedes pegar el enlace completo o solo el ID. Los vídeos de Bilibili usan un ID que empieza por BV. Los artículos de Bilibili y las publicaciones de Saolei.wang usan un número: los ceros iniciales no cuentan, así que `cv01646742` y `cv1646742` identifican el mismo artículo. No tienes que introducir el título ni la fecha de publicación. Un moderador los introduce para Zhihu; para otras plataformas suelen obtenerse automáticamente.

::: tip Si el sitio de origen no responde
Los envíos de Bilibili y Saolei.wang se conservan con **Título pendiente**. Un moderador completa el título y verifica la cuenta externa durante la revisión. Si falla la consulta a GitHub, el envío no se guarda y puedes volver a intentarlo. Un enlace no válido, un tipo incorrecto o un ID mal formado se rechazan sin dejar registro.
:::

### Artículos de Zhihu

Selecciona **Artículo de Zhihu** e introduce el ID numérico o `https://zhuanlan.zhihu.com/p/{ID}`. Solo se aceptan artículos individuales firmados por tu cuenta vinculada. Ser propietario de una columna no implica ser autor de sus artículos. No se admiten columnas completas ni respuestas.

Los envíos de Zhihu muestran directamente **Título pendiente**. Un moderador comprueba el artículo e introduce manualmente el título, el ID del autor y la fecha de publicación. La autoría se verifica durante la revisión; no se aprueban artículos de una cuenta distinta de la vinculada.

### Repositorios de GitHub

Vincula tu cuenta de GitHub, selecciona **Repositorio de GitHub** e introduce `OWNER/REPO` o la URL completa. El repositorio debe ser público, pertenecer a tu cuenta personal y no ser un *fork*. Quedan excluidos los repositorios de organizaciones y aquellos en los que solo colaboras. Se usa la fecha de creación del repositorio como fecha de publicación. El idioma se refiere al idioma natural de la creación.

Cambiar el nombre del repositorio no permite volver a enviarlo. Al pulsar su título se carga el enlace actual. Si la carga falla o el navegador bloquea la ventana, vuelve a pulsarlo una vez cargado. Las estrellas de GitHub no cuentan para los rubíes ni la popularidad del sitio.

### Gists de GitHub

Vincula tu cuenta de GitHub, selecciona **GitHub Gist** e introduce el ID del Gist, `OWNER/ID` o la URL completa. Solo se aceptan gists públicos de esa cuenta, incluidos los forks; no se admiten gists secretos. La fecha de publicación es la de creación del Gist. El título se guarda como `OWNER/ID` al enviarlo y no cambia al modificar la descripción o el nombre de usuario.

La respuesta de la API de Gist no debe superar los **500 KB** al enviarlo, incluidos los archivos y demás metadatos. Puedes conservar un archivo pequeño, quitar temporalmente los grandes, enviar el Gist y restaurarlos después. Que los archivos sumen menos de 500 KB no garantiza que la respuesta cumpla el límite. Después del envío no se vuelve a comprobar el tamaño; el enlace abre el contenido actual del Gist.

### Vincular primero la cuenta

Necesitas una cuenta **verificada** en la plataforma de origen para enviar una creación. El autor debe coincidir con esa cuenta; en Zhihu se comprueba durante la revisión. Los ID de los autores se utilizan para verificar la titularidad y no se guardan adicionalmente en el registro de la creación ni se muestran en la página de creaciones.

Los contenidos de Bilibili requieren una cuenta de Bilibili verificada. Las publicaciones de Saolei.wang requieren una cuenta de esa plataforma verificada. Los artículos de Zhihu requieren una cuenta de Zhihu verificada. Consulta [Cuentas vinculadas](./account-links.md). **El vínculo con la plataforma de creación es público**: al promocionar una creación se asocia públicamente esa cuenta con tu identidad en este sitio. Si no vas a promocionar creaciones, no necesitas vincular una cuenta de creador y se desaconseja hacerlo.

::: warning Un envío por enlace
Una URL externa no puede volver a enviarse **aunque se haya rechazado el envío anterior**. El enlace solo queda libre si un moderador elimina definitivamente el registro. Comprueba la URL y el tipo antes de enviar.
:::

## Revisión y visibilidad

| Ubicación | Qué se muestra |
| --- | --- |
| Página Creaciones | Solo creaciones aprobadas. |
| Pestaña **Creaciones** del perfil y de la base de datos | Todos los estados. Cualquier visitante puede ver el motivo del rechazo y el moderador que tomó la decisión. |
| Pestaña **Creaciones** de las clasificaciones | Solo creaciones aprobadas. Las cifras se agrupan por autor. |

Consulta la pestaña **Creaciones** de tu perfil para seguir un envío pendiente. Hasta su aprobación no aparecerá en la página de creaciones ni en las clasificaciones. Al aprobarse se contabilizan de inmediato los Me gusta que ya haya recibido.

::: warning Retirada de una creación
Antes de la aprobación puedes pedir a un moderador que rechace el envío. Una vez aprobado, el título y los demás datos quedan fijados. Solo un moderador puede eliminar la creación definitivamente y liberar el enlace.
:::

## Rubíes y popularidad

Con la sesión iniciada, pulsa **Dar un rubí** en la columna **Total de Me gusta**. Cada 24 horas completas desde el registro ganas un rubí, incluso si no inicias sesión. Los rubíes sin usar no caducan. Pasa el puntero por el botón para ver tu saldo.

- **Popularidad actual**. Cada rubí suma aproximadamente un punto. Su aportación disminuye de forma continua y conserva el 99 % de su valor de un día para otro.
- **Total de Me gusta**. Cuenta los rubíes recibidos sin depreciación. Vuelve a cero si se rechaza la creación.

Puedes dar rubíes hasta 10 veces al día, incluso a creaciones tuyas. El límite se restablece a las 00:00 UTC. Los intentos fallidos no cuentan.

::: warning Reembolso tras un rechazo
Se devuelven los rubíes gastados en una creación rechazada. Las operaciones que ya consumieron parte de tu límite diario siguen contando.
:::

## Preguntas frecuentes

### ¿Dónde está la creación que acabo de enviar?

Mira en la pestaña **Creaciones** de tu perfil. Allí verás si está pendiente o, si se ha rechazado, el motivo. Solo las creaciones aprobadas aparecen en la página de creaciones.

### ¿Por qué dice que esta creación ya se ha enviado?

El sitio conserva un registro de esa URL, incluso si el envío se rechazó. Cambiar el formato del enlace no permite enviarlo otra vez.

### ¿Qué significa «Título pendiente»?

Los datos de esta creación requieren la intervención de un moderador, que completa el título y verifica la titularidad de la cuenta externa durante la revisión.

### ¿Por qué no cambió la clasificación al dar un rubí?

La popularidad pierde un 1 % de su valor al día y cada creación recibe rubíes en momentos distintos. **Total de Me gusta** muestra el número acumulado sin aplicar esta reducción. La lista cambia de orden al volver a cargarla. Puedes usar el botón de actualización de la esquina superior derecha.

### Ya vinculé mi cuenta. ¿Por qué no puedo enviar?

Comprueba que un moderador haya verificado el vínculo y que el autor de la creación coincida con tu cuenta externa. Consulta [Cuentas vinculadas](./account-links.md).
