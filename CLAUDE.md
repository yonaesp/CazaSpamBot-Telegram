# CazaSpamBot — Bot Antispam Telegram

Bot de moderación antispam **en producción 24/7**, multi-grupo, federado y **bilingüe** (es/en). ~29.000 LOC en `src/`, Podman, **2437 tests**, 29 detectores (un módulo cada uno en `src/detectors/`).

> **Estado: PRODUCCIÓN.** No es un esqueleto. Cualquier cambio afecta grupos reales con miles de usuarios. **Investiga > Confirma > Actúa.**

Cada `(Ln)` remite a `docs/lecciones.md#ln`: el caso real, la medida y el porqué de esa regla. Léela entera antes de tocar esa zona.

## Identidad

Todos los identificadores reales viven en `.env` (gitignored), no en el repo. Configúralos a partir de `.env.example`:

| | Variable en `.env` |
|---|---|
| Bot (ej. `@CazaSpamBot`) | `TELEGRAM_BOT_TOKEN` (su user_id se obtiene en runtime) |
| Admin del bot | `ADMIN_USER_ID` — único con permisos de escritura |
| Cuenta Telethon (MTProto, opcional) | `TG_API_ID` / `TG_API_HASH` + `data/telethon.session` |
| Notificaciones a admin | DM directo del propio bot |

⚠️ `.env` y `data/telethon.session` van en **600**: en 644 los leía cualquier usuario del N100 y de la réplica del N6005, y la sesión da la cuenta secundaria entera. Nada de `.env.bak*` con secretos al lado (L1).

La cuenta secundaria no entra en grupos ajenos (`cuenta_secundaria.py`, al arrancar y cada 24 h): «añadirme a grupos» en «Todos» pasa a «Mis contactos», sin excepciones (decisión del admin; otra elección se respeta), y de un grupo donde no está el bot y al que la metió un extraño sale y avisa; si no se sabe quién la metió, no toca nada. `ChatInviteAlready` no prueba que sea miembro: antes de decirlo, `getParticipant`. Quien instala ve al confirmar el login su privacidad (grupos, número, llamadas; `AJUSTES`) y se le ofrece corregir lo que esté en «Todos»: `scripts.telethon_login privacidad [--corregir]`, sobre una copia de la sesión (L59).

## Grupos federados

- `MODERATED_CHAT_IDS` (CSV de chat_ids) o, vacío, autodescubrimiento. Las cuatro puertas (join, mensaje, reacción, canal) pasan por `_se_modera`: la lista explícita si la hay; si no, ser **admin con permiso de restringir** (`db.puede_moderar`). Un test impide usar `cfg.is_moderated` a pelo en una puerta: daba True en cualquier chat, y un grupo ajeno metía bans en la federación (L2); tampoco se pasa como filtro de «grupo propio» (`link_reader`, `external_reply`): sin lista explícita descartaba todo destino y `link_target_spam` y `external_quote_channel` no saltaron nunca hasta el 7-nov (hay test con `ast`) (L57).
- **Federación**: ban en uno = ban en todos (`federation.py`). No hay primitiva nativa; se itera `banChatMember` sobre los chats donde el bot es admin.
- `_is_admin_of_chat` cae del lado seguro («se asume admin, no se actúa») si no puede comprobar, salvo `Member not found` (`_no_es_miembro`), que es «no admin»: por eso 7 spammers fichados se libraron 113 veces (L4).
- Un privado o `/start` de quien no es admin de ningún grupo recibe que el bot es de código abierto, que en su grupo no funcionará y el enlace a GitHub, una vez al día por persona (`publico.py`; `REPO_URL=` vacío lo apaga). La descripción del perfil (es/en) se pone al arrancar solo si cambia (L3). En un privado, `my_chat_member` «kicked» es que esa persona bloquea al bot: una línea de log, sin aviso de «Perdí acceso a un grupo» ni fila en `bot_chats`; `all_chats()` no devuelve privados (hay test) (L75).

## Stack

- Python 3.11 + `python-telegram-bot[ext]` 22.8 (async polling, Bot API 10.0) · SQLite WAL (`data/antispam.db`) · `confusable-homoglyphs` (UTS#39) para detección de nombres decorativos
- Telethon 1.44 (MTProto) — **solo** para lo que Bot API no puede: reportes oficiales (`channels.reportSpam`), leer bio/fotos de perfil, admin_log, iter_messages histórico y vigilar lo que escriben los bots en los grupos (`bots_invitados`)
- **Podman con root** (en el servidor no hay Docker). `sudo docker …` es un envoltorio (`/usr/local/bin/docker`): `docker compose` = el cliente compose sobre la API de Podman, y lo demás, `podman`. Sin `buildx`. Contenedor `cazaspam-bot`, **sin root: uid 10112** (registro `/home/docs/uids-contenedores.md`); `docker exec` también corre como 10112.
- Escribe solo en `data/` y en `config/blacklist/custom/` (montada aparte con escritura: con todo `config/` en `:ro`, guardar palabras desde Telegram fallaba siempre). Si se añade otra ruta donde el bot escriba, hay que montarla y darle el dueño 10112, o fallará en silencio. Instalación nueva: `sudo install -d -o 10112 -g 10112 data config/blacklist/custom` (y `main()` avisa claro si `data/` no es escribible).

## Idiomas (i18n)

Todo el texto que ve el usuario vive en `src/locales/<código>.json` (`es.json` / `en.json`, **1.308 claves** cada uno), nunca en el código. Idioma global de la instancia: `/idioma` (persiste) o `BOT_LANG`/`LC_ALL`/`LANG` al arrancar. Soltar un `fr.json` basta para que `/idioma fr` funcione; fallback por clave al español (un idioma al 40 % ya es usable); un JSON roto se ignora con un log (por eso JSON y no `.py`: un `.py` con una comilla mal puesta tumbaba el arranque). Guía para traductores: `src/locales/README.md`.

1. **Toda clave nueva va a `es.json` y `en.json`** (test de paridad lo exige).
2. `t(key, _lang=None, **fmt)`. El selector se llama **`_lang` con guion bajo a propósito**: con el nombre `lang` colisionaba con un placeholder llamado igual y el usuario veía `{lang}` literal (bug real).
3. `t()` devuelve **la propia clave** si no existe. Nunca uses su resultado en un `or` sin comprobarlo antes: `explain(x) or respaldo` mostraba «rule.xxx» en pantalla. Ver la doble guarda de `rule_explain.explain()`.
4. **HTML balanceado** en cada texto: Telegram rechaza el mensaje entero si un `<b>` queda abierto, y un aviso de ban se pierde en silencio. Hay test.
5. **Frases alternativas** (quips, acuses) son claves numeradas `.1`, `.2`… y cada idioma puede tener su propio número (`i18n.variant_keys`, `quips._phrases`). Se leen del paquete directamente, sin fallback, para no mezclar idiomas dentro de una misma categoría.
6. **No se traducen**: logs y mensajes de arranque (los lee el operador y traducirlos impide buscarlos), ni los regex de detección.
7. Nombres de comando traducibles vía `cmd.name.<default>`, validados contra `^[a-z0-9_]{1,32}$` antes de publicarlos: si no, `setMyCommands` falla y el bot se queda **sin menú**.

## Arquitectura del flujo

**`on_chat_member` (join)** — orden de evaluación, cada uno con `return` al actuar:
1. `is_banned` federado → re-ban
2. trust precalculado (`rejoin_trust`) — si ≥70 salta verificación y protege de CAS/lols
3. `obvious_spam_profile` (≥2 campos no-latín; NFKC + confusable_homoglyphs anti-FP)
4. `bio_spam` (bio con invite link + emojis sexuales/comerciales + keywords)
5. `photos_batch_upload` (≥3 fotos en ≤2min = identidad robada; bypass si cuenta >1 año)
6. `lols.bot` lookup (se pide a la vez que CAS y el perfil, `_adelantar`, y se lee aquí; a los 3 fallos seguidos no se pregunta en 5 min, `cortacircuitos.py`: saltar es «no se sabe», nunca «limpio» ni guardado, L72) → ban (con trust≥90, revisión humana al privado con los botones de sospechosos, `_revision_humana`, L57)
7. `cas` lookup → ban si offenses≥2 (con =1 o trust≥90, revisión humana igual; hay test que exige el aviso en cada rama, también en `recien_llegados`). La API pide clave (`CAS_API_KEY`, la de Combot, en la cabecera y nunca en la URL): un rechazo (401) no es «limpio» ni se guarda en `cas_cache`; solo cuenta como limpio el «Record not found» (del 16 al 19-nov, 60 personas apuntadas como limpias sin que CAS las mirara; hay test) (L65). Con una infracción no banea sola, pero suma: si además tiene posts en el perfil o anuncia un servicio, ban `perfil_anuncio` antes de preguntar (L66)
8. `verification.on_join` — por defecto verificación, bienvenida y avisos de sospechosos, **los tres OFF** (los avisos por «sin foto» llenaban el privado). Encendidos, tres niveles por chat (`chat_settings.review_level`, NULL = el más callado): `alto` (defecto: otro alfabeto, homoglifos, cuenta nueva sin fotos), `medio` (una señal fuerte o dos cualesquiera) y `bajo` (cualquier indicio, también no tener @usuario). Todo por chat vía `/config` (L6).

**`on_message`** — recolecta hits, `decide()`, luego trust score:
- trust ≥70 → SKIP, salvo `HARD_RULES_BAN` (`cas_match`, `lols_match`, `federation_known_ban`, `reaction_farming`, `link_target_spam`, `adult_link`, `via_bot_referral`) y `dormant_bot_mention`, que banea antes de mirar la confianza (es una cuenta vieja que vuelve: la confianza es justo lo robado)
- trust 40-69 + acción severa → review-with-buttons al admin DM (✅Legítimo/❌Spam, aprende); + acción leve → degrada/noop
- antiflood per-user graduado por trust (5/8/12 msgs en 10s)

**Perfil y confianza**:
- **Un nombre entero en un alfabeto que el chat no permite es ban directo, sin excepciones** (decisión del admin), evaluado antes del salvoconducto de «cuenta antigua con foto». Mínimo **3 letras** de ese alfabeto (`ツ`, `彡`, `♛` son adornos de gente legítima; hay test). Los alfabetos son los del chat (`chat_settings.allowed_scripts`, vía `verification.allowed_scripts_de`, que vive ahí para que `recien_llegados` y `scan_cmd` lo usen sin ciclo). Incluye el chino; `han_requiere_decision` queda para los nombres Han de 2 letras (L7).
- Lo mismo para la **bio y el título del canal personal** (`_texto_en_otro_alfabeto`: NFKC, mezcla decorativa, ≥70 % y ≥3 letras; se mide sin enlaces ni @, y la mezcla decorativa mira solo letras: una cifra anulaba la regla, L62). Tener canal a secas no es ban, ni una bio que mezcla idiomas («Люблю Windows») (L7).
- `no_username` no es señal fuerte (29 % de Windows 11 y 14 % de Domótica no tienen): sin señal fuerte, tier normal (3 h + recordatorio). `_is_very_legit_profile` pide 1 foto: lo que prueba es la antigüedad (L8).
- Quien ya se verificó aquí (`seen_users.verified_ts`) o tiene ≥`MIN_MSGS_DE_CASA` mensajes no repite el botón al volver (`_ya_es_de_casa`; `record_join` conserva el historial con COALESCE). Solo se salta el botón: los detectores se aplican enteros (L5).
- El perfil se mira **en los tres momentos** (join, repaso de recién llegados y primer mensaje) con los mismos criterios; en el primer mensaje, solo si el bot vio el join (`join_ts IS NOT NULL`) y con un solo `user_signals.fetch` por mensaje (`_senales()`) (L9).
- La antigüedad sin participación no da confianza: los días cuentan a partir de `MIN_MSGS_PARA_ANTIGUEDAD` (4). Si alguien **nunca ha escrito** (`msg_count ≤ 1`) y su primer mensaje es un reenvío de un bot o llega opaco, el trust no ablanda nada (`_sin_confianza_posible`, aparte de la fórmula a propósito) (L10). Lo opaco (`MessageMediaUnsupported`) deja traza `mensaje opaco` con su `api_kwargs` (L11).
- **Banear en un supergrupo no borra los mensajes**: `federate_ban`, por donde pasan los bans federados (no el `solo_aqui`, el kick, el re-ban de readmisión ni el local por warns), llama al final a `_retirar_mensajes` (`mensajes_recientes` ∪ `moderation_log` de 7 días, solo donde se aplicó el ban, `deleteMessages` de 100 en 100, solo Bot API, sin poder tumbar el ban) y se lleva los avisos del bot de esa persona, que van en `gentle_warnings` (L12). Esa limpieza deja el mensaje que `_apply_action` aún copia al aviso (`conservar=`), y la copia y el aviso van en `try` separados: del 26-sep al 7-nov se perdió el aviso de todo ban decidido sobre un mensaje (hay test con un doble que no copia lo borrado) (L55).

## Detectores (`src/detectors/` + `verification.py`)

29 detectores en `src/detectors/`: `bio_spam`, `calentamiento`, `cas`, `commercial_ad`, `contact_spam`, `cross_post`, `dormant_bot_mention`, `emoji_only`, `external_mention`, `external_reply`, `first_msg_media`, `forward_first_msg`, `inline_buttons`, `investment_scam`, `jfm_delta`, `link_target`, `lols_bot`, `offplatform_contact`, `oleada`, `perfil_anuncio`, `personal_channel`, `photos_batch`, `posts_perfil`, `premium_new_link`, `reaction_farming`, `story_share`, `tg_deeplink`, `unicode_script` (`non_allowed_script`), `url_blocklist`. Fuera de esa carpeta deciden también `obvious_spam_profile` (`verification.py`) y `learned_similarity` (`learning.py`). También banea spam publicado en nombre de un canal (`sender_chat` → `banChatSenderChat`). `oleada` (mismo texto de varias cuentas nuevas en 1 h) y `calentamiento` (relleno y luego una invitación privada `t.me/+…`; con un @ o un grupo público expulsaba a gente normal) solo suman, 35 y 25: no subirlos sin medir antes en `moderation_log` (L47, L48).

`rule_explain.py` traduce el id técnico de regla a la explicación que lee el admin. **Es el texto más visible del bot** y tiene prioridad sobre el `reason` del detector. Con el payload de la decisión elige la variante (`rule.investment_scam.casino` / `.sorteo`: una frase para tres timos mentía en dos) y dice si el texto salió de una imagen; los avisos de acción le pasan `decision.payload` (test con `ast`) (L73).

**Telethon y el perfil**:
- `bio_spam`, `photos_batch`, `obvious_spam_profile` (parcial) y `personal_channel_spam` leen el perfil vía MTProto: sin Telethon no se activan y el resto sigue (documentado en los dos README) (L13). `bio_spam` cuenta un dominio sin `https://` si lleva ruta y suma 20 por un código de campaña (`?c=`, `?ref=`, `utm_`); las apuestas van por dominio o marca, nunca «stake» suelto (L46). Redes: cada enlace privado de una bio se apunta en `bio_enlaces` y suma 15 si otra cuenta lo lleva y 30 si son dos o más; la flecha que apunta al enlace cuenta como llamada a la acción. Enlace + red de dos cuentas sin nada más no banea, y todo `bio_spam.check` de una persona pasa `db` y `user_id` (hay test). El repaso de recién llegados también mira la bio (L49). Un enlace privado que no llega a 60 se lee (`recien_llegados.revisar_destino_bio`, en el join con `create_task`): destino que se confiesa spam (`link_target`) o con el título en un alfabeto que el chat no permite (decisión del admin, 12-nov; en el barrido semanal, solo enlaces privados) = ban `bio_spam`; limpio o caducado = revisión al privado una vez por persona (fila `bio_enlace_privado`) (L62). Medido: 20 de 20 cuentas con enlace privado en la bio eran spam, 0 de 600 veteranos lo llevan (L58).
- Historias (`story_reader.py`): la Bot API las da con solo `chat` e `id`. Se leen con `stories.getStoriesByID` (no cuenta como visualización; `incrementStoryViews` sí) y pasan por los mismos detectores. Las entidades MTProto se traducen a la Bot API, porque los detectores de enlaces y menciones solo miran entidades (hay test). Caducan en 6-48 h y `/scan` lo dice en vez de fingir un veredicto (L13).
- El canal personal (`personal_channel_id`) es un escaparate aparte de la bio; si aparece otro campo de perfil, mirarlo. `personal_channel_spam` no salta por tener canal: la señal es la discordancia (nombre latino + canal en otro alfabeto), más compuestos de la red (nunca sueltos como `结账`) y cadenas a máquina medidas por rachas de mayúsculas, no por vocales (marcaba apellidos checos y polacos). Ninguna señal suelta llega al umbral (L14).
- **Posts del perfil** (las historias fijadas, `posts_reader.py`): `GetFullUser` dice si los hay (`stories_pinned_available`, gratis); `stories.getPinnedStories` + la foto no cuentan como vista. Se leen 10 con su pie y OCR de las fotos (el de cada post se recuerda; vídeos, solo el pie) y los juzga `posts_perfil` (`posts_spam`): servicios ilegales en ≥2 posts 60, uno 30, ofrecerse 40, garantizar que se recupera el dinero estafado 45 (ancla, no cuenta además como vocabulario), umbral 100; «hacker» a secas no cuenta. **Nunca en la ruta de un update** (hay test con `ast`): el join y el primer mensaje lanzan `revisar_posts_aparte` con `create_task`, y el repaso de recién llegados los mira. No es reportable (L52).
- **El perfil que es un anuncio** (`perfil_anuncio`, decisión del admin, 19-nov-2026: «suma dos cosas»): las cosas son estar en CAS (`_cas_conocido`: la caché, sin llamar a nadie, 7 días), tener posts (`sig.tiene_posts`, sin leerlos) y cada escaparate que anuncia un servicio (nombre, bio, posts, canal; vocabulario de `posts_perfil._ilegal_en`). Banea **CAS + posts**, digan lo que digan («la gente normal no suele usar posts y si además ya tiene un cas es más que sospechoso»), **CAS + un escaparate que anuncia** o **el nombre + otro escaparate**. Ninguna cosa decide sola: tener posts sin CAS no es nada (4 de 30 recién llegados los tienen, y 1 de 9 es un participante normal), y bio + posts que anuncian sin el nombre ni CAS tampoco (un técnico con «experto en seguridad» en la bio y un post sobre un spyware es una persona normal; hay test). Se mira en el join (perfil y rama de CAS), en la tarea de los posts, en el repaso y en el primer mensaje (test con `ast`). La reventa de IPTV va en `bio_illegal_services.txt` solo como venta («IPTV reseller», «suscripción IPTV»), nunca «IPTV» a secas: en estos grupos es un tema normal. Medido: de 48 cuentas con una infracción en CAS, ninguna escribió sin acabar baneada; no subir a ban «CAS a secas» ni «posts a secas» sin volver a medir. La revisión de CAS lleva el nombre visible y el perfil ya leído (`sig=sig_pre`). No es reportable (L66).
- `channel_reader.py` lee la descripción y los últimos posts (75 puntos, no deciden solos): solo si el título no basta, sin unirse ni contar como visualización (`messages.getMessagesViews` no se usa), con la entidad de `GetFullUser.chats` y sin `contacts.ResolveUsername` (FloodWait) (L15).
- Recién llegados: vigilancia de **7 días** (con 24 h, la red escribía a las 29,6 h). El nombre se mira en cada vuelta los 7 días (`get_chat_member`, gratis); Telethon y listas, cada 1 h el primer día y cada 6 h después. No igualar `MAX_NOMBRES_POR_CICLO` con `MAX_POR_CICLO` (hay test; las cuentas del presupuesto también). El repaso guarda el nombre y registra el cambio; `updateUserName` lanza `recien_llegados.revisar_ahora`, que no decide nada y usa la misma `_revisar_perfil` (solo vigilados que no han escrito, 2 min por persona) (L16). **El armado** (L63): entran con el perfil vacío y se ponen foto, @ y bio minutos antes de escribir (medido: 3,5 y 4,6 min; la lectura por hora no llega). `vigilar_armado_job` mira cada minuto con `getChat` de la **Bot API** (da bio, foto, @ y canal personal de cualquier miembro, gratis y sin la cuenta secundaria) si ha cambiado el perfil de quien entró en las últimas 24 h, y solo entonces lanza `revisar_ahora(forzar=True)`: perfil completo y listas. No decide nada (test con `ast`), 6 disparos por persona, y ante un 429 se aparta 15 min. En el repaso, el criterio del join se aplica entero siempre que hay perfil leído, no solo si el nombre dispara; el mudo por nombre Han sigue siendo solo por el nombre.

**Fuera de `text` y `caption`** (`contenido_extra.py`, L71): encuesta, lista de tareas, lugar y `link_preview_options.url` se envuelven y los juzgan los mismos detectores; el módulo no puntúa (hay test). Telegram no marca los enlaces de la pregunta ni de las opciones: se añaden las entidades. Ese texto no cuenta como escrito por la persona (top semanal, último mensaje, aprendizaje, perdón, «solo emojis», vía de `@admin`). Un sitio del mapa (con id de Google o Foursquare) solo se lee si lleva enlace o mención.

**Por dónde entra cada uno**: `seen_users.join_via` y `via=` en el log del join. Solo se apunta, no decide nada (test con `ast`); del enlace, su nombre o una huella, nunca la dirección (L72).

**OCR** (`ocr.py`, Tesseract: 0,61 s por imagen y sin GPU) (L17):
- **No decide nada**: aporta texto que juzgan los mismos detectores (test: `ocr.py` no menciona `Hit`, `score` ni `rule`). Sus hits llevan `de_imagen` y `texto_imagen` en el payload (L73).
- **«No dio tiempo» no es «sin texto»** (L73): Tesseract va con un hilo (`OMP_THREAD_LIMIT=1`; con sus 4 y la CPU disputada, 10,1 s frente a 1,1 s, y con más carga no acaba: así se perdió una lectura el 8-dic). Fuera de `ocr.py` se usa `leer_con_estado` → `(texto, agotada)`, nunca `leer` (test con `ast`). Una agotada no gasta la segunda lectura en la ruta: `_reintentar_imagen_aparte` (`create_task`, 60 s, de una en una) la relee y actúa sola solo con ban o expulsión, confianza < 40, sin modo suave ni veto y sin acción previa sobre ese mensaje (`db.hubo_accion_en`); lo demás, aviso con botones, y si sigue sin leerse, WARNING y aviso «no he podido leerla». `posts_reader` tampoco recuerda una agotada.
- Solo primeros mensajes con imagen y sin texto propio, y la de quien **vuelve tras ≥90 días callado o sin fecha** (`cuenta_robada.vuelta`, que dura un día en memoria por si saluda antes de mandar la foto; una edición no es volver; medido: 5 de 18 personas con historial en 5 días), que no se juzga como primer mensaje (`primero=is_first`; hay test) (L74). Única excepción: `_perdon_por_contenido_limpio` lee también la imagen de un mensaje con texto antes de perdonar); corre en un hilo (`run_in_executor`) con tope duro; sin tesseract el bot funciona igual.
- **La foto de una pantalla** (L68): si la primera lectura no llega a ban (L74: la misma foto daba 90 tal cual y 120 enderezada; se queda con la que más suma), `ocr.leer(..., preparar=True)` la relee en grises, invertida si es oscura, agrandada y enderezada (perfil de proyección, ±12°; con Pillow, y sin él no se hace). Solo si hay inversión o giro: agrandar sin más no ganaba nada. El caso, torcido 5° y en modo oscuro: de 9 frases clave, 3 → 9; `tessdata_best` no aportaba. La regla y el perdón leen la misma foto: `_IMAGENES_LEIDAS` la recuerda 5 min.
- Por chat en `/config` (`chat_settings.ocr_enabled`, defecto 1; ilegible = encendido). Idiomas: `wordlists.active_langs()` filtrados por los instalados (pedir uno que falta tumba la llamada entera); `OCR_LANGS` los fija.
- El aviso de imagen dudosa (`ocr_review`) solo avisa, con freno de 30 min por persona, y sale **después de decidir y solo si no se actúa** (`diferido` + `_soltar_aviso_imagen`; caso Joka).
- Mismo vocabulario que el texto; `config/blacklist/ocr/` se suma y está vacía. `wordlists.modo_ocr()` entra en la clave de la caché de patrones. Patrones con `[\s\S]{0,N}` porque el OCR parte palabras; «activar», «instalación» o «licencia» nunca van sueltas en grupos de Windows.

**Contenido comercial**: el catálogo pirata (`_marcas_distintas` ≥ `_CATALOGO_MIN` = 4 marcas de pago distintas; la lista por defecto es `commercial_ad._DEFAULT_SOFTWARE_CATALOG` y un `commercial_software_catalog.txt` la sustituye entera) suma 40 y no decide solo (L18). Oferta de dinero + privado (`commercial_dm_cta.txt`) = +35; ganchos (`commercial_teaser.txt`) 1 = +20, 2+ = +45; guion entero +25. Sin oferta de dinero o trabajo, ni ganchos ni privado cuentan (hay test) (L19). «Trabajo extra» es oferta solo como «tengo un trabajo extra» / «trabajo extra al que…» (L20).

**Las señales de forma no castigan solas** (`forward_first_msg`, `first_msg_media`, `jfm_*`; Kleo: 80 + 70 = 150, baneado y reportado por una pregunta) (L21):
- Reenviarse algo propio no puntúa (`_es_reenvio_de_uno_mismo`: id, o nombre visible con la privacidad activada).
- `_perdon_por_contenido_limpio`: todos los hits de forma, reenvío que no viene de canal/chat/bot, texto propio de ≥40 caracteres y ≥6 palabras que no dispara nada ni lleva enlace o mención, y el OCR de la imagen tampoco → no castiga y avisa. Es la única vez que se lee una imagen con texto. El reenvío desde canal, chat o bot no tiene perdón (L29).
- **Un adjunto solo no castiga si el perfil no es sospechoso** (L64): `first_msg_media` como regla única con `is_suspicious` a False expulsó 3 veces (foto, vídeo, sticker) y ninguna era spam; con el perfil sospechoso, 4 de 5 bans en pie. Segunda puerta del perdón (`_solo_adjunto_de_perfil_normal`): sin enlace, mención, botones, reenvío ni `via_bot`, y el OCR limpio → `noop_solo_forma` y aviso. Las puntuaciones no se tocan: combinada sigue cayendo (sticker a los 6 s de entrar = ban, escena en el simulador). Para el adjunto, no tener @ ni foto no hace sospechoso (`verification.sospecha_para_adjunto`; el aviso de sospechosos al entrar sigue con `_is_suspicious_profile`): con solo eso, 2 de 5 bans eran gente normal; el nombre en otro alfabeto y la cuenta reciente siguen contando (hay test con `ast`) (L67).
- Los `jfm_*` no van en `_REGLAS_DE_FORMA`: `jfm_too_fast` como regla única acertó 2 de 2. Antes de meter una regla ahí, mirar en `moderation_log` qué ha cazado; una que mire contenido rompería el perdón (hay test).
- **No se reporta a Telegram por señales de pura forma**: el reporte quema la reputación de la cuenta secundaria.
- La prisa (`jfm_*`) se mide en ESTE mensaje desde la entrada, con la hora de Telegram en los dos lados (`_retraso_desde_la_entrada`), y `jfm_cron` solo en el primero: antes los tres primeros mensajes heredaban la prisa del primero, y una foto 46 días después contó como «a los 21 s» (hay test) (L69).
- La prisa sola no castiga a un perfil legítimo (`_solo_prisa_sin_contenido` + `_is_very_legit_profile` tras `decide()`, auditado `noop_prisa_legitimo`) si no hay nada más que la prisa (L28).

**Avisos al privado**: todo aviso con los botones Permitir/Banear se apunta (`revisiones.apuntar`, hay test con `ast`) y `federate_ban` lo cierra si esa persona cae después: uno pidió decidir 95 min tras el ban (L62). `_send_trust_notice` tiene cuatro llamadores y dos avisan con trust bajo (el perdón y el veto del modelo, `llm_veto`), así que la cabecera la elige `avala_historial`; un test cuenta los llamadores (L21). El de @admin sin responder enlaza el anterior DEL MISMO tema y de otra persona (cuenta secundaria; sin ella, `id-1` solo fuera de foros), sale siempre (si no se sabe cuál, enlaza al propio @admin) y una edición del @admin no lo repite (L54). Los cuatro avisos (`trust_notice_dm`, `ocr_review_dm`, `review_dm`, `report.admin_dm`) enlazan al mensaje con `enlaces.al_mensaje` y una sola clave `hdl.enlace_al_msg`: `t.me/<user>/<id>`, `t.me/c/<id sin -100>/<id>` y nada en un grupo básico; un `{enlace}` sin rellenar revienta el aviso con `KeyError` (hay test) (L22). Personas y grupos van enlazados con `enlaces.al_perfil` / `al_grupo`: con @, `https://t.me/<usuario>`; `tg://user?id=` solo de respaldo, porque la Bot API no lo garantiza fuera de un chat donde la persona sea miembro. Un aviso largo se recorta por bloques enteros, nunca a mitad de etiqueta (hay test). Los de confianza dicen de dónde sale (`_porque_confianza`) (L23). El de ban manual de otro admin lee el perfil en ese momento, manda la foto (`_perfil_para_aviso`, `_foto_de_perfil`: después del ban ya no se puede abrir) y trae «Banear en todos» / «Solo aquí» (`mban:`, solo el dueño; un ban de otro admin vale solo en su grupo) (L46, L47).

**Destinos, reglas duras**:
- La cuenta robada de un veterano la para el destino, no la confianza: `link_target_spam`; «caseros» solo emparejado con su reclamo, nunca suelto. Traza `destino de enlace … → SPAM/limpio/sin ficha` (L23). Una promesa de rentabilidad también confiesa (`promesa_de_rentabilidad`, estructural): una garantía de beneficio sola; un porcentaje de acierto o rentabilidad, solo con vocabulario financiero en la ficha y sin negación delante; nunca «broker», «señales», «invest…» ni «cripto…» sueltos, que en estos grupos son MQTT, wifi, investigación y criptografía (hay test). Y dos emojis sexuales distintos en la ficha (💦 🍑 🍆 🥵 👅 💋 🔞 🫦; sin 🔥 ni 😈; uno solo no basta) (L58).
- `adult_link` (`link_target.check_anuncio`, dura y reportable): enlace + dos señales explícitas distintas, o una + dominio de `adult_domains.txt`; la URL se quita antes de contar. Fuera de `adult_explicit.txt` lo que se dice hablando de control parental («porno», «xxx», «+18», «contenido filtrado»…) (L24).
- **Destinos fichados** (`destinos.py`): los enlaces de un ban con evidencia de spam (`REGLAS_QUE_FICHAN`; un ban manual a secas no, puede ser por insultar) se fichan por dominio, canal o invitación, nunca una plataforma (`NUNCA`): +45 en `bio_spam` y `url_blocklist` en mensajes; al desbanear se olvidan. «Cualquier t.me» no: 9 veteranos legítimos lo llevan (L50).
- **Cuenta robada** (`cuenta_robada.py`): veterano (≥`MIN_MSGS_DE_CASA`, sin warns) callado ≥90 días según Telegram (si no se sabe, no se banea) con la bio de spam → ban federado, aviso en el grupo 24 h (nombre e id, sin enlace) mencionando a quien diga `robada_mencion` y privado con «Bien baneada / Desbanear» (dueño o admin de ese grupo). Panel ▸ Cuentas robadas y `/robadas` (L50). **Y el veterano que vuelve tras ≥90 días callado con una imagen que llega sola a ban** (decisión del admin, 9-dic-2026): `_robada_por_imagen` va antes de la confianza, que es justo lo robado, y también en el reintento de la imagen; llama a `expulsar(via="imagen")`, que copia la foto al privado antes de banear, audita antes del ban y no ficha destinos (el OCR lee también el enlace del perfil imitado). El silencio lo da `ultimo_antes_de` (la base, y si no Telethon con `max_id` del primer mensaje de la vuelta); **si no se sabe, no se banea** y sigue la ruta de la confianza. Solo cuentan los hits `de_imagen`, y veterano se mide sin lo escrito desde que volvió (L74).
- **Un bot solo escribe si lo metió un admin** (decisión del admin, 5-nov-2026; `bots_invitados.py`). Al entrar (`_bot_añadido`): añadido por un admin de ese grupo, se queda; por otro, `bot_no_autorizado`. Al escribir: el que no es miembro (un **bot invitado**, Bot API 10.0: un @bot mencionado contesta en un grupo donde no está, sin dejar rastro en el registro; `Message.guest_bot_caller_user`, MTProto `guestchat_via_from`) → `bot_invitado`, lo llame quien lo llame. Lo ven tres vías (Bot API, la cuenta secundaria con `telethon_bridge._attach_bots_ajenos` y una pasada tardía de la sonda a los ~8 y ~33 s si el baneado mencionó bots) y `marcar` evita actuar dos veces. Los dos bans son **solo de ese grupo** (`payload["solo_aqui"]`: federado, un bot legítimo que un miembro invocó caería también donde lo metió un admin), sin frase ni reporte. Un bot miembro sigue la ruta de bots (L40), con `es_miembro` en caché 10 min. ⚠️ En un grupo, la Bot API pone un remitente falso que es un bot y no es miembro a lo que se manda en nombre de un chat (@GroupAnonymousBot, @Channel_Bot): `on_message` lo desvía por `sender_chat` antes de la ruta de bots y `REMITENTES_DE_TELEGRAM` no se toca nunca (hay test). La Bot API sí entrega los mensajes de un bot invitado (7-nov: tres en Windows 11 llegaron por las dos vías, la cuenta secundaria 0,4 s antes). Su aviso dice quién lo llamó (`_linea_llamante`) y «solo en este grupo» (L53, L55). **Bot de spam** (pedido del admin, 7-nov): un bot invitado con señales (`_señales_bot_de_spam`: ya fichado, nombre o texto en otro alfabeto, la misma persona llamó a ≥2 bots en 2 min, o quien lo llamó ya está baneado) se ficha como `t.me/<bot>` en `destinos`, se banea de antemano en los demás grupos donde no es miembro (`bot_de_spam_preventivo`) y quien lo llamó, con confianza < 40, cae (`llama_bot_de_spam`); mencionar un bot fichado es `bot_fichado` (100, no dura: un veterano que avisa no cae), y un ban por contenido ficha los @bots que mencionaba (`REGLAS_QUE_FICHAN_BOTS`, a la par de las de contenido de `autoaprendizaje` por test). `BOTS_CONOCIDOS` nunca se fichan. La primera llamada no se puede adelantar: el bot contesta en el mismo segundo (L56).
- `via_bot_referral` (`inline_buttons.enlaces_de_referido`): botón a bot o mini-app cuyo `start`/`startapp` lleva el id de quien publica o empieza por `ref`/`r_`/`invite`/`aff` = ban por `_apply_action` (copia antes de borrar). El resto de botones vía bot no banea (encuestas, juegos, cheques `t.me/send?start=CQ…`) (L25).

**Menciones**: un @ que el bot no conoce y está a una tecla del de un miembro (`external_mention.posible_errata`: una edición o dos vecinas cruzadas; dos si pasa de 9 letras; empate = nada) no puntúa, y en las salidas sin acción `errata_mencion` responde citando ese @ (`ReplyParameters.quote`, posición UTF-16; si se rechaza, sin cita). **Nunca en los primeros mensajes** (sería suplantar a un admin); los @ van en `<code>` para no mencionar a nadie; se borra al corregirlo editando (`on_edited_message`, aunque el re-escaneo esté apagado) o a los 10 min (`gentle_warnings.errata`; `barrido_job` cubre los reinicios) (L26). Si el aviso suave ya salió y una edición deja el mensaje sin hits, `_aviso_resuelto_al_editar` edita el privado a «✅ Corregido por su autor» con «Antes decía:» y borra el aviso del grupo; solo el camino del aviso suave guarda en `avisos_admin` (hay test) y una decisión ya tomada con los botones no se reescribe (L27).

### Listas negras (`config/blacklist/`)

Tres capas que se acumulan: `*.txt` genéricas versionadas, `<lang>/*.txt` (idioma activo + `BLACKLIST_LANGS`) y `custom/*.txt` (las del admin desde Telegram, gitignored, donde todo se escapa: no se puede colar un regex activo, `custom_terms.py`). Añadir un término desde el panel pasa siempre por la vista previa (`custom_terms.preview_term()`: «oferta» cazaba 3 de cada 4 mensajes de un grupo de informática) (L30).
- `compile_alternation` envuelve con `(?<!\w)…(?!\w)`, **nunca `\b`**: con `\b`, ni `$500` ni `500€` casaban y la señal de dinero estuvo muerta en silencio (L31).
- Monedas que son palabras comunes (`peso`, `real`, `sol`, `libra`, `corona`) solo pegadas a una cifra (hay tests). `500€`, `$500` y `$2000`; español de América («por día», voseo) (L32).
- `investment_scam` es el molde de un detector de contenido: la señal fuerte es la **discordancia**, no el tema (anclas `_GIVE_BACK_RE` con retorno ≥1.5×, `_SKEPTIC_FLIP_RE` con conector de reversión obligatorio y `_GIVEAWAY_RE` con el canje a ≤160 caracteres, 45 cada una, estructurales y no externalizadas; y `_bono_con_codigo`, 60 y vale por dos señales: código de canje + dinero + «bono/bonus» + casino, cripto o «withdraw» a ≤300 caracteres; sin «reward», «premio» ni «retirar», que en Windows son Microsoft Rewards y el pendrive, hay test) (L68); **ninguna señal decide sola** (`señales_estafa < 2 → none()`), los refuerzos no deciden, y el trozo del ancla no cuenta además como vocabulario (L33). Junto al bono con código, y solo con él, suman 30 la prisa (`investment_urgency.txt`) y 30 la captura de un perfil de red social (`_captura_de_perfil`, ≥3 rasgos de la pantalla); no cuentan como señal. El bono solo da 70 (expulsión) y con una de las dos, 100: el timo real, 130. Medido sobre 963 textos guardados: 0 cambios (L73).

### Convenciones al escribir/editar patrones de detección

- Cada línea de `config/blacklist/**.txt` es un **regex Python** (case-insensitive), acumulativo entre capas. Grupos **no capturantes** `(?:...)`, nunca `(...)`: rompen el conteo de coincidencias en `compile_alternation`. Un patrón inválido se ignora con un log, no tumba el bot.
- Las listas de vocabulario de `commercial_ad` e `investment_scam` (`*_cta.txt`, `*_work.txt`, `investment_*.txt`) son **editables**; el ancla estructural no se externaliza (es el núcleo). Documentado en `config/blacklist/README.md`.
- **Nunca un término genérico**: «money», «job», «oferta» solo cazan pegados a estructura. Ante la duda, no se añade. FP > FN.

### Ajustes por chat de detección

- **Alfabetos** (`chat_settings.allowed_scripts`, CSV; **NULL = hereda `ALLOWED_SCRIPTS` del `.env`**, resuelto por `_chat_allowed_scripts()`): nunca lista vacía (el helper cae al `.env` y el panel no deja quitar el último), y el panel enseña qué alfabetos se escriben de verdad en el grupo antes de decidir (L34).
- **`money_guard`** (`'normal'` | `'soft'` | `'off'`, en `_apply_money_guard()` del handler, no en los detectores): `soft` deja solo score ≥ `_MONEY_SOFT_MIN_SCORE` (100) de `commercial_ad` + `investment_scam`; `off` los apaga; nunca sube la agresividad; respeta `/sync` (L35).

## Aprendizaje (`/spam`, `/legal`)

Naive Bayes + coseno sobre las muestras marcadas. `BAYES_MIN_SAMPLES_PER_CLASS = 10` de **cada** clase (si no, solo actúa el coseno). Salvaguardas: tope al log-odds por token; el que sale en spam y en ham pesa la mitad; el visto una vez, un tercio; **una palabra nunca vista no es evidencia** (`naive_bayes_spam_prob` la salta: con Laplace un mensaje largo caía por ser largo, hay test); `classifier_excluded_tokens.txt` (el vocabulario temático lo pone cada admin) (L36).

Autoaprendizaje (`autoaprendizaje.py`, sin IA externa: lo que aprende no sale del servidor):
- Legítimos: sin hits, trust ≥70, ≥25 caracteres y ≥5 palabras, sin enlaces, menciones ni reenvíos; 1 por persona y día, 40 al día, 400 en total; se olvidan si la persona acaba baneada.
- Spam: solo de bans seguros (alguna regla de contenido, ni de forma ni de perfil, y además ≥150 o CAS/lols). `learned_similarity` no cuenta (sería un bucle). Al desbanear se olvida. `added_by = 0` marca lo automático.
- Un ban manual solo propone («¿era spam?» con botones): se banea también por insultar.
- Frases: solo si ya salió en otro spam confirmado, lleva una palabra nunca dicha en lo legítimo y la vista previa sale limpia; van a `commercial_illegal_services.txt` (35, no deciden solas).
- Las muestras se cachean (`_vector_muestra`, `_modelo_bayes`; 38 → 3 ms por mensaje; test de equivalencia del coseno).

`learned_similarity` **no** es HARD_RULE, así que el trust protege: con ≥70 se ignora, entre 40 y 69 va a revisión. El riesgo se concentra en usuarios nuevos. `llm_veto.py` (opcional y apagado por defecto: `LLM_VETO=true` + `ANTHROPIC_API_KEY`): segunda opinión de un modelo solo para ban/kick con score 70-160 y sin regla dura; solo puede anular, y ante cualquier fallo se mantiene la decisión. Es lo único que manda texto fuera del servidor (≤1.500 caracteres, las reglas que saltaron y el título del grupo).

## Panel `/config` y comandos

Todo ajuste por chat se toca **desde el panel visual y por comando en paralelo**. Con `/sync` ON (por defecto) cada cambio se aplica a todos los grupos y el panel no pide grupo.

Panel: sincronización · verificación · revisión de sospechosos · recordatorios · acción al no verificar · tiempos · **Bienvenida ▸** (texto, botones, autoborrado) · reglas · limpiar servicio · **Warns ▸** (límite, castigo, quién puede warnear, alcance del ban) · top semanal · **Alfabetos permitidos ▸** · **Rigor trabajo/dinero ▸** (`money_guard`) · **Palabras bloqueadas ▸** · **Frases al banear ▸** (con ejemplo real antes de activar) · avisos informativos.

- **Moderación**: `/ban` `/unban` (aceptan @username o reply), `/whitelist`, `/warn` `/warns` `/rmwarn` `/resetwarns` `/warnlimit` `/warnaction` · **Aprendizaje**: `/spam` `/legal` (alias `/ham`)
- **Info** (chat_admin read-only): `/help` `/comandos` `/stats` `/chats` `/recent` `/samples` `/top` `/topweekly` `/quips` `/scan`
- **Config**: `/config` `/verificacion` `/welcome` `/setwelcome` `/rules` `/setrules` `/cleanservice` `/setwelcomebutton` `/limpieza` `/idioma` `/alertas` `/sync`
- **Alias en inglés** (33 comandos en el menú): `/verification` `/language` `/alerts` `/cleanup` `/commands`. **Los nombres en español deben seguir funcionando siempre.**

Warns (L37): `/warn` `/warns` `/rmwarn` `/resetwarns` los usan los admins **de ese grupo**, comprobado en el chat donde se escribe (`chat_settings.warn_quien`, defecto `'chat_admins'`; `'bot_admin'` = solo el dueño); `/warnlimit`, `/warnaction` y todo lo demás, solo el dueño. `chat_settings.warn_ban_federado` (defecto 1 = federado; 0 = solo ese grupo). Un ajuste ilegible cae al lado restrictivo, salvo el de federación (al comportamiento de siempre), y en privado no se abre nada. Un comando sin permiso no puede ser silencioso: a quien es admin de algún grupo se le dice que no se aplicó (se borra a los 45 s, una vez cada media hora); al usuario normal se le ignora.

**Qué avisos por privado suenan** (`notify_prefs.sin_sonido`): primer botón de `/alertas`, en ciclo **solo lo importante** (defecto) · todo · nada. Importante = necesita que decidas o un grupo queda con menos protección (reporte @admin, avalancha, me quitan permisos o me echan, un admin banea en masa, revisión «¿es spam?», readmiten a un baneado, Han mudo esperando, error interno, y el aviso de confianza solo si un veterano habría caído baneado o expulsado). ⚠️ **Todo envío nuevo al privado lleva `disable_notification=notify_prefs.sin_sonido(db, importante=…)`**: un meta-test (ast) lo exige y fija la lista de importantes; solo se libran las respuestas a una orden tuya (`/scan`, acuses). «No recibir» es dejar de mandarlo; «sonido», si suena (L38).

Bienvenidas (L39): `config/welcomes/<chat_id>.txt` → `generic.<lang>.txt` → `generic.txt` → fallback traducido (el genérico por idioma va antes porque `generic.txt` está en español). El mensaje de verificación se edita al de «verificación correcta»; su vida la da `chat_settings.verified_ttl_s` (NULL = hereda `VERIFIED_WELCOME_DELETE_AFTER_S`, 5 min; **0 = no se borra nunca**, así que no se resuelve con un `or`; lo resuelve `_verified_ttl()`), y se borra en dos sitios que respetan el 0 (el `jq.run_once` y el barrido del `cleanup_job`). Botón «✅ Soy humano · Entrar» (test: ≤22 caracteres, no todo en mayúsculas): si cambia, cambian los pies que lo citan. El pie del sospechoso no publica motivos. Cada línea del catálogo es el saludo completo (`📥 Bienvenido/a {name}. <gracia temática>`).

## Jobs programados (`main.py`)

- `_heartbeat_job` (30s) — healthcheck del contenedor y latido de `vigia_cuelgue`: si el bucle lleva 5 min sin latir, el proceso vuelca los hilos, sale con código 70 y el contenedor se relanza (el healthcheck solo marca `unhealthy`, nadie reinicia por eso); al arrancar lo cuenta por privado. Cuenta comprobaciones propias, no reloj: un proceso congelado por el sistema no se mata al volver (L61)
- `borrado_diferido.barrido_job` (5min) — borra los mensajes del bot vencidos que un reinicio dejó sin job. **Todo borrado programado pasa por `borrado_diferido.programar`** (o `apuntar`, si el job es propio): queda en `borrados_pendientes`; un `run_once(borrar_mensaje_job…)` a pelo no sobrevive al reinicio (hay test con `ast`; el 10-nov había 8 avisos de hasta seis meses en los grupos) (L61)
- `_telethon_vivo_job` (5min) — Telethon se rinde tras unos reintentos y se queda desconectado hasta el siguiente reinicio: `reporter.asegurar_conexion()` reconecta, y a la tercera pasada caído avisa (suena) y otra vez al volver. Los trabajos de fondo con Telethon llevan tope (`wait_for`: reporter 90 s por reporte, `cuenta_secundaria` 10 min, `barrido_bios` 90 min, `_quien_borro` 15 s; hay test) (L61)
- `verification.cleanup_job` (15min) — 3 tiers: kick suspicious 30min, reminder normal 3h, kick post-reminder +6h
- `recien_llegados.revisar_job` (15min) — repaso de recién llegados que aún no han escrito (L16)
- `recien_llegados.vigilar_armado_job` (1min) — cambios de perfil (nombre, @, bio, foto, canal) de quien entró hace menos de 24 h y no ha escrito, por Bot API; el repaso lo hace para la semana entera. Una línea de latido a la hora, y aviso si en esa hora no respondió ninguna consulta (L63)
- `barrido_bios.barrido_job` (sábado 11:00 Madrid) — relee la bio de cada miembro cada 90 días, primero a quien no está en `seen_users`, 600 por pasada; positivo (`bio_spam`, otro alfabeto con enlace o grupo enlazado que `link_target` da por spam, leído con `link_reader`) de un veterano callado → `cuenta_robada`, de los demás → privado con los botones de sospechosos. Una bio con enlace privado bajo el umbral se relee cada semana (L49, L50)
- `errata_mencion.barrido_job` (5min) — borra las sugerencias de errata vencidas que dejó un reinicio (L26)
- `actualizaciones.informar_job` (al minuto de arrancar) y `comprobar_job` (a los 10 min y cada 24 h) — cuenta cómo fue el último `update.sh` y avisa en silencio, una vez por versión, si GitHub tiene una más nueva (`UPDATE_CHECK`); el aviso lleva el botón de silenciar de `notify_prefs` (`version_nueva`, se reactiva en `/alertas`) y, apagado, ni se pregunta a GitHub (L51). Una vez al día descarga además `update-check.json` de la última versión: GitHub cuenta las descargas y de ahí sale cuántas copias hay en marcha, sin mandar nada (L70)
- `cas_vigia.comprobar_job` (a los 90 s y cada 24 h) — prueba que CAS contesta de verdad. La clave es opcional (admin, 19-nov): sin clave, un privado callado y una sola vez; con la clave rechazada, privado que suena, una vez por motivo; otro al volver. Un corte de red ni avisa ni se da por bueno (L65)
- `maintenance.cleanup_nightly_job` (24h) — **copia de seguridad** + limpieza + **reconciliación banned_users↔Telegram**
- `topweekly.weekly_top_job` (domingo 20:00 Madrid)

Bots de otros admins (L40): `inline_buttons` es solo para humanos (aplicado a bots expulsó a `@MissRose_bot` de los 4 grupos); en la ruta de bots solo cuenta spam real (URL en lista negra, anuncio comercial). A un bot admin no se le puede banear: `maintenance.notify_bot_overlap` avisa una vez por pareja chat+bot (`bot_prefs`, prefijo `botoverlap_`). **`getChatAdministrators` no devuelve otros bots sin `return_bots=True`** (sin él, 0 bots; con él, 7). Los warns no salen en `/recent` (viven en `user_warns`): se miran con `/warns`.

Copia de la BD (L41): `maintenance.backup_database()` al principio del job nocturno, con **`VACUUM INTO`** (no una copia del fichero: en WAL el `.db` puede llevar días sin checkpoint) a `data/backups/antispam-YYYYMMDD.db`, 7 días. Si falla, avisa en el log y el mantenimiento sigue. Para **analizar** la base vale lo mismo: `cp data/antispam.db` da una foto incompleta sin avisar (se deja el WAL: el 2026-08-09 faltaban 27 usuarios y una fila «inexistente» llevó a un diagnóstico falso) (L42).

```bash
# íntegra, aunque el bot esté escribiendo
sudo -n docker exec cazaspam-bot python -c \
  "import sqlite3; sqlite3.connect('/app/data/antispam.db').execute(\"VACUUM INTO '/tmp/copia.db'\")"
# o consultar en el sitio, sin copiar nada
sudo -n docker exec cazaspam-bot python -c "import sqlite3; ..."
```

Si aun así se copia a pelo, los tres ficheros (`.db`, `.db-wal`, `.db-shm`). Un script por heredoc va con `docker exec -i`: sin `-i` no le llega nada y sale sin error ni salida (28-oct). Ante «este usuario no existe», sospechar primero de la copia y comprobarlo contra la base viva.

## Reglas críticas de diseño (lecciones de producción)

1. **Ninguna acción masiva sin dry-run.** `seen_users.msg_count` no refleja historial previo al bot: para "nunca escribió" usar Telethon `iter_messages` filtrando service messages (`m.action is None`).
2. **Falsos positivos > falsos negativos**: mejor dejar pasar spam que banear a un legítimo. Ante la duda, no se añade el patrón.
3. **Anti-FP de nombres**: NFKC + `confusable_homoglyphs.is_dangerous`. Cherokee/Thai decorativos no son spam. Bilingües tampoco. Bypass si cuenta >1 año con foto.
4. **Telethon es último recurso**: solo reportes/bio/fotos/admin_log/histórico y los mensajes de bots (decisión del admin, 5-nov-2026: lo único que lee en directo; un mensaje de una persona se descarta sin llamar a nada). Usar `reporter.get_client()` o copiar la session a `/tmp`, nunca parar el contenedor.
5. **Quips opacos**: no revelar el mecanismo de detección en público. No mencionar lols.bot/CAS por nombre en el grupo.
6. **Sin links clicables a perfiles de spammers** en público: `nombre (id: N)`. Excepción: DM al admin y top semanal.
7. **Castellano correcto**: `Bienvenido/a`, nunca `@`/`x` inclusivo. **Sin em dashes** en textos visibles.
8. **Consentimiento explícito** antes de anclar/editar anclados o cualquier acción pública no reversible.
9. **Reportes a Telegram con criterio**: whitelist de reglas + score alto (`_REPORT_MIN_SCORE` = 150) + rate limit (20/h y 100/día, `REPORTER_RATE_PER_HOUR`/`DAY`), y solo bans. Protege la reputación de la cuenta secundaria.
10. **Ajustes nuevos que hereden del `.env`**: usar columna NULLable donde NULL = «hereda» (ver `quips.quips_on`). Con default `0`, quien lo tuviera activo por `.env` se queda sin ello al actualizar, en silencio.

## Horas: una sola zona para todo lo que ve una persona

La base y los logs guardan `time.time()` (Europe/Madrid) y **Telethon devuelve UTC** con `tzinfo`. Toda fecha que se le muestre a una persona pasa por `fechas.cuando()` o `fechas.dia()` (aceptan epoch, `datetime` y `date`, y devuelven `?` ante basura). Un meta-test barre `src/` buscando `.strftime(`; las dos excepciones (`maintenance`, UTC para un nombre de fichero, y `topweekly`, que fija Madrid) llevan el porqué al lado (L43).

## Tests que pasan en verde sin comprobar nada

**Auditoría del 7-nov (L57)**: el «@admin» solo salta el pipeline si es un aviso limpio (`_aviso_admin_limpio`); `reaction_farming` actúa sin mensaje (el reaccionado es de otro); la revisión aprende del mensaje revisado (`mensaje_reciente`), no del último; `is_banned` solo cuenta bans federados; `BadRequest` no es «red transitoria»; desbanear siempre por `unfederate_ban`; toda función que banea audita antes de borrar. Cada uno con test en `tests/test_auditoria_l57.py`.

**Comprobación automática (L56)**: `scripts/verificar.sh` (ruff con `B`, `ASYNC`, `RUF006` y `PLE` de `ruff.toml`, compilación, JSON de idiomas, suite y simulador) la lanzan el pre-commit (`.githooks`, `core.hooksPath`; `--no-verify` solo diciendo por qué) y el hook Stop de Claude Code (`.claude/settings.json`: la suite entera si el código cambió desde la última pasada en verde); el PostToolUse pasa ruff al fichero editado y los tests de idiomas al tocar un JSON. Meta-tests de la clase de L55 en `tests/test_meta_avisos.py` (copia y aviso en el mismo `try`, `federate_ban` antes de copiar sin `conservar=`, «sincronizado» sin `_se_federa`). El pre-commit y `tests/conftest.py` quitan las variables de `git rev-parse --local-env-vars`: en un worktree van con ruta absoluta y el `git init` de `test_update_sh` dejó `.git/config` en `bare = true` y con la identidad «t <t@t>» (L60).

Un doble con firma genérica (`AsyncMock`) no ejerce el camino real: el doble imita cómo se comporta el servicio. Un `index()` sobre el fuente casa con comentarios y prosa: para invariantes de estructura, `ast` o la llamada literal (`await x.y(`). Un detector nuevo lleva escena en `scripts/simular.py` (conversación entera con el reloj avanzando, spam y persona normal; la suite la pasa con `--vacia`): la primera pasada cazó dos fallos que los tests unitarios no veían (L48). Antes de crear un fichero de tests, comprobar si existe; si el total de la suite baja, algo se ha perdido (lo vigila el contador de `test_docs_al_dia.py`) (L44).

## Convenciones de código

- Type hints en funciones públicas. `async def` para todo lo que toque Telegram API.
- Cada detector `check()` con tests (positivos + negativos, **foco en anti-FP**). `ruff check` limpio.
- **Grupos con temas** (`temas.py`, L54): la respuesta, siempre con `temas.respuesta(msg)` y nunca `.reply_to_message` (hay test con `ast`): en un tema la Bot API pone ahí el mensaje que CREÓ el tema, y un `/warn` sin responder iba contra quien lo abrió. Lo que el bot publica a raíz de un mensaje lleva `message_thread_id=temas.hilo(msg)` (sin él cae en General), salvo el aviso público de ban (`ban_announce`), que junta una ráfaga en un solo mensaje y va a General. `message_thread_id` solo es tema con `is_topic_message is True` (también existe en las cadenas de respuestas de un grupo normal). Los `message_id` son del grupo entero: «el anterior» se busca en el mismo tema (`temas.tema_mtproto`).
- `seen` es `sqlite3.Row`, no dict: usar `row["col"]`; **`.get()` no existe en Row** (causó un bug que impedía ejecutar bans). Hay meta-test.
- `callback_data` tiene **64 bytes** de tope: nunca metas texto del usuario dentro, usa un hash o índice.
- Migraciones de BD: `ALTER TABLE` blando en `_migrate()`, y añadir el campo a `ALLOWED` de `update_chat_setting`.
- Con `MODE=shadow` el bot solo registra lo que habría hecho, y toda acción se audita en SQLite antes de borrar el mensaje; el detalle, en `.claude/rules/antispam-conventions.md`.
- Commits convencionales. Co-Author: `Claude Opus`.

## Cuando llega un aviso del bot pegado sin ninguna orden

Es un encargo, no «para tu información»: se deduce el trabajo y se hace entero (L45).
1. **Reproducir el hecho contra los datos reales**: `moderation_log`, `seen_users` y `docker logs`, sobre la base viva.
2. **Distinguir**: el bot no lo detectó (falta cobertura) o lo detectó y se rompió (bug, más urgente; un `Traceback` con la hora del mensaje).
3. **Arreglar la causa raíz y la clase entera** (buscar el patrón en todo `src/` y dejar un meta-test).
4. **Comprobar qué habría pasado sin el fallo**: si ya puntuaba para ban, no se tocan las listas.
5. **Cerrar el ciclo**: tests con el caso real, docs, `docker compose restart`, commit y push.
6. **Contar qué se hizo y qué no se pudo saber**, y añadir la traza que falte.

Un ban manual de otro admin en el aviso es una pista de que el bot falló: averiguar por qué.

## Flujo de trabajo típico

```bash
.venv/bin/python -m pytest tests/ -q          # suite completa
.venv/bin/ruff check src/ tests/
sudo -n docker compose restart                # up -d si cambia .env; si cambia requirements, build --no-cache + up -d
sudo -n docker logs --tail 5 cazaspam-bot     # verificar "Bot ... listo"; las opciones ANTES del nombre (--since detrás: «no container --since»)
git add -A && git commit -m "..." && git push   # nunca tras `pytest | tail`: el tail se traga el rc y el commit sale con la suite en rojo (1-nov)
```

**Parar sin matar (L61)**: `docker compose restart` sin `-t`, con el cliente compose sobre la API de Podman, mandaba SIGKILL al instante (6 de 6 reinicios con «died 137»: se pierden los updates ya confirmados que estaban en cola). El envoltorio del N100 añade el `-t` desde el 10-nov y el compose lleva `stop_grace_period: 45s`; tras reiniciar, `sudo podman events --filter container=cazaspam-bot --since 5m` tiene que decir `died 0`. Una segunda señal de parada se ignora (`_parada_unica`: al reiniciar la máquina llegan dos y la segunda abortaba el apagado).

**`restart` recarga el código (src/ montado por volumen) pero no el `.env`**: para eso hace falta `up -d`, y para las dependencias, recompilar (se instalan al construir la imagen). ⚠️ **Compilar a mano, siempre `podman pull` de la base + `build --no-cache`, dentro del `flock`**: con caché, el `apt-get upgrade` salió de una capa vieja y el parche de pyasn1 del 31-oct devolvió libbrotli1 sin su arreglo (CVE crítica); `parcheo-auto` ya compila así.

## Docs detalladas

`docs/ARCHITECTURE.md`, `docs/ECOSYSTEM.md`, `docs/ROADMAP.md`, `docs/LEARNING.md`. `docs/lecciones.md` (el relato de cada regla, `Ln`). `CHANGELOG.md` (hitos por fecha, lo más reciente arriba). `src/locales/README.md` (traductores) · `config/blacklist/README.md` (listas) · `config/welcomes/README.md`.

## Versiones y publicación

`main` = lo que corre aquí; `stable` = la última versión (`vX.Y.Z`, `src/version.py`), que sale tras ≥48 h aquí sin errores. `update.sh` (clon o imagen) copia la base, recrea y vuelve atrás sola si el latido no llega; `--auto` solo en `stable` y sin saltar de mayor. **Nunca en esta carpeta** (va por `main`). La imagen `ghcr.io/yonaesp/cazaspambot` (amd64 + arm64) la publica `.github/workflows/image.yml` con cada etiqueta y cada lunes; las acciones, fijadas por SHA; el `push` de un workflow va con el token de `gh` (el de git no tiene ese permiso). Cómo se publica y cómo se escribe hacia fuera (notas, listas, PR ajenos): skill `publicar` (L51).

## Tráfico del repo (visitas y clones)

Web (SEO): el código vive en `site/` (en/es, `og.png` 1280×640) y se publica en la rama `gh-pages` con `git subtree split --prefix site -b tmp && git push -f origin tmp:gh-pages`; sin workflow, porque el token no tiene ese permiso. Sin rayas ni cifras que no salgan del README.

GitHub guarda solo 14 días: `scripts/traffic_log.py` los acumula en `traffic/history.json` (gitignored) y lo pasa `cazaspam-trafico.timer` cada lunes (avisa si falla), con estrellas, forks y copias estimadas (L70). Receta, permisos del token y `GH_TOKEN`: skill `trafico-repo`.

## Dónde va lo que se aprende

Lo nuevo va en su apartado temático de este fichero como invariante de 1-3 líneas (qué no hacer, el número medido, el test que lo fija), nunca al final por fecha. El relato (el caso, la medida, lo que se probó) va a `docs/lecciones.md` como lección nueva, con su línea en el índice, y aquí se cita con `(Ln)`. Un procedimiento de varios pasos que se usa a veces, a una skill en `.claude/skills/`. Las preferencias del admin y el estado del trabajo, a la memoria.

*Actualizado: 2026-12-10 — 29 detectores, 2437 tests, 1.308 claves por idioma.*
