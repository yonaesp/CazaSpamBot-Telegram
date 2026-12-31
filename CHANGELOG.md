# Changelog

Cambios relevantes de CazaSpamBot, lo más reciente arriba. Se anotan hitos, no
cada commit: para el detalle está el historial de git. Desde la v1.0.0 cada versión
publicada lleva su número (`stable` apunta a la última); los hitos de antes, solo
la fecha.

## Sin publicar · 2026-12-31 · Lee los mensajes del editor nuevo de Telegram

- Los usuarios Premium pueden escribir con un editor nuevo (títulos, tablas, fotos entre el texto). Esos mensajes llegaban vacíos
  al bot y ninguna regla los miraba. Ahora se juzgan igual que cualquier otro, también al editarlos y con `/scan` y `/spam`.
- Cuando alguien cae por reaccionar en masa, sus reacciones también se borran. Hace falta el permiso de borrar mensajes.

## Sin publicar · 2026-12-30 · Reconoce las webs de spam por su nombre, y el aviso trae la prueba

- Nuevo detector: webs de familias que casi solo se anuncian en el spam. Casinos sin licencia, desnudos falsos con IA, inversión
  falsa, porno e imitaciones de Telegram, Steam o Discord. En los primeros mensajes, ban y reporte a Telegram. Preguntar cómo
  bloquear una de esas webs no cuenta. La lista se edita en `config/blacklist/spam_websites.txt`.
- 28 acortadores de enlaces más, en `config/blacklist/url_shorteners.txt`.
- Cuando alguien entra con un enlace privado en la bio, el aviso trae el enlace, la hora a la que se leyó y lo que dice de sí
  mismo ese grupo o canal. Si la persona lo quita después de entrar, tú sigues viendo la prueba.
- Los canales que anuncian webs para «desnudar» fotos con IA se reconocen como spam.

## v1.13.0 · 2026-12-29 · Bienvenidas para cada fiesta, también las que cambian de día

- Las frases de temporada entienden fiestas que se mueven: Semana Santa, Carnaval, Año Nuevo chino, Día de la Madre y Black
  Friday. Se ponen por su nombre (`<chat_id>.pascua-7_pascua.txt`) y el bot calcula la fecha cada año.
- Si un día valen varios archivos, gana el que dura menos. Así Reyes o Nochevieja caben dentro de la Navidad.
- Un nombre de archivo que no se entiende sale en el log. Antes no se usaba y nadie lo sabía.

## v1.12.0 · 2026-12-25 · Lee los stickers y los avisos dicen si el mensaje ya se borró

- El bot lee los stickers de los primeros mensajes. Si llevan un anuncio en chino y el grupo no permite ese alfabeto, lo trata
  como un mensaje escrito en chino. También juzga lo que ponga en español o inglés. Los animados y de vídeo no se leen.
- La imagen incluye el idioma chino de Tesseract (2,4 MB): hay que recompilarla.
- Los avisos por privado con «Ir al mensaje» se actualizan: si alguien borra el mensaje, ponen «🗑️ Mensaje ya borrado». Los
  botones siguen. Hace falta la cuenta secundaria, que es quien ve los borrados.
- Si el mensaje es un sticker, una foto, un vídeo o un audio, el bot te lo reenvía encima del aviso. Antes solo ponía «(sin texto)».
- «🚫 No recibir más estos avisos» quita solo su botón. Antes quitaba también los de decidir sobre ese aviso.
- El bot reconoce la venta de tarjetas robadas por lo que ofrece («tarjetas de alta validez», filtrado por BIN, reembolso de
  las inválidas), en español y en inglés. Antes solo caía si además mencionaba a alguien o venía en otro idioma.
- Si la lista CAS lleva más de un día sin contestar, el bot te lo dice por privado, una vez y sin sonido, con el motivo. Te
  avisa también cuando vuelve. Antes solo quedaba en el log.
- El log dice qué contesta CAS («redirige a combot.org») en vez de un error de lectura. Pasó del 22 al 23 de
  diciembre: su API estuvo unas 12 horas sin responder.

## v1.11.0 · 2026-12-24 · Bienvenidas con texto propio, de temporada y que duran más

- Cada grupo puede tener su plantilla de bienvenida (`config/welcomes/<chat_id>.plantilla.txt`): enlaces y texto propios
  alrededor de la frase al azar. Con ella, la bienvenida llega sin sonido.
- Frases que solo salen entre dos fechas (`<chat_id>.12-01_01-06.txt`), para Navidad o cualquier otra. Se quitan solas.
- El mensaje de «verificación correcta» puede quedarse 3 horas. Si llegan varias bienvenidas seguidas sin que nadie
  escriba en medio, se borra la anterior cuando cumple 15 minutos.
- Arreglado: con «no borrar nunca», el mensaje de «verificación correcta» se borraba igualmente a los 15 minutos.
- Las reglas de los primeros mensajes miran los tres primeros, pero su texto decía siempre «primer mensaje». Ahora dicen
  cuál era: «segundo mensaje es sticker», «Su tercer mensaje fue un reenvío…». La prisa dice «Escribió a los N s de
  entrar», que vale para cualquiera de ellos.
- Un adjunto suelto de un perfil normal sigue sin castigo y con aviso, ahora con el número real del mensaje.
- `update.sh`: si no se puede compilar la versión nueva (un corte de red, por ejemplo), el bot sigue con la que tenía y
  lo reintenta la vez siguiente. Antes la descartaba para siempre y podía avisar de que el bot estaba parado sin estarlo.
- `update.sh`: si no se puede copiar la base de datos, no actualiza. Antes decía que el bot no estaba en marcha y seguía.
- `update.sh` con la imagen publicada: mirar si hay versión nueva, o saltarse una que falló, ya no la deja puesta para el
  siguiente `docker compose up -d`.
- La segunda opinión opcional (`LLM_VETO`) tenía tan poco sitio para contestar que podía no contestar nunca. Ahora cabe,
  y una respuesta vacía queda en el log.
- Quitadas de `.env.example` tres opciones que no hacían nada: `LLM_ENABLED`, `LLM_PROVIDER` y `LLM_MODEL`.

## v1.10.1 · 2026-12-21 · Los mensajes citados en los avisos se ven plegados

- Los avisos que citan un mensaje lo enseñan en una cita plegable: se ven las primeras líneas y el resto al tocarla.
  Antes iba en un bloque de código que ocupaba toda su altura.

## v1.10.0 · 2026-12-19 · La foto mandada nada más entrar y un botón para deshacer un ban

- Quien entra y manda una foto a los pocos segundos ya no acaba baneado si el bot ha mirado la foto, no dice nada malo y
  el perfil es normal. Te llega un aviso con los botones de siempre. Un sticker, un vídeo o un enlace con esa prisa
  siguen siendo ban.
- El aviso de un ban trae el botón «No era spam»: desbanea en todos los grupos y deja escrito quién lo hizo y cuándo.
- Los avisos reenvían el mensaje en vez de copiarlo: se ve de quién es, a qué hora lo mandó y de dónde venía.
- El nombre de la persona enlaza a su perfil en más avisos. Si oculta su cuenta, Telegram no deja enlazarla: el aviso lo
  dice y enseña su bio, sus fotos y la antigüedad.
- El motivo de un aviso ya no dice «perfil sospechoso» cuando el perfil era normal, y dice a los cuántos segundos
  escribió.
- `/notspam` vuelve a funcionar cuando el ban fue por varias reglas a la vez: antes desbaneaba, pero la misma persona
  podía volver a caer por lo mismo.

## v1.9.0 · 2026-12-17 · Cada admin configura sus avisos y los errores se explican

- Los avisos para más admins tienen una tercera forma: en `/alertas` ▸ «👥 Otros admins» puedes dejar que cualquier
  admin de tus grupos se apunte él solo desde su `/alertas`. Su ban vale solo en el grupo del aviso, y a ti te queda
  un botón «Banear en todos» para extenderlo. Viene apagado: si no lo tocas, todo sigue igual.
- Cada admin que recibe los avisos elige en su `/alertas` si le suenan, o los para cuando quiera.
- Los avisos de error explican qué ha pasado en tu idioma, dónde, en qué afecta y si hay que hacer algo. Si es un fallo
  del bot, traen un enlace para avisar en GitHub con los datos técnicos, sin nombres ni ids.
- Un corte suelto de Telegram al leer los mensajes ya no te llega como «Error interno»: el bot sigue solo. Si de
  verdad hay otra copia del bot con el mismo token, el aviso lo dice claro y explica qué hacer.

## v1.8.0 · 2026-12-15 · Más admins reciben los avisos, cada decisión dice quién la tomó y un bloqueo por privado ya no es un grupo perdido

- Al pulsar un botón de un aviso, el aviso dice qué se decidió, quién lo decidió, el día y la hora. Antes solo se
  quitaban los botones.
- Puedes elegir qué admins de tus grupos reciben también los avisos por privado: `/alertas` ▸ «👥 Otros admins». Cada
  uno recibe los de los grupos donde es admin, y nunca los técnicos (errores, versiones). Puede decidir con los botones
  igual que tú, también banear en todos los grupos. Enseñar al bot, las palabras y los ajustes siguen siendo tuyos.
- Cuando uno decide, el aviso de los demás se pone al día y pierde los botones. Si otro pulsa después, el bot le dice
  quién lo decidió y no hace nada dos veces.
- En el grupo de moderación (`ADMIN_NOTIFY_CHAT_ID`) pueden decidir ahora también los admins de ese grupo.
- Si alguien bloquea al bot por privado, ya no te llega «Perdí acceso a un grupo». Ese privado tampoco sale en `/chats`.

## v1.7.0 · 2026-12-11 · Encuestas y vistas previas, listas caídas, un contador de copias, el casino en una foto y la cuenta robada que lo publica

- El bot lee el texto de las encuestas, las listas de tareas y los lugares, y la dirección de la vista previa cuando no
  está escrita en el mensaje. Lo juzgan las mismas reglas de siempre. Publicar una encuesta no cuenta como sospechoso.
- Si lols.bot o CAS no contestan tres veces seguidas, el bot deja de preguntarles cinco minutos. Antes, cada entrada y
  cada primer mensaje esperaban varios segundos. Quien no se pudo consultar no queda como limpio.
- Al entrar y en el primer mensaje, las dos listas y el perfil se consultan a la vez.
- `/scanuser` ya no dice que alguien está limpio en lols.bot si lols.bot no ha contestado.
- El bot apunta por dónde entra cada persona: un enlace, una carpeta, una solicitud, añadida por otra o directa. No
  decide nada con ese dato y no guarda la dirección del enlace.
- La comprobación diaria de versiones descarga además un fichero pequeño de la última versión. GitHub cuenta esas
  descargas, y así se sabe más o menos cuántas copias del bot hay en marcha. No se envía ningún dato tuyo ni de tus
  grupos. Con `UPDATE_CHECK=false` no se hace ninguna de las dos cosas.
- El timo del casino en una foto acaba en ban. Antes se quedaba en expulsión y la cuenta podía volver. Junto al bono con
  código cuentan ahora la prisa («el post se borra en una hora») y que la foto sea la captura de un perfil de red social.
  Sin el bono, ninguna de las dos cuenta.
- El aviso de ese ban dice lo que pasó: un bono con código promocional, y que el texto estaba dentro de la imagen. Antes
  hablaba de un testimonio que no estaba en el mensaje.
- Leer una imagen ya no falla con el servidor cargado: el lector de texto usa un solo hilo. Si aun así no le da tiempo,
  el bot la lee otra vez un poco después y actúa o te pregunta. Si tampoco puede, te lo dice por privado. Antes lo tomaba
  por una imagen sin texto.
- La auditoría guarda el texto que se leyó en la imagen.
- Una cuenta robada que publica un timo en una foto ya no se libra por ser veterana. Si alguien que escribía vuelve
  tras tres meses o más callado y su imagen llega a ban, el bot lo trata como cuenta robada: ban en todos tus grupos,
  aviso en el grupo y un privado con la foto, lo que decía y el botón para deshacerlo. Si no puede saber cuánto llevaba
  callada, no banea y te avisa.
- El bot lee también la imagen sin texto de quien vuelve tras meses callado, no solo la de los primeros mensajes.
- Si la primera lectura de una imagen encuentra algo pero no llega a ban, se lee además enderezada y cuenta la mejor.

## v1.6.0 · 2026-11-29 · La foto de una pantalla, el timo del casino y dos señales de forma más justas

- El bot lee mejor la foto que alguien hace con el móvil a una pantalla. Si la primera lectura no dice nada, la vuelve a
  leer enderezada, y con el modo oscuro invertido. En el caso real pasó de entender 3 de 9 frases clave a entenderlas
  todas.
- Caza el timo del casino falso de un famoso: un código promocional, un bono en dinero y un casino, una cripto o la
  promesa de retirarlo. Un código de descuento de una tienda, o los de Microsoft Rewards, no cuentan.
- Una foto, un vídeo o un sticker como primer mensaje banea solo si el perfil es sospechoso de verdad: el nombre en
  otro alfabeto o una cuenta reciente. No tener @usuario ni foto de perfil ya no cuenta, porque mucha gente normal no
  los tiene. Si la imagen no lleva enlaces ni texto de spam, llega un aviso con botones y decides tú.
- «Escribió muy rápido tras entrar» ya solo cuenta en el mensaje que de verdad llegó rápido. Antes, el segundo y el
  tercer mensaje heredaban la prisa del primero aunque llegaran semanas después.

## v1.5.0 · 2026-11-22 · El perfil que es un anuncio: CAS con una infracción ya suma

- Una cuenta que está en la lista CAS con una infracción y tiene posts fijados en el perfil cae al entrar. Antes, una
  sola infracción en CAS solo preguntaba al admin. Tener posts sin estar en CAS no cuenta.
- También cae si está en CAS y su perfil anuncia un servicio ilegal, o si el nombre lo anuncia y la bio, los posts o el
  canal lo repiten. Ninguna cosa decide sola.
- El bot reconoce la reventa de IPTV como servicio ilegal. Hablar de IPTV no cuenta: solo venderlo.
- El aviso de revisión de CAS trae ahora el nombre visible, la bio, y cuántas fotos tiene y de qué fechas. Ya no hace falta abrir el perfil.

## v1.4.4 · 2026-11-21 · CAS pide clave (opcional), y el aviso de versión se apaga con un botón

- La lista CAS pide ahora una clave en cada consulta. La clave es opcional: sin ella, el bot funciona igual y no
  consulta CAS. Antes daba a todo el mundo por limpio sin avisar. Ahora te lo dice una vez por privado, en silencio.
- Para usar CAS, entra en https://combot.org/u/settings con tu cuenta de Telegram y copia la API key. Ponla en el `.env`
  como `CAS_API_KEY` y ejecuta `docker compose up -d`. Si CAS rechaza la clave, el bot te avisa.
- `/scanuser` ya no dice «limpio» cuando no ha podido consultar CAS.
- El aviso de versión nueva trae un botón para dejar de recibirlo. Se reactiva en `/alertas`.
- El asistente de instalación y el paso 0 del README explican dónde se saca la clave. El tutorial de instalación está
  reescrito con frases cortas: una idea por frase y un paso por acción.

## v1.4.3 · 2026-11-15 · La cuenta que entra vacía y se arma antes de escribir, y un sticker ya no expulsa

- Una cuenta que entra con el perfil vacío y, ya dentro, se pone la foto, el @ o la bio de spam cae en cuanto lo hace,
  sin esperar a que escriba: el bot mira cada minuto si ha cambiado el perfil de quien entró en las últimas 24 horas y
  aún no ha escrito, y entonces lo revisa entero y consulta las listas. Antes el perfil se releía una vez por hora.
- Esa vigilancia usa la Bot API y no gasta la cuenta secundaria; la revisión completa sigue necesitándola.
- Una bio entera en un alfabeto no permitido, puesta después de entrar, banea aunque no lleve enlace.
- El log del join dice cuánto perfil había al entrar (`bio=`, `fotos=`, `usuario=`).
- Quien estrena el grupo con un sticker, una foto o un vídeo sin texto ya no queda expulsado si su perfil no tiene
  nada de sospechoso: el mensaje se queda y te llega un aviso con botones por si quieres banearlo. Con un perfil
  sospechoso, un enlace, una mención, botones o un reenvío, y cuando salta además otra regla, todo sigue igual.
- El aviso de esa regla dice «un adjunto (foto, vídeo, sticker…)» y el registro guarda de qué paquete era el sticker.

## v1.4.2 · 2026-11-14 · Un enlace privado a un grupo en otro alfabeto es ban

- Quien entra con un enlace privado en la bio que lleva a un grupo escrito en un alfabeto que tu grupo no permite (un
  grupo en chino, si solo permites el latino) queda baneado en cuanto el bot lee el destino. Antes iba a revisión.
- Una bio en otro alfabeto ya no se libra por llevar un enlace, un @usuario o cifras: la regla del alfabeto mide solo
  lo escrito.
- Si el bot banea a alguien de quien tenías un aviso de revisión pendiente, ese aviso se actualiza solo («Ya está
  baneado», con el motivo) y pierde los botones.

## v1.4.1 · 2026-11-12 · Más difícil de tumbar

- Si el bot se queda colgado, sale solo y el contenedor lo vuelve a levantar; al arrancar te lo cuenta por privado.
  Antes el contenedor quedaba marcado como «unhealthy» y nadie lo reiniciaba.
- Los mensajes que el bot borra pasado un tiempo (avisos de ban, warns, bienvenidas) ya no se quedan para siempre si
  hay un reinicio por medio: quedan apuntados y se borran al volver.
- Si la cuenta secundaria pierde la conexión y no la recupera sola, el bot la reconecta cada 5 minutos y te avisa si
  lleva 15 minutos caída. Antes se quedaba sin leer perfiles hasta el siguiente reinicio, sin decir nada.
- Al parar, el bot termina lo que tenía entre manos (`stop_grace_period: 45s` en los dos compose, el del repositorio
  y el de la imagen), y una segunda señal de parada ya no corta el apagado a medias.

## v1.4.0 · 2026-11-10 · El enlace privado de la bio se mira, y nadie mete a la cuenta secundaria en grupos ajenos

**Bios con un enlace privado: el bot mira adónde llevan**

- Quien entra con un enlace privado de Telegram en la bio y nada más ya no pasa sin que nadie lo mire: el bot lee adónde
  lleva el enlace (sin entrar ni dejar rastro) y, si es un canal de spam, lo banea antes de que escriba. Si el destino
  parece limpio o el enlace ha caducado, te llega al privado para que decidas, una sola vez por persona.
- Un enlace a un canal que promete rentabilidades («90% de precisión», «100% de rentabilidad», «ganancias garantizadas»)
  cuenta ya como enlace a un canal de spam, también en los mensajes, igual que uno que se anuncia solo con emojis sexuales («💦 🍑»).

**Nadie mete a la cuenta secundaria en grupos ajenos**

- Telegram deja de serie que cualquiera añada una cuenta a un grupo. Si la de Telethon está en «Todos», el bot la deja
  en «Mis contactos» y te avisa. Si otra elección ya está puesta, la respeta.
- Al iniciar sesión con la cuenta secundaria, el instalador enseña su privacidad (quién puede meterla en grupos, ver su
  número y llamarla) y ofrece corregir de una vez lo que esté abierto a todos. Después, cuando quieras:
  `python -m scripts.telethon_login privacidad`.
- Si alguien la mete en un grupo donde no está el bot, sale de él y te dice quién fue. No toca los grupos que creó
  ella, ni a los que entró por su cuenta, ni a los que la añadiste tú o un contacto suyo.

## v1.3.0 · 2026-11-09 · Bots de spam que se banean de antemano

Un bot invitado con señales de spam (ya fichado, nombre o texto en otro alfabeto,
llamado junto a otros bots, o lo llamó alguien ya baneado) se banea también en los
demás grupos antes de que nadie lo llame allí, y quien lo llamó, si es nuevo, también.
Mencionar un bot de spam fichado es ban, salvo a quien tiene confianza. El aviso de un
bot invitado dice quién lo llamó, que el ban fue solo de ese grupo y el nombre del grupo.

Las coincidencias dudosas con las listas (CAS con una sola infracción, o una lista que
marca a un miembro veterano) llegan al privado con los botones Permitir y Banear; antes
se quedaban apuntadas donde nadie las veía.

Desde el 26-sep se perdía el aviso privado de un ban decidido sobre un mensaje: la
limpieza que sigue al ban borraba el mensaje antes de copiarlo al aviso, y la copia
fallida se llevaba el aviso. Ahora la limpieza lo deja y el aviso sale aunque la copia
falle.

Auditoría del código: un «@admin» con spam ya no se salta los detectores; el ban por
reacciones ya no borra el mensaje de otra persona; vuelven a funcionar el destino de
los enlaces a canales y las citas de canales ajenos cuando el bot descubre sus grupos
solo; la revisión «Legítimo/Spam» aprende del mensaje revisado; varios bans que no
quedaban registrados ahora sí. Y comprobaciones automáticas: `scripts/verificar.sh`
(ruff con más reglas, suite y simulador) antes de cada commit.

## v1.2.0 · 2026-11-08 · Solo escriben los bots que mete un admin

Telegram permite ahora mencionar un bot en un grupo donde no está y que conteste allí
mismo, sin entrar. Un spammer lo usa así: escribe los @ de varios bots suyos y, aunque
el bot lo banee al momento, los bots ya han recibido la llamada y publican su anuncio
segundos después. Ahora un bot solo puede escribir en tus grupos si lo añadió un
admin: el que añade otra persona se banea al entrar, y el que escribe sin ser miembro,
en cuanto escribe. Si la cuenta secundaria está conectada, también vigila lo que
escriben los bots, por si al bot no le llegan esos mensajes. Los bans de bots son solo
del grupo donde pasó, y un bot que añadiste tú no se toca.

En los grupos con temas, un @admin escrito sin responder a nada enlazaba a veces un
mensaje de otro tema: ahora el aviso busca el mensaje anterior en el mismo tema, y si
no puede saber cuál es, te lleva al propio @admin. Editar un @admin ya no te manda el
aviso otra vez. Los comandos sin responder (/warn, /ban, /spam, /scan) ya no apuntan a
quien abrió el tema, y lo que el bot contesta sale en el tema donde se le pidió, no en
General.

## v1.1.0 · 2026-11-05 · Los «Posts» del perfil

Con la cuenta secundaria, el bot mira también los «Posts» del perfil (las historias
que se dejan fijadas), con su pie y el texto que va dentro de cada foto. Si son un
catálogo de servicios ilegales (el mismo negocio en varios posts, ofreciéndose o
prometiendo recuperar dinero estafado), banea al que acaba de entrar aunque no haya
escrito nada. Se lee en segundo plano, sin frenar al bot, sin que la otra persona vea
quién ha mirado, y sin mandar nada fuera del servidor.

## v1.0.0 · 2026-11-03 · Versiones y actualizaciones que vuelven atrás solas

Primera versión con número. Hasta ahora quien instalaba el bot seguía `main`, que
cambia casi a diario. Ahora la rama `stable` apunta a la última versión, que sale
después de al menos 48 horas en la instalación de referencia sin errores.
`./update.sh` copia la base de datos, instala la versión nueva y vuelve sola a la
anterior si no arranca, y `./update.sh --auto` lo hace cada noche sin saltar nunca a
una versión mayor. El bot te avisa por privado, en silencio y una vez por versión,
cuando sale una nueva. Y hay imagen publicada para x86 y ARM: funciona en una
Raspberry Pi con sistema de 64 bits sin compilar nada.

## 2026-11 · Cuentas robadas y destinos que se aprenden

Cuando un miembro con historial que llevaba meses sin escribir aparece con la bio de
spam, el bot lo trata como una cuenta robada: lo banea en todos los grupos, avisa en
el grupo de que no hagan caso a sus privados y dice a quién escribir si es un error,
y te lo cuenta por privado con un botón para desbanear. A quién se menciona y quién
recibe el privado se elige en el panel (Cuentas robadas) o con /robadas. Además, los
enlaces de las cuentas baneadas por spam quedan fichados por destino (una web, un
canal o una invitación concretos, nunca YouTube o Instagram) y la siguiente bio o
mensaje que los lleve ya no pasa.

## 2026-10 · Redes de bios y barrido semanal

Cuentas distintas con el mismo enlace privado en la bio ya no pasan una a una: el
bot apunta cada enlace y suma puntos cuando lo ve en otra cuenta, y una flecha que
señala al enlace cuenta como llamada a la acción. El repaso de los recién llegados
también mira la bio. Además, cada sábado lee la bio de los miembros que el bot no
tiene vistos (entraron antes que él o su entrada no llegó) y te manda por privado lo
que caza, con los botones Permitir y Banear, sin banear a nadie solo.

## 2026-10 · Solo suena lo importante

Los avisos por privado ya no suenan todos. Por defecto suena lo que necesita que
decidas o deja un grupo con menos protección (un miembro pide ayuda con @admin,
una avalancha de entradas, al bot le quitan permisos, una revisión «¿es spam?», un
error interno…), y lo ya resuelto por el bot o lo leve llega en silencio. Se cambia
en `/alertas`: solo lo importante, todo o nada.

## 2026-10 · El aviso se da por resuelto si el autor lo corrige

Cuando alguien de confianza menciona un chat ajeno o pone un enlace, el bot solo
le avisa con suavidad y te lo cuenta por privado. Si después lo corrige editando,
ese privado se actualiza solo a «✅ Corregido por su autor», sin notificación y
conservando lo que decía antes, y el aviso del grupo se borra. Lo que el bot
habría baneado no se da por bueno aunque se edite.

## 2026-10 · «¿Quizás te referías a @…?»

Un @ mal escrito ya no se trata como una mención a alguien de fuera. Si el
@usuario no lo conoce el bot y está a una tecla del de un miembro del grupo
(`@Moliko` por `@Molkio`, el caso real), no puntúa y el bot responde citando
ese @ «No encuentro
a @Moliko en el grupo. ¿Quizás te referías a @Molkio?», sin avisar a ninguno de
los dos. Si el autor lo corrige editando, la pregunta se borra; si no, a los 10
minutos. No se aplica en los primeros mensajes, donde parecerse al @ de un
miembro es la forma de suplantarlo. Medido sobre 786 textos guardados: de 111
menciones a desconocidos, solo esta se parece a un miembro.

## 2026-10 · El clasificador aprendido ya no castiga los mensajes largos

En el Bayes, una palabra que no aparecía en ninguna muestra contaba como señal
de spam en cuanto hubo más ejemplos legítimos que de spam. Una pregunta técnica
larga de un recién llegado acabó silenciada y borrada. Ahora lo desconocido no
cuenta: de 421 mensajes legítimos guardados, 47 puntuaban así y ahora ninguno.

## 2026-10 · Referidos publicados con un bot inline

Quien publica con un bot inline un anuncio con su propio enlace de referido (el
caso: cajas de premios de una mini-app con `startapp=r_<su id>`) cae baneado,
también siendo miembro antiguo. Los demás mensajes con botones vía bot (encuestas,
juegos) se siguen borrando sin ban, y el aviso al admin trae ahora la copia del
mensaje y sus botones, que antes no enseñaba.

## 2026-10 · Porno con enlace y el guion del «trabajo extra»

Dos spams del 20-oct que el bot no llegó a banear. Nueva regla dura `adult_link`
(en `link_target`): anuncio porno con enlace a una web, con dos señales explícitas o
una y un dominio que se anuncia por el nombre; la confianza ya no lo deja pasar, que
era lo que salvaba a una cuenta veterana robada. Y `commercial_ad` reconoce el guion
del «tengo un trabajo extra… no son ventas… les envío la información» (0 → 135).
Medido sobre los mensajes reales de los cuatro grupos: ningún legítimo cambia.

## 2026-10 · README nuevo e instalación de copiar y pegar

Los dos README, reescritos para leerse de un tirón: qué ve el bot gracias a la
cuenta secundaria, lo que mide la instalación de referencia (casi 9 de cada 10
cuentas caen antes de escribir; los bans a mano, de 41 en mayo a 4 o 5 al mes),
lo que lo distingue, y la instalación en seis pasos
de copiar y pegar. Lo detallado queda en desplegables. El asistente pregunta
ahora la cuenta secundaria (opcional), deja el `.env` en 600 y dice cómo iniciar
su sesión. El healthcheck del compose pasa a `CMD-SHELL`, que con Podman fallaba.

## 2026-10 · El contenedor corre sin root

`cazaspam-bot` corre con el uid 10112, que no es de nadie en el host: escapar del
contenedor ya no da root. Solo puede escribir en `data/` y en la lista de palabras
personalizada, que de paso vuelve a funcionar (estaba en una carpeta de solo lectura).
Las instalaciones nuevas necesitan un paso más, ya en la guía y en el asistente.

## 2026-10 · La verificación se lee bien en el móvil

El botón «SOY HUMANO (PULSA PARA ENTRAR)» se cortaba en el móvil. Ahora es corto
(«✅ Soy humano · Entrar»), la acción va en negrita y el pie ya no anuncia en público
por qué una cuenta parece sospechosa.

## 2026-10 · El «gana dinero extra, escríbeme por privado» cae directo

Un mensaje de captación sin cifras ni enlace solo se llevaba un mute. Ahora la
oferta de dinero que se cierra por privado, con sus frases gancho, llega a ban y
reporte. Sobre 524 mensajes reales no cambia ningún otro.

## 2026-10 · Escribir rápido ya no expulsa a una cuenta legítima

Una cuenta de casi 8 años con 20 fotos fue expulsada dos veces por saludar a los
3 segundos de entrar. Ahora la prisa sola no castiga si el perfil es legítimo y
el mensaje no trae nada más (enlace, mención, reenvío, adjunto). El spam rápido con
contenido sigue cayendo igual.

## 2026-10 · El bot se presenta a quien no es de la casa

Gente ajena metía el bot en sus grupos, donde no puede moderar. Ahora su perfil y
la respuesta a un privado o `/start` de un desconocido explican que es de código
abierto, que en su grupo no funcionará y cómo montarse uno gratis. Apagable con
`REPO_URL=` vacío.

## 2026-10 · Sorteo cripto falso en una captura, y el aviso que contradecía al ban

Una captura de un tuit falso de Elon Musk («$2500 crypto giveaway… use my promo
code») puntuaba 0 aunque el OCR la leía entera. Nueva ancla estructural en
`investment_scam`: cripto + sorteo + canje en otra web o con código. Sobre 440
textos reales no salta en ninguno. Y el aviso de «imagen dudosa» ya no sale antes
de decidir: decía «no he hecho nada» de alguien baneado medio segundo después.

## 2026-09 · Un nombre entero en otro alfabeto es ban directo

Decisión explícita del admin. Antes hacían falta **dos** campos en un alfabeto no
permitido, así que un nombre 100 % árabe sin apellido ni usuario solo llegaba a
verificación. El criterio nuevo basta con **uno**, y se evalúa **antes** del
salvoconducto de «cuenta antigua con foto»: una cuenta de cinco años con foto cae
igual. Se le presentó el coste —cualquier persona real con nombre en árabe, ruso,
griego o hebreo queda fuera para siempre— y lo aceptó.

Medido sobre las 566 personas con nombre registrado antes de aplicarlo: el criterio
cambia el veredicto de **9**, todas con **0 mensajes**, y **5 ya estaban baneadas**
por otra vía. El único veterano con nombre exótico del censo (220 mensajes desde
2022) no se ve afectado: tras NFKC queda en 22 % no latino.

Tres salvaguardas que el criterio conserva:

- **Mínimo 3 letras** en el alfabeto no permitido. Sin ese mínimo se revivía el
  falso positivo de mayo por la puerta de atrás: `ツ` de apellido, `彡` o `♛` son
  adornos que usa mucha gente legítima y son campos de una letra al 100 %. Salió
  al ejecutar la suite, no al pensarlo.
- **Los alfabetos son los del chat**, no una lista fija, así que un grupo ruso o
  árabe que configure el suyo no se autodestruye al actualizar.
- NFKC y el descarte de mezclas decorativas de 3+ alfabetos, intactos.

⚠️ Alcanza también al chino, y eso deja `han_requiere_decision` sin uso práctico
para nombres Han de 3+ letras: el ban ocurre antes de preguntar. Ese camino sigue
vivo solo para nombres cortos. Es la consecuencia coherente de «sin excepciones».

1540 tests.

## 2026-09 · El testimonio de estafa que no lleva cifras

`investment_scam` anclaba en «di X y me devolvieron Y»: necesitaba números. El timo
viene en dos mitades y la segunda no los tiene. Caso real en Windows 10: «Saw your
post and honestly thought it was a scam, but the money actually came through and
I'm in shock». Ni cifras, ni @usuario, ni enlace, así que el ancla no casaba,
`commercial_ad` daba 0 y al estar en inglés tampoco saltaba `non_allowed_script`:
el detector puntuaba **0** y lo tuvo que borrar y banear un admin a mano.

Es el cómplice: uno publica el anzuelo y un segundo perfil responde haciéndose
pasar por cliente satisfecho. Por eso la cuenta entró el **7** y escribió su primer
y único mensaje el **11** — el enlace lo pone el otro.

Nueva ancla `_SKEPTIC_FLIP_RE`, del mismo peso que la numérica: admitir que se
sospechaba una estafa **y a continuación** decir que el dinero llegó. El conector de
reversión es obligatorio, porque sin él «pensé que era una estafa» y «me pagaron»
pueden ser frases de conversaciones distintas. Sigue mandando la guarda de dos
señales: ni la reversión ni el vocabulario de testimonio deciden solos.

Medido antes de desplegar sobre **365 mensajes reales** de los cuatro grupos:
disparan dos, y son las dos estafas conocidas. **Cero falsos positivos.** El
mensaje quedó además guardado como muestra de aprendizaje. 1536 tests.

## 2026-09 · Las señales de forma dejan de castigar solas

Un usuario legítimo acabó **baneado en los cuatro grupos y reportado a Telegram**
sin que ninguna regla de contenido hubiera disparado. «Kleo» entró en Windows 11,
se verificó en 10 segundos y reenvió un mensaje **suyo propio** con la captura de
una compra y 165 caracteres preguntando si la licencia que acababa de comprar era
retail. Saltaron dos detectores que no leen el mensaje:

| regla | qué mira | puntos |
|---|---|---|
| `forward_first_msg` | que sea un reenvío (origen `user`: él mismo) | 80 |
| `first_msg_media` | que lleve foto (`is_suspicious: false` en su payload) | 70 |

150 exactos, que es a la vez el umbral de ban y el de reporte oficial.

**El histórico daba la respuesta** (`moderation_log`, 15 casos desde mayo):
`forward_first_msg` había saltado 7 veces y **las 7 con origen CANAL**; con origen
usuario, nunca nada. Y todos los bans acertados llevaban además una señal de
contenido o el perfil marcado sospechoso. El de Kleo era el único sin ninguna.

Tres cambios, **ninguno tocando los scores**:

- **Reenviarse algo propio ya no puntúa.** Se compara el id del autor con el del
  origen; con la privacidad de reenvío puesta, donde no hay id, el nombre visible.
- **Perdón por contenido limpio.** Si todos los hits son de forma, el reenvío no
  viene de canal/chat/bot, la persona escribió texto propio suficiente que no
  dispara nada y **el OCR tampoco encuentra nada dentro de la imagen**, no se
  castiga: se avisa al admin con los botones de siempre. Es la única vez que se lee
  una imagen que ya trae texto, y cierra el hueco de «caption inocente + cartel».
- **No se reporta a Telegram por señales de pura forma**, que quemaban la
  reputación de la cuenta secundaria sin evidencia.

El perdón **no alcanza al reenvío desde canal, chat o bot**: ese es el patrón
fuerte y el único que ha acertado, ni a un texto con enlaces o menciones.

Auditando el propio cambio salieron dos cosas más, arregladas el mismo día: los
`jfm_*` no debían estar en la lista de reglas de forma (`jfm_too_fast` ha expulsado
a 2 personas como regla única y las 2 eran spam real), y el camino del OCR
descargaba el fichero **antes** de mirar su tamaño y su tipo, con lo que un adjunto
de 20 MB o un ZIP paraban la moderación mientras se bajaban. 1530 tests.

## 2026-09 · Leer el texto que va dentro de una imagen

Un cartel publicitario era, para el bot, un mensaje vacío. Caso real en Windows
11: imagen ofreciendo «INSTALACIÓN Y ACTIVACIÓN DE SOFTWARE — Windows, Office,
Photoshop, AutoCAD (todas las versiones) — ESCRÍBEME POR INTERNO», sin una sola
letra escrita, y ningún detector tenía nada que mirar.

**Tesseract**, medido: **0,61 s** por imagen, sin GPU, ~50 MB en la imagen Docker.
Se descartaron EasyOCR y PaddleOCR (PyTorch/ONNX, cientos de megas) porque el
texto de un cartel es grande y con contraste. Volumen real: 2 primeros mensajes
al día, o sea **~1 s de CPU diario**.

Lo que lo hace seguro, que era la condición del admin («que no baneemos a alguien
nuevo que pasa una foto de un ordenador»):

- **El OCR no decide nada.** Solo aporta texto; lo juzgan los detectores de
  siempre con sus mismos umbrales. Una foto sin letras da vacío y puntúa 0. Hay
  test que prohíbe que `ocr.py` mencione `Hit`, `score` o `rule`.
- Corre **en un hilo** con tope duro: PTB procesa los updates de uno en uno.
- **Solo primeros mensajes con imagen y sin texto propio.**
- Sin tesseract instalado, el bot funciona exactamente igual.
- **Se apaga por chat** desde `/config` (defecto encendido). Ante un ajuste
  ilegible se queda encendido, al revés que los demás: aquí «restrictivo» sería
  dejar de mirar, y el OCR no castiga por sí mismo.
- **Los idiomas salen de los que ya usa el bot** para sus listas, filtrando los
  que Tesseract no tenga instalados (pedirle uno que le falta hace fallar la
  llamada entera y no leería nada). `OCR_LANGS` lo fija a mano.
- **Si no llega para actuar pero deja dudas, avisa por privado** (`ocr_review`,
  silenciable desde `/alertas`): el texto en la franja gris, o una imagen SIN una
  sola letra en el primer mensaje de alguien sin historial, que es exactamente la
  forma de esquivar los detectores de contenido. Solo avisa, nunca actúa, y
  reutiliza los botones nada/avisar/banear ya probados. Freno de media hora por
  persona, y quien está asentado no genera aviso: si avisara de cada foto, el
  privado sería inservible.
- **El vocabulario es el mismo que el de los mensajes escritos.** Quien quiera
  términos solo para carteles los pone en `config/blacklist/ocr/`, vacía por
  defecto, que se suma. El modo entra en la clave de la caché de patrones: sin
  eso, el primer cartel dejaría cacheado un patrón aplicable a los mensajes
  normales.

**Y el OCR solo no habría servido**: el texto extraído puntuaba **0** con las
listas de entonces. Hizo falta añadir el vocabulario de venta de software pirata,
con cuidado porque el contexto son grupos de Windows y «activar», «instalación» y
«licencia» son palabras del día a día. Dos intentos fallidos por el camino:
`escríbeme por interno` marcaba «escríbeme por interno y te paso el driver», y
los patrones sin tolerancia a ruido no casaban con lo que devuelve el OCR. Lo
inequívoco resultó ser el **catálogo**: cinco programas de pago listados.

Resultado medido: el cartel pasa de **0 a 105 puntos** (ban), y las siete frases
de conversación normal de un grupo de Windows —incluida la venta legítima de un
portátil con Windows y Office— siguen en **0**.

## 2026-09 · `/scan` explica por qué una foto sin texto no dispara nada

El admin preguntó por qué no se baneó una foto sin texto de «LuisTech». El bot
tenía razón: esa persona **entró el 28 de abril**, antes de que el bot llegara al
grupo en mayo, así que no era su primer mensaje de verdad y la guarda anti falso
positivo de `first_msg_media` hizo lo suyo. (Comprobado preguntando a Telegram la
fecha real de entrada, no deduciéndola: iba a «arreglar» la guarda y habría
reintroducido el FP del lurker veterano que ya costó una vez.)

Lo que faltaba era explicarlo: el informe decía «NO dispararía ninguna regla» sin
contar que hay una regla que **no se le aplica a esa persona**. Ahora lo dice.

## 2026-09 · Un aviso de confianza no puede repetirse en bucle

El admin escribió «@spam» cuatro veces seguidas probando el bot y recibió
**cuatro avisos idénticos en 66 segundos**. No era duplicación —eran cuatro
mensajes reales, y cada `@algo` que no resuelve a nadie del grupo cuenta como
mención externa— sino ruido: el primero informa y los tres siguientes sobran.

Ahora hay un freno de **media hora por persona, regla y chat**. No se pierde
información: los `gentle_warn` se siguen registrando todos en `moderation_log`,
que es donde se consultan. El freno es solo del aviso.

## 2026-09 · Constancia del nombre en cada repaso

`seen_users.first_name` solo se escribía al **hablar**, así que de quien todavía
no ha escrito no había ningún nombre guardado con el que comparar. Consecuencia:
ante un caso como el del 1-sep-2026 (el 8846717922 entró a las 06:28 con un
nombre que no disparaba y escribió a las 09:21 como `电我煮叶`) no se podía
responder si se le había mirado y no saltó, o si cambió justo antes de escribir.
Solo se podía deducir, porque el repaso le miró el nombre unas once veces.

Ahora cada vuelta guarda el nombre actual y registra el cambio cuando lo hay:
`recien_llegados: user=… se ha cambiado el nombre: 'X' → 'Y'`. La traza es
cosmética y va dentro de un `except`: si falla, la revisión sigue igual y el ban
por nombre se aplica de todos modos (hay test).

## 2026-08 · Menos fricción para quien no la merece

«mario» entró en Windows 11 con nombre latino, **una foto de hace 540 días** y sin
@usuario, y se llevó el tier duro: «Cuenta sospechosa (sin username): verifica en
30 min o serás expulsado». Los dos motivos, medidos sobre el propio grupo:

- **`no_username` bastaba para el plazo de 30 minutos.** El **29 %** de los
  miembros de Windows 11 (454 de 1554) y el **14 %** de Domótica (479 de 3414) no
  tienen username. La lista `_STRONG_SUSP_REASONS` ya existía y ya excluía esta
  señal, pero solo decidía si avisar al admin, no el plazo. Ahora, sin ninguna
  señal fuerte, se pasa al tier **normal** (3 h + recordatorio): se sigue
  verificando, sin la prisa.
- **`_is_very_legit_profile` exigía 2 fotos.** Sobre 20 usuarios asentados del
  grupo, **el 15 % tiene una sola**. Lo que esa condición quiere probar es la
  antigüedad de la cuenta, y esa se calcula con la foto más vieja: una de hace año
  y medio la demuestra igual que dos.

Con los dos cambios, mario se salta la verificación entera; y si no la saltara,
tampoco iría al plazo corto. Nada de esto relaja la detección: los detectores de
perfil y de mensaje siguen aplicándose enteros, y el botón no protege de bots
(se pulsa en 3 segundos, medido aquí).

## 2026-08 · Ningún importe con símbolo de moneda se detectaba

Salió investigando por qué se coló «People from Europe, uk, usa, come for work /
Have Passport or id i pay you 500$ / Only one person i need» (autor con trust
**11 de 100**, primer mensaje a los **43 segundos** de entrar, y ya expulsado de
otro grupo en mayo por no verificarse). Ninguna señal casaba, y al mirarlas una
por una apareció algo mayor.

`compile_alternation` envolvía las listas en `\b(?:…)\b`, y eso mata toda
alternativa que empiece o acabe en algo que no sea carácter de palabra: `\b`
exige una frontera pegada al símbolo, y junto a `$` o `€` no la hay. **Ni `$500`
ni `500€` casaban.** La señal de dinero de `commercial_ad` llevaba muerta en
silencio, y el `CLAUDE.md` afirmaba lo contrario porque los tests usaban importes
en palabra («500 euros»), que sí pasan el `\b`.

- Envoltorio con lookarounds `(?<!\w)…(?!\w)`: para una palabra se comporta
  igual (`bet` sigue sin casar en «Roberto»), pero no exige una transición
  imposible junto a un símbolo.
- Comprobado sobre **164 mensajes reales**: cero cambios de puntuación salvo el
  spam que lo destapó. No introduce falsos positivos.
- Vocabulario nuevo en inglés para el reclutamiento de mulas: pedir pasaporte o
  DNI **junto a un pago**. Todos compuestos: «passport» a secas es una palabra
  normal y preguntar por trámites no es spam. El mensaje pasa de 0 a **105
  puntos**.

## 2026-08 · `/scan` mira también a quien escribió

El informe cubría el contenido y avisaba en una nota de que «no cubre reglas por
perfil/listas (CAS, lols, obvious_profile) que dependen de quién lo envía». Era
honesto, pero dejaba el trabajo a medias: el mismo «Buenos día guapa» es inocuo
de un vecino y sospechoso de una cuenta recién hecha con un canal de spam.

Ahora el informe acaba con una línea de usuario: **✅ si no hay nada**, o el
detalle de lo encontrado (baneado en la federación, perfil de spam evidente,
canal o bio de spam, CAS, lols). Mismos criterios que en el join, sin umbrales
propios.

Tres detalles que importan:

- **En un reenvío se analiza al autor ORIGINAL**, no a quien reenvía. Si Telegram
  no lo da porque esa persona oculta su cuenta, se dice en vez de firmar un
  veredicto sobre el remitente equivocado.
- **Sin Telethon no se firma en verde lo que no se ha comprobado**: se avisa de
  que el perfil quedó sin mirar.
- Un fallo analizando al autor no impide enviar el informe del contenido.

## 2026-08 · Guardar más de un mensaje por persona

La raíz de lo anterior: `seen_users` retiene **solo el último mensaje** de cada
persona, así que de ocho borrados siete no tenían texto que enseñar y el aviso
salía casi vacío aunque los listara todos.

Nueva tabla `mensajes_recientes` con los últimos 10 por persona y chat (texto
recortado a 500 caracteres), purgada a los 7 días en el job nocturno. El recorte
por usuario se hace **al escribir**, no en la purga, para que la tabla no crezca
entre limpiezas con quien escribe mucho.

El aviso de borrado la consulta primero y cae a `seen_users` como respaldo, así
que quien actualice no pierde el contenido de lo que ya tenía guardado.

## 2026-08 · Un lote de borrados es UN aviso, y con todos dentro

Reportado por el admin: «cuando un admin borra varios mensajes de golpe, solo
llega el aviso de que se ha borrado uno de ellos… confunde». Dos causas sumadas:

1. La notificación se lanzaba **una vez por cada `msg_id`** del evento.
2. El contenido sale de `seen_users`, que guarda **solo el último mensaje de cada
   persona**. De ocho borrados, siete no tenían texto y se descartaban con un
   `return` silencioso.

Ahora sale un solo aviso con los que tienen texto y, debajo, los ids de los que
no, para que no falte ninguno. Se sigue callando cuando NINGUNO tiene contenido
(una lista de ids pelados no informa de nada), y se respetan igual los filtros de
siempre: lo que borra el propio bot moderando, los bots de automatización
conocidos y el ajuste de autoborrados.

De paso, el registro de administración se recorre **una sola vez por lote** en
vez de una por mensaje: los borrados de una tacada son una misma acción, así que
el actor es el mismo para todos.

## 2026-08 · Las horas de Telethon salían dos horas atrasadas

El bot mezcla dos orígenes de fechas y cada uno viene en una zona distinta: la
base y los logs guardan `time.time()` (zona del proceso, Madrid), y **Telethon
devuelve UTC**. Al formatearlos a pelo, `/quienfue` mostraba las horas del
registro de administración **dos horas antes** que `/recent`, sin que nadie lo
notara porque las dos parecen plausibles.

Costó tiempo real investigando la queja de un usuario: los logs decían 11:16 y el
registro de Telegram 09:16, y parecían eventos distintos cuando eran el mismo.

Nuevo módulo `fechas.py`: **toda fecha que ve una persona** pasa por
`cuando()` o `dia()`. Aceptan epoch, `datetime` con o sin zona y `date`, y
devuelven `?` ante cualquier basura, porque esto se usa dentro de avisos y una
fecha rara no puede tumbar el mensaje. Aplicado en `/quienfue`, `/warns`,
`/recent`, `/scanuser` y las señales de perfil.

Meta-test que barre `src/` buscando `.strftime(` a mano. Las dos excepciones
—`maintenance` usa UTC para un nombre de fichero, `topweekly` ya fija Madrid—
llevan el porqué al lado, y otro test comprueba que ese porqué sigue escrito.

## 2026-08 · Salir y volver a entrar no borra el nivel ganado

Un miembro **desde julio de 2022**, con 14 mensajes y trust 74, intentó borrar un
foro de Domótica, resultó que los foros van integrados en el grupo y se salió
entero sin querer. Al volver a unirse se encontró la verificación otra vez:
*«el bot me está pidiendo que verifique todo el tiempo o me banea y ya no sé
dónde ni cómo hacerlo»*.

El bot no le baneó nunca —verificó en 2 min 40 s— pero la queja era justa. La
causa: `on_join` miraba el perfil de **Telegram** (foto, antigüedad de la cuenta)
y **nunca el historial en el grupo**. Y la marca de «este ya se verificó» no
existía en ninguna parte, porque `pending_verifications` se vacía al verificar.

- Nueva columna `seen_users.verified_ts`, puesta al superar la verificación.
- `_ya_es_de_casa()` salta el botón si esa marca existe **o** si hay ≥3 mensajes
  previos en el chat, que cubre a quien se verificó antes de que la marca
  existiera y a quien ya estaba cuando llegó el bot.
- El historial (`first_seen_ts`, `msg_count`) ya sobrevivía al reingreso;
  `record_join` lo conserva con COALESCE. Hay test que lo fija.

**Lo que no se relaja:** solo se salta el botón. Los detectores de perfil
(`obvious_spam_profile`, canal personal, bio, fotos en ráfaga) y los de mensaje
se aplican enteros a quien reentra, y un baneado en federación se resuelve antes
de llegar a la verificación. El botón, además, no protege de bots: en esta misma
instalación se pulsa en 3 segundos.

## 2026-08 · El aviso de «otro bot admin» no había avisado nunca

Salió de una pregunta del admin: por qué `@noarab_bot` baneaba en Windows 10 sin
que él hubiera recibido jamás un aviso de solape.

La causa: **`getChatAdministrators` devuelve la lista de admins excluyendo a los
demás bots**, que es justo lo único que este aviso busca. La función existía,
corría cada noche, recorría los cuatro grupos y no encontraba nada. Cero avisos,
cero logs, cero pistas: el mismo patrón que el detector con `tuple + list`.

Medido en los cuatro grupos reales:

```
sin return_bots → 0 bots
con return_bots → 7  (AlexaESPAli_bot, AlexaDomoChollosBot, noarab_bot, xxdamage2bot…)
```

El parámetro `return_bots` llegó con **Bot API 10.0**, así que hasta esa versión
esto era inviable; ahora es una palabra. El soporte se comprueba por **firma**
(`inspect.signature`) y no con un `except TypeError` alrededor de la llamada, que
se tragaría también un error de tipos de verdad y volvería a dejar esto mudo.

De paso, el censo de lo que hacen esos bots (últimos 500 eventos por grupo):
CazaSpamBot 143 bans y 33 borrados; `@noarab_bot` 1 ban y 1 borrado; el resto,
ninguna acción de moderación.

## 2026-08 · Cazar el cambio de nombre en el momento, no en el siguiente barrido

Pregunta del admin: si un cambio de nombre dejara algún registro, se podría
revisar al vuelo en vez de esperar al barrido. La respuesta tiene dos mitades:

- **Por Bot API, no.** Sus `chat_member` son cambios de ESTADO (entrar, salir,
  ban, promote); un cambio de perfil no genera ningún update. Por eso hasta ahora
  la única vía era preguntar cada 15 minutos.
- **Por MTProto, existe `updateUserName`**, con `user_id`, `first_name`,
  `last_name` y `usernames`: justo lo que hace falta. La documentación oficial
  **no dice para qué usuarios se entrega**, así que esto es defensa y experimento
  a la vez. Si Telegram lo manda para miembros de un supergrupo, el disfraz se
  caza en segundos; si no, el handler no se dispara jamás y el barrido sigue
  siendo la defensa. No se pierde nada por tenerlo, y el log lo dirá.

El update **no decide nada**: invalida las cachés de esa persona y lanza la
revisión normal (`revisar_ahora` → `_revisar_perfil`), para que no haya dos varas
de medir. Guardas: solo para gente bajo vigilancia y que aún no ha escrito, un
freno de 2 min por persona (si juegan a cambiarse el nombre en bucle, no vamos a
leerles el perfil por Telethon en cada cambio), y todo dentro de un `except` que
no puede tumbar el listener.

## 2026-08 · La red midió nuestra ventana y esperó a que venciera

Tercer asalto de la red 财天下/恒泰, y esta vez el hueco no era un detector: era
el **calendario**. El 7688429577 entró en Windows 10 el 14-ago a las 08:26 con el
perfil limpio (la traza del join lo prueba: `señales=sí canal=-`; con nombre Han
el join banea o silencia, y no pasó ninguna de las dos). Dejó pasar entera la
ventana de vigilancia de 24 h, se puso el nombre `六o0壹天` y el canal
`财天下飞机进群结演员结算频道` ya fuera de vigilancia, y escribió a las
**29,6 h** de entrar. Lo cazó el chequeo del primer mensaje con 440 puntos: la
última línea de defensa, porque todas las anteriores habían prescrito.

La secuencia de los tres casos lo dice todo: escribieron a las **5,7 h → 15 h →
29,6 h** de entrar. Se están adaptando a lo que medimos.

- **Ventana de vigilancia: 24 h → 7 días.** Contra un adversario que espera,
  cualquier plazo corto es un plazo que se puede esperar; una semana obliga a
  mantener la cuenta dormida tanto tiempo que deja de salirles a cuenta.
- El coste no se paga con más llamadas sino con **dos cadencias**: el primer día
  todo a ritmo caliente (nombre cada vuelta, perfil cada 1 h, listas cada 1 h);
  del segundo al séptimo, el perfil por Telethon y las listas pasan a cada 6 h.
- **El nombre no tiene ritmo frío**: es Bot API, gratis, y se mira en cada
  vuelta los 7 días (medido: 142 callados en la ventana ≈ 0,16 llamadas/s).
  Quien se pone el nombre chino el día 5 cae en ≤15 minutos igual que el día 1.
- Población medida al calibrar: 142 callados en 7 días, 27 de ellos del primer
  día. Presupuesto Telethon: ~46 lecturas/h necesarias contra 48 disponibles.
  Hay test con esta cuenta para que nadie mueva una constante sin rehacerla.

## 2026-08 · Los admins del grupo ya pueden warnear

Consecuencia del reporte anterior. El `CLAUDE.md` preveía este momento desde el
principio («hardcoded check, no role-based hasta que haya >1 admin»), y ya hay
varios admins por grupo.

La línea se traza entre **aplicar** el castigo y **decidirlo**:

- `/warn`, `/warns`, `/rmwarn`, `/resetwarns` → los admins **de ese grupo**. Es
  moderación del día a día y no puede depender de que el dueño esté delante.
- `/warnlimit`, `/warnaction` y todo lo demás → solo el dueño. Cambian el
  castigo, no lo aplican.

Se comprueba en el chat **donde se escribe**: ser admin de Windows 10 no da
derecho a warnear en Domótica.

Dos ajustes nuevos en **`/config` ▸ Warns ▸**, los dos por chat y respetando
`/sync`:

- **Quién puede warnear**: admins del grupo (defecto) o solo el dueño, que deja
  el comportamiento anterior.
- **Alcance del ban** al llegar al límite: todos los grupos (defecto, que es lo
  que el bot ha hecho siempre) o solo ese grupo. Existe porque un warn puede
  acabar en un ban federado a los cuatro, y eso es mucho poder si no todos los
  admins son de la misma confianza.

Guardas: un ajuste **ilegible** cae al lado restrictivo (no abre la mano), salvo
el de federación, que cae al comportamiento de siempre; y en **privado** no se
abre nada, porque un ajuste por chat no significa nada en un DM.

## 2026-08 · Un comando sin permiso parecía una avería

Reportado por un admin de grupo: «he usado `/warn`, el mensaje se borra pero no
pone el warn». No había ningún bug. Eran dos comportamientos correctos por
separado que juntos engañan:

1. la limpieza de comandos borra en los grupos **cualquier** mensaje que invoque
   un comando del bot, sin mirar quién lo escribe;
2. `/warn` lleva `@bot_admin_only`, cuyo docstring decía «Otros se ignoran
   silenciosamente».

Desde fuera: escribes `/warn`, tu mensaje desaparece —como si el bot lo hubiera
procesado— y no pasa nada. Peor que no hacer nada, porque el admin se queda
creyendo que el warn está puesto.

Ahora, a quien es **admin de algún grupo** se le contesta que ese comando es solo
del administrador del bot y que **no se ha aplicado nada**. El aviso se borra solo
a los 45 s y no se repite en media hora. A un usuario normal se le sigue
ignorando en silencio: contestarle sería enseñarle qué comandos existen.

**Lo que NO cambia**: quién puede warnear. Con la federación, un warn que alcanza
el límite puede acabar en un ban en los cuatro grupos, así que ampliar eso es una
decisión del dueño del bot, no un efecto secundario de arreglar un mensaje
confuso.

## 2026-08 · Un detector roto dejaba el mensaje sin moderar

Publicidad de servicios de hackeo entró en Windows 11 y **el bot no hizo nada**:
lo borró y baneó un admin a mano doce minutos después. En el log, a la hora exacta
del mensaje:

```
File "/app/src/detectors/premium_new_link.py", line 20, in _has_link
  for ent in (msg.entities or []) + (msg.caption_entities or []):
TypeError: can only concatenate tuple (not "list") to tuple
```

En python-telegram-bot 22 las entidades son **tuplas**; un `caption_entities`
vacío hace que `or []` devuelva una **lista**, y `tuple + list` no existe. El
error subió hasta el handler global y **abortó `on_message` entero**, así que el
mensaje no pasó por ninguno de los otros veinte detectores. Comprobado después:
ese texto puntúa **120 en `commercial_ad`**, o sea que el bot lo habría baneado
solo. No hacía falta vocabulario nuevo; hacía falta que el pipeline no se cayera.

Lo peor no fue el TypeError sino cuánto llevaba ahí: el detector vivía dentro de
un `try/except` que lo tragaba con `log.debug`, así que llevaba **meses muerto en
silencio** desde la actualización de la librería, y solo se destapó al sacarlo de
ese `try` en una refactorización.

- Arreglados los **dos** sitios con ese patrón (`premium_new_link`,
  `dormant_bot_mention`) y **meta-test** que barre todo `src/`.
- **Los 16 detectores del pipeline van aislados**: uno que reviente no puede
  llevarse por delante a los otros quince, y el mensaje se sigue evaluando.
- Pero su fallo se registra con **WARNING y traza**, nunca en `debug`. Tragárselo
  en silencio es exactamente lo que dejó el detector roto tanto tiempo.

## 2026-08 · El canal aparece cuando al spammer le conviene

`RELECTURA_PERFIL_S` estaba en 6 horas, con este razonamiento escrito: «un canal
personal no aparece y desaparece, con mirarlo un par de veces en la ventana
basta». Es falso.

Caso medido (Windows 10): «Simongirl40», nombre latino y foto de perfil normal,
entró a las 09:49 y escribió a las 15:32 con el canal
`财天下飞机进群结演员结算频道` en el perfil, que puntúa **160 de los 100**
necesarios. Como su nombre es latino, verle el canal dependía del presupuesto de
lecturas, y con relectura de 6 h cayó justo en la ventana muerta: se le cazó al
escribir (por el detector nuevo del primer mensaje), no antes. En cualquier
momento de esas casi seis horas se le habría echado.

- **Relectura del perfil: 6 h → 1 h**, y presupuesto de 8 → 12 por vuelta. Con
  las 16-23 personas que hay de media en la ventana salen 4-6 lecturas por
  vuelta, que entran holgadas. Hay test que comprueba que la capacidad por ciclo
  cubre la ventana real.
- **El join deja constancia de lo que pudo ver** (`señales=sí|NO canal=...`).
  Sin esa traza no había forma de saber, después, si alguien pasó porque su
  perfil estaba limpio o porque Telethon no llegó a leerlo, y el join es
  justamente el peor momento para resolver una entidad recién creada.

## 2026-08 · El canal se mira antes de molestar al admin

Salió al comprobar si un perfil como el de «李大哥» se banearía ya sin llegar a
escribir. Sí, salvo en un caso: un nombre en Han que se libra por el salvoconducto
de «cuenta antigua con foto» acababa **mudo esperando decisión humana** aunque su
canal ya cantara, porque `han_requiere_decision` cortaba el flujo antes de llegar
al canal. El admin decidía a mano algo que el bot ya sabía, y aquí un aviso que se
acaba ignorando es peor que no tenerlo.

Orden nuevo en el join: perfil obvio → **canal** → decisión humana → bio → fotos.
Al privado del admin ya solo llega lo que de verdad es dudoso.

## 2026-08 · El nombre es gratis; las listas externas no

Los dos frenos del repaso de recién llegados eran el mismo (una hora), y no
tienen por qué serlo:

- **`get_chat_member` es Bot API**: gratis, sin límite práctico y sin tocar la
  cuenta secundaria de Telethon. Y el nombre es justo lo que cambia, porque el
  truco consiste en entrar con uno que pasa los filtros y ponerse el de verdad
  poco antes de hablar.
- **CAS y lols.bot son APIs de terceros**, y ahí sí conviene espaciar.

Ponerle a lo gratis el freno de lo caro era regalarle al spammer esa hora a
cambio de nada. Ahora el nombre se mira **en cada vuelta** (cada 15 min, tope de
100 por vuelta para que una avalancha no se convierta en mil llamadas seguidas) y
las listas externas mantienen su espera. El presupuesto de lecturas de perfil por
Telethon, que es lo caro de verdad, no cambia.

## 2026-08 · El perfil también se mira al escribir

Faltaba el tercer momento. El perfil se revisaba al entrar y en el repaso de
recién llegados, pero **al hablar se juzgaba solo el texto**, así que quien entra
con el perfil limpio y lo cambia justo antes de escribir cabía entero por ahí:
entre la última pasada del repaso y el mensaje van minutos, y contra eso ninguna
cadencia de repaso sirve.

Caso medido (Domótica): «李大哥», nombre 100 % Han y con el canal
`财天下飞机进群结演员结算频道` en el perfil. Entró a las 00:39 pasando los filtros,
se verificó **en 4 segundos** y escribió 15 horas después. Lo cazó
`non_allowed_script`, o sea **por el idioma del texto**: con un «hola buenas»
habría pasado limpio, igual que habría pasado «Vickycat46», de la misma red pero
con nombre latino.

- En el primer mensaje se aplican los **mismos** criterios del join, sin umbrales
  propios: si con ese perfil no habría entrado, tampoco habla.
- **Guarda de usuario pre-bot**: solo si el bot presenció el join. Con `join_ts` a
  NULL el usuario ya estaba antes que el bot y esto no es su primer mensaje.
- **Un solo `fetch` por mensaje**: había hasta tres consumidores del perfil en el
  mismo mensaje, cada uno con su llamada y su tope de 12 s, en una ruta donde PTB
  procesa los updates de uno en uno.

Medido antes de tocar nada y **descartado**: usar el tiempo que tardan en pulsar
el botón de verificación. Suena a señal perfecta (los tres spammers del mes
pulsaron en 3, 4 y 5 segundos), pero sobre las 18 verificaciones registradas los
baneados tardaron 3,5-5,1 s y el resto 2,6-4,1 s: **no separa**. Cortar por ahí
habría echado a gente por ser rápida con el móvil.

## 2026-08 · El canal del perfil, leído por dentro

`personal_channel_spam` juzgaba el canal enlazado en el perfil **por su título**, y
esa red lo renombra en cuanto se le caza. Caso que lo destapó (Windows 11):
«Vickycat46», nombre latino y **foto de perfil normal**, con el canal
`恒泰招聘车队高速结算`. Sumaba **85 de los 100 puntos** necesarios y se libraba justo
por tener foto, que le quitaba los 25 de «perfil sin nada que mirar». Su primer post
era una confesión entera de blanqueo, con `洗米` («lavar arroz») donde la lista
esperaba `洗钱` («lavar dinero»): jerga hecha para esquivar filtros de palabras.

- **`channel_reader.py`** lee la descripción y los últimos posts del canal, y ese
  texto pasa por las mismas listas (75 puntos, que siguen sin decidir solos). Misma
  decisión que ya se tomó en `story_reader` y `link_reader`: cuando la evidencia
  existe y se puede leer, se lee. Solo se paga la llamada cuando el título **no** ha
  bastado para decidir; de 131 recién llegados en 14 días, apenas 6 tenían canal.
  No se une a ningún canal ni cuenta como visualización, así que la cuenta
  secundaria no aparece en ninguna parte.
- **Vocabulario al día** con los compuestos que usa la red ahora (`招聘车队`,
  `车队高[效速]结算`, `担保公群`, ingresos diarios con la cifra pegada). Un test cazó
  un falso positivo del primer intento: el patrón de ingresos casaba con
  `8月9日 10-12点 直播`, que es una fecha con su horario.
- **`recien_llegados` mira también ese escaparate**, porque el canal se puede
  enlazar DESPUÉS de entrar y no se ve desde la Bot API. Como ahí el nombre puede
  estar limpio, se leen algunos perfiles «por si acaso», con presupuesto por vuelta
  y una relectura cada 6 h para no quemar la cuenta secundaria.

Comprobado sobre los perfiles reales: de 131 recién llegados que aún no habían
escrito, **7 tenían un canal de esa red y los 7 caen**; los **124 sin canal quedan
intactos**.

## 2026-08 · Lo que faltaba del repaso a otros bots

Cuatro piezas que salieron de comparar con `tg-spam` y del propio roadmap, más un
bloque de mantenimiento.

### Antiraid — mirar el grupo, no a cada uno por separado

Todo lo demás razona persona a persona, y contra una raid eso no vale: el ataque
no está en ninguna cuenta, está en el conjunto. **No se cierra el grupo ni se
silencia a nadie por entrar** (eso convierte un ataque en una caída del grupo, que
es lo que busca quien lo lanza): el chat entra en alerta unos minutos y los
umbrales bajan un peldaño **solo para quien llegó con la avalancha**. El umbral se
calibró sobre las **881 entradas reales** registradas: el máximo histórico en 60 s
es **2**, así que con 6 hay un margen de tres veces.

### El mismo mensaje en varios grupos a la vez

Aprovecha la **federación**, que casi ningún bot tiene: quien modera un grupo no
puede ver esto. **No mira el contenido**, así que caza campañas cuyo vocabulario
las listas todavía no conocen. Tres chats como mínimo (con dos se equivocaba: quien
tiene un problema pregunta en el de Windows 10 y en el de Windows 11), ventana de
15 min, textos cortos fuera, y comparación sobre el texto normalizado.

### Modo suave por grupo

Silenciar para siempre en vez de expulsar: un falso positivo con mute se deshace
sin que la persona se entere. Apagado por defecto, por chat desde `/config`. **Las
reglas duras no se ablandan**: a un spammer confirmado por CAS o lols, dejarlo
dentro mudo es dejarlo dentro.

### Veto por LLM — solo puede TUMBAR acciones

La idea de `tg-spam` que sí merecía la pena, y solo en su modo veto. El modelo **no
acusa**: se le pregunta por lo que las reglas ya marcaron, y si dice que aquello no
es spam, se anula el castigo. Encaja con la primera regla del proyecto porque solo
puede **reducir** acciones: en el peor caso deja pasar un spam (el error barato) y
jamás castiga a alguien legítimo (el caro).

Apagado por defecto y con cinturones por todas partes: sin `ANTHROPIC_API_KEY` no
se activa aunque esté a true; solo se pregunta en la zona gris (70-160 puntos) y
nunca por las reglas duras; tope de 8 s porque los updates se procesan de uno en
uno; y **cualquier** problema — timeout, error de red, respuesta ambigua, paquete
ausente — mantiene lo que decidieron las reglas. El silencio no perdona a nadie.
Cada veto queda anotado en `moderation_log` y avisa al admin.

### Mantenimiento

- **Los contadores de los docs ya no se pudren**: un test compara lo que presumen
  README/ARCHITECTURE/ROADMAP con la realidad. Nada más escribirlo encontró dos
  desfases (el README decía 1018 con 1146 tests; ARCHITECTURE, «los 15 detectores»
  con 24).
- **Aviso cuando le recortan permisos sin echarlo**, que era el fallo más
  silencioso: el bot se quedaba dentro, aparecía en `/chats`, detectaba el spam y
  no podía tocarlo.
- **Se guarda el primer mensaje de cada usuario**: `last_msg_text` se pisa, y de
  una cuenta cuyo último texto era «0.1» no había forma de saber qué escribió al
  entrar.
- Fuera dos duplicados que iban a divergir (la tabla de tiempos de verificación,
  el pintado del top semanal).
- **`external_mention` deja de estar atado al español**: puntuaba 130 en vez de 60
  cuando el texto «no parece español», con la heurística clavada en el código.

## 2026-08 · Quitarle el disfraz al texto

De repasar qué hacen mejor otros bots conocidos. `tg-spam` (umputun, el más
completo de los abiertos) tiene dos comprobaciones que aquí no existían: palabras
que **mezclan alfabetos** y **espaciado anómalo**. Al probarlo contra este bot, el
agujero era peor de lo que parecía:

    «Gana 500 euros al dia trabajando desde casa»   commercial_ad = 75
    «Gana 500 eurоs al dia trabajando desde casa»   commercial_ad =  0

La única diferencia es la `о` de «euros», que es **cirílica**. Una letra, y el
mensaje se volvía invisible entero: tampoco saltaba `unicode_script`, porque mide
la PROPORCIÓN de caracteres ajenos y una entre cuarenta y siete no llega al umbral.
Con el espaciado (`G a n a  5 0 0  e u r o s`) pasaba lo mismo.

- **`desofuscar.py`** lo resuelve al revés que `tg-spam`, y sale más barato: en vez
  de una regla nueva que puntúe el disfraz, se **deshace el disfraz** y deciden las
  reglas de siempre con sus umbrales de siempre. Si el texto desenmascarado no dice
  nada punible, no pasa nada: **quitar el disfraz no puede inventar un falso
  positivo que no existiera ya**.
- **Solo se tocan las palabras MEZCLADAS.** Una palabra entera en cirílico, griego
  o árabe es una palabra de ese idioma y se deja intacta; «traducirla» a letras
  latinas convertiría la conversación de un grupo ruso en galimatías que podría
  casar con cualquier patrón por casualidad. Lo que delata el disfraz es la mezcla
  DENTRO de una palabra, que nadie escribe queriendo.
- La sustitución **conserva la longitud** (una letra por una letra): los
  desplazamientos de las entidades de Telegram se cuentan sobre el texto y
  cambiarla rompería enlaces y menciones. El desespaciado sí acorta, y por eso su
  texto solo lo ven los detectores que no miran entidades.
- Los dos disfraces combinados también caen: con las letras separadas no hay mezcla
  que ver, así que se vuelve a pasar el esqueleto **después** de juntarlas.
- `/scan` avisa de que el texto venía camuflado, para que el motivo no parezca un
  error del bot.
- **Medido contra el tráfico real: 11.560 mensajes, 0 tocados, 0 falsos positivos
  nuevos.** Ω y µ (grupo de domótica), «H O L A» de énfasis y los mensajes en ruso,
  griego, árabe y chino salen intactos.

## 2026-08 · La ventana ciega entre entrar y escribir

El bot miraba a cada usuario **dos veces**: al entrar y al escribir su primer
mensaje. Entre las dos pueden pasar horas, y en ese hueco no volvía a mirar nunca.

- **lols.bot ficha tarde**, porque se alimenta de denuncias: un spammer recién
  creado está limpio cuando entra. Medido en el grupo de domótica: **1 h 35 min**,
  **12 h 14 min** y **27 h** entre la entrada (limpio) y el primer mensaje (ya
  fichado). No es que el bot esperase a que escribieran: preguntó al entrar y le
  dijeron que no había nada.
- **El nombre se cambia después de verificarse.** Una cuenta pulsó el botón de
  verificación **en 3 segundos** y doce horas más tarde escribía como `唔活诗我`.
  Con ese nombre no habría entrado (`_is_obvious_spam_profile` lo banea al join):
  se lo puso ya dentro, y el perfil no se volvía a mirar.
- **`recien_llegados.py`**: cada 15 min repasa a quien entró hace menos de 24 h y
  **aún no ha escrito**, y le aplica **los mismos criterios del join**, listas
  externas y perfil incluidos. Ningún umbral nuevo: si la lista ya lo tiene o el
  nombre ya no es el de antes, se actúa igual que si acabara de entrar. La
  protección al veterano (trust ≥ 90 → revisión humana, nunca autoban) también.
- Topes: ventana de 24 h, una consulta por persona y hora como mucho, 25 personas
  por vuelta. Un fallo con una persona no interrumpe el repaso de las demás.
- **Dry-run antes de activarlo: 20 candidatos, 3 ya fichados** esperando dentro de
  los grupos sin haber escrito todavía.

## 2026-08 · «Escríbeme a este otro sitio»

Segundo de los dos spams que había que borrar a mano, y por un motivo **distinto**
al del enlace: a este no lo tapó ninguna regla, es que **no había regla**.

- **Lo que pasó** (07/08, Windows 10): cuenta nueva, catorce minutos después de
  entrar, primer y único mensaje: *«Este es mi número de Zangi; puedes escribirme
  ahí ahora mismo 👉👉 …  Cariño, este es mi nuevo número de Zangi: … Escríbeme
  ahora 💞❤️❤️»*. Ni enlace, ni @mención, ni alfabeto raro, y en español correcto:
  **ningún detector tenía nada que mirar**. Hora y cuarto en el grupo hasta que un
  admin lo borró y baneó a mano.
- Detector **`offplatform_contact`**. Es la entrada del timo romántico y de la
  estafa de inversión: sacar a la víctima de Telegram, donde nadie modera, antes de
  pedirle nada.
- Diseñado con el molde de `investment_scam`, porque el riesgo es el mismo: **la
  señal fuerte no es el tema, es la discordancia**. Dar un teléfono no es spam y
  decir «escríbeme por privado» tampoco; lo raro es un número **de otra app** más
  una llamada a seguir la conversación **allí**. El adverbio de destino («ahí»,
  «there») es justo lo que separa el spam del mensaje legítimo que más se le parece.
- **Ninguna señal decide sola**: sin ancla no se mira nada, y con ancla hace falta
  al menos un apoyo (redirección, gancho afectivo o «número nuevo»). El primer
  mensaje solo refuerza. Así «mi whatsapp es 600123456» NO cae.
- Cuatro listas editables (`offplatform_apps` · `_cta` · `_hook` · `_newnumber`).
- **Medido contra el tráfico real de los tres grupos: 11.560 mensajes, 0 falsos
  positivos.**

## 2026-08 · A dónde lleva el enlace

Un enlace `t.me` a otro chat era una señal **a ciegas**: el bot sabía que existía,
no adónde iba. Con esa duda solo se puede ser blando, y por ahí se coló un caso
real que estuvo dos semanas a la vista de todos.

- **Lo que pasó** (24/07, grupo de domótica): una cuenta con dos años y 34 mensajes
  publica un enlace a un canal de packs. El bot **sí lo detectó**
  (`external_mention_or_link`, 50 puntos), pero al ser su autor un veterano aplicó
  el **aviso suave**: recordatorio de normas que se autoborra a los 5 minutos y el
  enlace intacto en el grupo. Una hora más tarde otro miembro escribía «este se le
  ha escapado al bot». Ni ban fallido ni detector ciego: una decisión deliberada
  que no contemplaba la **cuenta robada**.
- **`link_reader.py`** va a ver el destino antes de juzgarlo: título y descripción
  públicas del chat enlazado. Incluye los **enlaces privados** (`t.me/+HASH`), que
  se leen con `messages.checkChatInvite` **sin entrar** al chat. Mismo principio
  que `story_reader`: se juzga la evidencia, no el indicio.
- Detector **`link_target`**: si ese destino se anuncia solo con vocabulario de
  spam, el enlace deja de ser borderline. Lista editable
  `config/blacklist/link_target_keywords.txt`, que **suma** la de `personal_channel`
  (mismo criterio, una sola lista que mantener). Verificado contra Telegram real:
  el canal del caso puntúa 100 y los canales legítimos de control, cero.
- Es **regla dura**, así que el trust ya no puede taparla. Era justo el agujero:
  una cuenta veterana robada seguía spameando con toda la protección del historial.
- **El aviso suave deja de ser un silencio.** Ahora se avisa al admin por privado
  con los mismos botones que el atajo por trust alto (nada / avisar / banear).
  Antes, el bot veía spam, decidía no tocarlo y no se enteraba nadie.
- Topes pensados para que no congele el bot (los updates se procesan de uno en
  uno): 5 s por llamada, 6 s en total, 2 enlaces por mensaje y caché de 6 h que
  guarda también los resultados negativos.

## 2026-08 · Historias, avisos que llegan y bienvenidas que se van

Dos días largos a raíz de un spam que se coló: publicidad de cripto compartida
como **historia** (story). El bot no estaba roto, estaba ciego.

### Historias (stories)

- Telegram entrega a los bots una historia con **solo `chat` e `id`**: ni texto, ni
  imagen, ni entidades, **ni marca de reenvío**, así que `forward_first_msg` tampoco
  saltaba. Para el bot era un mensaje vacío.
- Detector nuevo **`story_share`**, que **no necesita Telethon**: cubre compartir la
  historia de otro canal nada más entrar, o venir de un canal con nombre de spam
  siendo alguien que apenas participa.
- **`story_reader.py`** recupera el texto real por MTProto (`stories.getStoriesByID`)
  y lo pasa por los detectores de siempre, con los mismos umbrales. Comprobado en la
  documentación oficial antes de usarlo: **leer una historia no cuenta como
  visualización**, así que la cuenta secundaria no aparece en la lista de espectadores.
- Las **entidades hay que traducirlas** de MTProto a la Bot API: los detectores de
  enlaces no miran el texto plano, así que sin traducir se leía la publicidad pero se
  perdía el enlace, que es la prueba.
- Lista editable `config/blacklist/story_source.txt`, de **parejas** y nunca palabras
  sueltas. Lección cara: «insider» a secas casaba con «Windows Insider Program» y
  «pump» con «Heat Pump UK», o sea ban federado a usuarios legítimos en los grupos de
  Windows y de domótica.
- **Ninguna señal decide sola**, que es la doctrina que ya seguía `investment_scam`:
  la estructura por sí misma no llega al umbral de acción.

### Avisos que sí llegan

- **Bug real**: un `/ban` en respuesta baneaba y federaba bien, pero el admin solo veía
  desaparecer su comando. El acuse salía únicamente por el notificador externo, que es
  **opcional**, así que sin configurar se perdía en silencio. Ahora hay respaldo por el
  propio bot. Afectaba a 11 puntos de los comandos admin.
- **`/ban` y `/unban` no registraban en `moderation_log`**: no salían en `/recent` ni
  contaban en `/stats`.
- Con **trust alto** el bot ya no se calla: si a un veterano le salta una regla, llega
  aviso **por privado** con botones **Nada / Avisar / Banear**. Silenciable en `/alertas`.
- El botón **Avisar** hace ya lo mismo que `/warn` (publica, borra y respeta el límite).
  Al unificarlo apareció un `NameError` en `/warn`: con la acción por defecto (`ban`),
  llegar al límite reventaba, el contador no se reseteaba y el grupo no veía nada.

### Bienvenidas y `/ban`

- La **bienvenida del baneado se borra**, venga el ban de donde venga: `/ban`, el combo
  de `/spam`, una regla automática o un ban a mano desde la app de Telegram. Antes el id
  del mensaje solo se guardaba con la verificación activa, y el modo limpio (sin
  verificación) es el que viene por defecto.
- **`/ban` con reply borra el mensaje** del spammer, y el **motivo actúa como
  consentimiento**: sin motivo el ban sigue mudo; con motivo se publica y **se queda**
  (`BAN_NOTICE_DELETE_AFTER_S=0`).

### `/scan`

- Ahora **espera el mensaje**: escribe `/scan` y reenvía después, no solo al revés.
- Distingue **«no dispararía ninguna regla»** de **«no he podido leerlo»**, que es lo que
  pasaba con las historias y llevaba a dar por limpio un mensaje que nadie había leído.
- Explica **qué pasaría según quién comparta** el mensaje, y por qué
  `forward_first_msg` no puede saltar en una historia.

### Dependencias y arreglos

- **PTB 21.6 → 22.8** y **Telethon 1.36 → 1.44** (Bot API 7.10 → 10.0).
- Los **desplazamientos de las entidades** se calculaban en caracteres y Telegram los
  manda en unidades UTF-16: cada emoji antes de un enlace desviaba el corte. Estaba mal
  en 5 sitios; en las menciones dejaba un espacio pegado y no se encontraba al usuario.
- Aviso cuando **otro bot admin** del grupo puede solapar funciones.
- El HTML de los avisos al admin **se escapa**: el título de un canal lo elige el
  spammer, y un `<b>` suelto hacía que Telegram rechazara el aviso entero.

## 2026-07 · Bilingüe y configurable desde el móvil

Salto grande: el bot deja de ser una herramienta de un solo grupo en español y
pasa a poder instalarse y administrarse desde fuera.

### Idiomas
- **Todo el texto que ve el usuario vive en `src/locales/<código>.json`**, ninguno en el código.
- **Bilingüe es/en** completo (unas 900 claves por idioma), con **autodescubrimiento**: soltar un `fr.json` basta para que `/idioma fr` funcione, sin tocar código.
- **Fallback por clave** al español, así un idioma traducido al 40 % ya es usable.
- **A prueba de fallos**: un JSON roto se ignora con un log y el bot sigue. Se eligió JSON frente a módulos `.py` porque un `.py` se ejecuta al importarse y una comilla mal puesta por un traductor tumbaba el arranque.
- Nombres de comando traducibles (`/verification`, `/language`, `/alerts`, `/cleanup`, `/commands`); los nombres en español siguen funcionando siempre.
- Guía para traductores en `src/locales/README.md`.

### Panel visual `/config`
- Casi todo ajuste por chat se toca desde botones **y** por comando en paralelo.
- Modo **sincronización** (por defecto ON): cada cambio se aplica a todos los grupos a la vez.
- Subpantallas de Bienvenida (texto, botones del mensaje, autoborrado), Warns, top semanal, tiempos de verificación, Frases al banear (con ejemplo real antes de activar) y avisos informativos.
- **Palabras bloqueadas desde Telegram**: añadir y quitar términos sin acceso al servidor. Lo que se escribe se trata como literal (imposible colar un regex), y antes de guardar el bot enseña con cuántos mensajes reales del grupo coincidiría, para no bloquear conversación normal.

### Detección
- Nuevo detector **`personal_channel_spam`**: mira el canal enlazado en el perfil, un campo separado de la bio. Un perfil con la bio vacía puede tener ahí un canal entero de spam. No salta por tener canal (es legítimo): la señal es la discordancia, nombre en alfabeto latino con canal en otro alfabeto. Descubierto por un caso real de una red de blanqueo.
- **Listas negras por idioma** (`config/blacklist/<lang>/`, variable `BLACKLIST_LANGS`) que se acumulan, y `config/blacklist/custom/` para lo que añade el admin.
- Español de América: monedas locales, «por día» y voseo (`escribime`, `ganá`). El importe se reconoce con el símbolo delante (`$500`) o detrás (`500€`).

### Aprendizaje más prudente
- Salvaguardas para que el bot no aprenda a castigar el vocabulario normal de su grupo: ningún token decide solo (tope al log-odds), el que aparece en spam y en ham pesa la mitad, y el visto una sola vez pesa un tercio.
- Los tokens excluidos por defecto pasan a ser palabras funcionales del idioma (útiles a cualquiera); el vocabulario temático lo pone cada admin.

### Quips
- Configurables por chat (`quips_enabled`), heredando de `PUBLIC_QUIP_ENABLED` del `.env` mientras nadie lo toque. Adaptados al inglés, no traducidos literalmente.

## 2026-05 / 2026-06 · Núcleo antispam

La base sobre la que se construyó todo lo anterior.

### Detectores y anti falso positivo
- Batería de detectores de perfil, contenido y comportamiento: `obvious_spam_profile`, `bio_spam`, `photos_batch_upload`, `commercial_ad`, `forward_first_msg`, `inline_buttons_from_user` y más.
- **Trust score 0-100** (msgs + días + antigüedad + warns): ≥70 salta la detección blanda, 40-69 va a revisión o degrada, <40 flujo normal.
- **Revisión con botones**: trust medio + acción severa manda un DM al admin con Legítimo/Spam, y el bot aprende del veredicto.
- **NFKC + confusable_homoglyphs** (UTS#39) para nombres decorativos. Nace de un incidente real: una regla de Cherokee llegó a banear a más de 100 usuarios legítimos, se revirtió y se blindó.

### Aprendizaje activo
- Naive Bayes + similitud coseno sobre las muestras que marca el admin con `/spam` y `/legal`.

### Mensajería
- Quips opacos que no revelan el mecanismo de detección.
- Consolidación de ráfagas: varios bans seguidos se agrupan en un mensaje.
- Bienvenidas temáticas por grupo, en castellano correcto.
- Verificación en tres niveles según lo sospechoso que sea quien entra.

### Robustez y despliegue
- Reconciliación nocturna `banned_users` con Telegram, antiflood graduado por trust, limpieza post-ban solo con Bot API.
- `TELETHON_ENABLED` como interruptor: sin Telethon el bot corre solo con Bot API (se pierden bio, fotos, canal del perfil y reportes oficiales, el resto sigue).
- Secretos fuera del repo: `.env` y `*.session` gitignored, `.env.example` con valores vacíos.
