# Lecciones del CazaSpamBot

El relato íntegro de cada regla del `CLAUDE.md`: el caso real, la medida y el porqué. El `CLAUDE.md` guarda el
invariante y remite aquí con `(Ln)`. Se movieron sin recortar el 26-oct-2026 (dieta del CLAUDE.md para Opus 5.5).
Una lección nueva va al final, con el número siguiente y su línea en el índice.

## Índice

- [L1](#l1) · `.env` y `data/telethon.session` en 600
- [L2](#l2) · «Donde sea admin» no lo comprobaba nadie: `_se_modera`
- [L3](#l3) · Lo que ve un desconocido (`publico.py`)
- [L4](#l4) · «No es miembro» no es una duda (`_no_es_miembro`)
- [L5](#l5) · Salir y volver a entrar no borra el nivel ganado (`_ya_es_de_casa`)
- [L6](#l6) · Verificación, bienvenida y avisos de sospechosos: OFF por defecto, tres niveles
- [L7](#l7) · Nombre, bio o canal en un alfabeto no permitido: ban directo
- [L8](#l8) · Menos fricción: `no_username` no es señal fuerte y basta 1 foto
- [L9](#l9) · El perfil se mira en los tres momentos
- [L10](#l10) · La antigüedad sin participación no da confianza (`_sin_confianza_posible`)
- [L11](#l11) · Contenido opaco (`MessageMediaUnsupported`)
- [L12](#l12) · Banear no borra los mensajes: `_retirar_mensajes`
- [L13](#l13) · Detectores que dependen de Telethon e historias (`story_reader`)
- [L14](#l14) · El canal personal y la discordancia (`personal_channel_spam`)
- [L15](#l15) · El rótulo del canal lo elige el spammer (`channel_reader`)
- [L16](#l16) · Recién llegados: nombre visto, cambio en el momento y ventana de 7 días
- [L17](#l17) · El texto dentro de una imagen (`ocr.py`)
- [L18](#l18) · El catálogo de software pirata en inglés (Adobe)
- [L19](#l19) · El guion del «dinero extra» cerrado por privado (Natalia)
- [L20](#l20) · La variante del «trabajo extra» (María)
- [L21](#l21) · Las señales de forma no castigan solas (Kleo, el perdón y los `jfm_*`)
- [L22](#l22) · Los avisos por privado llevan enlace al mensaje
- [L23](#l23) · La cuenta robada de un veterano la para el destino (xevi)
- [L24](#l24) · Web porno: `adult_link` (Elxufas)
- [L25](#l25) · Referido publicado con un bot inline: `via_bot_referral` (Lil Pani)
- [L26](#l26) · Un @ mal escrito no es una mención externa: `errata_mencion`
- [L27](#l27) · El aviso suave se da por resuelto si el autor lo corrige
- [L28](#l28) · Escribir pronto no castiga a quien ya es legítimo (Saizor)
- [L29](#l29) · El perdón no alcanza al reenvío desde canal, chat o bot
- [L30](#l30) · Listas negras: las tres capas y la vista previa
- [L31](#l31) · El envoltorio de las listas: lookarounds, nunca `\b`
- [L32](#l32) · Anti falso positivo en los patrones (monedas, importes, América)
- [L33](#l33) · `investment_scam`: el molde para detectar sin falsos positivos
- [L34](#l34) · Alfabetos permitidos por chat
- [L35](#l35) · Ajuste `money_guard` por chat
- [L36](#l36) · Aprendizaje: salvaguardas, autoaprendizaje y la palabra nunca vista (Andre)
- [L37](#l37) · Quién puede warnear y el comando sin permiso que no puede ser silencioso
- [L38](#l38) · Qué avisos por privado suenan (`notify_prefs.sin_sonido`)
- [L39](#l39) · Bienvenidas y mensaje de verificación
- [L40](#l40) · Bots de otros admins en el grupo (`return_bots=True`)
- [L41](#l41) · Copia de seguridad de la BD (`VACUUM INTO`)
- [L42](#l42) · Analizar la base, no solo respaldarla
- [L43](#l43) · Horas: una sola zona para todo lo que ve una persona
- [L44](#l44) · Tests que pasan en verde sin comprobar nada
- [L45](#l45) · Cuando llega un aviso del bot pegado sin ninguna orden
- [L46](#l46) · Charlotte: el enlace de la bio sin `https://` y un aviso de ban manual que no dejaba ver el perfil
- [L47](#l47) · Repaso del 28-oct: lo que se escapaba, lo que hacen otros bots y lo que se añadió
- [L48](#l48) · Simulación del 29-oct: `calentamiento` expulsaba a gente normal y una red de reclutamiento no daba nada
- [L49](#l49) · Helen, Gloria y Brook: una red con el mismo enlace privado en la bio y 40 puntos cada una
- [L50](#l50) · Dos veteranos con la bio de spam tras años callados: cuentas robadas y destinos que se aprenden
- [L51](#l51) · Versiones, `update.sh` y la imagen para ARM: que otros la monten y la mantengan al día
- [L52](#l52) · ZERO: los «Posts» del perfil, un escaparate con OCR que el bot no miraba
- [L53](#l53) · Bots invitados: un spam que publica un bot que ni siquiera está en el grupo
- [L54](#l54) · Grupos con temas: un @admin que enlazaba otro tema y llegaba dos veces
- [L55](#l55) · El aviso de ban que no llegaba: la limpieza borraba el mensaje antes de copiarlo
- [L56](#l56) · Adelantarse a los bots de spam, y comprobaciones que se ejecutan solas
- [L57](#l57) · Auditoría del 7-nov: lo que no funcionaba como decía el CLAUDE.md
- [L58](#l58) · Rosario: un enlace privado en la bio que nadie fue a mirar
- [L59](#l59) · La cuenta secundaria: cualquiera podía meterla en un grupo
- [L60](#l60) · Un test que escribió en el repositorio de verdad
- [L61](#l61) · Auditoría de estabilidad: lo que solo se ve mirando producción
- [L62](#l62) · El enlace privado de la bio que lleva a un grupo en un alfabeto prohibido
- [L63](#l63) · La cuenta que entra vacía y se arma minutos antes de escribir
- [L64](#l64) · Un sticker como primer mensaje: la regla de forma que expulsaba sola
- [L65](#l65) · CAS empezó a pedir clave y el bot lo tomó por «limpio»
- [L66](#l66) · El perfil que era un anuncio entero y solo mereció una pregunta
- [L67](#l67) · Un meme de bienvenida: sin @ ni foto no es «cuenta sospechosa»
- [L68](#l68) · El casino de MrBeast: una foto torcida de una pantalla y un timo sin ancla
- [L69](#l69) · La prisa de hace 46 días: `jfm_*` medía siempre el primer mensaje
- [L70](#l70) · «¿Sabemos si la gente está usando el bot?»: contar copias sin recoger nada
- [L71](#l71) · Lo que va fuera de `text` y `caption`: encuestas, listas, lugares y vista previa
- [L72](#l72) · Una lista externa caída frenaba a todo el bot, y una prueba que no probaba nada
- [L73](#l73) · El casino otra vez: expulsión en vez de ban, y una foto que no dio tiempo a leer
- [L74](#l74) · La cuenta robada de un veterano publica el timo en una foto, y la confianza la protegía
- [L75](#l75) · Alguien bloquea al bot por privado y llega «Perdí acceso a un grupo»
- [L76](#l76) · «Le he dado a nada y se queda el mensaje tal cual»: firmar cada decisión y avisar a más admins
- [L77](#l77) · «Error interno: Conflict» por una lectura suelta que se pisó: no era otra copia
- [L78](#l78) · «Cada uno lo configure como quiera»: admins que se apuntan solos y avisos de error que se explican
- [L79](#l79) · La portada de una noticia a los 9 segundos: la prisa no es contenido
- [L80](#l80) · «Dice primer mensaje pero era su segundo»: las reglas de los tres primeros no sabían cuál era
- [L81](#l81) · Bienvenidas con plantilla, de temporada y seguidas: lo que cambia cuando duran horas
- [L82](#l82) · Repaso de los scripts: cada «no he podido» que se contaba como otra cosa
- [L83](#l83) · Tarjetas robadas: un ban correcto por el motivo equivocado
- [L84](#l84) · El anuncio en chino que venía dibujado en un sticker
- [L85](#l85) · CAS redirigía a otra web y el vigía se callaba
- [L86](#l86) · «Ir al mensaje» llevaba a un mensaje borrado, y el sticker no se veía
- [L87](#l87) · Bienvenidas para cada fiesta: las que se mueven, y el calendario chino que se equivoca
- [L88](#l88) · El enlace que ya no está: la prueba va dentro del aviso, y las webs de «nudify»
- [L89](#l89) · Familias de webs de spam: por el nombre, y medidas contra el millón más visitado
- [L90](#l90) · El editor nuevo de Telegram: mensajes sin `text` que nadie leía, y las reacciones del baneado
- [L91](#l91) · Un lector de imágenes mejor, a prueba y sin memoria fija

---

<a id="l1"></a>
## L1 · `.env` y `data/telethon.session` en 600

⚠️ **`.env` y `data/telethon.session` van en 600** (9-oct-2026, rotación de credenciales):
estaban en 644, legibles por cualquier usuario del N100 y de la réplica del N6005, y la
sesión da la cuenta secundaria entera. Nada de `.env.bak*` con secretos al lado. El
historial del repo público se revisó entero por hash: solo hay los ejemplos inventados.

---

<a id="l2"></a>
## L2 · «Donde sea admin» no lo comprobaba nadie: `_se_modera`

⚠️ **«Donde sea admin» no lo comprobaba nadie.** `cfg.is_moderated` devolvía True para
CUALQUIER chat en autodescubrimiento. Caso real (25/26-sep-2026): alguien metió el bot
como miembro normal en dos grupos de pesca ajenos; allí decidía «ban», avisaba al admin
de un «Baneado (sincronizado en todos los grupos)» que no podía ejecutar, el spammer
seguía dentro y cada ~4 h llegaba otro aviso idéntico. Y esos bans **entraban en la
federación**: un grupo ajeno podía banear gente en los propios. Las cuatro puertas
(join, mensaje, reacción, canal) pasan ahora por `_se_modera`: lista explícita si la
hay; si no, **admin con permiso de restringir** (`db.puede_moderar`). Hay test que
impide volver a usar `cfg.is_moderated` a pelo en una puerta.

---

<a id="l3"></a>
## L3 · Lo que ve un desconocido (`publico.py`)

**Lo que ve un desconocido** (`publico.py`, 4-oct-2026): la descripción del perfil
del bot (es/en, puesta al arrancar solo si cambia) y un privado o `/start` de quien
no es admin de ningún grupo reciben que el bot es de código abierto, que en su
grupo NO funcionará y el enlace a GitHub. **Una vez al día por persona**, para que
nadie use el bot de frontón. `REPO_URL=` vacío en `.env` lo apaga entero. A los
admins de los grupos no se les vende nada: siguen viendo el resumen de `/start`.

---

<a id="l4"></a>
## L4 · «No es miembro» no es una duda (`_no_es_miembro`)

⚠️ **«No es miembro» no es una duda.** `_is_admin_of_chat` cae del lado seguro
(«se asume admin, no se actúa») cuando no puede comprobar, y eso incluía `Member not
found`, que es una respuesta, y la contraria. Medido (24-sep a 1-oct-2026): **7
spammers fichados en lols.bot** que ya se habían ido los encontraba el repaso cada
6 h y la guarda los paraba siempre: **113 intentos**, ninguno baneado, libres para
volver. Ahora esa respuesta concreta (`_no_es_miembro`) es «no admin»; cualquier otro
fallo sigue cayendo del lado seguro.

---

<a id="l5"></a>
## L5 · Salir y volver a entrar no borra el nivel ganado (`_ya_es_de_casa`)

**Salir y volver a entrar no borra el nivel ganado.** El gate de verificación miraba el perfil de TELEGRAM (`_is_very_legit_profile`: foto, antigüedad de la cuenta) y nunca el historial EN EL GRUPO, así que a un miembro desde 2022 con 14 mensajes y trust 74 se le trataba como a un desconocido al reentrar. Caso real (2026-08-23): borró un foro sin saber que van integrados, se salió del grupo entero y se encontró la verificación otra vez «sin saber dónde ni cómo hacerlo». Ahora `_ya_es_de_casa()` salta el botón si ya se verificó aquí (`seen_users.verified_ts`, que antes no se guardaba en ninguna parte porque `pending_verifications` se vacía al verificar) **o** si tiene ≥`MIN_MSGS_DE_CASA` mensajes previos, que cubre a quien se verificó antes de existir esa marca. El historial (`first_seen_ts`, `msg_count`) ya sobrevivía al reingreso: `record_join` lo conserva con COALESCE. **Solo se salta el botón**: los detectores de perfil y de mensaje se aplican enteros, y un baneado en federación se resuelve antes de llegar aquí.

---

<a id="l6"></a>
## L6 · Verificación, bienvenida y avisos de sospechosos: OFF por defecto, tres niveles

8. `verification.on_join` — **default LIMPIO Y CALLADO**: verificación, bienvenida y **avisos de sospechosos, los tres OFF**. Los avisos estaban ON y llenaban el privado: saltaban por «sin foto de perfil», que cumple muchísima gente legítima, y un aviso que se acaba ignorando es peor que no tenerlo. Al encenderlos hay **tres niveles** (`chat_settings.review_level`, NULL = el más callado):
   - `alto` (defecto): solo señales que de verdad huelen a spam (nombre o usuario en otro alfabeto, nombre con homoglifos, cuenta nueva sin ninguna foto).
   - `medio`: el comportamiento anterior (una señal fuerte, o dos cualesquiera).
   - `bajo`: cualquier indicio, incluido no tener @usuario.
   Todo por chat vía `/config`.

---

<a id="l7"></a>
## L7 · Nombre, bio o canal en un alfabeto no permitido: ban directo

**Un nombre ENTERO en un alfabeto que el chat no permite es ban directo, sin
excepciones** (decisión explícita del admin, 13-sep-2026). Antes hacían falta DOS
campos y un nombre 100 % árabe sin apellido ni usuario solo llegaba a verificación,
que es lo que pasó con «محمد» el 12-sep. El criterio se evalúa **antes** del
salvoconducto de «cuenta antigua con foto», así que una cuenta de cinco años con
foto cae igual: se le presentó el coste al admin (cualquier persona real con nombre
en árabe, ruso, griego o hebreo queda fuera para siempre) y lo aceptó.

Tres cosas que no se deben romper:
- **Mínimo 3 letras** en el alfabeto no permitido. Sin ese mínimo el criterio
  revive el falso positivo de mayo por la puerta de atrás: `ツ` de apellido, `彡`
  o `♛` son adornos que usa muchísima gente legítima, y son campos de UNA letra
  con ratio 100 %. Los nombres reales cumplen de sobra (محمد=4, الحسن=5,
  Сервер=6). Hay test con los cinco adornos.
- **Los alfabetos son los DEL CHAT** (`chat_settings.allowed_scripts`, resuelto
  por `verification.allowed_scripts_de`), no una lista fija: un grupo ruso o árabe
  que configure el suyo no se autodestruye al actualizar. Ese helper vive en
  `verification` y no en `handlers` porque lo necesitan también `recien_llegados`
  y `scan_cmd`, que no pueden importar handlers sin ciclo.
- ⚠️ **Alcanza también al chino, y eso deja `han_requiere_decision` sin uso
  práctico** para nombres Han de 3+ letras: el ban ocurre antes de preguntar. Ese
  camino de «decide tú» sigue vivo solo para nombres cortos (`中文`, 2 letras).
  No es un descuido, es la consecuencia coherente de «sin excepciones».

**Y lo mismo para la BIO y el título del CANAL PERSONAL** (decisión del admin,
28-sep-2026): escritos en un alfabeto no permitido → ban directo, también antes del
salvoconducto (`_texto_en_otro_alfabeto`, mismas guardas: NFKC, mezcla decorativa,
≥70 % y ≥3 letras). Caso: «Mahmoud Rashed», nombre en latino y bio y canal
(«برامج و العاب», programas y juegos) en árabe; se saltó hasta la verificación (3
fotos, 650 días) y su único mensaje fue un comentario cebo en inglés para llevar
gente al canal. El nombre es justo la parte que se cambia para pasar los filtros.
**Tener canal a secas NO es ban**: es muy común en gente legítima. Una bio que mezcla
idiomas («Люблю Windows») tampoco cae. No se pudo medir el impacto: ni bios ni
canales de los miembros se guardan, y en tres semanas de logs solo entró este caso.

**Medido antes de aplicarlo** sobre las 566 personas con nombre registrado: el
criterio cambia el veredicto de **9**, todas con **0 mensajes**, y **5 ya estaban
baneadas** por otra vía. El único veterano con nombre exótico del censo
(`彡👽彡 - ꧁༒ 𝕄𝕧𝕀𝕚𝕀𝕒𝕏`, 220 mensajes desde 2022) **no se ve afectado**: tras NFKC
queda en 22 % no latino, lejos del 70 %. Los 4 que quedaban dentro se banearon a
mano al aplicar el cambio, con luz verde explícita.

---

<a id="l8"></a>
## L8 · Menos fricción: `no_username` no es señal fuerte y basta 1 foto

**Menos fricción para quien no la merece.** Dos criterios se relajaron con datos del propio grupo (30-ago-2026), a raíz de «mario»: nombre latino, **1 foto de hace 540 días**, sin @usuario, y le salió «verifica en 30 min o serás expulsado».
- **`no_username` NO es señal fuerte**: medido, **29 %** de los miembros de Windows 11 y **14 %** de Domótica no tienen username. Ya existía `_STRONG_SUSP_REASONS` excluyéndola, pero solo se usaba para avisar al admin; ahora también decide el tier. Sin ninguna señal fuerte se pasa al tier NORMAL (3 h + recordatorio), no se salta la verificación.
- **`_is_very_legit_profile` pide 1 foto, no 2**: sobre 20 usuarios asentados, **el 15 % tiene una sola**. Lo que esa condición prueba es la ANTIGÜEDAD, que sale de la foto más vieja: una de hace año y medio la demuestra igual que dos.

---

<a id="l9"></a>
## L9 · El perfil se mira en los tres momentos

**El perfil se mira en los TRES momentos**: al entrar, en el repaso de recién llegados y **en el primer mensaje**. Este último faltaba y se cobró casos: al hablar se juzgaba solo el texto, así que quien entraba con el perfil limpio y lo cambiaba justo antes de escribir pasaba. Caso medido (2026-08-09): «李大哥», nombre 100 % Han y canal `财天下飞机进群结演员结算频道`, entró limpio, se verificó en 4 segundos y escribió 15 h después; lo cazó `non_allowed_script`, o sea por el IDIOMA DEL TEXTO, y con un «hola buenas» habría pasado. En el primer mensaje se aplican los **mismos** criterios del join, sin umbrales propios. Dos guardas: solo si el bot presenció el join (`join_ts IS NOT NULL`, si no podría llevar años en el grupo) y **un solo `user_signals.fetch` por mensaje** (`_senales()`), porque había tres consumidores pidiéndolo por separado con 12 s de tope cada uno.

---

<a id="l10"></a>
## L10 · La antigüedad sin participación no da confianza (`_sin_confianza_posible`)

**La antigüedad sin participación no da confianza.** `user_trust_score` solo suma
los días en el grupo a partir de `MIN_MSGS_PARA_ANTIGUEDAD` (4: tres previos + el que
se juzga). Caso real (26-sep-2026, Windows 11): «Miguel Angel» entró el 24-jun, no
escribió nada en 3 meses y su primer mensaje fue un reenvío de un bot con publicidad
porno y un botón a una web: `forward_first_msg` dio 95 (kick), pero con 0 mensajes
tenía **trust 61, todo por días**, así que se preguntó al admin tres veces y el cuarto
mensaje pasó sin preguntar. Medido sobre las 15 decisiones ablandadas por trust:
**todas las de gente con ≤3 mensajes acabaron en ban**; las de quien participa,
ninguna. Una cuenta durmiente es justo lo que espera su momento, no un veterano.

**Y además, regla explícita** (decisión del admin, 26-sep): si alguien **nunca ha
escrito** (`msg_count ≤ 1`, que incluye el actual) y su primer mensaje es un **reenvío
de un bot** o llega **opaco**, el trust no ablanda nada, ni en la graduación suave ni
en el bloque de trust (`_sin_confianza_posible`). Va aparte de la fórmula a propósito:
la decisión no debe depender de cómo se calibre el trust.

---

<a id="l11"></a>
## L11 · Contenido opaco (`MessageMediaUnsupported`)

Ese contenido llegó **opaco**: MTProto lo da como `MessageMediaUnsupported` (sin texto
ni botón) y los detectores de contenido no vieron nada. Queda traza `mensaje opaco`
con las claves de la Bot API y su `api_kwargs` (donde PTB guarda lo que aún no
entiende): la próxima vez se sabrá si el botón llegaba y se podrá detectar.

---

<a id="l12"></a>
## L12 · Banear no borra los mensajes: `_retirar_mensajes`

**Banear en un supergrupo NO borra los mensajes del baneado.** Caso real
(26-sep-2026): cuatro reenvíos de spam, el admin pulsó «Spam» en uno y los otros tres
siguieron en el grupo, más dos avisos de «un administrador lo revisará» respondiendo a
un «mensaje eliminado». La función que debía limpiar (`aggressive_post_ban_cleanup`)
**no la llamaba nadie** y solo miraba `moderation_log`, donde el cuarto ni aparecía;
se retiró. Ahora `federate_ban`, por donde pasan TODOS los bans, llama al final a
`_retirar_mensajes`: `mensajes_recientes` ∪ `moderation_log` de los últimos 7 días,
solo en los chats donde el ban se aplicó, con `deleteMessages` (100 por llamada),
solo Bot API y sin poder tumbar el ban. Se lleva también los avisos del bot ligados a
esa persona: el «un admin lo revisará» se registra en `gentle_warnings` igual que el
aviso suave, así que además la cascada de borrados (Telethon) lo quita cuando el
mensaje se borra a mano sin pasar por los botones.

---

<a id="l13"></a>
## L13 · Detectores que dependen de Telethon e historias (`story_reader`)

`bio_spam`, `photos_batch`, `obvious_spam_profile` (parcial) y `personal_channel_spam` leen el perfil vía MTProto. **Sin Telethon no se activan** y el bot sigue funcionando con el resto. Documentado en ambos README, porque quien instale sin cuenta secundaria no sabría qué se pierde.

También depende de Telethon la lectura de **historias** (`story_reader.py`). La Bot API entrega una historia compartida con **solo `chat` e `id`**: sin texto, sin imagen, sin entidades y **sin marca de reenvío**, así que `forward_first_msg` tampoco salta. Para el bot es un mensaje vacío y el spam pasa limpio (caso real: publicidad de cripto con enlace de invitación). Se pide el contenido con `stories.getStoriesByID` y se sigue el flujo normal con ese texto: mismos detectores, mismos umbrales, porque la evidencia es el texto real.

Tres cosas que no se deben olvidar al tocarlo:
- **Las entidades hay que traducirlas** de MTProto a la Bot API. Los detectores de enlaces y menciones **no miran el texto plano, solo las entidades**: sin traducir se lee la publicidad pero se pierde el enlace, que es la prueba. Hay test que lo fija.
- **No delata la cuenta**: `getStoriesByID` no cuenta como visualización (eso es `incrementStoryViews`), así que la cuenta secundaria no aparece en la lista de espectadores. Era la condición para hacerlo.
- **Caducan entre 6 y 48 h.** Para moderar en vivo sobra; para analizar a posteriori un mensaje viejo ya no hay nada que leer, y `/scan` lo dice en vez de fingir un veredicto.

---

<a id="l14"></a>
## L14 · El canal personal y la discordancia (`personal_channel_spam`)

**El perfil tiene más de un escaparate.** Durante mucho tiempo solo leíamos `about` (la bio). El **canal personal** (Telegram 2024, `personal_channel_id`, disponible desde Telethon 1.36) es un campo SEPARADO: un perfil con la bio vacía puede tener ahí un canal entero de spam. Caso real que lo destapó: cuenta «Matthew», nombre latino, sin foto ni bio, con un canal chino reclutando mulas de blanqueo. Si aparece otro campo nuevo de perfil, mirarlo antes de fiarse de que el perfil está limpio.

El detector tuvo que ampliarse cuando la misma red volvió con el **nombre también en chino**: sin discordancia se quedaba en 40 de 100 y se colaba. Se sumaron los compuestos de la red (`结账通知`, `飞机加群`, nunca palabras sueltas como `结账`, que es corriente) y una señal de **cadenas generadas a máquina** en bio/usuario (`bhLQZZXwkU2M`): una bio de ruido informativamente es no tener bio. Esa señal mira **rachas de mayúsculas intercaladas**, no vocales, porque medir vocales marcaba a usuarios checos y polacos legítimos (`wchrzszcz`).

`personal_channel_spam` **no salta por tener canal**: eso es legítimo. La señal es la **discordancia** (nombre en alfabeto latino + canal en otro script), que es un disfraz deliberado. Ninguna señal suelta llega al umbral. Lección del caso: el bot ya cazaba a los de esta red que usaban nombre chino; los que se colaban eran los que se ponían nombre occidental.

---

<a id="l15"></a>
## L15 · El rótulo del canal lo elige el spammer (`channel_reader`)

**El rótulo del canal es la parte que el spammer elige.** Esa red renombra sus canales en cuanto se les caza, así que perseguir títulos siempre va por detrás. Caso medido (2026-08-08, Windows 11): «Vickycat46», nombre latino y **foto de perfil normal**, con el canal `恒泰招聘车队高速结算`; sumaba **85 de 100** y se libraba justo por tener foto. Su primer post decía `洗米来有码就要 无风险 日3-8k`, con `洗米` («lavar arroz») donde la lista esperaba `洗钱` («lavar dinero»): jerga para esquivar filtros. `channel_reader.py` lee ahora la descripción y los últimos posts, y ese texto pasa por las mismas listas (75 puntos, que siguen sin decidir solos). Tres cosas que no se deben romper:
- **Solo se paga cuando puede cambiar el veredicto**: primero el título (gratis, ya viene con las señales del perfil) y solo si no basta se hace la llamada de red. De 131 recién llegados en 14 días, 6 tenían canal.
- **No delata la cuenta ni se une a nada**: pedir el historial no cuenta como visualización (eso es `messages.getMessagesViews`), y un canal público se lee sin suscribirse. Mismo criterio que `story_reader`.
- **Usa la entidad que ya viene en `GetFullUser.chats`**, sin `contacts.ResolveUsername`, que es lo más propenso a FloodWait.

`recien_llegados` también mira ese escaparate, porque el canal se puede enlazar DESPUÉS de entrar y no se ve desde la Bot API. Allí el nombre puede estar limpio, así que hay que leer algunos perfiles «por si acaso»: de ahí el presupuesto de lecturas por vuelta, para no quemar la cuenta secundaria.

---

<a id="l16"></a>
## L16 · Recién llegados: nombre visto, cambio en el momento y ventana de 7 días

**Cada repaso deja constancia del nombre visto.** `seen_users.first_name` solo se escribía al HABLAR, así que de quien aún no ha escrito no había nada con que comparar y no se podía responder «¿lo miramos y no saltó, o cambió justo antes de escribir?». Caso del 1-sep-2026: el 8846717922 entró a las 06:28 con un nombre que no disparaba (traza del join: `señales=sí`, y fue a verificación, no a ban), y escribió a las 09:21 como `电我煮叶`; entre medias se le miró el nombre unas once veces sin saltar nada. Ahora el repaso guarda el nombre actual y registra el cambio (`se ha cambiado el nombre: X → Y`).

**El cambio de nombre se caza también en el momento.** La Bot API no entrega nada de esto (sus `chat_member` son cambios de ESTADO: entrar, salir, ban, promote), pero MTProto tiene `updateUserName`. `telethon_bridge` lo escucha y lanza `recien_llegados.revisar_ahora`, que **no decide nada**: invalida las cachés de esa persona y llama a la misma `_revisar_perfil` del barrido, para que no haya dos varas de medir. La documentación oficial no dice para qué usuarios se entrega ese update, así que es a la vez defensa y experimento: si llega, el disfraz cae en segundos; si no, el handler no se dispara y el barrido periódico sigue cubriendo. Frenos: solo gente vigilada que aún no ha escrito, y 2 min por persona.

**La ventana de vigilancia es de 7 DÍAS, con dos cadencias.** Estuvo en 24 h y la red lo midió: el 7688429577 entró limpio (traza del join: `señales=sí canal=-`), dejó vencer la ventana entera y escribió a las **29,6 h** con el nombre `六o0壹天` y el canal de la red puestos ya fuera de vigilancia. Los tres casos escribieron a las 5,7 h → 15 h → 29,6 h: se adaptan al plazo que ven. El primer día todo va a ritmo caliente (nombre cada vuelta, Telethon y listas cada 1 h); del segundo al séptimo, Telethon y listas cada 6 h, pero **el nombre se sigue mirando en cada vuelta los 7 días** porque es Bot API y es gratis. Cuentas medidas al calibrar (142 callados en la ventana, ~46 lecturas Telethon/h contra 48 de presupuesto) fijadas con test: quien mueva una constante tiene que rehacer la cuenta.

**Lo gratis no lleva el freno de lo caro.** En ese repaso hay dos ritmos distintos a propósito: el **nombre** se mira en CADA vuelta (`get_chat_member` es Bot API: gratis, sin límite práctico y sin tocar la cuenta secundaria), y las **listas externas** (CAS, lols) mantienen su espera de una hora porque son APIs de terceros. Estuvieron igualados y era regalarle al spammer una hora a cambio de nada: el nombre es justo lo que cambia, ya que el truco consiste en entrar con uno que pasa los filtros y ponerse el de verdad poco antes de hablar. Si alguien vuelve a igualar `MAX_NOMBRES_POR_CICLO` con `MAX_POR_CICLO`, ha perdido el porqué (hay test).

---

<a id="l17"></a>
## L17 · El texto dentro de una imagen (`ocr.py`)

Un cartel publicitario era, para el bot, un mensaje vacío: ningún detector tenía nada que mirar. Caso real (2026-09-06, Windows 11): imagen ofreciendo «INSTALACIÓN Y ACTIVACIÓN DE SOFTWARE — Windows, Office, Photoshop, AutoCAD (todas las versiones) — ESCRÍBEME POR INTERNO», sin una sola letra escrita.

**Tesseract**, no EasyOCR ni PaddleOCR: medido, **0,61 s** por imagen y sin GPU, contra cientos de megas de PyTorch/ONNX que aquí no hacen falta (el texto de un cartel es grande y con contraste, el caso más fácil). Volumen real: **2 primeros mensajes al día**, o sea ~1 s de CPU diario aunque todos llevaran foto.

Cuatro cosas que no se deben romper:
- **El OCR no decide nada**: solo aporta texto, y lo juzgan los MISMOS detectores con sus umbrales. Una foto de un ordenador sin letras da vacío y puntúa 0. Hay test que prohíbe que `ocr.py` mencione `Hit`, `score` o `rule`.
- **Corre en un hilo** (`run_in_executor`) con tope duro: PTB procesa los updates de uno en uno y 0,61 s bloqueando el bucle son 0,61 s sin moderar.
- **Solo primeros mensajes con imagen y SIN texto propio.** Aplicarlo a cada foto serían cientos de descargas diarias.
- **Sin tesseract el bot funciona igual**: se detecta una vez y no se reintenta.
- **Se apaga por chat** desde `/config` (`chat_settings.ocr_enabled`, defecto **1**). Ante un ajuste ilegible se deja ENCENDIDO, al revés que los demás: aquí «restrictivo» sería dejar de mirar, y el OCR no castiga por sí mismo.
- **Los idiomas salen de los del bot** (`wordlists.active_langs()`, o sea idioma activo + inglés, o `BLACKLIST_LANGS`), no de una lista aparte, y se filtran los que Tesseract no tenga instalados: pedirle uno que le falta hace fallar la llamada ENTERA. `OCR_LANGS` lo fija a mano si hace falta.
- **Si no llega para actuar pero deja dudas, avisa por privado** (`ocr_review`, silenciable desde `/alertas`): cuando el texto queda en la franja gris (≥`mute_score` y por debajo de la acción) o cuando NO hay texto y quien la manda es un desconocido con trust bajo, que es justo la forma de esquivar los detectores de contenido. Solo avisa, nunca actúa, y reutiliza los botones nada/avisar/banear del aviso de confianza. Con freno de media hora por persona: alguien asentado mandando una foto no genera nada.
- **Ese aviso se manda DESPUÉS de decidir, y solo si no se actúa** (`diferido` + `_soltar_aviso_imagen`, en los dos `return` sin hits y tras `decide()` con `noop`). Salía en cuanto acababa el OCR y medio segundo después las señales de forma baneaban: el admin recibió «No he hecho nada» de alguien ya baneado y creyó que se había colado (caso Joka, 3-oct-2026).
- **El vocabulario es el MISMO que el de los mensajes escritos** (decisión del admin: el spam es el mismo venga en texto o en cartel, y dos listas en paralelo acaban con una desactualizada). Quien quiera términos que solo valgan para carteles los pone en `config/blacklist/ocr/`, que se SUMA y está vacía por defecto. El modo se activa con `wordlists.modo_ocr()` y entra en la clave de la caché de patrones: sin eso, el primer cartel dejaría cacheado un patrón que luego se aplicaría a los mensajes normales.

**El vocabulario es la otra mitad, y sin él el OCR no sirve de nada**: el texto extraído puntuaba **0** con las listas de entonces. Al añadir el de venta de software pirata hay que recordar que el contexto son grupos de Windows, donde «activar», «instalación» y «licencia» son palabras del día a día: ninguna va suelta. Se probó `escríbeme por interno` y marcaba «escríbeme por interno y te paso el driver». Lo inequívoco es el CATÁLOGO (cinco programas de pago listados) y la estructura de oferta. Los patrones toleran ruido con `[\s\S]{0,N}` porque el OCR parte las palabras.

---

<a id="l18"></a>
## L18 · El catálogo de software pirata en inglés (Adobe)

**El mismo catálogo llega en inglés y en texto.** Caso real (30-sep-2026, Windows 10):
cuenta «Adobe» (@Adobe_Global) con «ADOBE REDEEM CODE ( 1month - 12months ) —>
( Warranty full )», Creative Cloud, CapCut Pro, Office Pro Plus, ChatGPT Pro… Puntuaba
45 (solo las líneas con emoji): el vocabulario de software pirata estaba en español.
Dos piezas: en `en/commercial_illegal_services.txt`, `redeem code`, `full warranty` y
el rango de duración `1month - 12months` (ninguna decide sola: una = 50 < 60); y la
señal de **catálogo** (`_marcas_distintas` ≥ `_CATALOGO_MIN` = 4 marcas de pago
DISTINTAS, lista editable en `commercial_software_catalog.txt`, +40, que sola tampoco
llega: un grupo de Windows nombra esas marcas a diario). Medido sobre **503 mensajes
reales**: solo cambia el spam, de 0 a 155.

---

<a id="l19"></a>
## L19 · El guion del «dinero extra» cerrado por privado (Natalia)

**El guion del «dinero extra» que se cierra por privado.** Caso real (8-oct-2026,
Windows 10): «Natalia», «Si alguna vez has querido ganar dinero extra pero no sabes
por dónde empezar, puedo compartir contigo algo que estoy haciendo… estoy
obteniendo buenos resultados… solo envíame un mensaje». Sin cifras ni enlace sumaba
50 (< 60) y solo lo paró `learned_similarity` con un mute. Tres piezas nuevas en
`commercial_ad`: oferta de dinero + petición de **privado** (`commercial_dm_cta.txt`)
= +35, el mismo peso que oferta + enlace, porque aquí el privado ES el enlace;
**frases gancho** (`commercial_teaser.txt`, 1 = +20, 2+ distintas = +45); y el
guion entero (dinero + privado + 2 ganchos) = +25. El caso da **155**: ban y
reporte. ⚠️ **Ni los ganchos ni el privado cuentan sin oferta de dinero o
trabajo**: «si no sabes por dónde empezar, escríbeme y te paso la guía» es ayuda
normal en un grupo de Windows (hay test). Medido sobre 524 textos reales: solo
cambia este (0 → 155).

---

<a id="l20"></a>
## L20 · La variante del «trabajo extra» (María)

**La variante del «trabajo extra»** (20-oct-2026, Windows 10, «María», cuenta
callada 42 días): «Tengo un trabajo extra al que solo le dedico unas pocas horas…
no se trata de ventas ni implica molestar a familiares… si les interesa, les envío
la información». Daba **0** y solo hubo mute por `learned_similarity`. Ahora es
oferta de trabajo **solo con «tengo un trabajo extra» / «trabajo extra al que…»**
(«me supone un trabajo extra» no cuenta), «les envío la información» hace de
privado y las objeciones («pocas horas», «no son ventas», «sin molestar a
familiares», «no hay nada igual») son ganchos: **135**. Medido sobre 669 textos
reales: solo cambia este. ⚠️ «Tengo un trabajo extra en una tienda, si os interesa
os paso la información» en un primer mensaje da **65** (mute de recién llegado,
nada para quien tiene confianza ≥40): es autopromoción y se aceptó así.

---

<a id="l21"></a>
## L21 · Las señales de forma no castigan solas (Kleo, el perdón y los `jfm_*`)

`forward_first_msg`, `first_msg_media` y los `jfm_*` no miran lo que DICE el
mensaje, solo su forma o su circunstancia: que sea un reenvío, que lleve foto, que
se escribiera a los pocos segundos de entrar. **Ninguna es prueba de spam por sí
misma**, y sumadas de dos en dos llegaban al umbral sin que nadie hubiera leído el
mensaje.

Caso real (7-sep-2026, Windows 11): «Kleo» entró, se verificó en 10 s y reenvió un
mensaje **suyo propio** con la captura de una compra y 165 caracteres preguntando
si la licencia que acababa de comprar era retail. Sumó `forward_first_msg` (80,
origen `user` = él mismo) + `first_msg_media` (70, con `is_suspicious: false` en su
propio payload) = **150 exactos**, que es a la vez el umbral de ban y el de
reporte: acabó **baneado en los cuatro grupos por federación y reportado dos veces
a Telegram**, sin que una sola regla de contenido disparara. Una pregunta sobre
licencias de Windows, en un grupo de Windows.

**Lo que dice el histórico** (`moderation_log`, 15 casos desde mayo):
`forward_first_msg` ha saltado 7 veces y **las 7 con origen CANAL**; con origen
`user` no ha cazado nunca nada. Y **todos** los bans acertados llevaban además una
señal de contenido (`commercial_ad`, `non_allowed_script`,
`external_mention_or_link`, `inline_buttons_from_user`) o el perfil marcado como
sospechoso. El de Kleo es el único sin ninguna de las dos.

Tres cambios, y ninguno toca los scores (cambiar un umbral sin datos es justo lo
que se desaconseja aquí):

1. **Reenviarse algo propio no es traer contenido de fuera** y no puntúa
   (`_es_reenvio_de_uno_mismo`): se compara el id del autor con el del origen, y
   con la privacidad de reenvío activada —donde no hay id— el nombre visible.
2. **`_perdon_por_contenido_limpio`**: si TODOS los hits son de forma, el reenvío
   no viene de canal/chat/bot, la persona escribió texto propio suficiente
   (≥40 caracteres y ≥6 palabras) que no dispara nada, y **lo que el OCR saca de la
   imagen tampoco**, no se castiga: se avisa al admin con los botones de siempre.
   Ese último paso es el que cierra el hueco de «caption inocente + cartel de
   spam», y **es la única vez que se lee una imagen que ya trae texto**: se paga
   solo donde puede cambiar el veredicto, igual que en `channel_reader`.
3. **No se reporta a Telegram por señales de pura forma.** Un reporte oficial quema
   la reputación de la cuenta secundaria, que es justo lo que `_REPORT_MIN_SCORE`
   pretendía proteger, y dos señales de forma llegaban a 150 sin evidencia.

⚠️ **«Parece estructural» no es lo mismo que «no ha cazado nada».** Al escribir el
perdón se metieron también los `jfm_*` (escribir a los pocos segundos de entrar) por
parecerse a los otros dos, y hubo que sacarlos el mismo día: `jfm_too_fast` ha
expulsado a 2 personas como regla única y **las 2 eran spam real** (PopcornTV con
enlace, 1xbet), o sea 2 aciertos de 2. Con ellos dentro, el perdón habría tapado los
dos. Antes de meter una regla en `_REGLAS_DE_FORMA` hay que mirar en
`moderation_log` qué ha cazado de verdad. De ahí salió la segunda red: **un texto con
enlace o mención no compra el perdón**, porque `astrurl.io` no estaba en ninguna
lista negra y aquel spam llegó a la decisión con una sola regla disparada.

⚠️ **El aviso del perdón NO puede decir «alguien de confianza».** Reutiliza
`_send_trust_notice`, que nació para el trust alto, y de sus cuatro llamadores **dos
avisan con el trust por los suelos** (este perdón y el veto del modelo): a «Eduardo»,
**confianza 1/10**, preguntando por qué su PC no se veía a sí misma en la red, le
salió «Algo raro de alguien de confianza… su historial le avala». Quien manda el
aviso sabe por qué lo manda, así que elige cabecera y pie con `avala_historial`. Hay
test que cuenta los llamadores: si aparece un quinto, hay que pensar su variante.

---

<a id="l22"></a>
## L22 · Los avisos por privado llevan enlace al mensaje

**Los cuatro avisos por privado llevan enlace al mensaje** (`enlaces.al_mensaje`,
módulo propio porque `admin_report` no puede importar `handlers` sin ciclo):
`t.me/<user>/<id>` en grupo público, `t.me/c/<id sin -100>/<id>` en supergrupo
privado, y **nada** en un grupo básico, donde no existe permalink y no se inventa
(ni `<a href="None">` ni `{enlace}` a medio rellenar). La forma plana vale también
con foros, sin `message_thread_id`. Es un privado al admin: la regla de «sin enlaces
clicables» rige para lo que se publica en el grupo.

Una sola clave `hdl.enlace_al_msg` para los cuatro (`trust_notice_dm`,
`ocr_review_dm`, `review_dm`, `report.admin_dm`): con una por aviso, la menos usada
se queda atrás en silencio. El del reporte enlaza al mensaje **reportado**, no al del
reportante, porque la copia que se manda llega sin el hilo alrededor. Hay test de que
los cuatro huecos se rellenan desde el código: un `{enlace}` que nadie rellene
revienta el aviso entero con un `KeyError` y el admin no se entera de nada.

---

<a id="l23"></a>
## L23 · La cuenta robada de un veterano la para el destino (xevi)

**La cuenta robada de un veterano la para el DESTINO, no la confianza.** Caso real
(1-oct-2026, Domótica): «xevi», en el grupo desde 2018 con 70 mensajes (confianza
9/10), publicó «t.me/+… Caseros Exclusivos, únete rápido!» hacia «Caseros Wild 🌎🌀»
(5.507 miembros). Por la confianza solo hubo aviso suave, y es correcto que la
confianza proteja a un veterano de una señal dudosa. Lo que faltaba era reconocer el
destino: «caseros» solo contaba junto a «packs». Se añadió emparejado con su reclamo
(wild, exclusivos, filtrados, xxx, hot…), nunca suelto («remedios caseros»), y como
`link_target_spam` es regla dura, la confianza ya no lo ablanda. Queda traza
`destino de enlace … → SPAM/limpio/sin ficha`: aquella vez no quedó ninguna. Y los
avisos con confianza dicen de dónde sale (`_porque_confianza`: desde cuándo, cuántos
mensajes, warns), a petición del admin: «9/10» a secas no explicaba nada.

---

<a id="l24"></a>
## L24 · Web porno: `adult_link` (Elxufas)

**Y lo mismo con una WEB porno: `adult_link`** (`link_target.check_anuncio`, regla
dura y reportable). Caso real (20-oct-2026, Windows 11): «Elxufas», en el grupo
desde 2025 con confianza 64, publicó tres veces «JERK OFF… leaked content… 🔞
http://nsfwlook.online»; solo saltó `learned_similarity` y la confianza lo anuló.
Una web no se lee como un t.me (salir a mirarla delataría al servidor), pero se
presenta sola: exige **enlace + dos señales explícitas distintas**, o una y un
dominio que se anuncia por el nombre (`adult_domains.txt`). ⚠️ **Fuera de
`adult_explicit.txt` todo lo que se dice al hablar de control parental**: «porno»,
«xxx», «contenido para adultos», «+18», «sexo explícito», «contenido filtrado» (el
test lo cazó: «cómo bloqueo el contenido xxx… pornhub.com» daba ban). La URL se
quita del texto antes de contar, para que el dominio no cuente dos veces. Medido
sobre 453 mensajes legítimos: ni una coincidencia de vocabulario.

---

<a id="l25"></a>
## L25 · Referido publicado con un bot inline: `via_bot_referral` (Lil Pani)

**Y el referido publicado con un bot inline: `via_bot_referral`**
(`inline_buttons.enlaces_de_referido`, regla dura). Caso real (21-oct-2026, Windows
11): «Lil Pani», miembro desde 2025 con 27 preguntas sobre Windows, publicó con
@case_rush_bot un anuncio de cajas de premios con un botón a
`t.me/case_rush_bot/app?startapp=r_<su id>`: cobra por cada uno que entre. El
camino `via_bot` solo borraba y avisaba «no le he baneado», **sin enseñar qué era**.
Ahora, un botón a un bot o mini-app cuyo `start`/`startapp` lleva **el id de quien
publica** o empieza por `ref`/`r_`/`invite`/`aff` = ban por `_apply_action` (que
copia el mensaje al privado antes de borrarlo). ⚠️ **El resto de botones vía bot
NO banea**: encuestas (@vote) y juegos llevan callbacks, y un cheque de cripto
(`t.me/send?start=CQ…`) lleva parámetro pero no es un referido (hay test). Esos
siguen en «borrar y avisar», ahora con copia y la lista de botones. Solo había un
caso en `moderation_log`: no hay más con qué medir.

---

<a id="l26"></a>
## L26 · Un @ mal escrito no es una mención externa: `errata_mencion`

**Un @ mal escrito no es una mención externa: `errata_mencion`.** Caso real
(25-oct-2026, Domótica): «Juan M.», confianza 9/10, escribió «Era porque @Moliko
tenía varios Spot…» por @Molkio (382 mensajes): aviso suave en el grupo y «Algo
raro de alguien de confianza» al admin, para nada. Ahora un @ que el bot **no
conoce** (si resuelve a alguien, es otra persona) y que está a una tecla del de un
miembro (`external_mention.posible_errata`: una edición o dos letras vecinas
cruzadas; dos si pasa de nueve letras; empate entre dos miembros = no se adivina)
no puntúa, y en las salidas sin acción el bot responde **citando justo el @ mal
escrito** (`ReplyParameters.quote`, posición en UTF-16; si Telegram rechaza la cita,
responde sin ella) «No encuentro a @x en el grupo. ¿Quizás te referías a @y?». Se borra al corregirlo editando
(`on_edited_message`, aunque el re-escaneo esté apagado) o a los 10 min; va en
`gentle_warnings` (columna `errata`) para heredar la cascada al borrar y la
limpieza al banear, y `barrido_job` cubre los reinicios. ⚠️ **Nunca en los
primeros mensajes**: parecerse por una tecla al @ de un admin es suplantarlo, y
ahí sigue puntuando. ⚠️ **Los @ van en `<code>`**: sin eso el bot mencionaría al
miembro y al dueño de lo mal escrito, que puede ser cualquiera de fuera. Medido
sobre 786 textos: de 111 menciones a desconocidos (casi todas bots de spam con
nombres al azar) solo esta se parece a un miembro.

---

<a id="l27"></a>
## L27 · El aviso suave se da por resuelto si el autor lo corrige

**Y si el aviso ya salió y el autor lo corrige editando** (petición del admin,
25-oct-2026): el camino del aviso suave (solo reglas borderline y alguien de
confianza) guarda en `avisos_admin` el id del privado, el del aviso del grupo y el
texto. Si una edición deja el mensaje sin ningún hit, `_aviso_resuelto_al_editar`
**edita** el privado a «✅ Corregido por su autor», sin botones y con «Antes decía:»
(editar no notifica, y la prueba queda por si era una cuenta robada borrando el
rastro), y borra el aviso del grupo. Una edición que sigue igual no repite ninguno de
los dos. ⚠️ **Solo ese camino se registra** (hay test): lo que el bot habría baneado
no se da por bueno porque se edite. Si el admin ya pulsó un botón, la fila se borra
y su decisión no se reescribe.

---

<a id="l28"></a>
## L28 · Escribir pronto no castiga a quien ya es legítimo (Saizor)

**Escribir pronto no castiga a quien el bot ya da por legítimo**
(`_solo_prisa_sin_contenido` + `_is_very_legit_profile`, tras `decide()`). Caso real
(6-oct-2026, Windows 11): «Saizor», cuenta de 2.885 días con 20 fotos, a quien al
entrar se le saltó la verificación por eso mismo, escribió «BUENAS» a los 3 s y lo
expulsó `jfm_too_fast`; volvió, «HOLA» a los 3 s, otra expulsión. Con esto el
historial de esa regla como única queda en 2 aciertos y 1 falso positivo, y los
aciertos llevaban contenido. Solo se perdona si **no hay nada más que la prisa**
(ni enlace, ni mención, ni reenvío, ni adjunto, ni botones, ni otra regla) **y** el
perfil es legítimo: PopcornTV, con su enlace, sigue cayendo. Queda auditado como
`noop_prisa_legitimo`. No se tocó el umbral ni se metieron los `jfm_*` en
`_REGLAS_DE_FORMA`: el perdón de forma exige texto largo, y un saludo no lo es.

---

<a id="l29"></a>
## L29 · El perdón no alcanza al reenvío desde canal, chat o bot

⚠️ **El perdón NO alcanza al reenvío desde un canal, un chat o un bot**: ese es el
patrón fuerte y el único que ha acertado. El caption lo escribe el spammer y le
sale gratis, así que un texto limpio no puede comprarlo. Si alguien mete en
`_REGLAS_DE_FORMA` una regla que sí mira el contenido, el perdón deja de exigir
evidencia y empieza a tapar spam real: hay test que lo impide.

---

<a id="l30"></a>
## L30 · Listas negras: las tres capas y la vista previa

Tres capas que se **acumulan** (el spam llega en cualquier idioma):

1. `config/blacklist/*.txt` — genéricas, versionadas (11 archivos).
2. `config/blacklist/<lang>/*.txt` — por idioma (`en/` con 9). Se cargan según el idioma activo + `BLACKLIST_LANGS`.
3. `config/blacklist/custom/*.txt` — **las que añade el admin desde Telegram**. Gitignored, para que un `git pull` no las pise.

Cada línea es un **regex**, salvo en `custom/`, donde todo se escapa: es imposible colar un regex activo desde Telegram (`custom_terms.py`). Un patrón inválido se ignora con un log, nunca tumba el bot.

**Añadir un término desde el panel pasa SIEMPRE por vista previa**: `custom_terms.preview_term()` dice con cuántos mensajes reales y recientes del grupo coincidiría, con ejemplos, antes de guardar. Un término como «oferta» caza 3 de cada 4 mensajes de un grupo de informática.

---

<a id="l31"></a>
## L31 · El envoltorio de las listas: lookarounds, nunca `\b`

`compile_alternation` envuelve los términos con `(?<!\w)…(?!\w)`. **No es un
detalle de estilo.** Con el `\b(?:…)\b` que había antes, cualquier alternativa
que empiece o acabe en algo que no sea carácter de palabra queda muerta: `\b`
exige una frontera pegada al símbolo y junto a `$`, `€` o un espacio no existe.

Medido el 2026-08-29: **ni `$500` ni `500€` casaban**, o sea que la señal de
dinero de `commercial_ad` llevaba muerta en silencio. Este mismo fichero afirmaba
lo contrario porque los tests usaban importes en palabra («500 euros»), que sí
pasan el `\b`. Comprobado tras el arreglo sobre 164 mensajes reales: **cero
cambios de puntuación** salvo el spam que lo destapó.

---

<a id="l32"></a>
## L32 · Anti falso positivo en los patrones (monedas, importes, América)

- Las palabras de moneda que son palabras comunes (`peso`, `real`, `sol`, `libra`, `corona`) **solo cuentan pegadas a una cifra**. Hay tests con «el peso del paquete», «hace un sol», «media libra de harina» para que nadie las añada sueltas.
- El importe se escribe distinto por región: `500€` (detrás) y `$500` (delante). Ambas formas soportadas, más `$2000` sin separador.
- Cubierto el español de América: monedas locales, «por día» (patrón central del spam laboral latinoamericano) y voseo (`escribime`, `ganá`, `trabajá`).

---

<a id="l33"></a>
## L33 · `investment_scam`: el molde para detectar sin falsos positivos

Caza el testimonio «di X y me devolvieron Y (mucho mayor)» (caso real: «I gave her 25,000 Rs … she gave me 318,000 Rs 👇 @X»). Sin él se colaba cuando no ponían `@usuario` final. Su diseño es el molde para cualquier detector de contenido nuevo:

- **La señal fuerte no es el tema, es la discordancia.** «Dinero» lo dice todo el mundo; lo raro es «di X y recibí mucho más». El **ancla** es esa estructura numérica (`_GIVE_BACK_RE`, retorno ≥1.5× la entrega), calculada comparando importes, no una palabra suelta.
- **Ninguna señal decide sola** (`señales_estafa < 2 → none()`). Con ancla basta una señal de apoyo; sin ancla hacen falta dos. Así «invertí 1000 y ahora vale 1500» (solo ancla, y `worth` está **fuera** de los verbos de retorno a propósito) no cae, ni «gracias John» (un elogio suelto) tampoco.
- **Refuerzos que nunca deciden**: tiempo («after 12 hours»), primer mensaje. Solo suman si ya hay estructura.

**El timo viene en DOS mitades, y la segunda no lleva cifras.** Uno publica el
anzuelo y un segundo perfil responde haciéndose pasar por cliente satisfecho. Caso
real (11-sep-2026, Windows 10): «Saw your post and honestly thought it was a scam,
but the money actually came through and I'm in shock». Ni cifras, ni @usuario, ni
enlace, así que el ancla numérica no casaba, `commercial_ad` daba 0 y al estar en
inglés tampoco saltaba `non_allowed_script`: **el detector puntuaba 0** y lo tuvo
que borrar y banear un admin a mano. Detalle que lo delata y conviene recordar: la
cuenta entró el **7** y escribió su primer y único mensaje el **11** — llega días
después precisamente porque el enlace lo pone el otro.

Se añadió `_SKEPTIC_FLIP_RE` como **segunda ancla del mismo peso** (45): admitir que
se sospechaba una estafa **y a continuación** decir que el dinero llegó. El conector
de reversión («pero», «but») es obligatorio; sin él, «pensé que era una estafa» y
«me pagaron» pueden ser dos frases de conversaciones distintas del mismo párrafo.
Es estructural, no vocabulario, así que **no se externaliza** (hay test). Lo que sí
es editable es `investment_testimony.txt`: las fórmulas de testimonio en primera
persona («I'm in shock», «saw your post»), que **por sí solas no deciden nada**.

Medido antes de desplegarlo sobre **365 mensajes reales** de los cuatro grupos:
disparan **dos**, y son las dos estafas conocidas. Cero falsos positivos.

**Tercera ancla: el sorteo cripto falso de un famoso** (`_GIVEAWAY_RE`, 45). Caso
real (3-oct-2026, Windows 10): captura de un tuit falso de Elon Musk, «New $2500
crypto giveaway | Is now LIVE on WexPred.com Use my promo code ElonX». El OCR lo
leyó entero y puntuó **0**; lo cazaron por suerte `jfm_fast` + `first_msg_media`.
La discordancia es regalar cripto y mandarte a canjearlo a otra web: exige
cripto + sorteo/airdrop **y** el mecanismo de canje (código o «live on x.com») a
≤160 caracteres. «Cuidado con los crypto giveaway» no cae. **El trozo del ancla no
cuenta además como vocabulario**: si no, una sola frase sumaba dos señales y la
guarda de dos señales dejaba de exigir nada. El caso real da 80 (kick); con la foto
del primer mensaje pasa de 150. Medido sobre 440 textos reales: el ancla no salta
en ninguno.

---

<a id="l34"></a>
## L34 · Alfabetos permitidos por chat

`ALLOWED_SCRIPTS` del `.env` era **global y sin interfaz**: quien instalara el bot en una comunidad árabe, rusa o griega tenía al bot marcando a sus usuarios normales (medido: un saludo en árabe puntúa 100 con el default `latin`). Ahora hay columna `chat_settings.allowed_scripts` (CSV) donde **NULL = hereda el `.env`**, resuelta por `_chat_allowed_scripts()` en `handlers.py`.

Dos guardas que no se deben quitar:
- **Nunca lista vacía**: sin ningún alfabeto permitido el bot marcaría TODOS los mensajes. El helper cae al `.env` y el panel rechaza quitar el último.
- **NULL = hereda**: con default `'latin'`, una instalación que ya permitía cirílico habría empezado a marcar a los suyos al actualizar.

El panel enseña **qué alfabetos se escriben de verdad en el grupo** (sobre `seen_users.last_msg_text`) y avisa de cuáles causarían falsos positivos: mismo patrón de «ver antes de decidir» que la vista previa de palabras bloqueadas.

---

<a id="l35"></a>
## L35 · Ajuste `money_guard` por chat

Modula la agresividad de **`commercial_ad` + `investment_scam`** (los de trabajo/dinero). Columna `chat_settings.money_guard` (`'normal'` | `'soft'` | `'off'`), filtro en `_apply_money_guard()` de `handlers.py`:
- `normal` (defecto): caza claros y borderline.
- `soft`: solo score ≥ `_MONEY_SOFT_MIN_SCORE` (100); el borderline de trabajo/dinero pasa. **No** sube la agresividad, solo la baja.
- `off`: esos dos detectores no actúan (el resto sigue).

El filtro vive en el handler, no en los detectores: siguen puros. Botón en el panel principal y por `/config`, respeta `/sync`.

---

<a id="l36"></a>
## L36 · Aprendizaje: salvaguardas, autoaprendizaje y la palabra nunca vista (Andre)

Naive Bayes + coseno sobre las muestras marcadas por el admin. `BAYES_MIN_SAMPLES_PER_CLASS = 10` de **cada** clase: con 0 muestras ham el Bayes está dormido y solo actúa el coseno.

Salvaguardas para que el bot no aprenda a castigar el vocabulario normal de su grupo:
- Ningún token decide solo el veredicto (tope al log-odds).
- El que aparece en spam Y en ham pesa la mitad: no separa nada.
- El visto una sola vez pesa un tercio: es ruido, no evidencia.
- `classifier_excluded_tokens.txt`: los defaults en código son palabras funcionales del idioma (valen para cualquier comunidad). **El vocabulario temático lo pone cada admin**: solo él conoce su grupo.

**Aprende solo, sin IA externa** (`autoaprendizaje.py`, decisión del admin 30-sep-2026:
de «juez con IA», «aprender solo» y «que proponga reglas» eligió las dos que no sacan
nada del servidor). **El clasificador llevaba dormido desde siempre**: solo mira 90
días y en esa ventana había **1** ejemplo de spam y **0** legítimos (pide 10 y 10).
- **Legítimos automáticos**: mensaje sin ningún hit de alguien con trust ≥70, ≥25
  caracteres y ≥5 palabras, sin enlaces ni menciones ni reenvíos; uno por persona y
  día, 40 al día, 400 en total. Si esa persona acaba baneada, se olvidan.
- **Spam automático** solo de bans SEGUROS: alguna regla de CONTENIDO (ni de forma,
  que es Kleo, ni de perfil) y además ≥150 o CAS/lols. `learned_similarity` no cuenta:
  aprender de lo que ya se parece a lo aprendido es un bucle. Al desbanear se olvida.
- `added_by = 0` marca lo automático: se deshace sin tocar lo que marcó el admin.
- **Un ban manual solo PROPONE** («¿era spam?» por privado con botones): se banea
  también por insultar, y aprender de eso enseñaría a castigar insultos.
- **Propuestas de FRASES**: solo si la frase ya salió en OTRO spam confirmado, lleva
  alguna palabra que nunca se ha dicho en la conversación legítima, y la vista previa
  sale limpia. Medido: entre 37 spams reales **solo una** frase se repetía («al mes»,
  corriente), y proponer frases de un único spam era proponer falsos positivos (a una
  pregunta normal le sugería «no me aparece»; del Adobe, «office pro plus»). Serán
  raras, a propósito. Se añaden a `commercial_illegal_services.txt` (35, no deciden
  solas).
- Ensayo en seco antes de activar, con 16 ejemplos de spam de los bans seguros de 90
  días y 12 legítimos simulados: de 327 mensajes legítimos **ninguno sube** salvo dos
  que resultaron ser spam (Mila y DARK VECTOR, cuyos bans nunca se federaron).

⚠️ **Una palabra NUNCA vista no es evidencia** (`naive_bayes_spam_prob` la salta).
Con Laplace pesa hacia la clase con MENOS texto. Al activar el autoaprendizaje esa
era el ham y el sesgo absolvía; el ham crece más rápido (40 al día) y el 24-oct ya
eran 91 legítimos frente a 30 spams, así que cada palabra nueva sumaba +0,37 a
spam y **un mensaje largo caía por ser largo**. Caso real (24-oct-2026, Windows
11): «Andre», recién llegado, preguntó en 500 caracteres por qué la instalación de
Windows no veía sus discos (partdisk, particionar, HDD…): p=0,997, mute y mensaje
borrado. Medido sobre los textos guardados: **47 de 421 legítimos** (el 11 %, casi
todo preguntas técnicas largas) puntuaban así y ahora **0**; de 169 spams, 18
pierden esa señal y 9 de ellos siguen cayendo por otros detectores. Hay test de
que la longitud no puede acusar.

**Las muestras se cachean** (`_vector_muestra`, `_modelo_bayes`): antes se recalculaban
TODAS en cada mensaje. Con 200 + 200 (el tamaño al que las lleva el autoaprendizaje)
eran **38 ms por mensaje** en serie; ahora **3 ms**, con **0 resultados distintos** en
352 mensajes reales (hay test de equivalencia del coseno).

`learned_similarity` **no** es HARD_RULE, así que el trust protege: con ≥70 se ignora, entre 40 y 69 va a revisión. El riesgo se concentra en usuarios nuevos.

---

<a id="l37"></a>
## L37 · Quién puede warnear y el comando sin permiso que no puede ser silencioso

Los grupos tienen **varios admins** y poner un warn es moderación del día a día, así que no puede depender de que esté el dueño del bot delante. La línea se traza entre aplicar el castigo y decidirlo:

- **`/warn` `/warns` `/rmwarn` `/resetwarns`** → los admins **de ese grupo** (`chat_settings.warn_quien`, defecto `'chat_admins'`; `'bot_admin'` lo deja como estaba). Se comprueba en el chat DONDE se escribe: ser admin de Windows 10 no da derecho a warnear en Domótica.
- **`/warnlimit` `/warnaction`** y todo lo demás → solo el dueño. Cambian el castigo, no lo aplican.

Un warn que llega al límite puede acabar en **ban federado a los cuatro grupos**, así que el alcance también es ajustable: `chat_settings.warn_ban_federado` (defecto **1**, federado, que es lo que el bot ha hecho siempre; **0** = solo ese grupo). Es lo prudente si no todos los admins son de la misma confianza.

Dos guardas que no se deben quitar: un ajuste **ilegible** cae al lado restrictivo (no abre la mano) salvo el de federación, que cae al comportamiento de siempre; y en **privado** no se abre nada, porque un ajuste por chat no significa nada en un DM.

**Un comando sin permiso NO puede ser silencioso.** La limpieza de comandos borra en los grupos cualquier mensaje que invoque un comando del bot, sin mirar quién lo escribe. Si además el comando se ignora en silencio, el admin ve desaparecer su `/warn` y cree que se aplicó: reportado como «el mensaje se borra pero no pone el warn», y es peor que no hacer nada. A quien es admin de algún grupo se le contesta que no se ha aplicado nada (aviso que se borra solo a los 45 s, sin repetirse en media hora); al usuario normal se le sigue ignorando, porque contestarle sería enseñarle qué comandos existen.

---

<a id="l38"></a>
## L38 · Qué avisos por privado suenan (`notify_prefs.sin_sonido`)

**Qué avisos por privado SUENAN** (`notify_prefs.sin_sonido`, petición del admin
25-oct-2026: hasta entonces sonaba casi todo, y lo que suena siempre se ignora).
Primer botón de `/alertas`, en ciclo: **solo lo importante** (defecto) · todo ·
nada. Importante = necesita que decidas o un grupo queda con menos protección:
reporte @admin de un miembro, avalancha, me quitan permisos o me echan, un admin
banea en masa, revisión «¿es spam?», readmiten a un baneado, Han mudo esperando,
error interno, y el aviso de confianza solo si un veterano habría caído baneado o
expulsado. Lo ya resuelto por el bot (bans, copias, antiflood) y lo leve (aviso
suave, OCR, perdones, propuestas) llega callado. ⚠️ **Todo envío nuevo al privado
tiene que llevar `disable_notification=notify_prefs.sin_sonido(db, importante=…)`**:
un meta-test (ast) lo exige y fija la lista de importantes; solo se libran las
respuestas a una orden tuya (`/scan`, acuses). En `/alertas`, «no recibir» es
dejar de mandarlo y «sonido» es si suena: antes los dos se llamaban «silenciar».

---

<a id="l39"></a>
## L39 · Bienvenidas y mensaje de verificación

`config/welcomes/<chat_id>.txt` (privado) → `generic.<lang>.txt` → `generic.txt` → fallback traducido.
El genérico por idioma va **antes** que `generic.txt` a propósito: `generic.txt` está en español y, como existe, ganaba al fallback traducido (un usuario inglés recibía bienvenidas en castellano).

El mensaje de verificación **se EDITA** al de «verificación correcta» (no se envía uno nuevo, para no dejar dos mensajes en el chat). Cuánto dura ese mensaje editado lo decide `chat_settings.verified_ttl_s` (**NULL = hereda `VERIFIED_WELCOME_DELETE_AFTER_S`**, defecto 5 min; **0 = no se borra nunca**), resuelto por `_verified_ttl()`.

Dos trampas de ese ajuste:
- **0 es un valor VÁLIDO**, así que no se puede resolver con un `or` (se comería el «nunca» y devolvería el default).
- Se borra en **dos sitios**: el `jq.run_once` al verificar y el **barrido por BD** del `cleanup_job` (que existe porque los jobs en memoria se pierden al reiniciar). Los dos respetan el 0; sin la guarda del barrido, el mensaje «permanente» sobrevivía hasta el siguiente reinicio y luego desaparecía.

**El mensaje de verificación se diseña para MÓVIL** (9-oct-2026). El botón era
«✅ SOY HUMANO (PULSA PARA ENTRAR)»: 33 caracteres en mayúsculas, y en el móvil se
cortaba («…PARA ENTRAR» sin el paréntesis). Ahora «✅ Soy humano · Entrar» (hay test:
≤22 caracteres y no todo en mayúsculas) y el texto y los pies lo citan por su nombre,
«Soy humano», así que **si cambia el botón hay que cambiar también los pies**. Y el pie
del sospechoso **ya no publica los motivos**: decía «Cuenta sospechosa (sin username,
sin foto)» delante de todo el grupo, que enseña al spammer qué mira el bot y señala
a gente legítima. La bienvenida propia de Windows 10 y 11 (en `chat_settings`, no en
el repo) se rehízo a juego; la de Domótica es otra y no se tocó.

Cada línea del catálogo es el saludo COMPLETO (`📥 Bienvenido/a {name}. <gracia temática>`); la cabecera de verificación no saluda, para no duplicar el «Bienvenido/a». El pie fijo y los botones se añaden aparte.

---

<a id="l40"></a>
## L40 · Bots de otros admins en el grupo (`return_bots=True`)

Un bot con botones inline **no es sospechoso**: es su forma normal de trabajar. El detector `inline_buttons` es solo para HUMANOS (que no pueden crearlos). Aplicarlo a bots expulsó a `@MissRose_bot` de los 4 grupos por publicar su aviso de warn, tras 685 mensajes legítimos. En la ruta de bots solo cuentan señales de spam REAL (URL en lista negra, anuncio comercial).

A un bot que es **admin** Telegram no permite banearlo, así que ahí no hay nada que hacer salvo avisar: `maintenance.notify_bot_overlap` manda **un solo aviso por pareja chat+bot** (dedupe en `bot_prefs`, prefijo `botoverlap_`) contando que puede haber solape en bienvenida, verificación y warns. No afirma qué hace el otro bot, porque no se puede saber. Silenciable desde `/alertas` (tipo `bot_overlap`).

**`getChatAdministrators` NO devuelve otros bots** salvo que se le pase `return_bots=True` (Bot API 10.0). Sin ese parámetro el aviso de solape recorría los cuatro grupos y no encontraba nada: cero avisos y cero logs desde que se escribió. Medido el 2026-08-21: sin él 0 bots, con él **7**, uno de ellos (`@noarab_bot`) baneando por su cuenta. Si alguna comprobación sobre bots ajenos «no encuentra nada», sospechar de esto antes que del grupo.

**Los warns NO salen en `/recent`**: viven en `user_warns` y `/recent` solo lee `moderation_log`. Se consultan con `/warns` respondiendo al usuario.

---

<a id="l41"></a>
## L41 · Copia de seguridad de la BD (`VACUUM INTO`)

`maintenance.backup_database()` corre al principio del job nocturno (antes de limpiar y compactar, para que la copia refleje el estado previo por si el borrado sale mal). Deja `data/backups/antispam-YYYYMMDD.db`, rotando **7 días**.

Usa **`VACUUM INTO`, no una copia del fichero**, por dos motivos medidos en producción:
1. En modo WAL el `.db` puede llevar **días sin checkpoint**: copiarlo a pelo perdía 5 baneos y 20 registros de auditoría.
2. Copiarlo mientras el bot escribe puede dar una foto **inconsistente**; `VACUUM INTO` es íntegra aunque haya escrituras a la vez (probado con 266 concurrentes).

`data/` es gitignored, así que las copias nunca llegan al repo, pero **sí van al N6005** en el rsync semanal (ese bloque no excluye nada). Si la copia falla, se avisa en el log y el mantenimiento continúa: nunca aborta el job.

---

<a id="l42"></a>
## L42 · Analizar la base, no solo respaldarla

`cp data/antispam.db /tmp/copia.db` da una foto **incompleta**, y no avisa de nada: se lee sin errores y con datos que parecen buenos. Error cometido el 2026-08-09 investigando un caso: la copia decía que un usuario **no estaba registrado**, y de ahí salió un diagnóstico entero equivocado sobre joins que el bot no anotaba. La fila existía; estaba en el WAL. Faltaban además **27 usuarios** del censo de recién llegados, que se quedaron sin revisar en el primer barrido.

Para trabajar sobre una copia, dos formas correctas:

```bash
# íntegra, aunque el bot esté escribiendo
sudo -n docker exec cazaspam-bot python -c \
  "import sqlite3; sqlite3.connect('/app/data/antispam.db').execute(\"VACUUM INTO '/tmp/copia.db'\")"
# o consultar en el sitio, sin copiar nada
sudo -n docker exec cazaspam-bot python -c "import sqlite3; ..."
```

Si aun así se copia a pelo, hay que llevarse **los tres ficheros** (`.db`, `.db-wal`, `.db-shm`). Y ante un resultado sorprendente («este usuario no existe», «no hay registro de esto»), sospechar primero de la copia y comprobarlo contra la base viva antes de construir una explicación encima.

---

<a id="l43"></a>
## L43 · Horas: una sola zona para todo lo que ve una persona

El bot mezcla dos orígenes de fechas y **cada uno viene en una zona distinta**:
la base de datos y los logs guardan `time.time()` (zona del proceso,
`Europe/Madrid` aquí), y **Telethon devuelve UTC** con `tzinfo` puesto
(admin_log, fotos de perfil, creación de cuenta).

Formatearlos a pelo con `.strftime()` los mezcla en la misma pantalla: `/quienfue`
mostraba las horas del registro de administración **dos horas atrasadas** respecto
a `/recent`, y nadie lo había notado porque las dos parecen horas plausibles.
Costó tiempo real el 2026-08-23 investigando la queja de un usuario: los logs
decían 11:16 y el registro de Telegram 09:16, y parecían eventos distintos cuando
eran el mismo.

**Regla: toda fecha que se le muestre a una persona pasa por `fechas.cuando()` o
`fechas.dia()`.** Aceptan epoch, `datetime` (con o sin zona) y `date`, y devuelven
`?` ante cualquier basura, porque esto se usa dentro de avisos y una fecha rara no
puede tumbar el mensaje. Hay meta-test que barre `src/` buscando `.strftime(` a
mano; las dos excepciones (`maintenance`, que usa UTC para un NOMBRE DE FICHERO, y
`topweekly`, que ya fija Madrid) llevan el porqué escrito al lado y el test
comprueba que sigue ahí.

---

<a id="l44"></a>
## L44 · Tests que pasan en verde sin comprobar nada

Dos formas medidas en este repo de tener un test inútil que además da confianza
falsa. Las dos costaron tiempo real:

**1. Un doble con firma genérica no ejerce el camino de verdad.** Los 18 tests de
`notify_bot_overlap` estaban en verde mientras la función **no había avisado
jamás**: sus dobles eran `AsyncMock`, cuya firma acepta cualquier cosa, así que
`inspect.signature` no veía el parámetro `return_bots` y el código bajo prueba
tomaba otra rama. Un doble debe imitar **cómo se comporta el servicio real**, no
solo devolver lo que al test le conviene: el de ahora filtra los bots igual que
hace Telegram, y con el código anterior falla.

**2. Un `index()` sobre el fuente casa con comentarios y prosa.** Pasó tres
veces: buscar `verification.on_join` encontró dos comentarios antes que la
llamada; buscar `JoinChannel` casó dentro del docstring que explica que NO se
usa; y medir sangría para comprobar que algo está fuera de un bucle falló porque
estaba dentro de un `try`. Para invariantes de estructura, usar `ast` (como en
`test_borrados_agrupados`) o anclar a la llamada literal (`await x.y(`), nunca al
nombre suelto.

Y una regla de trabajo que salió de romperlo: **antes de crear un fichero de
tests, comprobar si existe.** Un `cat >` sobre `test_bot_overlap.py` borró 18
tests ya escritos; solo se notó porque el total de la suite BAJÓ en vez de subir.
El contador de `test_docs_al_dia.py` es la red que lo detecta: si el número no
cuadra al alza, algo se ha perdido por el camino.

---

<a id="l45"></a>
## L45 · Cuando llega un aviso del bot pegado sin ninguna orden

El admin reenvía a menudo un aviso del bot (un ban, un error interno, una captura
de un perfil) **sin decir qué hacer**. Eso no es «solo para tu información»: es un
encargo. Hay que **deducir el trabajo y hacerlo entero**, no preguntar qué se
quiere ni limitarse a explicar lo que se ve.

El guion, en este orden:

1. **Reproducir el hecho contra los datos reales.** Nunca de memoria ni por lo
   que parece: `moderation_log`, `seen_users` y `docker logs` del contenedor. Y
   siempre sobre la base VIVA, que copiarla a pelo se deja el WAL fuera (ver
   arriba).
2. **Distinguir las dos causas posibles**, porque llevan a arreglos opuestos:
   - **el bot no lo detectó** → falta cobertura: vocabulario, umbral, o un
     escaparate del perfil que no se estaba mirando;
   - **lo detectó y se rompió** → hay un bug, y es más urgente, porque un fallo
     así no afecta a un mensaje sino a todos los que pasen por ahí.
   El log lo dice: un `Traceback` con la hora del mensaje es la segunda.
3. **Arreglar la causa raíz, y también la clase entera.** Si un detector tenía
   un `tuple + list`, buscar ese patrón en TODO `src/` (había otro igual) y
   dejar un meta-test que impida que vuelva.
4. **Comprobar qué habría pasado sin el fallo.** Pasar el texto real por los
   detectores. Si ya puntuaba para ban, el problema era el bug y **no hay que
   tocar las listas**; añadir vocabulario «por si acaso» solo sube el riesgo de
   falsos positivos.
5. **Cerrar el ciclo**: tests que fijen el caso real con su fecha y su medida,
   docs, `docker compose restart`, commit y push.
6. **Contar qué se hizo y qué no se pudo saber.** Si un dato no está registrado,
   decirlo y **añadir la traza** que lo responda la próxima vez, en vez de
   elegir la hipótesis que mejor suena.

Un ban manual de otro admin en el aviso es una **pista de que el bot falló**, no
el final de la historia: el admin tuvo que hacer a mano lo que debía ser
automático. Hay que averiguar por qué.

<a id="l46"></a>
## L46 · Charlotte: el enlace de la bio sin `https://` y un aviso de ban manual que no dejaba ver el perfil

28-oct-2026, Windows 10. Charlotte (id 5031063111) entró a las 19:59, el bot la dio por perfil legítimo (4 fotos
subidas de una vez en enero de 2022, cuenta de 1.755 días, nombre latino) y a las 20:05 un admin la baneó a mano sin
que hubiera escrito nada. El aviso de ban manual decía «sin mensajes registrados» y no dejaba ver por qué: tras el ban,
la mención `tg://user?id=` ya no abre el perfil de quien no es miembro.

Leído después con Telethon, la bio era «Reels are ready when you are — stake1036.com/?c=tg»: un espejo del casino
Stake con código de campaña. `bio_spam` sumó 0, por dos huecos:
- `_EXTERNAL_URL_RE` solo veía enlaces con `https://` o `www.`. Ahora `_BARE_URL_RE` cuenta también `dominio.tld/ruta`;
  exige la barra para no tomar por enlace un «trabajo en Google.com» ni un correo.
- No había ninguna marca de apuestas en `bio_spam_keywords.txt`. Se añadieron por dominio o marca (`stake\d*.com`,
  1xbet, mostbet, melbet, 1win, roobet, rollbit, bitstarz, bc.game, pin-up). «stake» suelto no: es una palabra corriente
  en inglés.
- Señal nueva, `_CAMPAIGN_PARAM_RE` (`?c=`, `?ref=`, `utm_source=`…), que suma 20: quien enlaza su web no le pone un
  rastreador. Con 20 y no 30, una tienda con `?ref=` y una llamada a la acción se queda en 50: hace falta además algo del
  tema. Charlotte da 15 + 20 + 30 = 65.

El aviso de ban manual lee ahora el perfil en el momento (`_perfil_para_aviso`: fotos, bio, canal personal y si la bio
es spam para `bio_spam`) y responde con la foto de perfil (`_foto_de_perfil`, Bot API). Sin Telethon no añade nada; si
no puede leerlo, lo dice.

<a id="l47"></a>
## L47 · Repaso del 28-oct: lo que se escapaba, lo que hacen otros bots y lo que se añadió

Pedido del admin: «investiga a fondo cómo mejorar aún más el bot pero sin exagerar». Medido sobre la base viva, 60 días
(unas 900 acciones):
- Los bans manuales (del dueño y de otros admins) que el bot se dejó ya estaban cubiertos por arreglos posteriores
  (María Casilla, Elxufas, Mila, Charlotte en L46); el único sin regla era «Mahmoudㅤ» (relleno invisible U+3164 en el
  nombre y «Your use What are its specifications?»). Nombres con relleno invisible en la base: 1 de 1.077. No compensa un
  detector.
- La verificación expulsó a 251 sospechosos; ninguno volvió a entrar ni escribió después. Sin falsos positivos a la vista.
- `learned_similarity` marcó 73 veces a veteranos (Ulises, Molkio…) con score 50 (Bayes), siempre salvados por la
  confianza; dejó de pasar el 22-oct. Sobre los mensajes de veteranos de la última semana da 0 positivos.
- Primeros mensajes idénticos de cuentas distintas en toda la historia: 1 (apuestas en chino), ya cazado. Reportes con
  @admin: 0.

Lo que hacen otros (investigado: `umputun/tg-spam` README y `lib/tgspam/detector.go`, CheeseSpamBot, `Priler/samurai`):
espaciado anómalo, alfabetos mezclados en una palabra y normalización de invisibles ya los cubre `desofuscar.py`;
avalanchas, `antiraid.py`. Se eligieron tres, con el OK del admin:
- **Botones en el aviso de ban manual** (`mban:all` / `mban:here`): Charlotte hubo que extenderla a todos a mano.
- **`oleada`** (de `--duplicates` de tg-spam): coseno ≥ 0,9, ≥ 40 caracteres y 6 palabras, en 1 h, solo para quien está
  en sus primeros mensajes. 35 puntos.
- **`calentamiento`** (de `--max-short-msg-count`): fuera de la ventana de primeros mensajes, entrada vista hace ≤ 7 días,
  ≤ 8 mensajes, ≥ 2 previos de ≤ 3 palabras en 24 h y un @ o enlace de Telegram de fuera ya puntuado. 25 puntos. Es
  una hipótesis sin datos que la midan: si empieza a aparecer en `moderation_log` junto a acciones dudosas, se baja.

Descartados por ahora: umbral de denuncias de miembros (0 reportes en la base), clasificador transformer local (no hay
modelo en español y el N100 no va sobrado), y el veto de IA con contexto (gasta API y saca texto del servidor).

<a id="l48"></a>
## L48 · Simulación del 29-oct: `calentamiento` expulsaba a gente normal y una red de reclutamiento no daba nada

Pedido del admin: «haz una simulación realista». Se pasaron conversaciones completas por `on_chat_member`, `on_message` y
`on_manual_ban_callback` con el código de `src/`, una copia de la copia nocturna de la base (muestras aprendidas, ajustes
por chat), updates en el formato exacto de la Bot API, el reloj avanzando de verdad entre mensajes (entrada, «hola» a
los 5 min, el enlace a los 50) y sin red: Telegram era un doble que apuntaba cada llamada, CAS y lols contestaban «no
fichado», Telethon apagado y el `.env` real sin cargar.

Dos fallos:
- **`calentamiento` con cualquier @ o enlace.** «buenas», «gracias!!», «ok» y luego «yo lo pregunté en
  t.me/WindowsAyuda y me ayudaron» daba 50 + 25 = 75: expulsión de una persona normal, cuando sin la señal era silencio.
  Con un @ la señal no cambiaba nada (40 + 25 sigue siendo silencio). Ahora solo suma ante una invitación privada
  (`t.me/+…`, `t.me/joinchat/…`, `calentamiento.es_invitacion`); un grupo público o un @ no cuentan. Hay test.
- **Reclutamiento sin vocabulario de oferta.** «busco 5 personas serias para un proyecto online, se gana entre 200 y
  300 euros al día desde el móvil, interesados escribidme por privado» daba 0: cifra periódica (25) + primer mensaje
  (15) = 40 < 60, y el «escribidme por privado» no cuenta sin `has_work`. Se añadieron a `commercial_work.txt` (y a
  `_DEFAULT_WORK`) «busco N personas serias/responsables/para trabajar», «se busca(n) N personas» y «gana… desde el
  móvil»: ahora da 90 (expulsión) y, con `oleada` en la segunda cuenta, 125 (ban). Medido antes sobre 633 mensajes
  legítimos de la base: 0 coincidencias. Se descartaron «interesados», «con ganas» y «trabajar desde casa» sueltos (los
  dice quien no ofrece nada), con test.

Lo que salió bien: los botones `mban:` (4 de 4 grupos y «Ya estaba baneado» al repetir) y `oleada`, que solo sumó 35 a
dos personas que pegaron el mismo error de Windows, sin acción.

El banco de pruebas quedó en `scripts/simular.py`, con la acción esperada de cada escena, y la suite lo pasa con
`--vacia` (`tests/test_simulacion.py`, en un proceso aparte porque cambia `time.time` y bloquea la red). Con
`MUTE_SCORE=45` falla en las dos escenas del @, que es lo que tiene que hacer.

<a id="l49"></a>
## L49 · Helen, Gloria y Brook: una red con el mismo enlace privado en la bio y 40 puntos cada una

El admin vio el 31-oct a «Helen» en Domótica: foto de modelo, sin @ y en la bio «Get inspired, then go. Cursway →
t.me/+3JVb6dw6WbI0ODk6». Había entrado a las 05:25, no escribió nunca y seguía dentro (muda por la verificación, pero
visible en la lista de miembros, que es lo que busca la red). Una muestra de 33 bios de quien nunca había escrito en
Domótica sacó dos más con el MISMO enlace: Gloria («Holidays made simple. Cursway → …», entró el 29) y Brook («Find
warm seas and good flights → …», el 28). Las tres: nombre suelto en inglés, sin apellido ni @, 4 fotos subidas en el
mismo minuto de dic-2021 o ene-2022 (por eso `photos_batch` las perdonaba: cuenta de más de un año) y una entrada cada
uno o dos días, que no es una oleada.

Por qué no saltó: `bio_spam` daba 40 por el enlace privado y nada más (sin emojis, sin palabras de spam, sin las frases
de llamada a la acción que conoce) y el umbral es 60. Además el repaso de recién llegados descargaba la bio para mirar el
canal personal y no la pasaba por `bio_spam`.

Lo que se añadió, probado con las tres bios reales antes de banearlas:
- **Red**: cada enlace privado de una bio se apunta en `bio_enlaces` (enlace, cuenta). Si otra cuenta lo lleva suma 15;
  si son dos o más, 30. El código del enlace distingue mayúsculas. Mirar dos veces a la misma cuenta no cuenta como red.
- **Flecha al enlace** (`→ ➡️ 👉 👇 ⬇️ » >>` pegada a un enlace) cuenta como llamada a la acción (el mismo +15 que las
  palabras, no se suma dos veces). Los dos puntos no: «Web: https://…» es lo normal. Una flecha sin enlace detrás, tampoco.
- Con eso, Brook (la primera) se queda en 55; Gloria, con la red de una cuenta, 70; Helen, 85; y Brook, al volver a
  mirarla el repaso, 85. Dos conocidos con el mismo grupo privado en la bio y nada más dan 55: no basta.
- El repaso de recién llegados pasa la bio por `bio_spam`, con la base, y banea igual que el join. Los cuatro que miran la
  bio de una persona (join, repaso, `/scan` y aviso de ban manual) pasan `db` y `user_id`: lo fija un test con `ast`.


El mismo día, a las 18:44, entró en Windows 10 una cuarta cuenta de la red («Waves, water temp, flights. Cursway → …»)
y el bot la baneó al segundo de entrar, con 85 puntos (la red ya sumaba 3 cuentas más).

**Barrido en seco de los 4 grupos** (31-oct, con el OK del admin; ni banea ni escribe en la base): 6.534 miembros sin
admins, leídos uno a uno con `GetFullUser` (la bio no viene en la lista de miembros) con una copia de la sesión. Listar
1.000 miembros cuesta 0,7 s; cada bio, ~1 s con 1 s de pausa. En 6.534 llamadas hubo un solo FloodWait, de 6 s, tras
125; con la pausa a 2 s ya no hubo más (unas 4 horas en total). Un `docker compose restart` mata lo lanzado con
`docker exec`, así que el barrido se reanuda pasando por stdin los ids ya hechos.
- 703 bios, 67 con algún enlace y 10 con enlace privado. El detector nuevo marca 7 cuentas y el viejo, 5. **Ninguna de
  las 7 ha escrito nunca** y todas estaban silenciadas hasta 2038; de quien ha escrito alguna vez no marca a nadie. Las
  3 personas con un enlace privado y nada más se quedan en 40.
- Una quinta cuenta de la red de Helen (Windows 11, 4 fotos en el mismo minuto) y otra red de 5 cuentas «my blog 18+»
  con el mismo enlace privado, en Domótica desde sep-2025: el viejo ya cazaba 4 con 70, pero el bot no tenía su entrada
  y no las había mirado nunca. La quinta solo cae por la red.
- **1.982 miembros no constan en `seen_users`**: entraron antes que el bot o su entrada no llegó (la quinta de la red
  entró el 29-oct, según Telegram, sin rastro en la base). El repaso de recién llegados no los ve; solo un barrido sí.
- Sin cazar: 3 cuentas con el mismo canal PÚBLICO de «señales» de trading en la bio (sin red posible: el canal público
  lo enlaza también gente normal, p. ej. un admin de comunidad) y un referido a bot con el propio id (`?start=<id>`).

Con el informe, el admin mandó banear las 7 y, por su criterio, las 3 de «señales» (`manual_admin_ban`). Antes de
banear se releyó cada bio, así que los dos enlaces de red quedaron apuntados (5 cuentas cada uno). El ban solo entró
en el grupo donde estaba cada una: en los otros, la Bot API responde `Participant_id_invalid` a quien no ha visto nunca.
Quedan en `banned_users`, y si entran en otro grupo el join las vuelve a banear.

**Barrido semanal** (`barrido_bios.py`, sábado 11:00): lee la bio de quien no está en `seen_users` ni se ha leído ya
(`barrido_bios`), 400 por pasada a 2 s (~15 min; los ~2.000 de partida salen en cinco semanas) y para con un FloodWait
de más de 60 s, el que Telethon no espera solo. No banea: lo que caza `bio_spam` va al privado con los botones de la
revisión de sospechosos (`susrev:`, suena: pide decisión) y queda un `noop` en `moderation_log`. Una bio con enlace
privado que no llega al umbral no se da por leída: la primera cuenta de una red se queda en 55, y cuando aparece la
segunda, a la semana siguiente salta también (lo fija un test).

<a id="l50"></a>
## L50 · Dos veteranos con la bio de spam tras años callados: cuentas robadas y destinos que se aprenden

El informe del barrido (L49) llevaba dos cuentas que sí habían escrito en Domótica: «BITNEST https://bitnest.me/QSZPR»
(8 mensajes, todos del 20 al 22-dic-2022) y «付费广告 https://t.me/ZOGJ001» («publicidad de pago»; 25 mensajes, del 28 y
29-dic-2019). El admin las vio el 1-nov: cuentas robadas. Nadie las había mirado, porque el perfil solo se lee al entrar,
en los 7 días siguientes y con el primer mensaje, y el barrido solo leía a quien no estaba en `seen_users`. Se banearon
con su OK, sin aviso en el grupo (llevaban años sin escribir).

Lo que no sirvió, medido antes de proponerlo: el admin vio un aviso de phishing al abrir `bitnest.me`, pero desde el
servidor la página carga sin aviso (HTTP 200, título «BITNEST»), el DNS de seguridad de Cloudflare (`1.1.1.2`) y el
familiar (`1.1.1.3`) la resuelven normal y Google Safe Browsing la da por limpia. Un comprobador de dominios no la habría
cazado; se descartó. Banear «cualquier t.me en la bio», tampoco: en el barrido, 9 veteranos legítimos lo llevan.

Lo que se hizo, con lo que decidió el admin:
- **Destinos fichados** (`destinos.py`): los enlaces de un ban con evidencia de spam quedan fichados por destino concreto
  (dominio, `t.me/canal` o invitación; `joinchat/X` y `+X` son la misma) y nunca una plataforma compartida. Suman 45 en
  `bio_spam` (con la web más barata, 15, llega justo a 60: la bio de BitNest) y cuentan como `url_blocklist` en mensajes.
  Un ban manual a secas no ficha (puede ser por insultar) y al desbanear se olvida lo fichado de esa cuenta.
- **Cuenta robada** (`cuenta_robada.py`): el barrido relee ahora a todos cada 90 días. Un veterano (≥3 mensajes, sin warns)
  con la bio de spam y que lleva ≥90 días sin escribir según Telegram se banea en todos los grupos, con un aviso de 24 h en
  el grupo («si os escribe por privado, no le hagáis caso; si es tu cuenta, escribe a @admin») y el privado con «Bien
  baneada / Desbanear». Si escribe a menudo o no se puede saber cuándo escribió, solo se avisa: su propio canal en la bio no
  es una cuenta robada. La mayoría de los veteranos se importaron del historial: 5.816 de 5.941 no tienen `last_msg_ts`,
  así que la fecha se pregunta a Telegram, una llamada y solo para quien ya ha dado positivo.
- La bio en un alfabeto que el grupo no permite y con un enlace también da positivo en el barrido («付费广告» se quedaba en
  25 en `bio_spam`). Los enlaces se quitan antes de medir: sus letras latinas bajaban la proporción por debajo del 70 %.
- El barrido lee también la ficha del grupo o canal que enlaza la bio (`link_reader` + `link_target`, lo mismo que con los
  enlaces de los mensajes, sin entrar en él). Los enlaces se pasan tal cual: las invitaciones distinguen mayúsculas, así
  que la clave en minúsculas de `destinos` no sirve para leerlas.

<a id="l51"></a>
## L51 · Versiones, `update.sh` y la imagen para ARM: que otros la monten y la mantengan al día

El admin (1-nov-2026) quiere que el código lo aproveche cuanta más gente mejor y que sea fácil de integrar, con
actualizaciones opcionales o automáticas. Hasta entonces no había versiones (el CHANGELOG lo decía a propósito: «servicio
en producción continua») y quien instalaba seguía `main` con `git pull`: se llevaba cada commit el mismo día, también los
que salían con la suite en rojo (0914fa6), sin aviso de que hubiera algo nuevo ni vuelta atrás si no arrancaba.

Lo que eligió, con sus razones:
- **Dos canales.** `main` es lo que corre en la instalación de referencia; `stable` apunta a la última versión
  (`vX.Y.Z`, SemVer), que sale cuando el cambio lleva ≥48 h en ese bot sin errores. La v1.0.0, también tras 48 h.
- **`update.sh`** sirve para las dos formas de instalar (clon de git o imagen publicada): copia la base (`VACUUM INTO`, a
  `data/backups/preupdate-*.db`, 3 copias; con el prefijo `antispam-` la rotación diaria las habría tomado por las más
  recientes y se habría comido las diarias), recrea el contenedor y da por buena la versión si el latido
  (`data/heartbeat`) llega ≥31 s después de arrancar: dos latidos, o sea que pasó el arranque. Si no, vuelve a la anterior
  (`git reset --keep` o reetiquetar la imagen vieja) y apunta la versión en `.update-failed` para que la noche no la
  repita. Si tampoco arranca la anterior, avisa por Telegram con el token por stdin (`curl -K -`), nunca en la línea de
  órdenes. `--auto` (temporizador de systemd, 04:00 + hasta 1 h al azar) solo en `stable` y sin saltar de versión mayor.
  En la carpeta de producción no se usa: va por `main` y dice «ya tienes la última».
- **El bot avisa** (`actualizaciones.py`, `UPDATE_CHECK`, encendido): una consulta anónima al día a la API de GitHub, un
  privado silencioso por versión. Antes de reiniciar, `update.sh` deja `data/update-pending.json` y el bot que arranca
  cuenta si se quedó la nueva o volvió a la anterior. Se escribe con `exec` dentro del contenedor (uid 10112): desde el
  host, `data/` no es escribible ni con Docker ni con Podman sin root. La pregunta «¿salen mis datos?» del README y de la
  web lo menciona.
- **Imagen para amd64 y arm64** (Raspberry Pi con sistema de 64 bits), publicada por GitHub Actions en
  `ghcr.io/yonaesp/cazaspambot` con cada etiqueta y cada lunes con los parches del sistema base (`no-cache`, por el
  `apt-get upgrade`). Las acciones van fijadas por SHA: una etiqueta se puede mover a otro código; un SHA, no.
  La imagen lleva `config/` (sin `custom/` ni las bienvenidas de cada grupo); `docker-compose.image.yml` usa `:1`.
- **CONTRIBUTING y SECURITY** (con el aviso privado de vulnerabilidades de GitHub), sin plantillas de issues ni CI.

Trampa que cazó el test: `def f(ruta=PENDIENTE)` fija el valor al definir la función, y un `monkeypatch` del módulo no
llega. Se resuelve al llamar (`ruta or PENDIENTE`). Cómo se publica una versión y cómo se escribe hacia fuera (notas,
listas, PR ajenos): skill `publicar`.

## L52 · ZERO: los «Posts» del perfil, un escaparate con OCR que el bot no miraba

1-nov-2026, Windows 11: «𝐙𝐄𝐑𝐎» (@zerotrace505) entró a las 21:36:45, la verificación lo marcó sospechoso y la pasó en
6 s, no escribió nada y a las 21:38:40 otro admin lo baneó a mano. Con el aviso del ban manual el admin pegó una captura
de su perfil: en la pestaña «Posts», carteles de «Recuperación de fondos», «Alerta de estafadores», «Quieres saber si tu
pareja te engaña», un WhatsApp con código OTP. Bio vacía, sin canal y nombre normal: nada de lo que el bot miraba. Pidió
«implementar el OCR a los posts de los usuarios».

Lo comprobado antes de escribir nada, leyendo sus posts con la cuenta secundaria:
- Los «Posts» son las historias que se dejan fijadas: `stories.getPinnedStories`. `GetFullUser`, que ya se pedía por la
  bio, trae `stories_pinned_available`: quien no tiene no cuesta ni una llamada. Ni la lista ni la descarga cuentan como
  vista (eso es `incrementStoryViews`/`readStories`).
- 12 de sus 15 posts en 0,09 s; cada foto (32-153 KB) en 0,05-0,23 s y su OCR en 0,3-2 s. Las miniaturas de los vídeos
  (3-15 KB) no dieron texto legible: de un vídeo cuenta solo el pie.
- El pie solo ya lo delataba («La recuperación de dinero es segura», «Vincula WhatsApp a tu dispositivo y espía»,
  «Espionaje🎭»), y el OCR añadía «NUESTRO SERVICIO · Recuperación de estafas de criptomonedas…» y «COMUNICATE CON
  NOSOTROS».
- Pero pasados post a post por los detectores de mensajes (`commercial_ad`, `investment_scam`, `offplatform_contact`)
  **ninguno puntuaba**: cada pie es una frase corta y suelta. Juntos, `commercial_ad` daba 60 y por las mayúsculas. Pasar
  OCR a los posts no bastaba: hacía falta juzgar el CONJUNTO, como con la bio.

Lo que se hizo:
- `posts_reader.py` lee 10 posts (pie, URL de las pegatinas de enlace y OCR de las fotos). El OCR de cada post se
  recuerda por (persona, post) y la lectura entera, 1 h.
- `detectors/posts_perfil.py` (`posts_spam`), molde de `investment_scam`: servicios ilegales en ≥2 posts distintos 60
  (uno, 30), ofrecerse a terceros 40, garantizar que se recupera el dinero estafado 45 (ancla estructural; su trozo no
  cuenta además como vocabulario, L33). Umbral 100; ninguna señal llega sola. El vocabulario es el de `bio_spam` y
  `commercial_ad` (sin lista nueva); «hacker», «hacking» o «hackeo» a secas no cuentan: en grupos de informática salen
  en memes y en cursos de hacking ético.
- **Nunca en la ruta de un update**: con OCR son segundos y PTB procesa los updates de uno en uno. El join y el primer
  mensaje lanzan `recien_llegados.revisar_posts_aparte` con `create_task` (espera 5 s para no dejar publicada una
  bienvenida de alguien ya baneado) y el repaso de recién llegados los mira con su presupuesto. Test con `ast`:
  `posts_reader.leer` solo se llama desde `recien_llegados`. `/scan` solo dice si los hay. El barrido semanal de bios no
  los lee (600 perfiles con OCR por pasada no compensan).
- No es reportable a Telegram (regla 9) hasta ver qué caza.

Medido el 2-nov-2026 antes de activarlo, leyendo con la cuenta secundaria a 524 cuentas: las 244 baneadas en 30 días y
las 280 no baneadas con actividad en 30 días (2 s entre cuentas, sin un solo FloodWait). Tienen Posts 12 baneadas (4,9 %)
y 22 no baneadas (7,9 %), una de ellas ZERO (al medir, su ban manual aún no estaba en `banned_users`).
- Con el vocabulario de partida cazaba a ZERO (145) y se quedaba en 45-70 con tres baneadas de la misma familia
  (hackeo de cuentas, «recuperación», espiar a la pareja). Con las frases que llevaban de verdad, añadidas a
  `bio_illegal_services.txt` («recuperar tu dinero», «Recuperar Facebook», «WhatsApp HACKEADO», «Pirater WhatsApp»,
  «¿Está su pareja mintiéndole?», «hacking/Recovery»), suben a 100, 105 y 100 sin tocar los umbrales. Las otras 9
  baneadas tenían fotos normales o un anuncio de otra cosa (un taxi): eso no es de este detector.
- De las 21 legítimas con posts, ninguna da ni una señal suelta (0 puntos todas).
- Las tres están en los tests con su texto (sin identificadores) y ZERO, en la escena de `scripts/simular.py`.

---

<a id="l53"></a>
## L53 · Bots invitados: un spam que publica un bot que ni siquiera está en el grupo

5-nov-2026, Domótica/Alexa. A las 16:10:58 una cuenta nueva escribe solo «@xcb1cv5fdbot @dsfsfds56bot @cxvxcrfdsfbot».
El bot la banea a las 16:10:59 por mencionar cuentas de fuera (130). Ella misma borra su mensaje ese segundo. A las
16:11:01 aparece el mensaje de @dsfsfds56bot y a las 16:11:07 el de @cxvxcrfdsfbot: el mismo anuncio en chino (billetes
falsos «que pasan la máquina», prostitución, blanqueo) con diez botones a un mismo `t.me/…`. La sonda que limpia tras un
ban se llevó el primero a las 16:11:02 (por los botones) y paró tras tres ids vacíos; el segundo llegó cinco segundos
después y se quedó en el grupo hasta que un miembro avisó con @admin a las 21:47.

Lo que se comprobó con la cuenta secundaria, solo leyendo:
- Ninguno de los tres bots es miembro del grupo y el registro de administración no tiene ni una entrada suya (ni entrada
  ni invitación). Los mensajes llevan `guestchat_via_from` = la cuenta baneada: son **bots invitados**, una función de la
  Bot API 10.0 (PTB 22.8 ya trae `Message.guest_bot_caller_user`, `Update.guest_message` y `answer_guest_query`). Se
  menciona el bot en un grupo cualquiera, Telegram le pasa la llamada y el bot contesta allí mismo. No hay ningún permiso
  de grupo para apagarlo (ni en los `ChatBannedRights` de MTProto ni en los `ChatPermissions` de la Bot API).
- Es el único caso en 30 días en los cuatro grupos.
- No se sabe si la Bot API entrega a los demás bots del grupo el mensaje de un bot invitado: la ruta de bots
  (`_moderate_bot_message`) no dejaba traza cuando no encontraba nada y solo mira URL fichadas y anuncios (L40), así que
  «no lo vio» y «lo vio y lo dio por limpio» no se distinguían.

Por qué la cuenta secundaria no lo pilló: no lee los mensajes de los grupos, a propósito (Telethon solo para lo que la
Bot API no puede). Y no era un reenvío: es el mensaje propio del bot.

Lo que se hizo (`bots_invitados.py`), sin depender de esa duda:
- Si el mensaje baneado mencionaba bots, la sonda vuelve a pasar a los ~8 y ~33 s, sin repetir lo ya visto, y banea con
  `bot_invitado` (sin frase pública ni reporte) lo que publicaron ESOS bots. Solo si el bot no es miembro del grupo: un
  bot de la casa que el spammer mencione (el de warns) no se toca, y si no se puede saber, tampoco.
- Si la respuesta llega por la Bot API y quien la llamó ya está baneado, lo mismo, y queda la traza
  `bot invitado @… llamado por …` en cualquier caso: la primera vez que salga dirá si la Bot API los entrega.
- Llamar a un bot no es spam por sí solo: si quien lo llama no está baneado, el mensaje del bot sigue la ruta de bots de
  siempre.

Ese mismo día, a la vista de esto, el admin decidió la regla general: **«debería de banear a cualquier bot que escriba
directamente si no ha sido añadido por un admin ese bot al grupo […] y si el bot nuestro no lo detecta solo, la cuenta
secundaria real de MTProto debería»**. Lo que se cambió:
- Al entrar, un bot añadido por alguien que no es admin de ese grupo se banea (`bot_no_autorizado`); lo que añade un admin
  se queda. Antes se expulsaba a todo bot, también al de un admin, y se le pedía volver a añadirlo.
- Al escribir, un bot que no es miembro se banea lo llame quien lo llame (antes, solo si quien lo llamó estaba baneado).
  Un bot miembro sigue la ruta de bots de siempre: quién lo añadió solo se sabe al entrar (la Bot API lo da en el
  `chat_member`; MTProto no guarda quién invitó a un miembro normal, y el registro de administración solo guarda 48 h).
- La cuenta secundaria mira los mensajes nuevos de los grupos moderados (`telethon_bridge._attach_bots_ajenos`): el de una
  persona se descarta sin ninguna llamada y solo el de un bot pasa a la misma regla. Es lo único que lee en directo.
- Los dos bans son solo de ese grupo. Federados, un bot legítimo que un miembro invocase caería también en el grupo
  donde lo metió un admin y quedaría en la lista federada, que lo rebanearía al entrar.
- «Algo que no permita a los bots escribir»: para los invitados no existe (ni en `ChatBannedRights` ni en
  `ChatPermissions`). Para los que añade un miembro, sí: quitar a los miembros el permiso «Añadir miembros».

Trampa cazada antes de desplegar: en un grupo, lo que se manda en nombre de un chat (un admin anónimo, un canal)
llega por la Bot API con un remitente FALSO que es un bot y no es miembro (`@GroupAnonymousBot`, `@Channel_Bot`; PTB lo
documenta como compatibilidad hacia atrás). `on_message` solo desviaba a la ruta de canales los mensajes sin `from`, así
que estos iban a la ruta de bots desde siempre (sin consecuencias: 0 acciones registradas sobre esas cuentas); con la
regla nueva se habría baneado al bot de los admins anónimos y borrado sus mensajes. Ahora se desvía por `sender_chat` y
esas cuentas (y 777000) no se tocan nunca.

Lo que sigue sin hacerse: banear por el texto en otro alfabeto de un mensaje (los alfabetos solo deciden en el nombre,
la bio y el canal).

---

<a id="l54"></a>
## L54 · Grupos con temas: un @admin que enlazaba otro tema y llegaba dos veces

5-nov-2026, Domótica/Alexa, un grupo con temas («categorías»). A las 18:50:28 un miembro escribe «@admin» en General, sin
responder a nada; justo encima estaba el anuncio de un bot invitado (L53). El admin dijo que el aviso le llegó «muy tarde» y
que «Ir al mensaje» le llevaba a un mensaje de otra categoría: «quizás este bug es por que no estaba previsto para esto,
debemos estar al día en estas cosas siempre».

Lo que pasó, comprobado con el log y leyendo los mensajes con la cuenta secundaria:
- Sin respuesta, `admin_report` suponía que lo reportado era `id - 1` (451505). En un grupo con temas los ids son del grupo
  entero: el 451505 era un mensaje del propio avisador de las 18:11, en otro tema. El spam era el 451503.
- El privado salió a las 18:50:28, en el mismo segundo. A las 21:47:29 el miembro EDITÓ su «@admin» (sin cambiar el texto),
  `on_edited_message` lo pasa por `on_message` como si fuera nuevo y el bot repitió la confirmación en el grupo y el
  privado. Ese segundo aviso es el que llegó «tarde».
- Nada en `src/` sabía de temas. En un tema la Bot API pone en `reply_to_message` el mensaje que creó el tema
  (`forum_topic_created`) aunque no se responda a nada, así que `/warn`, `/ban`, `/spam`, `/legal` y `/scan` sin responder
  iban contra quien abrió el tema, y `dormant_bot_mention` no saltaba nunca dentro de uno. Y lo que el bot publicaba a
  raíz de un mensaje (el resultado de `/scan`, el warn, el antiflood, el aviso de permisos) caía en General.

Lo que se hizo (`temas.py`): `respuesta()` (y un test con `ast` que prohíbe leer `.reply_to_message` fuera de ahí), `hilo()`
para publicar en el tema del mensaje, y `tema_mtproto()` para saber de qué tema es un mensaje leído con la cuenta
secundaria. El @admin sin respuesta busca el anterior DEL MISMO tema que no sea del avisador ni del bot; sin cuenta
secundaria, `id - 1` solo en un grupo sin temas. El privado sale siempre (antes, si la copia fallaba, se perdía también el
aviso), y si no se sabe qué se reporta enlaza al propio @admin, que está en su tema con lo reportado encima. Una edición de
un @admin ya registrado no repite nada. El agradecimiento sale en el tema del @admin (`admin_reports.thread_id`).

Trampa al probarlo: los tests viejos usan `MagicMock` como mensaje, que contesta a cualquier atributo; con `bool()` y
`is not None`, todo parecía un tema y 11 tests cayeron. `es_tema()` compara `is True` y el inicio de tema se reconoce por
el tipo de PTB (`ForumTopicCreated`): es lo correcto también con un mensaje real.

## L55 · El aviso de ban que no llegaba: la limpieza borraba el mensaje antes de copiarlo

Caso (7-nov-2026, 04:45, Windows 11): «Chelsea» (8686388890), que había entrado el día antes, escribió su primer
mensaje (61715) mencionando a @amsoslbot, @ybjsibot y @tbjsibot. Los tres contestaron como bots invitados (61716-61718).
El bot la baneó por `external_mention_or_link` (130) y baneó a los tres bots por `bot_invitado`. Al admin le llegaron los
tres avisos de los bots y no el de ella, y preguntó: «¿no podemos ver quién los mencionó?».

Lo que pasaba, desde el 26-sep (L12): `_apply_action` audita en `moderation_log`, banea con `federate_ban`, y después
copia el mensaje al privado, manda el aviso y borra el mensaje. Pero `federate_ban` acaba retirando los mensajes del
baneado (`mensajes_recientes` ∪ `moderation_log`), y el que se estaba juzgando ya estaba en `moderation_log`: se borraba
antes de copiarlo. La copia fallaba («Message to copy not found») y, como la copia y el aviso iban en el mismo `try` con
un `log.debug`, el aviso se perdía sin rastro. Solo quedaba un `delete_message fallo: Message to delete not found`. En la
última semana, 6 de 6 bans decididos sobre un mensaje; los de perfil (sin mensaje) y los `solo_aqui` sí avisaban. Los
tests no lo veían: sus dobles copiaban cualquier cosa.

Lo que se hizo:
- `federate_ban(..., conservar=(chat_id, message_id))`: la limpieza deja ese mensaje, que `_apply_action` copia y borra.
- La copia y el aviso, en `try` separados y con `log.warning`: si la copia falla, el aviso sale igual.
- Aviso de bot invitado: «🗣 Lo llamó: <nombre enlazado> (id)» (`_linea_llamante`, del payload `llamado_por` y
  `seen_users`), «Baneado (solo en este grupo)» cuando el ban no se federa (también con la federación apagada) y el
  nombre del grupo enlazado cuando llega por la cuenta secundaria sin título (`_chat_del_aviso`, de `bot_chats`).
- `tests/test_aviso_accion.py`, con un doble de Telegram en el que lo borrado ya no se puede copiar ni borrar; con el
  arreglo quitado, el test del caso real falla.

De paso quedó resuelto lo que L53 dejaba abierto: la Bot API SÍ entrega los mensajes de un bot invitado (las dos trazas,
`(cuenta secundaria)` a las 04:45:03,9 y `(Bot API)` a las 04:45:04,3; `marcar` evitó actuar dos veces).

## L56 · Adelantarse a los bots de spam, y comprobaciones que se ejecutan solas

Pedido del admin (7-nov-2026), tras L55: «si alguien mencionó a esos bots directamente se banee a esa persona y a los
bots mencionados antes de que lleguen incluso a escribir […] y usa hooks y scripts que revisen que el código está
perfectamente programado».

**Lo que no se puede**: adelantarse a la PRIMERA llamada. El bot invitado contesta en cuanto Telegram le entrega la
mención, a la vez que nos llega a nosotros (7-nov: llamada 61715 y respuestas 61716-61718 en el mismo segundo), y para
banear a un bot hace falta su id, que una mención no trae (resolverlo es `contacts.ResolveUsername`, el que da FloodWait).

**Lo que sí** (reutilizando `destinos`, la confianza y la ruta de bots invitados):
- Un bot invitado con señales de spam (`handlers._señales_bot_de_spam`): ya fichado; nombre o texto en un alfabeto que el
  chat no permite; la misma persona llamó a ≥2 bots en 2 min (`bots_invitados.anotar_llamada`); o quien lo llamó ya está
  baneado. Ninguna mira el tema: son las del caso real. Entonces (`_bot_de_spam`): se ficha como `t.me/<bot>` (una
  mención y un enlace al bot cuentan igual), se banea en todos los grupos moderados donde no es miembro
  (`bot_de_spam_preventivo`, auditado por grupo, en shadow solo se apunta; donde lo metió un admin se queda) y quien lo
  llamó se banea si su confianza es < 40 (`llama_bot_de_spam`, una vez aunque conteste más de un bot).
- Mencionar un bot fichado es `bot_fichado` (100) en `url_blocklist`. No es regla dura: un veterano que avisa «cuidado
  con @x_bot» no cae. La ruta de bots miembro no lo mira (un bot de moderación que cita al spammer no es spam).
- Un ban por contenido ficha los @bots que mencionaba (`destinos.aprender_bots_de_ban`, `REGLAS_QUE_FICHAN_BOTS`).
- `BOTS_CONOCIDOS` (los de `dormant_bot_mention`, ahora compartidos) nunca se fichan. Desbanear el bot lo olvida.
- Medido antes de activarlo: en 7 días, las únicas menciones de `@…bot` en `mensajes_recientes` eran los seis bots de
  spam (5 y 7-nov); ninguna persona legítima mencionó un bot.

**Comprobaciones que se ejecutan solas**:
- `ruff.toml` añade `B`, `ASYNC`, `RUF006` y `PLE`. Cazó un `lstrip("www.")` en `external_mention` (la misma trampa que ya
  documentaba `url_blocklist`: quita letras sueltas, no el prefijo), sets con repetidos y un espacio de ancho cero sin
  escapar.
- `tests/test_meta_avisos.py` (ast): ningún `try` con copia y aviso juntos (encontró otro: el aviso de modo shadow),
  `federate_ban` antes de copiar lleva `conservar=`, y «sincronizado en todos los grupos» solo con `_se_federa`. Pasados
  sobre el código de antes de L55, cazan sus dos fallos.
- `scripts/verificar.sh` lo junta todo. Lo lanzan el pre-commit (`.githooks/pre-commit`, con `core.hooksPath`) y el hook
  Stop de Claude Code (`.claude/settings.json`), que no deja dar un turno por acabado con la suite en rojo si el código
  cambió desde la última pasada en verde; el PostToolUse pasa ruff a cada fichero editado. En su primera pasada, el Stop
  ya cazó las cifras de tests desfasadas en los README.

## L57 · Auditoría del 7-nov: lo que no funcionaba como decía el CLAUDE.md

Pedido del admin (7-nov-2026): «haz un audit completo de todo el código para revisar que todo funciona como debe […] que no
se nos pase nada como lo de antes». Lo hizo un agente Opus (solo lectura, ~1 h, con reproducciones contra un doble fiel
de Telegram y medidas en la base viva). Lo confirmado y arreglado, cada uno con su test en `tests/test_auditoria_l57.py`:

1. **Cualquier «@admin» saltaba todos los detectores**: `on_message` atendía el reporte y hacía `return` antes de juzgar
   nada, así que «@admin 🔥 packs t.me/+XXXX» de una cuenta nueva pasaba entero. Ahora solo un aviso limpio
   (`_aviso_admin_limpio`: sin enlaces, sin otras menciones, sin reenvío, botones ni vía bot, ≤400 caracteres y, quitado
   el propio @admin, en un alfabeto permitido) toma el atajo; lo demás se juzga como cualquier mensaje. Sin explotar aún.
2. **`reaction_farming` copiaba y borraba el mensaje de OTRA persona**: le pasaba a `_apply_action` el mensaje al que se
   reaccionó. Ahora actúa sin mensaje. Activo pero sin saltar nunca (155 reacciones en 30 días).
3. **`link_target_spam` y `external_quote_channel` muertos en producción**: con `MODERATED_CHAT_IDS` vacío,
   `cfg.is_moderated` dice que sí a cualquier chat, y se pasaba como filtro de «grupo propio»: todo destino se descartaba.
   Además Telethon da el id crudo (positivo) y los grupos se guardan con el de la Bot API (`-100…`), y lo cacheado no pasaba
   el filtro (la primera lectura se descartaba y la segunda no). Arreglado con `_se_modera`, `link_reader._id_bot_api` y
   `_es_propio` también para la caché. 0 disparos desde que existen: conviene mirar las trazas «destino de enlace» unos días
   (`link_target_spam` es regla dura).
4. **Los botones «Legítimo/Spam» aprendían del último mensaje de la persona** (`last_msg_text`), no del revisado: en 4 de
   5 revisiones de la base ya era otro. Ahora `mensaje_reciente(chat, msg_id)` del mismo autor, o nada.
5. **El ban local por warns acababa federado**: `is_banned` no miraba `federated`. Latente (los 957 bans vigentes son
   federados). `is_banned` y la reconciliación nocturna, solo federados.
6. **`BadRequest` se trataba como «red transitoria»** en `_on_error` (en PTB hereda de `NetworkError`): un «Can't parse
   entities» no dejaba traceback ni aviso. El mismo fallo mudo de L55.
7. **«Levantar» en el aviso de readmisión** desbaneaba a mano y no olvidaba lo aprendido; ahora `unfederate_ban`.
8. **Bans sin auditar o auditados después de borrar**: /spam, el botón «Banear» de sospechosos, el límite de warns, la ruta
   de canales y /ban. Además `/warn` borraba el mensaje advertido sin guardarlo. Todos guardan antes.
9. Menores: la bio se perdía en `render_markup` con premium y dos fotos; títulos de grupo y texto sin escapar en tres
   avisos HTML; `es_miembro` guardaba en caché el «no se pudo saber»; el aviso de modo shadow tenía copia y aviso en el
   mismo `try`; `lstrip("www.")` en `external_mention` (L56).

Meta-tests nuevos (ast): `cfg.is_moderated` no se pasa sin llamar; `_apply_action` de `on_message_reaction` sin
mensaje; los botones de revisión no leen `last_msg_text`; quien banea audita, y antes de borrar; `revoke_ban` solo en
`federation`/`maintenance`; el atajo del @admin exige `_aviso_admin_limpio`.

**Pendiente de decisión del admin** (no se tocó):
- ~~Las revisiones humanas de CAS y lols~~: HECHO el mismo día con el OK del admin. Las de CAS (1 infracción) y las de
  lols/CAS con confianza ≥ 90 solo dejaban una fila `noop` (49 en silencio; 6 de esas personas acabaron baneadas); ahora
  van al privado con los botones de sospechosos (`_revision_humana`).
- Con modo suave (`soft_ban`, hoy apagado), el ban pasa a mute antes del bloque de confianza y desaparecen el aviso de
  «¿cuenta robada?» y la revisión.
- En modo shadow (hoy `active`) aún salen en público el aviso suave, la revisión y el antiflood, y `_moderate_via_bot_message`
  borra de verdad.

<a id="l58"></a>
## L58 · Rosario: un enlace privado en la bio que nadie fue a mirar

**El caso (8-nov-2026, Alexa).** «Rosario Vargas» (foto de una madre con su hijo, sin @usuario) entró el 28-oct a las
15:32 y pulsó «Soy humano» a los 47 s. Su bio era solo `https://t.me/+WcrsCd2W0ZZkYjM0`. Once días después, a las 09:01
del 8-nov, publicó un testimonio de inversión («Empecé con una pequeña inversión de 150 €… En 72 horas, recibí mi ganancia
de 1750 $…», @Trader_Alice00 y `t.me/+ALBlhFVEFx5kNGU0`) y cayó en 2 s por `external_mention_or_link` +
`learned_similarity` (210). El admin preguntó si no se podía haber evitado.

**Por qué entró.** `bio_spam` da 40 puntos a un enlace privado y el ban empieza en 60: sin emojis, llamada a la acción, red
ni palabras clave, la bio pasaba como inocente, a propósito (un enlace solo no prueba nada). Lo que habría decidido es
adónde lleva, y eso solo lo leía el barrido de los sábados (`barrido_bios._positivo`), que va de 600 en 600 y empieza por
quien no está en `seen_users`: a ella no había llegado. El join y el repaso de 7 días leían la bio, pero no el destino.
El enlace de la bio ya había caducado el 8-nov (`InviteHashExpiredError`): no se sabe adónde llevaba.

**El juez de destinos tampoco lo habría visto.** El enlace del mensaje llevaba a «Trade Republic investment Fx📊» (6.720
miembros): «La mejor compañía de inversión… 90% de precisión · 100% de rentabilidad · @Trader_Alice00». La traza dijo
`→ limpio`: `link_target` solo conocía sexo, blanqueo, documentos falsos y apuestas. Con una cuenta robada de un veterano
(confianza ≥70) no habría saltado nada: `link_target_spam` es la regla dura que debe pararlo.

**Medido antes de decidir.** De las 20 cuentas con un enlace privado en la bio que ha visto el bot (`bio_enlaces`, desde
el 31-oct), las 20 acabaron baneadas por spam (19 por `bio_spam` con más señales y esta). En los 600 veteranos que repasó
el primer barrido, ninguno lleva un enlace privado en la bio.

**Lo que se hizo (opción elegida por el admin: «leer el destino; ban o revisión»).**
- `recien_llegados.revisar_destino_bio`: si la bio lleva un enlace privado y `bio_spam` no basta, se lee el destino con
  `link_reader` (sin unirse ni contar como visita, el mismo camino que el barrido) y se juzga con `link_target`. Si se
  confiesa spam, ban con regla `bio_spam` y la bio en el payload (así `destinos` ficha el enlace). Si sale limpio, no se
  puede leer (caducado, sin cuenta secundaria) o lleva a uno de nuestros grupos (este último, nada), revisión al privado
  con los botones de sospechosos, una sola vez por persona: la fila `noop` `bio_enlace_privado` es la traza y el «ya
  avisado», y lleva `bio_preview` para que «Banear» fiche el enlace (`ultima_bio_vista`).
- En el join va en una tarea aparte (`revisar_destino_bio_aparte`, tras los mismos 5 s que los posts), porque es una
  llamada por la cuenta secundaria y PTB procesa los updates de uno en uno. En el repaso, justo después de `bio_spam`.
- `link_target.promesa_de_rentabilidad`, estructural y no en la lista: una garantía de beneficio («rentabilidad
  garantizada», «guaranteed profits») basta; un porcentaje de acierto o de rentabilidad («90% de precisión», «100% de
  rentabilidad», «95% accuracy») solo con vocabulario financiero en la ficha. Una negación delante lo anula («no existe la
  rentabilidad garantizada» es lo que escribe un canal que avisa de estafas). El vocabulario financiero deja fuera lo que
  en estos grupos es de casa: «broker» (MQTT), «señales» (wifi), «invest…» suelto (investigación), «cripto…» suelto
  (criptografía), «binary». Probado con frases de OCR, domótica e inversión honesta (`tests/test_bio_destino.py`).

**Los 20 enlaces, uno a uno (pregunta del admin: «¿ya los detectaría?»).** Eran 6 enlaces distintos: uno lo llevaban
11 cuentas («Cursway», un falso planificador de viajes con 2 miembros), otro 5 («Baby blog España 💦 🍑», 143), y cuatro
una cuenta cada uno («Private 💋.», 23.283; un grupo chino de blanqueo, 22.746; otro chino, «公群 2714», que Telegram
devolvió como `ChatInviteAlready` aunque la cuenta secundaria no es miembro (L59); y el de Rosario, caducado). Cinco estaban fichados en `destinos_spam` desde sus bans de `bio_spam`: una
cuenta nueva con cualquiera de ellos suma 40 + 45 y cae al entrar. El de Rosario no, porque su ban fue por
`external_mention_or_link`, que no ficha. Con el juez de entonces solo el chino de blanqueo se confesaba; el de los
emojis salía limpio, así que `link_target` cuenta ya dos emojis sexuales DISTINTOS de una lista estricta (💦 🍑 🍆 🥵 👅
💋 🔞 🫦, sin 🔥 ni 😈, que llevan medio Telegram). «Private 💋.», con uno solo, va a revisión. «Cursway» no se puede
generalizar: lo para la ficha del enlace y la red (11 cuentas con el mismo enlace).

**Lo que no se tocó.** `investment_scam` no cazó el testimonio («inversión de 150 €… ganancia de 1750 $» no casa con
`_GIVE_BACK_RE`), pero el mensaje ya puntuaba para ban (210) y la regla de la casa es no tocar un detector cuando el caso
ya se resolvió. Queda anotado por si vuelve con una cuenta de confianza media.

<a id="l59"></a>
## L59 · La cuenta secundaria: cualquiera podía meterla en un grupo

**El caso (8-nov-2026).** Al leer los destinos de L58, una invitación a un grupo chino de blanqueo («公群 2714
-墨颜集团色料代收») contestó `ChatInviteAlready`, y se dio por hecho que la cuenta secundaria ya era miembro. No lo era:
el propio objeto traía `left=True` y `channels.getParticipant` dio `UserNotParticipantError`. Telegram devuelve
`ChatInviteAlready` también para un grupo que la cuenta puede ver sin estar dentro. **Antes de afirmar que la cuenta
está en un chat, `getParticipant` o la lista de diálogos; `ChatInviteAlready` no lo prueba.**

**Lo que sí estaba mal.** «¿Quién puede añadirme a grupos?» seguía en «Todos», lo que trae Telegram de serie: cualquiera
podía meter la cuenta en un grupo de spam, que la luciría de escaparate. Además, estar dentro de grupos así le resta
reputación, y es la que respalda los reportes a Telegram. El admin pidió «evita que otros puedan añadir esa cuenta a
otros grupos».

**Lo que se hizo (`src/cuenta_secundaria.py`).** Al arrancar (a los 5 min) y cada 24 h:
1. Si la privacidad de grupos está en «Todos» (cualquier regla `PrivacyValueAllowAll`, también «Todos menos…»), pasa
   a «Mis contactos», sin excepciones. Cualquier otra elección se respeta: la tomó alguien a propósito. Primero se
   cerró a contactos + el admin; el admin pidió dejarla en «Mis contactos» a secas («para facilitarlo»): es la opción
   que enseña la app, sin excepciones que explicar. La cuenta tiene 0 contactos, así que hoy nadie puede añadirla;
   para meterla en un grupo nuevo, se guarda la cuenta del admin en sus contactos.
2. Un grupo o canal donde no está el bot (`bot_chats` o `_se_modera`) y al que la metió otra persona (ni el admin, ni un
   contacto, ni ella misma con un enlace o una solicitud, ni creado por ella) se abandona y se avisa al admin, en
   silencio porque ya está resuelto. Si no se sabe quién la metió, o no se pueden leer los contactos, no se sale de
   nada: un grupo legítimo perdido es peor que uno de spam un día más.

El alta en un grupo (`events.ChatAction` con `user_added`, en `telethon_bridge`) lanza la misma revisión en el momento,
pero no está garantizado que Telegram le mande ese aviso al recién añadido a un supergrupo: el job diario es la red. En
`MODE=shadow` no toca nada. Medido el 8-nov: la cuenta está en sus 5 grupos (los 4 moderados, más «Informática (PC)
en Español», que creó ella) y en ninguno ajeno. La primera pasada (22:05) no dejó ni una línea en el log, así que no
se podía saber si había corrido: ahora deja `cuenta secundaria: pasada hecha; …` cada vez.

**Para quien instala (petición del admin: «que el instalador le informe de dichos permisos y sugiera correcciones
automáticas»).** `scripts/telethon_login confirm`, recién hecho el login, enseña tres ajustes de privacidad que importan
a una cuenta de moderación (`cuenta_secundaria.AJUSTES`): grupos («Mis contactos»), quién ve el número («Nadie»: es
admin en los grupos) y llamadas («Mis contactos»). Solo marca lo que está en «Todos», y con terminal pregunta
«¿Lo corrijo ahora? (S/n)»; sin terminal, da el comando. `privacidad [--corregir]` hace lo mismo después, sobre una
copia de la sesión, porque el bot puede estar usando la buena. `setup.py` pide meter la cuenta en los grupos ANTES del
login: después solo podrán sus contactos. En la cuenta de aquí: grupos y número estaban en «Mis contactos» y llamadas en «Todos», que pasó a «Mis
contactos» el 8-nov con el OK del admin.
Tests: `tests/test_cuenta_secundaria.py`.

<a id="l60"></a>
## L60 · Un test que escribió en el repositorio de verdad

**El caso (9-nov-2026, al sacar la v1.3.0).** La versión se prepara en un worktree aparte (`git worktree add --detach`,
skill `publicar`). Su `git commit` lanzó el pre-commit (`scripts/verificar.sh`, L56), y `tests/test_update_sh.py`, que
monta un repo de juguete con `git init --bare`, `git config user.name t` y un commit, escribió en el repositorio del bot:
`core.bare = true` en `.git/config` (`git status` en la carpeta del bot: «esta operación debe ser realizada en un árbol
de trabajo»), la identidad de commit pasó a «t <t@t>» y la rama de la versión avanzó a un commit «v1.0.0» con solo los
ficheros del juguete. El `git remote add origin` chocó con el `origin` real y el test se paró ahí, antes de cualquier
`push`. Nada salió del servidor.

**Por qué.** Git pasa a sus hooks `GIT_DIR` y `GIT_INDEX_FILE`. En la carpeta principal van relativos (`.git`), y un
`git` lanzado desde otra carpeta los resuelve contra la suya: inofensivo, y por eso los commits en `main` nunca lo
mostraron. En un worktree van con ruta absoluta, y todo `git` que lance un test actúa sobre el repo real. La v1.2.0 no
lo vio porque salió de un commit anterior al pre-commit.

**Lo que se hizo.** Se restauró `.git/config` (`core.bare false`, la identidad de siempre), la rama volvió a e852d40 y
`git fsck` salió limpio. El pre-commit hace `unset $(git rev-parse --local-env-vars)` antes de `verificar.sh`, y
`tests/conftest.py` quita esas mismas variables al cargar, para cualquier otra vía. Comprobado: con `GIT_DIR` apuntando a
un repo cebo, los 12 tests de `update.sh` pasan y el `.git/config` del cebo no cambia.

**La regla.** Un test que lanza `git` (o cualquier herramienta que lea `GIT_*`) no hereda las variables que fijan el
repositorio. Al hacer commit en un worktree, comprobar después que `.git/config` sigue igual.

<a id="l61"></a>
## L61 · Auditoría de estabilidad: lo que solo se ve mirando producción

**El encargo (10-nov-2026).** «Haz un audit de estabilidad al bot.» Se empezó por producción (eventos del contenedor,
el log entero, la base, los mensajes del bot que siguen en los grupos) y después el código. Lo que estaba bien: 0
`Traceback` y 0 `ERROR` en el log, base íntegra (3,5 MB, 20.293 filas la mayor tabla), 94 MB de memoria, todas las
esperas de la ruta de un update con tope, todos los cachés con límite salvo uno. Lo que no:

**1. Cada reinicio era un SIGKILL.** `sudo podman events --filter container=cazaspam-bot --since 72h`: los 6
`docker compose restart` acabaron en «died 137», y en el mismo segundo. Reproducido con un contenedor que atrapa
SIGTERM: `docker compose restart` (compose v5.6.1 sobre la API de Podman 5.4.2) tarda 0,18 s y el trap no corre; con
`-t 20` llega el SIGTERM y sale con 0. `stop`, `up -d --force-recreate` y `podman restart` sí son limpios. Lo que
cuesta: PTB confirma a Telegram los updates al pedir los siguientes, así que lo que estaba en cola sin procesar se
pierde, y un ban federado se queda a medias (lo repara la reconciliación nocturna). `sesiones` arregló el envoltorio
(añade `-t` con el mayor `StopTimeout` del proyecto) y el compose lleva `stop_grace_period: 45s`: al parar, PTB espera
a las tareas de `create_task`, y la pasada tardía de los bots invitados duerme hasta 33 s.

**2. Dos señales de parada abortaban el apagado.** Al reiniciar la máquina el log dejó «coroutine 'Updater.stop' was
never awaited»: llegan dos SIGTERM (Podman y systemd), y el manejador de PTB relanza `SystemExit` en medio del apagado.
Salía con código 0 sin procesar la cola ni cerrar nada. `main._parada_unica` atiende la primera e ignora las demás; se
instala en `_post_init`, sobre los manejadores de `run_polling`.

**3. Un bucle colgado no lo reiniciaba nadie.** El healthcheck (latido de menos de 300 s) solo pone el contenedor en
`unhealthy`; `HealthcheckOnFailureAction` es `none` y ni Docker ni Podman reinician por eso. Con texto de terceros
pasando por decenas de expresiones regulares, un bucle bloqueado es posible. `vigia_cuelgue`: un hilo que mira si el
latido avanza y, tras 20 comprobaciones de 15 s sin latido, vuelca los hilos (`faulthandler`), deja una marca en
`data/cuelgue.txt` y sale con 70. Comprobado que Podman relanza un contenedor `unless-stopped` que sale solo (3
reinicios en 16 s en la prueba). Cuenta comprobaciones y no segundos porque un cgroup con `MemoryHigh` congela el
proceso entero (pasó el 9-nov en otro servicio): al descongelarse, por reloj habría matado a un bucle sano.

**4. Los borrados programados vivían en memoria.** Listando con la cuenta secundaria los mensajes del bot en los grupos
salieron 8 que debieron borrarse: avisos de ban de mayo y junio, un warn, un recordatorio, una «Verificación correcta»
de septiembre y un «ha sido baneado» del 16-oct. Cada uno se publicó poco antes de un reinicio. `borrado_diferido`
apunta ahora cada borrado en `borrados_pendientes`, el job que borra a su hora olvida la fila y `barrido_job` (cada
5 min, con 90 s de margen para no adelantarse al job) borra lo vencido; un fallo de red se reintenta hasta un día. Los
ocho sitios que llamaban a `jq.run_once(borrar_mensaje_job…)` pasan por `programar`, y los tres con job propio
(bienvenidas y aviso suave) llaman a `apuntar`.
Los 8 viejos se borraron a mano con el OK del admin, y ahí salió otro límite: **la Bot API no deja al bot borrar un
mensaje de más de 48 h, ni siendo admin** («Message can't be deleted», 8 de 8); la cuenta secundaria, admin del grupo,
sí pudo. Por eso el barrido no insiste con lo que lleva más de un día vencido.

**5. Telethon caído hasta el siguiente reinicio.** Telethon reintenta la conexión 5 veces y, si no puede, se queda
desconectado: bio, fotos, Posts y reportes apagados sin una línea (en dos días, 12 «Server closed the connection», cada
una con su reconexión). `_telethon_vivo_job` reconecta cada 5 min y avisa a la tercera pasada caído. Además, 28 llamadas
de Telethon en trabajos de fondo no tenían tope: una que no volviera dejaba parada la cola de reportes, o el cerrojo de
`cuenta_secundaria` cogido, o el barrido semanal sin acabar (y el planificador se salta las pasadas siguientes).

**Menores.** `_admin_any_cache` no tenía límite (una entrada por cada desconocido que escribe al bot); `faulthandler`
activado para que una caída en código nativo deje traza.

**Lo que no se tocó.** PTB procesa los updates de uno en uno y `AIORateLimiter` duerme lo que pida Telegram (hasta 3
reintentos): en una avalancha con la verificación encendida, un 429 al publicar pararía la moderación ese tiempo (el
limitador para todas las peticiones, no solo las de ese grupo). Aquí la verificación está encendida en tres grupos (la
primera redacción decía «apagada»: se miró el valor por defecto y no `chat_settings`). Medido el 10-nov: en 90 días, el
minuto con más entradas en un grupo con verificación tuvo 4 (Telegram admite 20 mensajes por minuto y grupo) y en los
logs guardados no hay ningún «Rate limit hit». Solo lo alcanzaría una avalancha de verdad; queda anotado y sin tocar.
Tampoco se puso `mem_limit` al contenedor.

**La regla.** Una auditoría de estabilidad empieza por los eventos y el log del contenedor, no por el código: los
códigos de salida, lo que quedó en los grupos y lo que el log no dice. Tests: `tests/test_estabilidad_l61.py`.

<a id="l62"></a>
## L62 · El enlace privado de la bio que lleva a un grupo en un alfabeto prohibido

**El caso (12-nov-2026, Windows 10).** Entró a las 04:38 con la bio «赚钱进群了解https://t.me/+… 业务员@MY1588888», pasó el
botón en 4 s, y a las 04:53 el repaso leyó el destino del enlace, «公群 2714 -墨颜集团色料代收 押金28888U», y lo mandó a
revisión humana. A las 04:57 escribió, ya con el nombre en chino, y cayó por `non_allowed_script+obvious_spam_profile`.
El aviso de revisión siguió en el privado diciendo «ya está DENTRO del grupo», y a las 06:32 el admin baneó a mano a
quien llevaba 95 minutos fuera. Su encargo: «Si el chino está prohibido y el grupo de spam que tiene en la descripción
lleva a un grupo chino, el ban debería estar asegurado».

**Tres causas.**
1. *Las cifras hacían «decorativo» cualquier texto.* `_is_decorative_mix` usa `confusable_homoglyphs.is_dangerous`, y para
   UTS#39 las cifras son confundibles con letras latinas: un texto con dos alfabetos (chino y una sola letra latina) y una
   cifra salía «decorativo», y `_texto_en_otro_alfabeto` devolvía None. El título tenía un 92 % de letras chinas. Ahora
   la guarda mira solo las letras.
2. *La bio se medía con el enlace dentro.* Las letras de `https://t.me/+0bXkM6iJhUQ1ZWEx` y de `@MY1588888` son latinas:
   la bio daba un 28 % de chino (el umbral es 70 %). `barrido_bios` ya quitaba los enlaces por su cuenta; el join, el
   primer mensaje y el repaso, no. Ahora los quita `_texto_en_otro_alfabeto` para todos, y los @ también. Con esto la
   cuenta habría caído al entrar.
3. *El destino solo se juzgaba por lo que confiesa.* `revisar_destino_bio` pasaba el destino por `link_target` y, si no
   saltaba, revisión. Ahora un título en un alfabeto que el chat no permite es ban `bio_spam` (100 puntos, sin reporte:
   el alfabeto no prueba nada ante Telegram). En el barrido semanal vale solo para enlaces privados: un veterano puede
   llevar en la bio su canal público en otro idioma.

**Medido antes de tocar** (base viva, en seco): de 19.514 nombres, 6 dejan de ser «decorativos» y 2 pasarían a ban, los
dos ya baneados por spam; de las 31 bios guardadas cambian 4, las cuatro de cuentas baneadas. Ninguna deja de
detectarse y ningún miembro actual cambia.

**El aviso que pedía decidir lo ya decidido.** Los avisos con Permitir/Banear no se apuntaban en ningún sitio, así que
nadie podía cerrarlos. `revisiones.py`: cada aviso se apunta al mandarlo (`revisiones_pendientes`), y `federate_ban` lo
edita («Ya está baneado» y el motivo) y le quita los botones; quien decide con el botón lo olvida él. Un test con `ast`
exige que todo aviso con esos botones se apunte. Los avisos anteriores al despliegue no están apuntados.

**Lo que no se tocó.** Los enlaces de los mensajes: `link_target_spam` es regla dura y banea también a veteranos, y un
veterano puede enlazar un canal en otro idioma. Tampoco el cirílico mezclado con alguna palabra latina, que sigue
saliendo «decorativo» (las letras cirílicas sí son confundibles con las latinas): es otra decisión, con su propia medida.

**La regla.** Una guarda contra falsos positivos también se prueba con los positivos reales: esta anulaba la regla del
alfabeto ante cualquier texto con una cifra y una letra latina. Tests: `tests/test_destino_alfabeto_l62.py`.

## L63 · La cuenta que entra vacía y se arma minutos antes de escribir

**El caso (13-nov-2026, Windows 10).** «Cortney» (9159287262) entró a las 04:38:38 y pulsó el botón en 4 s. El join leyó
su perfil (`señales=sí`) y no vio nada; lols.bot tampoco la tenía. A las 08:00:46 escribió «来码 挣1W» con una foto con
letras chinas, un @ de letras al azar y la bio «https://t.me/+… 新人有码进群 私信老板日入8000+»; el primer mensaje la baneó
en un segundo (`non_allowed_script+lols_match+obvious_spam_profile`, 400). «Tabitha», igual 50 s antes. La pregunta del
admin: «estaba en lols.bot y con descripción en chino + enlace a canal y ha podido escribir?».

**Lo que se pudo saber.** lols las fichó a las 07:56:07 y 07:56:26 (su campo `when`), unos 4 minutos antes de que
escribieran aquí y más de tres horas después de entrar: ya habían escrito en otro grupo. El repaso había pasado a las
07:49 y volvía a las 08:04. Y dentro había 24 cuentas más del mismo molde (cuenta recién creada, nombre de pila inglés,
botón en 4-5 s), todas con el perfil vacío: sin foto, sin @ y sin bio. En 90 días, de 308 cuentas nuevas sin @ que
pulsaron el botón en 6 s o menos, 122 acabaron baneadas, 186 no han escrito nunca y ninguna ha escrito un mensaje normal.

**Lo que no se pudo saber.** Qué tenía el perfil al entrar: la traza del join decía que se leyó, no qué había. Que entró
vacía se deduce de que el criterio que la baneó a las 08:00 corrió también a las 04:38, con el mismo código, y de las
24 gemelas. Ahora la traza lo dice: `bio=0 fotos=0 usuario=no`.

**Por qué leer más a menudo no era el camino.** El perfil completo se lee con la cuenta secundaria, una vez por hora y
persona (regla 9). Para cazar un armado de 4 minutos habría que leer cada minuto a unas 35 personas. Y `updateUserName`,
que iba a avisar de los cambios de nombre, no ha llegado ni una vez en cinco días de log.

**Lo que sí.** `getChat` de la Bot API devuelve de cualquier miembro (y de un baneado) nombre, @, bio, foto y canal
personal: gratis, sin la cuenta secundaria, 0,06-0,5 s por llamada. El proyecto daba por hecho que la bio solo se veía
por MTProto. `recien_llegados.vigilar_armado_job` (cada 60 s, quien entró en las últimas 24 h y no ha escrito; el repaso
de 15 min lo hace para la semana entera) guarda una huella de esos cinco campos y, si cambia, lanza `revisar_ahora`: la
lectura completa de siempre con los criterios de siempre, más lols y CAS sin esperar a su hora. El cambio no decide nada.
Frenos: 80 personas por pasada, 6 disparos por persona, y si Telegram contesta 429 la vigilancia se aparta 15 minutos
(un 429 para todas las peticiones del bot, L61). Una línea de latido a la hora, y un aviso si en esa hora no respondió
ninguna consulta. La primera vez que se ve a alguien (también tras un reinicio) solo se toma nota.

**Un hueco que salió al mirar.** En el repaso, el criterio del alfabeto para la bio y el título del canal solo se
evaluaba si el NOMBRE ya disparaba: una bio entera en chino y sin enlace, puesta después de entrar, no caía hasta el
primer mensaje. Ahora `_revisar_perfil` aplica `_is_obvious_spam_profile` con el perfil leído siempre que lo hay. Dejar
mudo un nombre Han con salvoconducto sigue siendo solo para un nombre que dispara: si no, a quien el admin dejó pasar
se le silenciaría otra vez en cada lectura.

**Medido antes de tocar** (base viva, en seco): 76 vigilados en la ventana, 33 del primer día; leerlos todos por la Bot
API tardó 6,2 s, sin ningún 429; 12 dieron «Chat not found»; 46 de los 64 legibles tienen el perfil vacío del todo. Con
el criterio completo en el repaso no cae nadie de los que están dentro.

**Lo que no se tocó.** Las 24 cuentas dormidas: el molde no es prueba (quien acaba de instalar Telegram también entra
sin foto ni @ y pulsa el botón al momento), y banear por él sería una acción masiva sobre cuentas que aún no han hecho
nada. Caen al armarse. Tampoco se cambia la lectura por Telethon del join por `getChat`: es otro cambio, con su medida.

**La regla.** Antes de espaciar una comprobación porque es cara, mirar si hay una forma gratis de saber cuándo toca
hacerla. Tests: `tests/test_armado_l63.py`.

## L64 · Un sticker como primer mensaje: la regla de forma que expulsaba sola

**El caso (13-nov-2026, Windows 11).** «Javier» (784909, una cuenta de 2013 con foto y @) entró el 30-sep, no escribió
en 44 días y su primer mensaje fue un sticker animado. `first_msg_media` dio 70 + 20 (sin pie) = 90 y lo expulsó; el
aviso decía «una foto o vídeo, con un perfil sospechoso», con `is_suspicious: false` en su propio payload. La pregunta
del admin: «ha sido baneado por pasar un sticker animado que creo que es de los oficiales y no uno personalizado de
spam, puede ser?».

**La causa.** El detector se pensó para «adjunto + cuenta sospechosa» (+50: 120-140, ban) y su docstring dice que sin
la sospecha da un «score medio para combinar con otros». Pero 70 ya es el umbral de expulsión (`KICK_SCORE`), así que
sola expulsaba siempre. El perdón por contenido limpio (L21) no llegaba: pide 40 caracteres de texto propio y un
sticker no lleva ninguno. La regla no mira qué adjunto es: un sticker de un paquete oficial y uno hecho para anunciar
puntúan igual.

**Medido** (todo `moderation_log`, 16 acciones de la regla): sola y con el perfil no sospechoso, 3 expulsiones (una
foto, un vídeo y este sticker) y ninguna era spam: nadie los ha vuelto a tocar y uno lleva 357 mensajes. Sola y con el
perfil sospechoso, 5 bans, 4 en pie. Combinada con otras, 8 bans, 7 en pie (el revocado es Kleo, L21); de ellos, el
único con el perfil normal y sin regla de contenido es Joka: una foto a los 6 s de entrar (`jfm_fast`).

**El arreglo.** `_solo_adjunto_de_perfil_normal`, una segunda puerta de `_perdon_por_contenido_limpio`: si lo único que
ha saltado es `first_msg_media` con `is_suspicious` a False (de verdad: un hit sin ese dato no entra), sin enlace ni
mención (en el texto o en las entidades), sin botones, sin reenvío y sin `via_bot`, y lo que el OCR lee de la imagen
tampoco dispara nada, no se castiga: `noop_solo_forma` en la auditoría y el aviso con botones al privado, callado. Las
puntuaciones no cambian, así que toda combinación sigue como estaba (dos escenas en el simulador: el sticker de una
persona normal, nada; el mismo sticker a los 6 s de entrar, ban). El payload guarda `sticker_set` y `sticker_emoji`:
esta vez no se pudo saber de qué paquete era. La explicación de la regla dice «un adjunto (foto, vídeo, sticker…)».

**Lo que se pierde.** Un adjunto sin texto (una foto sin letras, un vídeo, un sticker) mandado desde una cuenta con
nombre, @, foto y más de 90 días, robada por ejemplo, ya no se expulsa solo: llega el aviso con «Banear». Con Telethon
caído no se sabe si el perfil es sospechoso y cuenta como normal; ya era así (90, expulsión) y ahora es aviso.

**La regla.** Una señal que «solo suma» tiene que quedar por debajo del umbral más bajo o tener su perdón: se comprueba
contra los umbrales, no contra el docstring. Tests: `tests/test_adjunto_solo_l64.py`.

<a id="l65"></a>
## L65 · CAS empezó a pedir clave y el bot lo tomó por «limpio»

**El caso (19-nov-2026).** Revisando los logs tras la v1.4.3 había 75 «CAS lookup falló … Name or service not known» el
16-nov, de 00:00 a 14:23, y después silencio. El silencio no era que CAS hubiera vuelto: `api.cas.chat/check` contestaba
ya `401 {"ok": false, "error_code": 401, "description": "API key required"}` a todo. `cas.check` leía `ok: false`, lo
tomaba por «no está en la lista» (así dice CAS que alguien está limpio: `ok: false`, «Record not found») y guardaba 0
antecedentes en `cas_cache` durante 24 h.

**La medida.** 60 personas apuntadas como limpias desde el 16-nov a las 14:24 sin que CAS hubiera dicho nada de ellas, y
ni una línea de aviso. El último positivo de CAS es del 25-oct (2 bans al mes en septiembre y octubre), así que por los
datos no se sabe desde cuándo pide clave: la caché solo tenía ceros. lols.bot siguió funcionando (3 bans esos días).

**Lo que se hizo.** `CAS_API_KEY` (la clave de la API de Combot: https://combot.org/u/settings), enviada en la cabecera
`Authorization` y nunca en la URL, que acaba en los logs. `cas.consultar` distingue tres respuestas: contestó (`ok: true`
o la negativa «not found»), rechazó la clave (401 o 403) y no se entiende (red, 429, JSON raro); solo la primera se
guarda en la caché. Sin clave no se llama. `cas_vigia.comprobar_job` prueba a los 90 s de arrancar y cada día. La clave
es opcional (el admin, 19-nov: «lo del cas que sea opcional»): sin clave, un privado callado y una sola vez, con los
pasos por si la quiere; con la clave rechazada, privado que suena, una vez por motivo; otro al volver. Un corte de red
ni avisa ni se da por bueno. `/scanuser` dice «apagado» o «no responde» en vez de «limpio».

**La regla.** Una lista externa que contesta «no» tiene que decirlo como esa lista dice «no»; cualquier otra negativa es
«no lo sé»: no se guarda y se cuenta. `ok: false` era a la vez el «limpio» y el «no te atiendo». Tests:
`tests/test_cas_clave.py`.

**Comprobado con una clave válida (19-nov).** A quien no está en la lista, CAS sigue contestando 200 con `ok: false` y
«Record not found.»; a quien está, `ok: true` con sus `offenses` (cinco cuentas que el bot ya tenía fichadas, las cinco
con 1). Con una clave inventada, 401 «Invalid API key». Otra negativa cae en «no se entiende»: línea en el log y nada
guardado.

<a id="l66"></a>
## L66 · El perfil que era un anuncio entero y solo mereció una pregunta

**El caso (19-nov-2026, Domótica).** El admin pegó un aviso de revisión: «aparece en CAS con una sola infracción (no
basta para banear): decide tú». La cuenta se llamaba «BEST IPTV RESELLING PANEL 🎁». Era Premium, con tres fotos, la bio
«Need a reliable IPTV service or reseller panel available» y nueve posts con el catálogo. El aviso llegó con el @ y nada
más: ni nombre, ni bio. Hubo que abrir el perfil para verlo. Su respuesta: «si ya tiene un cas y todos esos posts
debería ser motivo de ban porque suma dos cosas».

**La medida.** Releído el perfil con una copia de la sesión, todos los detectores de perfil daban 0. La bio no lleva
enlace, así que `bio_spam` no suma nada. `posts_perfil` no encontró ningún servicio en los nueve posts: en `src/` y en
las listas no existía la palabra «IPTV». El nombre no lo juzgaba nadie por lo que dice, solo por su alfabeto. Y CAS con
una infracción, por regla, pregunta. De 19.612 personas vistas, es la única con «IPTV» en el nombre o el @. De 48 cuentas
con una sola infracción en CAS, 6 acabaron baneadas, 23 expulsadas por no verificar y 19 no hicieron nada: ninguna
escribió un mensaje sin acabar baneada.

**La corrección del admin.** La primera versión pedía que los posts anunciaran algo. Él: «no es solo por revender IPTV
sino por tener posts + el cas, eso debería ser ban directo, la gente normal no suele usar posts y si además ya tiene un
cas es más que sospechoso». Medido con los logs de cuatro días: 4 de 30 recién llegados tienen posts, y de 9 personas
con posts, 3 acabaron baneadas, 5 no escribieron y 1 es un participante normal. Los posts solos no dicen nada. De las 11
cuentas con CAS en la caché, ninguna escribió nada legítimo. La suma sí aguanta.

**Lo que se hizo.** Detector `perfil_anuncio`: las «cosas» son estar en CAS, tener posts (lo dice `GetFullUser`, sin
leerlos) y cada escaparate que anuncia un servicio (nombre, bio, posts, canal). Banea con CAS más posts, con CAS más un
escaparate que anuncia, o con el nombre más otro escaparate. Se mira en el join
(con el perfil ya leído, y otra vez en la rama de CAS antes de preguntar), en la tarea de los posts, en el repaso y en
el primer mensaje. CAS se lee de la caché (`_cas_conocido`, 7 días): no cuesta una llamada. La reventa de IPTV entra en
`bio_illegal_services.txt` como venta («IPTV reseller», «reseller panel», «suscripción IPTV», «restream connections»).
La revisión de CAS enseña el nombre visible y el perfil leído.

**Lo que no banea, a propósito.** Tener posts sin estar en CAS, y estar en CAS sin nada más (sigue yendo a revisión). Bio
y posts que anuncian sin el nombre ni CAS: un técnico con «experto en seguridad» en la bio y un
post sobre un spyware cumpliría. «IPTV» a secas, «lista IPTV» o «app de IPTV» no son un servicio: en un grupo de Alexa y
Fire TV se habla de eso. «Hacker» a secas tampoco, como en `posts_perfil`.

**La regla.** Una señal que no basta sola no se tira: se guarda para sumarla. Una lista externa con una infracción y un
perfil que vende algo son dos fuentes que no se conocen. Y el aviso que pide decidir tiene que llevar lo que el bot ya
leyó. Tests: `tests/test_perfil_anuncio.py` y cinco escenas en `scripts/simular.py`.

<a id="l67"></a>
## L67 · Un meme de bienvenida: sin @ ni foto no es «cuenta sospechosa»

**El caso (24-nov-2026, Windows 11).** Una cuenta llamada «A», sin @usuario y sin foto de perfil, entró el 20-nov,
se cambió el nombre dos veces y su primer mensaje, cuatro días después, fue un meme sin texto: un clip y un USB («tienes
que intentarlo 3 veces antes de enchufarlo bien»). `first_msg_media` dio 70 + 20 (sin pie) + 50 (cuenta sospechosa:
«sin username, sin foto») = 140: ban en los cuatro grupos y el meme borrado. El admin: «no parece nada ilegítimo,
quizás quería caer bien». Los logs de ese día se perdieron al recrearse el contenedor el 26-nov; el porqué estaba
entero en el payload de `moderation_log`.

**La causa.** L64 perdonó el adjunto solo de un perfil normal, pero «sospechoso» seguía siendo `_is_suspicious_profile`,
que cuenta cualquier indicio: basta no tener @ o no tener foto. Es la lista pensada para el nivel `bajo` de avisos, y el
propio `CLAUDE.md` dice que `no_username` no es señal fuerte (29 % de Windows 11 no tiene @, L8). Una cuenta sin fotos,
además, no deja medir su antigüedad.

**Medido** (todo `moderation_log`, 19 filas con `first_msg_media`): la regla sola con el perfil sospechoso baneó 6
veces. Con un motivo de verdad (nombre en otro alfabeto), 1, en pie. Solo por no tener @ o foto, 5: dos eran gente
normal (este caso y uno desbaneado en agosto) y de los otros tres no consta nada, ni queja ni prueba de spam.

**El arreglo.** `verification.sospecha_para_adjunto`: la misma comprobación sin `no_username` ni `no_photo`. La usa
solo `first_msg_media` en `on_message`; el aviso de sospechosos al entrar y `/scanuser` siguen con la de siempre.
Sin la sospecha, el adjunto da 90 y pasa por el perdón de L64: si no lleva enlace, mención, botones, reenvío ni
`via_bot`, y el OCR de la imagen no dispara nada, `noop_solo_forma` y aviso con botones al privado.

**Lo que se pierde.** Una imagen sin texto legible (una foto, un sticker, un vídeo) de una cuenta sin @ ni foto, con
el nombre en el alfabeto del grupo, ya no se banea sola: llega el aviso con «Banear». El cartel de spam con letras lo
sigue parando el OCR, y la prisa (`jfm_*`) o cualquier otra regla siguen sumando como antes.

**La regla.** Antes de usar una lista de señales para castigar, mirar para qué se escribió: la de «cualquier indicio»
vale para preguntar, no para banear. Tests: `tests/test_adjunto_discreto_l67.py`.

<a id="l68"></a>
## L68 · El casino de MrBeast: una foto torcida de una pantalla y un timo sin ancla

**El caso (27-nov-2026, Windows 11).** Una cuenta que entró el 12-oct y había escrito dos veces mandó una foto hecha con
el móvil a una pantalla: un post falso de MrBeast, en modo oscuro y torcido 5°. «Lanzo mi casino de criptomonedas;
regalo $3,200 a quien se registre; el bono se retira al momento; código promocional FAST en weazex.com; el post se borra
en una hora». Cayó con 120 por `jfm_fast` + `first_msg_media`, señales de pura forma, no por lo que decía. El admin:
«efectivamente era spam […] pero no conseguiste leer lo que pone por el OCR local? puedes mejorarlo actualizándolo?».

**Lo que se midió.** El OCR sí leyó (562 caracteres), pero del párrafo clave solo «on A amped een on Srthdrave the bonus
immediately». Con 9 frases clave del timo como vara: tal cual, 3. Tesseract ya estaba al día (5.5.0) y los modelos
precisos (`tessdata_best`, 15 MB frente a 4) daban lo mismo, 3. Probado cada paso por separado: agrandar e invertir sin
enderezar, 3; enderezar solo, 8; enderezar e invertir, 9. Las opciones de umbral de Tesseract (`thresholding_method`),
peor. Lo que importa es el giro. Y lo segundo: **con el texto entero y perfecto, ningún detector saltaba**. No es un
testimonio ni dice «crypto giveaway» (el ancla 3 de `investment_scam` pide esas dos palabras juntas).

**El arreglo, en dos partes.**
- `ocr.leer(..., preparar=True)`: grises, inversión si la media es oscura (< 110), agrandada hasta 1400 px de ancho y
  enderezada. La inclinación sale de un perfil de proyección: se gira una copia pequeña de −12° a +12° en pasos de 0,5°
  y se queda el giro con más varianza entre filas (las medias por fila, reduciendo la imagen a 1 px de ancho con Pillow,
  en C). Si no hay inversión ni giro de al menos 1°, no hay segunda lectura. `_hits_de_la_imagen` la pide solo si la
  primera no dispara nada, así que nunca se pierde un hit que ya salía. En el caso: 0,74 s de preparar y 1,48 s de
  Tesseract. La regla y el perdón leen la misma foto: `_IMAGENES_LEIDAS` guarda lo que dio 5 min. Hace falta Pillow
  (13.0.0, en `requirements.txt`); sin él la segunda lectura no se hace y todo sigue como antes.
- Ancla 4 de `investment_scam`, `_bono_con_codigo`: un código de canje con, a ≤300 caracteres, una cantidad de dinero,
  «bono/bonus» y un casino, una cripto o «withdraw/cash out». Vale 60 y por dos señales: ya junta cuatro cosas que no van
  juntas en un mensaje normal. La primera versión cazó una frase de prueba de Windows («código de regalo de Microsoft
  Rewards, 5 € de premio… para retirar el pendrive»): fuera «reward», «premio» y «retirar». El dinero, sin «K»: en una
  captura «24K» son los «me gusta». Sobre los 623 textos guardados de los grupos, 0 disparos.

**Lo que no cubre.** Una foto girada más de 12° o con perspectiva fuerte, y las letras sobre fondos de colores. Un aviso
que hable del timo con la palabra «bonus» saltaría: a un veterano lo protege la confianza.

**La regla.** Ante «el OCR no lo leyó», separar las dos preguntas: si leyéndolo bien lo habría cazado algún detector, y
qué hace falta para leerlo. Aquí fallaban las dos. Y medir cada paso de preparación por separado antes de añadir nada.
Tests: `tests/test_foto_de_pantalla_l68.py`.

<a id="l69"></a>
## L69 · La prisa de hace 46 días: `jfm_*` medía siempre el primer mensaje

**El caso (27-nov-2026, Windows 11).** La cuenta del casino de MrBeast (L68) entró el 12-oct, escribió a los 21 s y otra
vez enseguida, y 46 días después mandó la foto: su tercer mensaje. El ban (120) fue `jfm_fast` («primer mensaje a los
21 s») + `first_msg_media`. Era spam, pero la prisa no era de ese mensaje.

**La causa.** `on_message` calculaba `first_msg_ts - join_ts` y lo pasaba a `jfm_delta` en cada uno de los
`FIRST_MSG_WINDOW` (3) primeros mensajes. El 2.º y el 3.º heredaban la prisa del 1.º, llegaran cuando llegaran. Y la
prisa combinada con un adjunto no tiene perdón (L64): una persona que saluda a los 20 s y semanas después manda una foto
habría caído.

**Medido** (todo `moderation_log`): 4 acciones con la prisa heredada. 3 `noop` sin efecto y este ban, que era spam.
Ningún ban injusto todavía.

**El arreglo.** `_retraso_desde_la_entrada(seen_row, msg)`: la hora de ESTE mensaje (`msg.date`) menos `join_ts`, las
dos de Telegram (`join_ts` ya era la hora del evento por el caso Yorscluni). Un bot que suelta tres mensajes en 10 s
sigue teniendo prisa en los tres. `jfm_cron` («justo 24 h») solo se mira en el primero (`cron=msg_count <= 1`): en cada
mensaje multiplicaría por tres las coincidencias por azar.

**La regla.** Una señal de tiempo se mide sobre el mensaje que se juzga. Tests:
`tests/test_prisa_de_este_mensaje_l69.py`.

<a id="l70"></a>
## L70 · «¿Sabemos si la gente está usando el bot?»: contar copias sin recoger nada

**La pregunta (8-dic-2026).** No había forma de saberlo: las estrellas y los issues no lo dicen, y los
clones son casi todos robots que rastrean GitHub.

**Lo que se eligió.** Cada versión publicada lleva un fichero `update-check.json`. La comprobación diaria de versiones
(`actualizaciones.comprobar_job`) lo descarga como mucho una vez por día UTC, y GitHub suma su `download_count`. Copias en
marcha ≈ lo que sube entre dos lecturas, partido por los días. Una es la nuestra. No hay servidor propio ni id, y el bot
no manda nada: es una descarga más. `UPDATE_CHECK=false` apaga las dos cosas, y README, SECURITY y `.env.example` lo dicen.

**Cuidados.** La dirección se acepta solo si empieza por `https://github.com/`. Solo cuentan las copias con la v1.7.0 o
más. Si una versión sale sin el fichero, ese tramo no se cuenta y no falla nada.

**El tráfico.** GitHub guarda 14 días y el script se pasaba a mano. Ahora lo pasa `cazaspam-trafico.timer` cada lunes, y
avisa si falla. `traffic_log.py` guarda además estrellas, forks y descargas del fichero (`totals`). Un histórico corrupto
se aparta en vez de pisarse. Tests: `tests/test_traffic_log.py` y `tests/test_actualizaciones.py`.

<a id="l71"></a>
## L71 · Lo que va fuera de `text` y `caption`: encuestas, listas, lugares y vista previa

**El hueco (4-dic-2026, buscando mejoras).** Todos los detectores leen `msg.text or msg.caption`. Una encuesta lleva su
texto en `poll`, una lista de tareas en `checklist` y un lugar en `venue`: llegaban vacíos. Y `link_preview_options.url`
puede apuntar a algo que no está escrito. No había ningún caso en los datos: es preventivo.

**El arreglo.** `contenido_extra.completar(msg)` envuelve el mensaje, igual que con las historias, y siguen los mismos
detectores y umbrales. Tres cosas que no eran obvias:
- **Telegram no marca los enlaces de la pregunta ni de las opciones** (ahí solo admite emojis propios), y los detectores
  de enlaces solo miran entidades. Se añaden a mano, con la posición en UTF-16.
- **«@admin» en una encuesta** habría contado como mencionar a alguien de fuera: 130 en un primer mensaje. Se quita, y
  tampoco sirve para saltarse los detectores.
- **Un sitio del mapa** trae el nombre en el alfabeto de su país: compartir la torre de Tokio no es escribir en japonés.
  Con id de Google o Foursquare solo se lee si lleva un enlace o una mención.

**Lo que no cuenta como escrito por la persona**: ni el top semanal, ni el último mensaje, ni el aprendizaje, ni el perdón
por contenido limpio, ni la regla de «solo emojis» (las opciones «👍 / 👎» son normales). De paso se vio que el pie de una
historia ajena sí podía entrar como muestra legítima del autoaprendizaje: ya no.

**Lo que no cubre.** La opción que otra persona añade a una encuesta abierta llega como mensaje de servicio y no se juzga.
En los bots miembros tampoco se mira. Tests: `tests/test_contenido_extra_l71.py` y cinco escenas en `scripts/simular.py`.

<a id="l72"></a>
## L72 · Una lista externa caída frenaba a todo el bot, y una prueba que no probaba nada

**El problema.** PTB procesa los updates de uno en uno. Al entrar y en el primer mensaje se pedían en fila el perfil,
lols.bot (tope de 4 s) y CAS (5 s). Contestan en 0,06 s, pero con las dos caídas cada persona costaba 9 s, y los demás
esperaban detrás.

**El arreglo.**
- `cortacircuitos.Cortacircuitos`: a los 3 fallos seguidos no se pregunta en 5 min, y después basta un fallo para otra
  pausa. Traza al cortar y al volver, con cuántas consultas se saltaron. Saltar es «no se sabe»: no se guarda en
  `cas_cache` (L65). Una clave rechazada no es una caída. `cas_vigia` usa `consultar` y prueba siempre de verdad.
- Las tres consultas salen a la vez y se leen en el mismo orden de antes. En el join, `_adelantar` nunca lanza: una
  excepción ahí dejaría a la persona con el mute provisional para siempre.
- Dos «limpio» falsos que aparecieron al hacerlo: un fallo de lols quedaba una hora en caché como limpio, y `/scanuser`
  decía «limpio» sin respuesta. Los dos miran ahora `lols_bot.corte.sano`.

**Por dónde entra cada uno.** `seen_users.join_via` y `via=` en la línea `join user=…`: `carpeta`, `enlace:<nombre o
huella>`, `solicitud`, `añadido` o `directo`. Solo se apunta (test con `ast`). Va en una columna y no en el registro de
bans porque para medir hace falta también la gente normal. Del enlace se guarda una huella: la dirección es una invitación
que funciona. Falta medir en enero si el spam se agrupa por enlace.

**La prueba que no probaba nada.** La primera escena de «se piden a la vez» esperaba a que llegaran las tres consultas y
miraba si habían llegado. Pasaba igual pidiéndolas en fila: la primera se cansaba de esperar, y al final llegaban todas. Se
vio al estropear el código a propósito. Ahora cuenta como fallo que alguna se canse.

**La regla.** Una prueba de concurrencia se da por buena cuando falla con el código en fila. Tests:
`tests/test_resistencia_l72.py` y la escena «Listas externas» de `scripts/simular.py`.

<a id="l73"></a>
## L73 · El casino otra vez: expulsión en vez de ban, y una foto que no dio tiempo a leer

**El caso (8 y 9-dic-2026).** El timo de L68 llegó dos veces más, con otra web y otro código. El 9-dic el OCR lo leyó
(908 caracteres, enderezada) y saltó el ancla del bono: 60 + 10 = 70, **expulsión**. La cuenta podía volver. Y el aviso
decía «publicó el testimonio típico de una estafa de inversión», que no estaba en la foto. El admin: «no has podido
corroborar mediante OCR que efectivamente es spam? Se ve el típico diseño de perfil de Twitter». La noche antes, la misma
foto en otro grupo: «OCR: no se pudo leer la imagen» dos veces, ninguna regla y ninguna fila en `moderation_log`. Estuvo
2 h 30 min, hasta que otro admin la baneó a mano.

**Lo que se midió.**
- La foto, con el OCR del bot: tal cual, 532 caracteres y 0 puntos; enderezada, 908 y 70. Leer, leía.
- Por qué no leyó la noche antes: la máquina iba saturada por un trabajo ajeno (92 % de CPU, cola de 32). Tesseract abre
  4 hilos y, con la CPU disputada, se pasan el tiempo esperándose. La misma imagen en un contenedor con un núcleo: 10,1 s
  con 4 hilos y 1,1 s con uno. Con tres procesos compitiendo: más de 60 s (no acabó) frente a 12 s. Sin carga, 1,2 s de
  las dos formas y el mismo texto.
- El tope de 8 s convertía «no acabó» en una cadena vacía, igual que «no hay letras», con una línea INFO. Nadie podía
  enterarse.
- La prisa y la captura de perfil, contra los 963 textos guardados (muestras, mensajes recientes, primer y último
  mensaje de cada persona y auditoría): la prisa sale en 2, que ya eran anuncios; la captura y el ancla, en 0; ninguna
  puntuación cambia respecto a lo que corría.

**El arreglo.**
- `ocr.py`: Tesseract con `OMP_THREAD_LIMIT=1` (el entorno lo cambia). `leer_con_estado()` devuelve `(texto, agotada)`;
  fuera de `ocr.py` nadie usa `leer()` a secas (test con `ast`). Un Tesseract que falla (un idioma que falta, un formato
  raro) lo dice con WARNING y su error.
- `_hits_de_la_imagen`: si la primera lectura se agota, no gasta otro tope con el grupo esperando. Lanza
  `_reintentar_imagen_aparte` (tarea aparte, 60 s, de una en una). El reintento actúa solo en lo más claro: ban o
  expulsión, confianza < 40, sin modo suave ni veto del modelo, y si nadie ha actuado ya sobre ese mensaje. Lo demás va al
  privado con los botones. Si sigue sin leerse: WARNING siempre, y aviso «no he podido leerla» si la confianza es < 40.
- `posts_reader`: lo que no dio tiempo a leer ya no se recuerda como «sin texto».
- `investment_scam`: junto al bono, y solo con él, +30 la prisa (`investment_urgency.txt`, editable) y +30 la captura de
  un perfil de red social (≥3 rasgos de la pantalla: pestañas, seguidos, seguidores, fecha de alta, post fijado). No
  cuentan como señal para pasar la criba. El caso: 60 + 30 + 30 + 10 = 130, ban.
- `rule_explain.explain(rule, payload)`: una frase para el testimonio, otra para el sorteo y otra para el bono, y «El
  texto estaba dentro de la imagen» si salió del OCR. Los hits de una imagen llevan `de_imagen` y `texto_imagen` (600
  caracteres) en la auditoría: la próxima vez se podrá medir sobre lo que se leyó.

**Lo que no cubre.** El reintento no repite toda la ruta del mensaje (el perdón, los umbrales de avalancha): por eso
solo actúa en el caso claro y lo demás lo pregunta. Una máquina tan cargada que ni en 60 s lee: avisa. La captura de
perfil reconoce la pantalla de X en inglés y en español; otras redes, no.

**La regla.** «No pude mirar» y «miré y no había nada» son dos respuestas, y la función tiene que poder dar las dos; si
devuelve lo mismo, el fallo es mudo. Un motivo que cubre tres timos con una frase miente en dos. Y una escena que solo
comprueba «ban» no nota que falta una de dos señales que suman: se comprueban los puntos. Tests:
`tests/test_casino_l73.py` y la escena «El casino en una foto» de `scripts/simular.py`.

<a id="l74"></a>
## L74 · La cuenta robada de un veterano publica el timo en una foto, y la confianza la protegía

**El caso (9-dic-2026).** Dos horas después de desplegar L73, el mismo timo en otro grupo (otra web, otro código). Esta
vez no lo publicó una cuenta recién llegada: lo publicó una con 58 mensajes antiguos y confianza 90. El bot no dejó ni
una línea en el log ni una fila en `moderation_log`. Estuvo 40 minutos, hasta que un admin la baneó a mano con el motivo
«cuenta robada».

**Lo que se midió.** Tres cosas la dejaban pasar, una detrás de otra.
- La imagen solo se leía en los primeros mensajes (`is_first`), y este no lo era.
- La foto, con el OCR del bot: tal cual, 805 caracteres y 90 puntos (el bono y la prisa; sin el +10 de primer mensaje),
  que es expulsión. Enderezada, 972 caracteres y 120. Pero la segunda lectura solo se hacía si la primera no daba nada.
- Con 120 tampoco habría caído: `investment_scam` no es regla dura y con confianza ≥ 70 la acción se anula y se avisa.
- Cuánto llevaba callada: la base no lo sabía (`last_msg_ts` vacío: historial importado). Telegram, preguntado por lo
  anterior a ese mensaje, contestó en 0,1 s: 17 meses.
- El coste de leer más: de 6.197 personas con más de 3 mensajes, 6.013 no tienen fecha de último mensaje (el bot la
  apunta desde mayo de 2026). En 5 días escribieron 18 personas con historial, y 5 volvían de un silencio de 90 días o
  sin fecha. Leer la imagen sin texto de esas 5 no es leer cada foto del grupo.

**El arreglo** (decisión del admin: «Banear como cuenta robada»).
- La imagen sin texto se lee en los primeros mensajes **y de quien vuelve tras 90 días callado o sin fecha**
  (`cuenta_robada.vuelta`, con la fila de `seen_users` de antes de apuntar el mensaje). De quien vuelve no se juzga como
  primer mensaje (`primero=is_first`): los puntos son los de ese texto escrito por él.
- Volver dura un día (`VUELTA_S`, en memoria): la cuenta robada puede saludar y mandar la foto después. La vuelta
  recuerda el último mensaje de antes, el primero de la vuelta y cuántos lleva. Una edición no es volver.
- `_leer_y_juzgar`: la lectura enderezada se hace también si la primera da algo pero no llega a ban. Se queda con la que
  más suma, así que nunca se pierde un hit que ya salía.
- `_robada_por_imagen`, antes de mirar la confianza y también en el reintento de la imagen: si los hits **de la imagen**
  llegan solos a ban, es un veterano (sin contar lo escrito desde que volvió, sin warns), no es admin y llevaba ≥ 90 días
  callado, se trata como la cuenta robada del barrido de bios: `cuenta_robada.expulsar(via="imagen")`. Ban federado,
  aviso en el grupo 24 h, y privado con «Bien baneada / Desbanear», lo que decía la imagen y la foto copiada antes de
  banear.
- Cuánto llevaba callada: `cuenta_robada.ultimo_antes_de`. La fecha de la base de antes de volver y la de los demás
  grupos; si no hay, Telethon con `max_id` del primer mensaje de la vuelta (sin él contestaría con el de ahora). **Si no se sabe, no se banea**:
  sigue la ruta de siempre y la confianza lo convierte en un aviso que suena.
- `expulsar` audita antes de banear (la limpieza del ban borra el mensaje) y de una imagen no ficha destinos: el OCR lee
  también el enlace del perfil que la foto imita.

**Lo que no cubre.** Quien escribe a menudo y manda una foto: no se lee (es el coste que se decidió no pagar). La cuenta
robada que espera más de un día entre el saludo y la foto, o un reinicio del bot entre los dos. Una imagen que en un
veterano se queda en expulsión: aviso al admin, no ban.

**La regla.** Una regla que se salta por confianza protege también a quien ha robado esa confianza: la cuenta que vuelve
tras meses callada se mira como nueva. Y arreglar un caso no es arreglar su clase: L73 dejó el timo en ban para el
recién llegado y dos horas después entró por la cuenta de un veterano. Antes de cerrar un arreglo, preguntarse por qué
otras puertas entra lo mismo. Tests: `tests/test_robada_imagen_l74.py` y la escena «El veterano callado que vuelve con el
timo en una foto» de `scripts/simular.py`.

<a id="l75"></a>
## L75 · Alguien bloquea al bot por privado y llega «Perdí acceso a un grupo»

**El caso (10-dic-2026).** Una persona escribió al bot por privado y recibió el mensaje de «el bot es de código
abierto» (`publico.py`). A los 75 s lo bloqueó, a los 3 min lo desbloqueó y a los 17 s lo volvió a bloquear. Al admin le
llegó dos veces «⚠️ Perdí acceso a un grupo: me han BANEADO de 7536503030 · Por: @… (7536503030)». El número era el id
de la persona, el mismo en el grupo y en el autor. Preguntó: «¿El bot sigue en algunos grupos ajenos?».

**Lo que se midió.**
- Telegram manda el bloqueo de un privado como `my_chat_member` con estado «kicked», y el desbloqueo como «member». En
  un privado el `chat.id` es el de la persona y no hay título. `on_my_chat_member` no miraba el tipo de chat: lo trataba
  como un grupo, lo apuntaba en `bot_chats` y avisaba de que lo habían echado.
- `bot_chats` tenía 5 privados apuntados así. Salían en `/chats` como «❌ … (private) sin permisos».
- En qué grupos está el bot de verdad, preguntado a Telegram: los 4 propios, admin y con permiso de restringir. Los otros
  3 supergrupos de `bot_chats` (dos ajenos del 25-sep y uno de mayo) dan «Chat not found»: ya no está en ellos.

**El arreglo.** En un privado, `on_my_chat_member` deja una línea `privado: user=… bloquea/desbloquea al bot` y vuelve,
sin aviso ni fila. `_ensure_chat_registered` tampoco apunta un privado. `all_chats()` no devuelve privados, así que los 5
viejos dejan de salir sin borrar nada.

**La regla.** Un update que se llama igual en un grupo y en un privado no significa lo mismo en los dos: antes de
avisar, mirar el tipo de chat. Tests: `tests/test_privado_bloqueo.py`.


<a id="l76"></a>
## L76 · «Le he dado a nada y se queda el mensaje tal cual»: firmar cada decisión y avisar a más admins

**El caso (13-dic-2026).** Llegó «🤔 Algo que he dejado pasar» por una foto con una pregunta sobre un programa. El admin
pulsó «Nada 👌» y el aviso se quedó igual, solo sin botones. Pidió dos cosas: que dijera «decidido por X el día X a la
hora X», y que los avisos pudieran llegar a varios admins, porque sus grupos tienen más y solo los recibía él.

**Lo que había.** Diez tipos de aviso con botones, cada uno con su forma de cerrarse: unos solo quitaban los botones
(`_quitar_botones`), otros añadían «por el admin» y solo la cuenta robada decía el nombre. Todos los botones, salvo los
de la cuenta robada, los podía pulsar solo `ADMIN_USER_ID`, también en el grupo de moderación de `ADMIN_NOTIFY_CHAT_ID`.

**Lo que eligió el admin** (con `AskUserQuestion`): las dos vías a la vez, «Da ambas opciones». Una, él elige en el panel
qué admins de sus grupos reciben los avisos por privado. Otra, el grupo de moderación, donde ahora deciden también sus
admins. Y el ban de alguien del equipo, «En todos, como tú (Recomendado)»: federado.

**El diseño (`src/equipo.py`).**
- `equipo.enviar(bot, db, cfg, origen, …)` manda el aviso al destino de siempre exactamente como antes (devuelve su
  mensaje y propaga el error) y después una copia a cada elegido que es admin de `origen` (comprobado con
  `getChatMember`, 10 min de caché). Las copias no llevan los botones del dueño (silenciar, la tuerca de ajustes), se
  tragan sus errores y quedan apuntadas con el principal en `avisos_copias`. Un `Forbidden` marca al elegido como «no ha
  abierto el bot» (⚠️ en el panel) y `/start` lo quita.
- Solo los avisos de moderación de un grupo pasan por ahí (15 funciones, fijadas por test). Los técnicos (errores,
  versiones, CAS, la cuenta secundaria, permisos recortados) siguen siendo solo del dueño.
- Al decidir: `puede_decidir` (el dueño; un admin del grupo de moderación si el aviso está allí; un elegido, en su
  privado y si es admin del grupo del aviso, preguntado en ese momento), `reclamar` (la primera decisión gana, con
  `INSERT OR IGNORE` en `avisos_decididos`; el segundo recibe «Ya lo decidió X» y su copia se pone al día) y `firmar`
  (el aviso y todas sus copias con el resultado y «Lo decidió X el D a las H», sin botones; si no cabe, se quitan los
  botones y la firma va en una respuesta callada).
- Siguen siendo del dueño los avisos que vigilan a otros admins (ban manual, readmisión, bans en masa): el admin
  vigilado recibiría el aviso sobre sí mismo. Y lo que cambia el bot para todos: con «Legítimo/Spam» del equipo se actúa
  pero no se guarda muestra para el clasificador, y la tuerca de ajustes no sale en las copias.
- El panel está en `/alertas` (también desde `/config` ▸ 🔔): «👥 Otros admins que los reciben», con los admins humanos
  de los grupos del bot y cuántos grupos administra cada uno. Elegir o quitar se le dice al interesado por privado.

**Lo que se probó.** 36 tests en `tests/test_equipo_l76.py`. Seis errores metidos a propósito (copias con los botones
del dueño, dos decisiones, firmar solo el pulsado, copias a quien no es admin, el equipo enseñando al clasificador,
decidir desde el chat de otro): los seis los caza la suite. Los meta-tests de sonido (`test_sonido_avisos`) y de copia y
aviso por separado (`test_meta_avisos`, L55) reconocen ahora `equipo.enviar`: sin eso habrían pasado en verde sin mirar.

**La regla.** Un aviso con botones se cierra con `equipo.reclamar` + `equipo.firmar`, nunca editándolo a mano: dejaría
las copias de los demás con botones vivos. Un aviso de moderación nuevo va por `equipo.enviar`, nunca con `chat_id=
cfg.admin_notify_chat_id` a pelo. Los dos los vigila un meta-test.


<a id="l77"></a>
## L77 · «Error interno: Conflict» por una lectura suelta que se pisó: no era otra copia

**El caso (14-dic-2026, 22:24:45).** Llegó al privado, sonando, «⚠️ Error interno del bot · Conflict: terminated by
other getUpdates request; make sure that only one bot instance is running». El admin lo pegó sin más.

**Lo que se miró.**
- Un solo `Conflict` en todo el log del contenedor (desde el 10-dic), sin cortes de red alrededor.
- Ninguna otra copia: en el N100 solo `cazaspam-bot` (los otros `python -m src.main` son otros bots, cada uno con su
  token); en el N6005, nada. Ningún script ni ninguna sesión llamó a `getUpdates` con este token.
- `getWebhookInfo` a los 4 minutos: sin webhook y 0 actualizaciones pendientes. El sondeo de PTB reintenta solo tras un
  `TelegramError` (`network_retry_loop`), así que el bot siguió leyendo.

**Por qué salía como error interno.** `Conflict` hereda de `TelegramError`, no de `NetworkError`: `_on_error` no lo
tomaba por algo de red y lo mandaba con traceback y aviso que suena. Telegram lo da cuando dos lecturas con el mismo
token se pisan. Con otra copia de verdad se
repite cada pocos segundos, porque cada una corta a la otra, y mientras tanto cada copia recibe solo parte de los
mensajes: eso sí deja pasar spam.

**El arreglo.** En `_on_error`, un `Conflict` se cuenta en una ventana de 5 minutos (`_conflictos_recientes`). Con menos
de 3, un WARNING y nada más. Con 3 o más, un ERROR y el aviso `main.conflicto`, que dice qué pasa y qué hacer (buscar
la otra copia y pararla, o pedir un token nuevo a @BotFather), una vez por hora y con su propio freno, para que el del
error interno no lo tape. 6 tests en `tests/test_conflicto_l77.py`; dos errores metidos a propósito (avisar con el
primero, compartir el freno) los cazan.

**La causa, encontrada después (el admin preguntó «¿has encontrado la causa?»).** Un corte de internet del N100: el
túnel de Cloudflare registra «no recent network activity» de 22:24:00 a 22:25:17, con una reconexión breve a las
22:24:35. Entre las 22:24:45 y las 22:24:48 dieron el mismo `Conflict` cuatro bots con cuatro tokens distintos: este,
el de enlaces de Amazon (systemd), `botchollos` y el `telegram_bot` de Home Assistant. Una segunda copia no explica
cuatro tokens a la vez. Lo que pasa: el corte deja colgada en Telegram la lectura larga de cada bot; al volver la red,
la librería abre otra, y Telegram corta una de las dos con `Conflict`. `red-vigia` mide cada 3 minutos y no lo vio.
Para buscar la causa de un error de Telegram, mirar primero si otros bots del servidor lo dieron a la vez (journal y
`podman logs` de todos los contenedores) y el journal de `cloudflared`.

**Y un fallo de los tests que salió al documentarlo.** El commit de esta corrección, hecho en la carpeta del proyecto
(no en un worktree), falló en el simulador: tres escenas del OCR. `src/config.py` llama a `load_dotenv()` al
importarse, y el primer test que importaba `main` (ya lo hacía `test_auditoria_l57`) metía el `.env` de producción en
el entorno. Pasaba suelto y en los worktrees, que no tienen `.env`. Arreglo en `tests/conftest.py`: `load_dotenv` no
hace nada en los tests. Lo vigila `test_los_tests_no_cargan_el_env_real`, que no enseña valores si falla.

**La regla.** Un error que el sondeo resuelve solo no es «error interno»: se avisa cuando se repite lo bastante como
para que haya algo que hacer, y con un texto que lo diga.


<a id="l78"></a>
## L78 · «Cada uno lo configure como quiera»: admins que se apuntan solos y avisos de error que se explican

**El caso (14-dic-2026).** Tras L76 y L77, el admin pidió dos cosas. Sobre los avisos para varios admins: «implementa
todo, en mi caso seguiré como estoy pero cada uno lo configure como quiera». Lo que faltaba era la tercera opción de la
pregunta del 13-dic, «Cualquier admin que lo pida». Y sobre el aviso «Error interno · Conflict»: «estaría bien que el
mensaje se explique mejor, en castellano si es el idioma principal […] y que diga en qué afecta, si se debe reiniciar,
si contactar en github con el creador si no pasa nada etc».

**Lo que eligió** (`AskUserQuestion`, al principio): el ban de un admin que se apunta solo, **«Solo en su grupo
(Recomendado)»**, como el ban a mano de otro admin. Los que elige el dueño siguen como él («En todos, como tú», L76).
Y desplegar al terminar sin volver a preguntar.

**Avisos para varios admins.**
- `equipo_modo` en `bot_text_prefs`: «dueño» (defecto, y lo que vale si no se puede leer) o «libre». Se cambia arriba
  del panel del dueño. Con «libre», cualquier admin de un grupo moderado abre `/alertas` en su privado y se apunta
  (`equipo_apuntados`). Al dueño le llega una línea callada.
- Cada uno en su `/alertas` (lo que ve un admin que no es el dueño): parar o reanudar sus copias (un elegido queda en
  `equipo_pausados`, ⏸️ en el panel) y su sonido (`equipo_sonido_<uid>`, los mismos tres modos que el dueño). El `/start`
  de un admin le dice dónde está, si puede usarlo.
- El sonido de cada copia necesita saber si el aviso era importante, y `equipo.enviar` solo recibe el `disable_notification`
  del dueño. `notify_prefs.sin_sonido` apunta su `importante` en un ContextVar que `enviar` lee al empezar. Funciona
  porque cada llamada lleva el `sin_sonido(...)` en línea, y eso lo fija un test.
- El ban de un apuntado: `equipo.solo_su_grupo` (decide en su privado, no es el dueño ni un elegido). En el aviso de
  confianza y en los sospechosos, `federation.ban_en_un_grupo` (audita antes, banea y retira sus mensajes de ese grupo);
  en la revisión y el flood, `solo_aqui` en el payload de `_apply_action`. No ficha destinos: eso vale para todos los
  grupos. El aviso del dueño se queda con «🌐 Banear en todos» (`eqext:`), que firma debajo sin reclamar y solo pulsa el
  dueño. Un admin del grupo de moderación sigue como hasta ahora: ese grupo lo monta el dueño.

**Avisos de error.** El texto ya salía en el idioma del bot, pero solo traía el error de Telegram, en inglés. Ahora
`_texto_error` dice dónde pasó (un grupo y su nombre, un botón, una tarea programada o la lectura de mensajes), qué es
(16 errores de Telegram conocidos, explicados), en qué afecta, que no hace falta reiniciar (si se cuelga, `vigia_cuelgue`
lo reinicia) y si es un fallo del bot. Si lo es, trae un issue de GitHub ya rellenado con versión, tipo, fichero y línea,
sin ids ni @ (`_sin_datos`), con `&amp;` en el `href` para que Telegram no rechace el HTML. Si no se puede explicar,
sale el error a secas: explicar nunca deja sin aviso. El de otra copia (L77) lleva las mismas preguntas.

**Lo que se probó.** 27 tests en `tests/test_equipo_libre_l78.py` y 14 en `tests/test_avisos_error_l78.py`. Tres errores
metidos a propósito (el apuntado banea en todos, las copias suenan como el dueño, los ids llegan al enlace) los caza la
suite.

**La regla.** Lo que cada instalación quiera distinto va en un ajuste con el defecto de siempre, nunca cambiando lo que
ya tiene quien no lo toca. Y un aviso que pide algo al admin dice qué ha pasado, qué afecta y qué hacer, en su idioma.

<a id="l79"></a>
## L79 · La portada de una noticia a los 9 segundos: la prisa no es contenido

**El caso (17-dic-2026, 02:33, Windows 11).** «enchantment» entró, pulsó el botón de verificación a los 3 s y a los 9 s
mandó una imagen sin texto: la portada de una noticia de Computer Hoy («a partir de 2027 ya no podrás usar Rufus para
saltarte los requisitos de instalación de Windows 11»). `jfm_fast` 30 + `first_msg_media` 90 = 120: baneado en los cuatro
grupos. El admin: «no era spam […] estaría bien poner el perfil clicable, quizás reenviar su mensaje en vez de copiar».
Desbaneado con su OK.

**Cuatro fallos en un aviso.**
1. La decisión. El bot había leído la imagen dos veces (135 y 120 caracteres) sin que saltara nada, y el perfil era
   normal. El perdón de L64 pide que el adjunto sea la única regla, y la prisa lo impedía. L64 dejó esa combinación como
   ban por un solo caso, el de Joka, cuando el OCR todavía no cazaba los sorteos cripto.
2. El motivo mentía: «con un perfil sospechoso», con `is_suspicious: false` en el propio payload. L64 ya lo había visto
   y solo cambió «una foto o vídeo» por «un adjunto».
3. El nombre llegaba sin enlace.
4. No se podía deshacer desde el aviso.

**Medido.** `jfm_fast` + `first_msg_media` con el perfil normal, en todo `moderation_log`: 3 casos. Joka (sorteo cripto,
3-oct) y el bono del casino (27-nov) caen hoy por lo que dice la foto; el tercero es este. La prisa no aportaba ningún
acierto que el contenido no dé ya.

**Lo que se hizo con la decisión.** `_foto_con_prisa`, tercera puerta de `_perdon_por_contenido_limpio` (decisión del
admin: «no banear y avisarte», para cualquier foto que el bot haya podido mirar, tenga texto o no). Pasa por las
condiciones de L64 (sin enlace, mención, botones, reenvío ni vía bot) y exige además que la imagen se haya leído de
verdad. `_hits_de_la_imagen` devuelve una lista vacía también sin OCR, con la descarga fallida o sin tiempo, así que la
caché guarda si se llegó a mirar (`_imagen_mirada`). Siguen siendo ban con esa prisa: un sticker, un vídeo, una foto que
no se pudo leer, y todo lo que llegue antes de 5 s (`jfm_too_fast`).

**El enlace al perfil.** Se probó con el bot de verdad, mandando avisos al privado y borrándolos. Telegram acepta
`<a href="tg://user?id=…">` y, si la persona oculta su cuenta al reenviar, quita la entidad sin dar error: el nombre llega
como texto. Reenviar su mensaje no lo arregla, porque es el mismo ajuste (`MessageOriginHiddenUser`). Con la cuenta
visible funcionan los dos. `tg://openmessage?user_id=` y `t.me/@id…` no se filtran, pero al admin no le abrieron el
perfil. Por eso: se reenvía (`equipo.reenviar`, con la copia de respaldo), `equipo.oculta_su_cuenta` lee en el reenvío si
la cuenta está oculta, y entonces el aviso lo dice y trae el perfil de `_perfil_para_aviso`. Como leerlo tarda, el
mensaje se borra del grupo antes de montar el aviso. Los enlaces por id escritos a mano en otros avisos pasan por
`enlaces.al_perfil` (hay test con `ast`).

**«No era spam».** Ya existía `/notspam <id>`, pero callaba la regla tal como se guarda, «jfm_fast+first_msg_media», y al
juzgar se pregunta por cada una: con dos reglas no callaba ninguna. Tampoco auditaba. El botón y el comando usan ahora
`federation.no_era_spam`: desbanea, audita y calla cada regla por separado 7 días para esa persona. Lo pulsa el dueño o un
admin elegido por él; quien se apuntó solo, no (su palabra vale en su grupo y el ban es de todos). Solo lo que juzga el
dueño enseña al clasificador.

**Lo que no se tocó.** `jfm_cron` + una foto (escribir justo a las 24 h de entrar) también suma ban por pura forma; no hay
ningún caso.

**Lo que se probó.** `tests/test_foto_rapida_l79.py`, cuatro escenas en el simulador (la noticia, una foto sin letras, el
casino con la misma prisa y la que no da tiempo a leer) y nueve errores metidos a propósito, todos cazados.

**La regla.** «No ha saltado nada» no es «lo he mirado y está limpio»: quien perdona por contenido tiene que saber que se
leyó. Y una excepción que se dejó por un caso se vuelve a medir cuando cambia lo que caza ese caso.

<a id="l80"></a>
## L80 · «Dice primer mensaje pero era su segundo»: las reglas de los tres primeros no sabían cuál era

**El caso (21-dic-2026, Windows 10).** «Agustín» entró el 16-dic. El 21, a las 17:47, preguntó si Windows 10 Pro tenía
aún soporte y si convenía la LTSC IoT. A los 10 s mandó un sticker de Pepe con un café. `first_msg_media` saltó con 90 y el
perdón de L64 (perfil normal, solo un adjunto) lo dejó en «Algo que he dejado pasar»: «primer mensaje es sticker … un
adjunto en su primer mensaje». El admin: «dice primer mensaje pero era su segundo mensaje y es un sticker común».

**La causa.** «Primeros mensajes» son los `FIRST_MSG_WINDOW` (3) primeros (`is_first = msg_count <= 3`), y todas las
reglas que los miran decían «primer mensaje» en los tres. Los detectores recibían un `bool`, sin saber cuál era.

**Medido** (todo `moderation_log`). Reglas que dicen «primer mensaje» y actuaron sobre uno que no lo era: `jfm_fast` 22
de 45, `first_msg_media` 15 de 28, `external_mention_or_link` 12 de 128, `commercial_ad` 2 de 17, `forward_first_msg`
2 de 11, `jfm_too_fast` 1 de 5, `investment_scam` 1 de 2. De los 7 avisos de «solo un adjunto» que ha habido, los 7 eran
gente normal, y en los 6 contestados se pulsó «Nada»; 5 llegaron tras una pregunta normal sobre Windows. Tras un texto así,
la regla del adjunto ha saltado 10 veces y ninguna era spam confirmado: se le preguntó al admin si dejar de avisar y
eligió **seguir avisando, con el número real**. Uno de esos 10, JOSE GIL (19-oct), seguía baneado en los 4 grupos solo
por no tener @ ni foto (que desde L67 no cuenta): desbaneado con `federation.no_era_spam`, con su OK.

**El arreglo.** `orden.cual_mensaje(n)` da «primer mensaje», «segundo mensaje», «tercer mensaje» o «mensaje n.º N» (sin
número, «primer mensaje»: `/scan`, bots y canales se juzgan «como si fuera el primero»). Cada detector que lo escribe
recibe `n_mensaje=msg_count` y lo deja en el payload: el adjunto, el reenvío, el anuncio, el timo de inversión, solo
emojis, Premium con enlace, la historia (ya recibía `msg_count`), el alfabeto, la cita de un canal y la mención externa
(estos cuatro saltan también después, más flojos: el número va en el payload solo si era uno de los primeros, y su
explicación base ya no dice «primer mensaje»). La lectura de imágenes lo pasa hasta sus detectores, también en el
reintento. `rule_explain` usa `rule.<regla>.n` (o `.normal.n`) cuando el payload trae el número. La prisa dice «Escribió a
los N s de entrar», que vale para cualquiera desde L69, y las dudas del OCR dicen «de alguien sin historial».

**Lo que no se tocó.** Las frases públicas al banear (quips) que dicen «primer mensaje»: son de tono y no explican nada.
Los avisos viejos de `moderation_log` no tienen el número y siguen con la frase de siempre.

**Lo que se probó.** `tests/test_orden_mensaje_l80.py`: el caso de Agustín del detector al aviso, el ordinal en los dos
idiomas, los demás detectores, un meta-test sobre los JSON (ningún motivo ni explicación dice «primer mensaje» salvo
`jfm_cron` y las bases con variante `.n`) y otro con `ast` (toda llamada de `on_message` y del OCR a un detector que
escribe el ordinal pasa el número). Escena en el simulador: pregunta y a los 10 s un sticker, sin castigo y con
«segundo mensaje» en el aviso. Siete errores metidos a propósito, todos cazados.

**La regla.** Un texto que afirma un dato («su primer mensaje», «a los 21 s») tiene que salir del dato del mensaje que se
juzga, no del nombre de la regla.

---

<a id="l81"></a>
## L81 · Bienvenidas con plantilla, de temporada y seguidas: lo que cambia cuando duran horas

**El encargo** (21-dic-2026, Windows 10 y 11): el anclado lo primero, el enlace a las claves más abajo, una felicitación
de Navidad al azar y «no borres el mensaje de bienvenida hasta unas 12h después a menos que entren varios nuevos y sean
seguidos los mensajes (esto creo que ya estaba así)». No estaba: duraba 5 min (15 la de quien entra sin verificación) y
nada miraba si había varias seguidas. Al enseñarle el diseño lo dejó en **3 h como máximo y mensajes silenciosos**, y
quitó el botón del anclado, que repetía el enlace.

**Medido** (30 días). 79 entradas en Windows 10 y 92 en Windows 11; se verifican 46 y 38, casi todos en menos de un
minuto (41 y 34); como mucho 4 en 12 h. El mensaje que `getChat` da como anclado en Windows 11 no es el de las normas,
sino el último que se ancló (un chollo): el enlace bueno es el del botón de siempre, `t.me/Windows11ESP/2`.

**Cómo está hecho.** Dos ficheros opcionales por grupo, fuera del repo: `<chat_id>.plantilla.txt` (HTML con `{saludo}`;
sustituye al pie y a los botones, y silencia también el «Soy humano») y `<chat_id>.<MM-DD>_<MM-DD>.txt` (frases entre dos
fechas, puede cruzar el año). Sin ellos no cambia nada en ningún grupo. La duración es `verified_ttl_s` de siempre, puesta
a 10800 **solo en esos dos chats y directamente en la base**: con `/sync` encendido, el panel la aplicaría a todos.

**Las seguidas** (`_recortar_seguidas`): al publicarse una bienvenida, la anterior se borra al cumplir 15 min si no hay
nada en `mensajes_recientes` entre las dos. Se mira al **publicar** el saludo y no al entrar la persona: una de cada
cuatro entradas caduca sin verificarse y no deja saludo, así que borraría el de otro sin poner nada. Lo que escribe un
admin anónimo o un canal no está en esa tabla: ahí la vieja se va a los 15 min aunque hubiera algo en medio.

**Tres fallos que con 5 min casi no se veían**:
- Con «no borrar nunca» (0), la hora del aviso de «Soy humano» seguía en `borrados_pendientes` y el barrido borraba el
  mensaje a los 15 min. Desde L61.
- El job de una bienvenida vieja borraba la fila de `pending_verifications` de esa persona, fuera la que fuera. Quien
  salía y volvía a entrar con otro botón sin pulsar se quedaba silenciado sin fila: nadie lo habría soltado.
- La de quien entra sin verificación duraba 15 min fijos, dijera lo que dijera el chat.

**Lo que se probó.** `tests/test_bienvenida_l81.py`, con una cola que imita a la de verdad (nombres, horas y
cancelaciones), y trece errores metidos a propósito, todos cazados. La primera pasada de esos errores no valió: dos tests
ya fallaban sin tocar nada y todo salía «cazado». **La prueba de mutaciones empieza por el código sin tocar en verde.**

---

<a id="l82"></a>
## L82 · Repaso de los scripts: cada «no he podido» que se contaba como otra cosa

**Por qué** (22-dic-2026): el admin pidió a las sesiones que repasaran lo que tienen montado. En los scripts salió el mismo
fallo con cinco caras: un error que se tomaba por un estado normal.

- **`update.sh`, compilar**: `up --build` que falla por la red contaba como «la versión nueva no arranca». La apuntaba en
  `.update-failed`, así que la automática no la probaba nunca más, y si la vuelta atrás tampoco compilaba avisaba de «el bot
  está parado» con el contenedor viejo en marcha. Ahora compila antes de tocar nada; si no puede, deshace el `merge` y sale.
- **`update.sh`, copia**: cualquier fallo de la copia decía «el bot no está en marcha» y seguía sin copia. Ahora pregunta
  primero si está en marcha (`exec true`); si lo está y la copia falla, no actualiza.
- **`update.sh`, imagen**: `pull` mueve la etiqueta aunque luego no se instale (`--check`, versión mayor, una que ya falló,
  contestar que no). El siguiente `up -d`, por cambiar el `.env`, arrancaba justo la descartada. `leave_as_it_was` la devuelve.
- **pre-commit**: comprueba la carpeta de trabajo, no lo preparado. Un fichero sin añadir daba verde aquí y rojo a quien
  clonara. Ahora se niega y lo dice. Entran también los documentos con cifras, `scripts/` y `update.sh`.
- **`llm_veto`**: los modelos 5 razonan por defecto y eso sale de `max_tokens` (documentación de Anthropic, 22-dic). Con 64
  la respuesta podía salir vacía, que se leía como «no vetar» sin decir nada. Son 1024 y el vacío deja un WARNING. Aquí está
  apagado y no se ha medido con la API: antes de encenderlo, probarlo con mensajes reales y mirar los 8 s de tope.

De paso, fuera del repo una copia `.bak` de un script personal que entró con un `git add -A` el 29-ago (sin secretos ni
datos), y tres opciones `LLM_*` que se leían y no usaba nadie.

**Lo que se probó.** Los tests nuevos (`test_update_sh.py`, `test_pre_commit.py`, `test_llm_veto.py`) se escribieron primero:
11 en rojo con el código de antes, todos en verde después.

---

<a id="l83"></a>
## L83 · Tarjetas robadas: un ban correcto por el motivo equivocado

**El caso** (22-dic-2026, Windows 10). Una cuenta sin foto entra, se verifica en 8 s y al minuto publica «Daily restocks of
50,000+ high-validity premium cards (75%-95% success rate) […] BIN filtering […] refund for invalid cards» y un @bot. Ban en
2 s en los 4 grupos, con 130 puntos. El admin pegó el texto: «Claramente si era spam».

**Lo que no se veía.** Los 130 eran de `external_mention_or_link`: una mención y un texto que no es español. El contenido
puntuaba **0**. La traducción al español daba 0 y el original sin la mención también: el mismo anuncio habría pasado. Las
listas tenían `carding`, `fullz` y `cvv shop`, que es como lo llama quien lo persigue, no quien lo vende.

**El arreglo.** Tres compuestos en `en/commercial_illegal_services.txt` y cuatro en la genérica: tarjetas de alta validez,
filtrado por BIN, reembolso de tarjetas inválidas y venta de tarjetas clonadas o con CVV. Una sola no decide (50 de 60); las
tres del caso dan 85, y 105 con un enlace. «Tarjeta», «reembolso» y «bin» nunca van sueltas: en estos grupos son una compra
que falla y un fichero `.bin`.

**Medido**: 1.370 textos guardados (recientes, primeros y últimos mensajes, muestras y `moderation_log`); cambia de puntuación
uno, el del caso. **Editar una lista general pide reiniciar**: la huella que invalida la caché de `load_and_compile` mira solo
`custom/` (lo que se añade desde Telegram), y el proceso en marcha sigue con el patrón viejo. Un `docker exec` engaña: es otro
proceso y lee la nueva.

**La regla.** Un ban correcto también se mira: si la regla que saltó no dice de qué era el spam, falta cobertura.

---

<a id="l84"></a>
## L84 · El anuncio en chino que venía dibujado en un sticker

**El caso** (23-dic-2026, Domótica, 07:28). Una cuenta sin foto, bio ni @ entra, pulsa el botón y horas después manda un
sticker: «足球红单 百家乐稳台 进群免费领红包» (pronósticos de fútbol, bacará, entra al grupo y llévate un sobre de dinero). El bot
dio 90 y lo perdonó (`noop_solo_forma`): un adjunto solo, de un perfil normal, no castiga (L64). El OCR solo miraba fotos y
documentos. El admin: «no puedes transcribir los stickers? Es chino si es spam».

**Lo que no vale.** El título del paquete («加.入.足.球.群👉 @zuqiu200») parecía la señal gratis. Medido en 18.000 mensajes de tres
grupos: de 50 paquetes que usa la gente, unos 20 llevan un @ ajeno en el título y 5 están en ruso, persa o coreano. Tampoco vale
contar letras chinas a secas: el modelo chino las «ve» en 65 de 98 stickers normales, hasta 6 en uno.

**El arreglo.** `ocr.leer_sticker`: el sticker sobre fondo blanco, en grises y a mitad de tamaño, con `chi_sim`, y solo las
palabras con confianza ≥70. El anuncio da 19 letras; los 98 normales, 2 como mucho. Con 8 o más (`STICKER_MIN_LETRAS`) en un
grupo que no permite ese alfabeto, `non_allowed_script`: lo mismo que si lo hubiera escrito. Si no, se lee como cualquier
imagen (español e inglés). Cuesta 0,5 s.

**Los límites.** Solo chino: el modelo ruso leería «COCHE» en cirílico y eso no está medido. Los animados y de vídeo (31 de 86)
no se leen, ni una letra suelta gigante (el resto de ese paquete). Las fotos no pasan por el chino: la etiqueta de un aparato es
una foto normal en un grupo de domótica. Un sticker leído y mandado a los 5-30 s de entrar sigue siendo ban (L79): la primera
versión lo perdonaba y lo cazó su test.

**La medida estaba sucia.** La primera contaba 104 normales y uno daba 19: era el mismo anuncio, que la cuenta mandó otra vez a
las 07:39, más cinco stickers de su paquete. El 19 salía ya en la primera tabla y se leyó por alto. Antes de decir «ningún
normal pasa de 2» se mira qué es el que más da.

---

<a id="l85"></a>
## L85 · CAS redirigía a otra web y el vigía se callaba

**El caso** (22 y 23-dic-2026). Desde la noche del 22 el log repetía «CAS lookup falló … Expecting value: line 1 column 1». Sonaba
a caída pasajera y así se apuntó dos veces («falla a ratos»). No lo era: la última respuesta buena es del 22-dic a las 20:53 y
desde entonces ninguna. `api.cas.chat/check` contestaba 302 hacia `combot.org/check`, que da una página 404. Todo el dominio hacía
lo mismo, también `export.csv` y la portada. La clave no tenía que ver: sin ella pasaba igual, y desde otra red también.

**Lo que se buscó.** La documentación de Combot (`docs.combot.org`, `llms.txt`), su canal de noticias y `api.combot.org/v5`: no
hay otra dirección. Su portada sigue ofreciendo CAS a bots ajenos con un enlace a `cas.chat`. Parece un fallo suyo, así que la
dirección no se cambió: adivinarla sería mandar la clave a ciegas. Acertado: a las 09:19 del 23 volvió a contestar donde siempre,
unas 12 h después. A quien entró en ese rato lo mira el repaso de recién llegados, que consulta las listas durante 7 días.

**Los dos fallos nuestros.**
1. El bot seguía la redirección, leía una página web como si fuera JSON y apuntaba el error del lector, no lo que pasaba. Ahora
   no la sigue y dice «redirige a combot.org (HTTP 302)».
2. `cas_vigia` no avisaba de un «no contesta», por no molestar con un corte de red (L65). Sin límite, eso es un vigilante mudo:
   CAS podía llevar semanas apagado con una línea al día en el log. Ahora prueba cada 6 h y, con más de 24 h desde la última
   respuesta buena, manda un privado callado, uno por caída, y otro al volver.

**La regla.** «No se sabe» puede callarse un rato, no para siempre: todo silencio de un vigilante lleva fecha de caducidad. Y un
error de lectura no es un diagnóstico: antes de escribir «falla a ratos» se mira qué contesta el servicio y cuándo fue la última vez
que contestó bien. Tests: `tests/test_cas_clave.py`.

---

<a id="l86"></a>
## L86 · «Ir al mensaje» llevaba a un mensaje borrado, y el sticker no se veía

**El caso** (23-dic-2026, Domótica). El aviso «Algo que he dejado pasar» del sticker en chino (L84) decía «Mensaje: (sin texto)». Para
saber qué era había que ir al grupo, y el mensaje ya no estaba. El admin: «Como el bot sabe cuando se borra un mensaje, podríamos
poner que el botón de ir al mensaje se actualice […] y si ha publicado algo que no se puede citar entonces lo reenviamos».

**El arreglo.**
1. `mensaje_borrado.py`: los cuatro avisos con enlace (confianza, imagen dudosa, revisión y @admin) se apuntan en `avisos_enlace` con su
   texto y sus botones. Cuando la cuenta secundaria ve el borrado, la línea del enlace pasa a «🗑️ Mensaje ya borrado», en el del dueño y en
   las copias del equipo.
2. `_reenviar_si_no_se_cita`: sin texto, o con un adjunto aunque lleve pie, el mensaje se reenvía encima del aviso, callado y en su propio
   `try` (L55). Si no se puede, el aviso sale igual.

**Por qué se guarda el aviso entero.** La Bot API no deja leer un mensaje ya mandado, y editarlo sin pasar `reply_markup` le quita los
botones. Quien edita uno de esos avisos tiene que dejar guardado cómo queda (`cambiado`): si no, el borrado, que llega después, repone lo
viejo. Pasaba con «Banear», que borra el mensaje y luego firma: el borrado llega en medio. Con la decisión a medias no se toca, y la firma
pone lo que falta.

**Lo que salió de paso.** Silenciar un tipo de aviso desde su botón quitaba todos los botones, también «Banear»: ahora solo el suyo. Y otro
bot puede borrar el mensaje antes de que salga el aviso; ese borrado no se repite, así que se recuerdan los 1.000 últimos.

**Los límites.** Sin cuenta secundaria no se sabe nada de los borrados. Los avisos de antes del cambio no se tocan. Se guardan 7 días.
Tests: `tests/test_mensaje_borrado_l86.py`.

---

<a id="l87"></a>
## L87 · Bienvenidas para cada fiesta: las que se mueven, y el calendario chino que se equivoca

**El encargo** (27-dic-2026). El admin: «programa que cuando finalice la navidad los mensajes aleatorios sean otros de forma
automática […] y el dia de reyes pon mensajes de reyes magos», y luego «estaria bien programar los mensajes segun fecha, los dias de
san valentin otros, […] año nuevo, año nuevo chino, si es un dia festivo importante etc, ya sea de españa o mundial». Eligió los tres
grupos con frases propias: Windows 10, Windows 11 y Domótica.

**Qué faltaba.** Que la Navidad se quitara sola ya estaba (L81). Pero el nombre del fichero solo admitía un día fijo, y Semana Santa,
Carnaval, Año Nuevo chino, Día de la Madre y Black Friday cambian cada año. Y con dos ficheros válidos el mismo día ganaba el primero
por orden alfabético: Inocentes o Nochevieja no habrían salido nunca, tapadas por `12-01_…`.

**El arreglo.** `festivos.py`: cada lado del nombre es un día o una fiesta con días de más o de menos (`pascua-7_pascua`). Gana el tramo
más corto y, a igual duración, la fiesta que se mueve (en 2033 el Día de la Madre cae en 1 de mayo).

**La trampa.** El Año Nuevo chino va en una tabla hasta 2050, no calculado. El calendario chino de ICU, que es el de Node y los
navegadores, da el 7-feb-2027 y el 2-feb-2030. Los buenos son el 6-feb-2027 y el 3-feb-2030: esas lunas nuevas caen a las 23:55 y a las
00:07 de Pekín, y un cálculo aproximado se pasa de día. La tabla está contrastada con la luna nueva (Meeus) y, 2027 y 2030, con fuentes
publicadas.

**La regla.** Un nombre de fichero que no se entiende se dice en el log: un `pascuas_pascuas.txt` callado es una fiesta que no sale y
nadie sabe por qué. Tests: `tests/test_festivos_l87.py`, que también mira los ficheros puestos en esta instalación.

---

<a id="l88"></a>
## L88 · El enlace que ya no está: la prueba va dentro del aviso, y las webs de «nudify»

**El caso** (29-dic-2026, Domótica). «Pepe» entró a las 23:16 con la bio en un solo enlace privado. El bot leyó el destino, lo dio por limpio
y mandó el aviso de revisión: «lleva a «Aprovechen»; decide tú». Pasó la verificación en 2 minutos y escribió «Holi». A las 03:17 el admin
abrió el perfil: «No veo ese enlace, lo ha quitado?». La bio estaba vacía, vista desde dos cuentas distintas.

**Qué era.** Un canal de 52 suscriptores cuya descripción era un enlace de referido a una web de «nudify» (desnudar con IA la foto de
alguien). El bot tenía esa descripción delante y falló dos veces:
1. «Nudify» no estaba en ninguna lista.
2. El aviso citaba solo el título, que no dice nada. La prueba se quedó en el bot, y ni siquiera en la base: solo se guardaba el título.

**El arreglo.** El vocabulario, en `link_target_keywords.txt` (y sus dominios en `adult_domains.txt`). Y el aviso trae el enlace, la hora a la
que se leyó, «si ya no lo ves en su bio, lo ha quitado» y la descripción del destino en una cita. La descripción se guarda también en el
payload (`destino_desc`), para poder medir la próxima vez.

**Lo que no se hizo.** La marca no va en `adult_explicit.txt`: «¿cómo bloqueo nudify.… en el router?» lleva la palabra y el dominio, y habría
sido ban por preguntar. «Desnudar» solo cuenta con su objeto detrás («desnuda a cualquier chica»): «la IA desnuda sus límites» es normal.
Tampoco se banea por tener solo un enlace privado: decide el admin, como hasta ahora.

**Medido.** Los patrones nuevos, 0 coincidencias en los 10.701 textos guardados. Y de las 74 cuentas vistas con un enlace privado en la bio,
las otras 73 acabaron baneadas y ninguna readmitida.

**La regla.** Un aviso que pide decidir lleva dentro todo lo que el bot leyó para dudar. Lo que está en el perfil de otro puede
desaparecer antes de que se mire. Tests: `tests/test_nudify_l88.py`; escenas «Bio con un enlace privado» en el simulador.

---

<a id="l89"></a>
## L89 · Familias de webs de spam: por el nombre, y medidas contra el millón más visitado

**El encargo** (30-dic-2026). El admin, tras el caso de «Aprovechen» (L88): «Revisa que más webs suelen ser spam para así ampliar el
conocimiento del bot». Para un recién llegado eligió «Ban directo», y añadió: «además del ban directo reporte de spam automático».

**Lo que dijeron los datos.** Entre todos los baneados solo había una docena de webs distintas, y cada una salía una vez. Una lista de cien mil
dominios no habría cazado nada: lo que se repite es la familia, y se lee en el nombre (`1xbet-team.vip`, `keno.great-site.net`,
`binance-capital.com`). El 4 de junio, `1xbet-team.vip` solo costó una expulsión, y fue por escribir deprisa: la web no sumó nada.

**El arreglo.** `web_spam.py` y `spam_websites.txt`: cinco familias por el nombre de la web. 150 puntos en los primeros mensajes (ban y reporte:
`_REPORT_MIN_SCORE` es 150) y 60 después. También en la bio (+45) y en la descripción del canal enlazado. Y 28 acortadores más.

**La trampa.** Los trozos «obvios» marcan webs normales. Medidos contra Tranco (el millón más visitado): `airdrop` marcaba pairdrop.net, que
en un grupo de Windows se recomienda; `undress`, thelaundress.com; `xvideo`, jeuxvideo.com y nflxvideo.net; `erome`, aeromexico.com (y ese
trozo ya estaba en `adult_domains.txt`, donde no decide solo); `sexcam`, un club de fotografía de Wessex; `1win`, win11windows; `porn`, una línea
de ayuda a víctimas. Anclados, lo que marcan en el millón es lo que dicen ser. Sobre lo guardado en la base, 37.122 filas: 0 de gente normal.

**Dónde no.** Casino no cuenta en `link_target`, que es regla dura: muchos canales de fútbol llevan en la descripción a su patrocinador, y
compartirlo no puede costarle el ban a un veterano. El porno no cuenta en la bio: tener OnlyFans no es ser spam. Y preguntar cómo bloquear una de
estas webs, o si es fiable, no puntúa (L24).

**Lo que vio el simulador.** Solo marcaba como enlace los `t.me`, así que las escenas con una web cualquiera pasaban sin probar nada. Corregido,
salió un falso positivo: el ban del que anuncia un casino ficha su web (`destinos`), y el siguiente que preguntaba «me sale todo el rato, ¿cómo lo
quito?» se llevaba 60 puntos de `url_blocklist` y un silencio. Preguntar por una web fichada ya no cuenta; un canal `t.me` fichado, sí.

**Límites.** Por el nombre se reconoce el 45 % de la lista de juego de hagezi y el 15 % de la de porno: quien se llame «lucky-river.com» pasa. No
se empaqueta ninguna lista entera: serían 70.000 líneas que caducan en días para una docena de casos en siete meses.
Tests: `tests/test_web_spam_l89.py`; escenas en el simulador.

<a id="l90"></a>
## L90 · El editor nuevo de Telegram: mensajes sin `text` que nadie leía, y las reacciones del baneado

**El caso.** No lo destapó un spam, sino leer el registro de cambios de la Bot API (31-dic-2026, encargo del admin: «investiga si hay novedades
relevantes»). Desde el 14-jul-2026 cualquier usuario Premium escribe con el «editor enriquecido»: títulos, tablas, fotos, 32.768 caracteres. Ese
mensaje llega sin `text` ni `caption`; todo va en `rich_message` (Bot API 10.1). PTB 22.8 no lo conoce y lo deja en `api_kwargs`.

**La medida.** En el simulador, cuatro anuncios escritos normal y con el editor nuevo: ban, ban, expulsión y ban, frente a nada, nada, nada y
nada. En los grupos, desde el 14-jul quedaban 2 mensajes así, de una persona normal; uno borrado no saldría. tg-spam lo arregló en julio y
PythonID-bot documenta un spam real que entró por ahí. Reenviados esos dos por la Bot API: `text` vacío, y ahora 91 y 82 caracteres leídos.

**El arreglo.** `mensaje_rico.py` rellena `text` y `entities` (o el pie y la foto) nada más llegar, en el grupo de handlers -1. No se envuelve a
mitad de camino como una encuesta (L71) porque esto sí lo ha escrito la persona: cuenta para el último mensaje, el top y el aprendizaje, y lo ven
también los filtros, `/spam`, `/scan` y los comandos. Venir del editor nuevo no puntúa. Por la cuenta secundaria (bots invitados y canales
personales), `mensaje_rico.texto_mtproto`.

**Decisiones que parecen raras.**
- El texto no se recorta. Los detectores tardan lo mismo por carácter (con 32.768, unos 0,3 s), y un recorte deja un hueco donde esconder el anuncio.
- Los enlaces que Telegram no marca (`noautolink`) se marcan, salvo en el código: en un mensaje normal tampoco cuentan ahí.
- Los botones solo pasan a `reply_markup` si los puso un bot. En una persona ya cuentan como enlaces, y `inline_buttons` la expulsaría por la forma.
- Con foto y texto, es una foto con pie; con varias fotos, el OCR solo lee la primera.

**Las reacciones.** Banear no quita las reacciones: el perfil de quien cayó por `reaction_farming` seguía bajo cada mensaje, que era lo que buscaba.
`federation.retirar_reacciones` usa `deleteAllMessageReactions` (Bot API 10.0) en los grupos donde se le vio reaccionar, solo con el ban aplicado.
Tests: `tests/test_editor_nuevo_l90.py`; escenas en el simulador.

<a id="l91"></a>
## L91 · Un lector de imágenes mejor, a prueba y sin memoria fija

**La medida** (31-dic-2026, N100 con la máquina cargada). 20 imágenes hechas para esto (casino, trabajo, chino y una captura normal; fondo claro,
oscuro y torcido, cartel, sobre una foto y letra pequeña), 100 líneas de texto, y cuenta la línea leída entera:

| Lector | Líneas | Mediana | Memoria |
|---|---|---|---|
| Tesseract como lo usa el bot (dos lecturas) | 58 | 1,5 s | ~50 MB |
| PP-OCRv6 small (el que trae RapidOCR 3.10.1) | 94 | ~10 s | 776 MB |
| PP-OCRv6 tiny | 94 | 0,8 s | 320 MB |

La diferencia está en el texto puesto sobre una foto: Tesseract, 0 de 16 líneas en español; tiny, 14 de 16. En chino, 0 y 20 de 20 (el bot no pide
chino en las fotos a propósito, L84). En 135 fotos normales de los grupos, tiny no dispara ninguna regla y tarda 1,2 s de mediana; pico, 698 MB.

**La condición del admin**: «el de ocr nuevo si es puntual no pasa nada, si es uso de ram permanente dejamos el actual». Por eso no se carga en el
bot (hay test): `ocr_prueba.guardar` deja en `data/ocr_prueba/cola` cada foto que ya lee Tesseract, y `cazaspam-ocr-prueba.timer` (05:30) las lee
en un contenedor que muere al acabar, apunta la diferencia y las borra. Solo existe en este servidor: sin esa carpeta, el bot no guarda nada. Se
cierra sola a las 40 fotos o los 30 días, con un resumen por Telegram.

**Trampas.**
- Ese contenedor va sin red ni root: abre imágenes de desconocidos con código de terceros, y onnxruntime trae telemetría.
- Una de cada tres fotos normales sale con algún carácter chino inventado (6 como mucho). La regla de alfabeto no se aplica a su texto sin medirlo antes.
- `timeout` por fuera de `podman run` no para el contenedor: va dentro.
Tests: `tests/test_ocr_prueba_l91.py`. Los guiones, en `ocr_prueba/` (fuera de git).
