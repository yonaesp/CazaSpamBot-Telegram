"""SQLite schema + CRUD para auditoría, federación, reputación y reacciones.

Concurrencia: WAL + un solo writer (el handler async corre en un thread).
"""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS bot_chats (
    chat_id        INTEGER PRIMARY KEY,
    title          TEXT,
    username       TEXT,
    type           TEXT,
    am_admin       INTEGER NOT NULL DEFAULT 0,
    can_restrict   INTEGER NOT NULL DEFAULT 0,
    can_delete     INTEGER NOT NULL DEFAULT 0,
    added_at       REAL NOT NULL,
    updated_at     REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS seen_users (
    chat_id        INTEGER NOT NULL,
    user_id        INTEGER NOT NULL,
    username       TEXT,
    first_seen_ts  REAL NOT NULL,
    join_ts        REAL,
    first_msg_ts   REAL,
    msg_count      INTEGER NOT NULL DEFAULT 0,
    reaction_count INTEGER NOT NULL DEFAULT 0,
    reputation     INTEGER NOT NULL DEFAULT 0,
    whitelisted    INTEGER NOT NULL DEFAULT 0,
    verified_ts    REAL,
    join_via       TEXT,                  -- por dónde entró: `handlers._via_de_entrada` (L72)
    last_msg_id    INTEGER,
    last_msg_text  TEXT,
    last_msg_ts    REAL,
    first_name     TEXT,
    PRIMARY KEY (chat_id, user_id)
);
-- total_msgs_user() suma msg_count por user_id en TODOS los chats (se llama en
-- cada reacción). Sin este índice sería full-scan por la PK (chat_id, user_id).
CREATE INDEX IF NOT EXISTS idx_seen_user ON seen_users(user_id);
-- telethon_bridge busca por (chat_id, last_msg_id) una vez POR CADA mensaje borrado
-- en lote. Sin este índice era un range-scan de todas las filas del chat: medido en
-- 2,7 ms por lookup (271 ms de event loop bloqueado al limpiar 100 mensajes).
CREATE INDEX IF NOT EXISTS idx_seen_lastmsg ON seen_users(chat_id, last_msg_id);

CREATE TABLE IF NOT EXISTS banned_users (
    user_id        INTEGER PRIMARY KEY,
    reason         TEXT NOT NULL,
    rule           TEXT NOT NULL,
    banned_at      REAL NOT NULL,
    banned_in_chat INTEGER NOT NULL,
    federated      INTEGER NOT NULL DEFAULT 1,
    revoked_at     REAL,
    revoked_by     INTEGER
);

CREATE TABLE IF NOT EXISTS moderation_log (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    ts             REAL NOT NULL,
    chat_id        INTEGER NOT NULL,
    user_id        INTEGER,
    username       TEXT,
    message_id     INTEGER,
    rule           TEXT NOT NULL,
    action         TEXT NOT NULL,
    score          INTEGER NOT NULL DEFAULT 0,
    mode           TEXT NOT NULL,
    payload_json   TEXT
);
CREATE INDEX IF NOT EXISTS idx_modlog_ts      ON moderation_log(ts DESC);
CREATE INDEX IF NOT EXISTS idx_modlog_user    ON moderation_log(user_id);
CREATE INDEX IF NOT EXISTS idx_modlog_chat    ON moderation_log(chat_id, ts DESC);

CREATE TABLE IF NOT EXISTS reaction_events (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    ts             REAL NOT NULL,
    chat_id        INTEGER NOT NULL,
    user_id        INTEGER NOT NULL,
    message_id     INTEGER NOT NULL,
    new_emojis     TEXT
);
CREATE INDEX IF NOT EXISTS idx_react_userts ON reaction_events(user_id, ts DESC);

CREATE TABLE IF NOT EXISTS cas_cache (
    user_id        INTEGER PRIMARY KEY,
    offenses       INTEGER NOT NULL DEFAULT 0,
    checked_at     REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS mensajes_recientes (
    chat_id  INTEGER NOT NULL,
    user_id  INTEGER NOT NULL,
    msg_id   INTEGER NOT NULL,
    texto    TEXT,
    ts       REAL NOT NULL,
    PRIMARY KEY (chat_id, msg_id)
);
CREATE INDEX IF NOT EXISTS idx_msgrec_user ON mensajes_recientes(chat_id, user_id, ts DESC);
CREATE INDEX IF NOT EXISTS idx_msgrec_ts   ON mensajes_recientes(ts);

-- Mensajes del bot que hay que borrar a una hora (L61). El job que lo hace vive en
-- memoria y un reinicio se lo lleva: `borrado_diferido.barrido_job` borra desde aquí.
CREATE TABLE IF NOT EXISTS borrados_pendientes (
    chat_id     INTEGER NOT NULL,
    message_id  INTEGER NOT NULL,
    vence       REAL NOT NULL,
    PRIMARY KEY (chat_id, message_id)
);
CREATE INDEX IF NOT EXISTS idx_borrados_vence ON borrados_pendientes(vence);

-- Avisos de revisión («decide tú») que siguen abiertos en el privado del admin (L62).
-- Si el bot banea después a esa persona por otra regla, el aviso se edita y se cierra:
-- el 12-nov-2026 uno seguía pidiendo una decisión 95 minutos después del ban.
CREATE TABLE IF NOT EXISTS revisiones_pendientes (
    admin_chat_id  INTEGER NOT NULL,
    aviso_msg_id   INTEGER NOT NULL,
    user_id        INTEGER NOT NULL,
    texto          TEXT NOT NULL,
    ts             REAL NOT NULL,
    PRIMARY KEY (admin_chat_id, aviso_msg_id)
);
CREATE INDEX IF NOT EXISTS idx_revisiones_user ON revisiones_pendientes(user_id);

CREATE TABLE IF NOT EXISTS username_map (
    username_lower TEXT PRIMARY KEY,
    user_id        INTEGER NOT NULL,
    updated_at     REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS suppressions (
    user_id        INTEGER NOT NULL,
    rule           TEXT NOT NULL,
    suppressed_until REAL NOT NULL,
    PRIMARY KEY (user_id, rule)
);

CREATE TABLE IF NOT EXISTS learning_samples (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    text_norm     TEXT NOT NULL,
    text_hash     TEXT NOT NULL,
    label         TEXT NOT NULL CHECK (label IN ('spam','ham')),
    added_by      INTEGER NOT NULL,
    chat_id       INTEGER,
    source_user   INTEGER,
    ts            REAL NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_samples_hash_label ON learning_samples(text_hash, label);
CREATE INDEX IF NOT EXISTS idx_samples_label_ts ON learning_samples(label, ts DESC);

CREATE TABLE IF NOT EXISTS chat_settings (
    chat_id                       INTEGER PRIMARY KEY,
    welcome_text                  TEXT,
    -- Default OFF: en modo limpio no se saluda al entrar. Independiente de la
    -- verificación (se puede tener welcome sin verificación y viceversa).
    welcome_enabled               INTEGER NOT NULL DEFAULT 0,
    welcome_button_text           TEXT,
    welcome_button_url            TEXT,
    welcome_delete_after_s        INTEGER NOT NULL DEFAULT 900,
    rules_text                    TEXT,
    warns_limit                   INTEGER NOT NULL DEFAULT 3,
    warns_action                  TEXT NOT NULL DEFAULT 'ban',
    -- Quién puede poner y quitar warns: 'chat_admins' (los admins del grupo) o
    -- 'bot_admin' (solo el dueño del bot). Los ajustes (/warnlimit, /warnaction)
    -- y los comandos destructivos siguen siendo SIEMPRE del dueño.
    warn_quien                    TEXT NOT NULL DEFAULT 'chat_admins',
    -- Si el ban que dispara el límite de warns se replica a todos los grupos
    -- (1, el defecto) o se queda solo en este (0).
    warn_ban_federado             INTEGER NOT NULL DEFAULT 1,
    -- Leer el texto que va dentro de las imágenes (OCR). Activado por defecto:
    -- no puede banear por su cuenta, solo aporta texto a los detectores de
    -- siempre, así que una foto sin letras se comporta igual que antes.
    ocr_enabled                   INTEGER NOT NULL DEFAULT 1,
    -- Default LIMPIO: verificación/bienvenida OFF, revisión de sospechosos por
    -- privado ON. El grupo no se molesta con welcomes ni botón SOY HUMANO; solo
    -- llega aviso privado al admin (Permitir/Banear) cuando entra un perfil dudoso.
    -- Todo ajustable por chat con /config o /verificacion.
    verification_enabled          INTEGER NOT NULL DEFAULT 0,
    -- SIN USO: no la lee nadie. La sustituyo verification_suspicious_kick_minutes.
    -- Se conserva para no romper instalaciones; no añadir logica nueva sobre ella.
    verification_suspicious_kick_h INTEGER NOT NULL DEFAULT 12,
    verification_suspicious_kick_minutes INTEGER NOT NULL DEFAULT 30,
    verification_reminder_hours   INTEGER NOT NULL DEFAULT 3,
    verification_kick_after_reminder_hours INTEGER NOT NULL DEFAULT 6,
    verification_reminders_enabled INTEGER NOT NULL DEFAULT 1,  -- enviar recordatorio a los normales
    verification_kick_normal      INTEGER NOT NULL DEFAULT 1,   -- 1=kick al no verificar, 0=quedan muteados
    -- OFF por defecto: quien monte el bot por primera vez no debe encontrarse
    -- el privado lleno de avisos el primer dia. Se enciende desde /config.
    verification_review_suspicious INTEGER NOT NULL DEFAULT 0,  -- 1=en vez de verificar en grupo, aviso privado con botones
    cleanservice                  INTEGER NOT NULL DEFAULT 1,
    topweekly_enabled             INTEGER NOT NULL DEFAULT 0,
    -- NULL = hereda de PUBLIC_QUIP_ENABLED (.env). Ver quips_on() en quips.py.
    quips_enabled                 INTEGER DEFAULT NULL,
    soft_ban                      INTEGER DEFAULT NULL,
    -- Agresividad de los detectores de dinero/trabajo (commercial_ad, investment_scam)
    -- en el primer mensaje. 'normal' (defecto) | 'soft' (solo casos muy claros) |
    -- 'off' (no actúan). Ver _apply_money_guard() en handlers.py.
    money_guard                   TEXT NOT NULL DEFAULT 'normal',
    -- Alfabetos permitidos en ESTE chat (CSV: 'latin,cyrillic'). NULL = hereda
    -- ALLOWED_SCRIPTS del .env. Imprescindible para comunidades que no escriben en
    -- latino: sin esto el bot marcaría a sus usuarios normales. Ver
    -- _chat_allowed_scripts() en handlers.py.
    allowed_scripts               TEXT DEFAULT NULL,
    -- Cuánto dura el mensaje de «verificación correcta» (el prompt EDITADO) antes
    -- de borrarse. NULL = hereda VERIFIED_WELCOME_DELETE_AFTER_S del .env.
    -- 0 = no se borra nunca. Ver _verified_ttl() en verification.py.
    verified_ttl_s                INTEGER DEFAULT NULL,
    updated_at                    REAL NOT NULL DEFAULT 0
);
-- Migración blanda para bases ya creadas


CREATE TABLE IF NOT EXISTS pending_verifications (
    chat_id          INTEGER NOT NULL,
    user_id          INTEGER NOT NULL,
    welcome_msg_id   INTEGER,
    joined_at        REAL NOT NULL,
    is_suspicious    INTEGER NOT NULL DEFAULT 0,
    reminder_sent_at REAL,
    verified_at      REAL,
    PRIMARY KEY (chat_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_pendver_joined ON pending_verifications(joined_at) WHERE verified_at IS NULL;

CREATE TABLE IF NOT EXISTS user_warns (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL,
    chat_id      INTEGER NOT NULL,
    by_admin     INTEGER NOT NULL,
    reason       TEXT,
    ts           REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_warns_user_chat ON user_warns(user_id, chat_id);

CREATE TABLE IF NOT EXISTS welcome_buttons (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id      INTEGER NOT NULL,
    position     INTEGER NOT NULL DEFAULT 0,
    text         TEXT NOT NULL,
    url          TEXT NOT NULL,
    same_row     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_wb_chat_pos ON welcome_buttons(chat_id, position);

CREATE TABLE IF NOT EXISTS gentle_warnings (
    chat_id      INTEGER NOT NULL,
    user_msg_id  INTEGER NOT NULL,
    bot_msg_id   INTEGER NOT NULL,
    user_id      INTEGER NOT NULL,
    ts           REAL NOT NULL,
    errata       TEXT,
    PRIMARY KEY (chat_id, user_msg_id)
);
CREATE INDEX IF NOT EXISTS idx_gw_botmsg ON gentle_warnings(chat_id, bot_msg_id);

-- Aviso por privado al admin de un aviso suave (mención o enlace de alguien de
-- confianza), para poder darlo por resuelto si el autor lo corrige editando.
CREATE TABLE IF NOT EXISTS avisos_admin (
    chat_id        INTEGER NOT NULL,
    user_msg_id    INTEGER NOT NULL,
    admin_chat_id  INTEGER NOT NULL,
    aviso_msg_id   INTEGER NOT NULL,
    publico_msg_id INTEGER,
    texto          TEXT,
    ts             REAL NOT NULL,
    PRIMARY KEY (chat_id, user_msg_id)
);

-- Avisos de moderación repartidos a varios admins (L76): el principal (el de
-- ADMIN_NOTIFY_CHAT_ID) y sus copias, para firmarlos todos a la vez al decidir.
CREATE TABLE IF NOT EXISTS avisos_copias (
    principal_chat INTEGER NOT NULL,
    principal_msg  INTEGER NOT NULL,
    chat_id        INTEGER NOT NULL,
    message_id     INTEGER NOT NULL,
    ts             REAL NOT NULL,
    PRIMARY KEY (chat_id, message_id)
);
CREATE INDEX IF NOT EXISTS idx_avisos_copias_principal ON avisos_copias(principal_chat, principal_msg);

-- Quién decidió cada aviso con botones y qué se le añadió (la primera decisión gana).
CREATE TABLE IF NOT EXISTS avisos_decididos (
    chat_id     INTEGER NOT NULL,
    message_id  INTEGER NOT NULL,
    por         INTEGER NOT NULL,
    nombre      TEXT,
    texto       TEXT,
    ts          REAL NOT NULL,
    PRIMARY KEY (chat_id, message_id)
);

-- Avisos que enlazan a un mensaje del grupo (L86): lo que dicen y sus botones, para poder
-- editarlos cuando ese mensaje se borra. `aviso_*` es el principal (ver avisos_copias).
CREATE TABLE IF NOT EXISTS avisos_enlace (
    aviso_chat  INTEGER NOT NULL,
    aviso_msg   INTEGER NOT NULL,
    chat_id     INTEGER NOT NULL,
    user_msg_id INTEGER NOT NULL,
    url         TEXT NOT NULL,
    texto       TEXT NOT NULL,
    botones     TEXT,
    borrado     INTEGER NOT NULL DEFAULT 0,
    ts          REAL NOT NULL,
    PRIMARY KEY (aviso_chat, aviso_msg)
);
CREATE INDEX IF NOT EXISTS idx_avisos_enlace_msg ON avisos_enlace(chat_id, user_msg_id);

CREATE TABLE IF NOT EXISTS weekly_msg_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id     INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    ts          REAL NOT NULL,
    length      INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wml_chat_ts ON weekly_msg_log(chat_id, ts);
CREATE INDEX IF NOT EXISTS idx_wml_user ON weekly_msg_log(user_id);

CREATE TABLE IF NOT EXISTS friendly_greeters (
    user_id        INTEGER PRIMARY KEY,
    username       TEXT,
    reactions_json TEXT NOT NULL,
    added_by       INTEGER NOT NULL,
    ts             REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_reports (
    chat_id              INTEGER NOT NULL,
    reporter_msg_id      INTEGER NOT NULL,
    reporter_user_id     INTEGER NOT NULL,
    reporter_username    TEXT,
    reported_msg_id      INTEGER,
    reported_user_id     INTEGER,
    bot_confirm_msg_id   INTEGER,
    action_taken         TEXT,
    ts                   REAL NOT NULL,
    resolved_at          REAL,
    PRIMARY KEY (chat_id, reporter_msg_id)
);
CREATE INDEX IF NOT EXISTS idx_ar_reported ON admin_reports(chat_id, reported_msg_id) WHERE resolved_at IS NULL;
CREATE TABLE IF NOT EXISTS flood_state (
    chat_id          INTEGER NOT NULL,
    user_id          INTEGER NOT NULL,
    human_confirmed  INTEGER NOT NULL DEFAULT 0,  -- un admin pulsó "no es bot"
    mute_count       INTEGER NOT NULL DEFAULT 0,  -- nº de mutes por flood acumulados
    last_mute_ts     REAL,
    review_sent      INTEGER NOT NULL DEFAULT 0,  -- ya se preguntó al admin (es/no bot)
    PRIMARY KEY (chat_id, user_id)
);

-- Baneos MANUALES hechos por otros admins (no el bot). Para detectar posible
-- abuse: N baneos por el mismo admin en una ventana de tiempo.
CREATE TABLE IF NOT EXISTS admin_ban_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         REAL NOT NULL,
    chat_id    INTEGER NOT NULL,
    admin_id   INTEGER NOT NULL,   -- quién baneó
    target_id  INTEGER NOT NULL    -- a quién baneó
);
CREATE INDEX IF NOT EXISTS idx_adminban ON admin_ban_events(chat_id, admin_id, ts DESC);

-- Preferencias globales del bot en runtime (p.ej. silenciar tipos de aviso desde
-- un botón, sin tocar el .env). Clave -> activado/desactivado.
CREATE TABLE IF NOT EXISTS bot_prefs (
    pref_key   TEXT PRIMARY KEY,
    enabled    INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS bot_text_prefs (
    pref_key   TEXT PRIMARY KEY,
    value      TEXT
);
"""


# Mensajes (incluido el que se está juzgando) a partir de los cuales el tiempo en
# el grupo suma confianza: 3 previos + el actual. Ver `user_trust_score`.
MIN_MSGS_PARA_ANTIGUEDAD = 4


class DB:
    def __init__(self, path: str) -> None:
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")
        self._conn.executescript(SCHEMA)
        self._migrate()

    def _migrate(self) -> None:
        """Migraciones blandas para DBs existentes (ALTER TABLE idempotente)."""
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(chat_settings)").fetchall()}
        if "welcome_delete_after_s" not in cols:
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN welcome_delete_after_s INTEGER NOT NULL DEFAULT 900"
            )
        bot_chat_cols = {r[1] for r in self._conn.execute("PRAGMA table_info(bot_chats)").fetchall()}
        if "username" not in bot_chat_cols:
            self._conn.execute("ALTER TABLE bot_chats ADD COLUMN username TEXT")
        pv_cols = {r[1] for r in self._conn.execute("PRAGMA table_info(pending_verifications)").fetchall()}
        if "reminder_sent_at" not in pv_cols:
            self._conn.execute("ALTER TABLE pending_verifications ADD COLUMN reminder_sent_at REAL")
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS mensajes_recientes ("
            " chat_id INTEGER NOT NULL, user_id INTEGER NOT NULL,"
            " msg_id INTEGER NOT NULL, texto TEXT, ts REAL NOT NULL,"
            " PRIMARY KEY (chat_id, msg_id))")
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_msgrec_user "
            "ON mensajes_recientes(chat_id, user_id, ts DESC)")
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_msgrec_ts ON mensajes_recientes(ts)")
        su_cols = {r[1] for r in self._conn.execute("PRAGMA table_info(seen_users)").fetchall()}
        if "verified_ts" not in su_cols:
            # Cuándo pasó la verificación en ESTE chat. Antes no se guardaba en
            # ninguna parte: `pending_verifications` se limpia al verificar, así
            # que al reentrar el bot no tenía forma de saber que ya había pasado
            # por el aro y se la volvía a pedir.
            self._conn.execute("ALTER TABLE seen_users ADD COLUMN verified_ts REAL")
        if "join_via" not in su_cols:
            self._conn.execute("ALTER TABLE seen_users ADD COLUMN join_via TEXT")
        cs_cols = {r[1] for r in self._conn.execute("PRAGMA table_info(chat_settings)").fetchall()}
        if "ocr_enabled" not in cs_cols:
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN ocr_enabled INTEGER NOT NULL DEFAULT 1")
        if "warn_quien" not in cs_cols:
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN warn_quien TEXT NOT NULL DEFAULT 'chat_admins'"
            )
        if "warn_ban_federado" not in cs_cols:
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN warn_ban_federado INTEGER NOT NULL DEFAULT 1"
            )
        if "verification_reminder_hours" not in cs_cols:
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN verification_reminder_hours INTEGER NOT NULL DEFAULT 6"
            )
        if "verification_suspicious_kick_minutes" not in cs_cols:
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN verification_suspicious_kick_minutes INTEGER NOT NULL DEFAULT 30"
            )
        if "verification_kick_after_reminder_hours" not in cs_cols:
            # Tras enviar reminder, esperar N horas antes de kickear (tier 'normal')
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN verification_kick_after_reminder_hours INTEGER NOT NULL DEFAULT 6"
            )
            # Migración de valores antiguos (10min/6h) → nuevos (30min/3h+6h).
            # Solo actualiza filas con los defaults exactos previos para no pisar configs custom.
            self._conn.execute(
                "UPDATE chat_settings SET verification_suspicious_kick_minutes=30 "
                "WHERE verification_suspicious_kick_minutes=10"
            )
            self._conn.execute(
                "UPDATE chat_settings SET verification_reminder_hours=3 "
                "WHERE verification_reminder_hours=6"
            )
        if "verification_reminders_enabled" not in cs_cols:
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN verification_reminders_enabled INTEGER NOT NULL DEFAULT 1"
            )
        if "verification_kick_normal" not in cs_cols:
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN verification_kick_normal INTEGER NOT NULL DEFAULT 1"
            )
        if "verification_review_suspicious" not in cs_cols:
            self._conn.execute(
                # DEFAULT 1 para que coincida con el esquema. Estaba en 0, asi que las
                # instalaciones que ACTUALIZARON se quedaron con la revision de
                # sospechosos apagada mientras las nuevas la tenian encendida, y a
                # nadie se le dijo. Cambiarlo aqui solo afecta a chats futuros: las
                # filas ya creadas conservan su valor, hay que subirlas a mano.
                "ALTER TABLE chat_settings ADD COLUMN verification_review_suspicious INTEGER NOT NULL DEFAULT 0"
            )
        if "topweekly_enabled" not in cs_cols:
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN topweekly_enabled INTEGER NOT NULL DEFAULT 0"
            )
        # Soft-ban: silenciar para siempre en vez de expulsar. NULL = hereda el
        # .env, como manda la regla del proyecto para todo ajuste nuevo: con un
        # default 0, quien lo tuviera activo por .env se quedaría sin él al
        # actualizar y en silencio.
        if "soft_ban" not in cs_cols:
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN soft_ban INTEGER DEFAULT NULL")
        if "quips_enabled" not in cs_cols:
            # SIN default 0 y aceptando NULL a propósito: NULL significa «lo que
            # diga PUBLIC_QUIP_ENABLED del .env». Si la columna naciera en 0, una
            # instalación que hoy tiene los quips activados por .env se quedaría
            # sin ellos al actualizar, en silencio y sin que nadie lo pidiera.
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN quips_enabled INTEGER DEFAULT NULL"
            )
        if "money_guard" not in cs_cols:
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN money_guard TEXT NOT NULL DEFAULT 'normal'"
            )
        if "allowed_scripts" not in cs_cols:
            # NULLable a propósito: NULL = «hereda ALLOWED_SCRIPTS del .env». Si la
            # columna naciera con 'latin', una instalación que hoy permite cirílico
            # por .env empezaría a marcar a sus usuarios normales tras actualizar.
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN allowed_scripts TEXT DEFAULT NULL"
            )
        if "verified_ttl_s" not in cs_cols:
            # NULLable: NULL = hereda el .env. 0 es un valor VÁLIDO (no borrar nunca),
            # por eso no se puede usar 0 como "sin definir".
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN verified_ttl_s INTEGER DEFAULT NULL"
            )
        su_cols2 = {r[1] for r in self._conn.execute("PRAGMA table_info(seen_users)").fetchall()}
        if "first_name" not in su_cols2:
            self._conn.execute("ALTER TABLE seen_users ADD COLUMN first_name TEXT")
        ar_cols = {r[1] for r in self._conn.execute("PRAGMA table_info(admin_reports)").fetchall()}
        if ar_cols and "action_taken" not in ar_cols:
            self._conn.execute("ALTER TABLE admin_reports ADD COLUMN action_taken TEXT")
        if "thread_id" not in ar_cols:
            # El tema donde se escribió el @admin (grupos con temas, `temas`).
            self._conn.execute("ALTER TABLE admin_reports ADD COLUMN thread_id INTEGER")
        su_cols = {r[1] for r in self._conn.execute("PRAGMA table_info(seen_users)").fetchall()}
        if "last_msg_id" not in su_cols:
            self._conn.execute("ALTER TABLE seen_users ADD COLUMN last_msg_id INTEGER")
        if "last_msg_text" not in su_cols:
            self._conn.execute("ALTER TABLE seen_users ADD COLUMN last_msg_text TEXT")
        if "last_msg_ts" not in su_cols:
            self._conn.execute("ALTER TABLE seen_users ADD COLUMN last_msg_ts REAL")
        # El PRIMER mensaje, además del último. `last_msg_text` se pisa con cada
        # mensaje nuevo, así que de quien escribió dos veces solo queda el segundo:
        # de una cuenta baneada a mano cuyo último texto era «0.1» no hubo forma de
        # saber qué había escrito al entrar, que es justo lo que hace falta para
        # entender por qué el bot no la vio. El primer mensaje no se pisa nunca.
        if "first_msg_text" not in su_cols:
            self._conn.execute("ALTER TABLE seen_users ADD COLUMN first_msg_text TEXT")
        # Id del mensaje de bienvenida, para poder borrarlo si al usuario lo banean
        # después. Antes solo se guardaba en `pending_verifications`, así que con la
        # verificación desactivada (que es el defecto) la bienvenida se quedaba
        # huérfana en el grupo saludando a alguien ya expulsado.
        cs_cols_nv = {r[1] for r in self._conn.execute("PRAGMA table_info(chat_settings)").fetchall()}
        if "review_level" not in cs_cols_nv:
            # NULL = el nivel mas callado ("alto"). Patron NULL = hereda: quien ya
            # tuviera los avisos encendidos no cambia de comportamiento al azar.
            self._conn.execute(
                "ALTER TABLE chat_settings ADD COLUMN review_level TEXT DEFAULT NULL")
        # Cuentas robadas (`cuenta_robada`). Las tres NULL = hereda el defecto: se
        # menciona solo al dueño del bot y se le avisa por privado.
        for col in ("robada_mencion TEXT", "robada_admins TEXT", "robada_privado INTEGER"):
            if col.split()[0] not in cs_cols_nv:
                self._conn.execute(f"ALTER TABLE chat_settings ADD COLUMN {col} DEFAULT NULL")
        if "welcome_msg_id" not in su_cols:
            self._conn.execute("ALTER TABLE seen_users ADD COLUMN welcome_msg_id INTEGER")
        # Sugerencia «¿quizás te referías a @x?»: JSON con lo escrito y lo sugerido.
        # NULL en los demás avisos. Va en esta tabla para heredar su borrado en
        # cascada (si el autor borra su mensaje) y la limpieza al banear.
        gw_cols = {r[1] for r in self._conn.execute("PRAGMA table_info(gentle_warnings)").fetchall()}
        if "errata" not in gw_cols:
            self._conn.execute("ALTER TABLE gentle_warnings ADD COLUMN errata TEXT")
        # Enlaces de invitación PRIVADOS vistos en bios, por cuenta. Una red reparte
        # el mismo enlace entre perfiles distintos y cada uno, por separado, se queda
        # en los 40 puntos del enlace (Helen, Gloria y Brook, 31-oct-2026).
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS bio_enlaces ("
            " enlace TEXT NOT NULL, user_id INTEGER NOT NULL, ts REAL NOT NULL,"
            " PRIMARY KEY (enlace, user_id))")
        # Cuentas cuya bio ya leyó el barrido semanal (`barrido_bios`): no se vuelven
        # a leer. Una bio con enlace privado que no llegó al umbral no se apunta.
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS barrido_bios ("
            " user_id INTEGER PRIMARY KEY, ts REAL NOT NULL)")
        # Destinos de enlaces (dominio, canal o invitación) de cuentas baneadas por
        # spam, por cuenta: al desbanear a una se olvida lo que se fichó de ella.
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS destinos_spam ("
            " destino TEXT NOT NULL, user_id INTEGER NOT NULL, regla TEXT, ts REAL NOT NULL,"
            " PRIMARY KEY (destino, user_id))")

    def close(self) -> None:
        self._conn.close()

    @contextmanager
    def _cur(self):
        cur = self._conn.cursor()
        try:
            yield cur
        finally:
            cur.close()

    # ------------- bot_chats -------------

    def upsert_bot_chat(
        self,
        chat_id: int,
        title: str | None,
        chat_type: str | None,
        am_admin: bool,
        can_restrict: bool,
        can_delete: bool,
        username: str | None = None,
    ) -> None:
        now = time.time()
        with self._cur() as c:
            c.execute(
                """
                INSERT INTO bot_chats (chat_id, title, username, type, am_admin, can_restrict, can_delete, added_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(chat_id) DO UPDATE SET
                  title=excluded.title, username=COALESCE(excluded.username, bot_chats.username),
                  type=excluded.type,
                  am_admin=excluded.am_admin, can_restrict=excluded.can_restrict,
                  can_delete=excluded.can_delete, updated_at=excluded.updated_at
                """,
                (chat_id, title, username, chat_type, int(am_admin), int(can_restrict), int(can_delete), now, now),
            )

    def titulo_chat(self, chat_id: int) -> str | None:
        """Título del grupo según `bot_chats`, o None."""
        with self._cur() as c:
            row = c.execute("SELECT title FROM bot_chats WHERE chat_id=?", (chat_id,)).fetchone()
        return row["title"] if row else None

    def chat_username(self, chat_id: int) -> str | None:
        with self._cur() as c:
            row = c.execute("SELECT username FROM bot_chats WHERE chat_id=?", (chat_id,)).fetchone()
        return row["username"] if row else None

    def puede_moderar(self, chat_id: int) -> bool:
        """¿El bot es admin con permiso de restringir en ese chat? Sin fila, no."""
        with self._cur() as c:
            row = c.execute("SELECT am_admin, can_restrict FROM bot_chats WHERE chat_id=?",
                            (chat_id,)).fetchone()
        return bool(row and row["am_admin"] and row["can_restrict"])

    def admin_chats(self) -> list[int]:
        with self._cur() as c:
            rows = c.execute("SELECT chat_id FROM bot_chats WHERE am_admin=1").fetchall()
        return [r["chat_id"] for r in rows]

    def all_chats(self) -> list[sqlite3.Row]:
        """Los grupos y canales donde está o estuvo el bot. Sin privados: hasta el
        10-dic-2026 se apuntaba también el de quien bloqueaba al bot."""
        with self._cur() as c:
            return c.execute("SELECT * FROM bot_chats WHERE type IS NOT 'private' "
                             "ORDER BY title").fetchall()

    # ------------- seen_users -------------

    def get_seen(self, chat_id: int, user_id: int) -> sqlite3.Row | None:
        with self._cur() as c:
            return c.execute(
                "SELECT * FROM seen_users WHERE chat_id=? AND user_id=?",
                (chat_id, user_id),
            ).fetchone()

    def chats_con_el_mismo_texto(self, user_id: int, texto_normalizado: str,
                                 desde_ts: float) -> list[int]:
        """Chats donde esta persona tiene ese mismo texto como último mensaje.

        Sale de `seen_users`, sin tabla nueva: ahí ya está el último mensaje de cada
        persona en cada chat. La comparación se hace en Python y no en SQL porque hay
        que NORMALIZAR los dos lados (el mismo `learning.normalize` del clasificador),
        y así cambiar mayúsculas o colar caracteres invisibles no sirve para esquivarlo.

        Limitación asumida: si en uno de los chats la persona escribió otra cosa
        DESPUÉS, ese chat ya no cuenta. Da igual para lo que se usa, porque la
        comprobación se hace en el momento del mensaje, que es cuando el reparto
        está recién hecho.
        """
        from .learning import normalize
        objetivo = normalize(texto_normalizado or "")
        if not objetivo:
            return []
        with self._cur() as c:
            filas = c.execute(
                "SELECT chat_id, last_msg_text FROM seen_users "
                "WHERE user_id=? AND last_msg_ts IS NOT NULL AND last_msg_ts>? "
                "AND last_msg_text IS NOT NULL",
                (user_id, desde_ts),
            ).fetchall()
        return [f["chat_id"] for f in filas if normalize(f["last_msg_text"]) == objetivo]

    def vigilancia_de(self, user_id: int, desde_ts: float) -> list[sqlite3.Row]:
        """Los chats donde ESA persona está bajo vigilancia y aún no ha escrito.

        Misma población que `recien_llegados_callados` pero para un solo usuario:
        la usa el disparador de cambio de nombre, que sabe a quién mirar y no
        quiere recorrer la ventana entera.
        """
        with self._cur() as c:
            return c.execute(
                """SELECT s.chat_id, s.user_id, s.username, s.first_name, s.join_ts,
                          b.title AS chat_title
                     FROM seen_users s
                     LEFT JOIN bot_chats b ON b.chat_id = s.chat_id
                    WHERE s.user_id = ?
                      AND s.join_ts IS NOT NULL
                      AND s.join_ts > ?
                      AND s.msg_count = 0
                      AND s.whitelisted = 0""",
                (user_id, desde_ts),
            ).fetchall()

    def recien_llegados_callados(self, desde_ts: float, limite: int = 50) -> list[sqlite3.Row]:
        """Quien entró después de `desde_ts` y todavía NO ha escrito.

        Es la ventana en la que el bot está ciego: la comprobación del join ya
        pasó y la del primer mensaje aún no ha llegado. Ahí es donde a un spammer
        le da tiempo a que lols.bot lo fiche o a cambiarse el nombre.

        Se excluye a los de la lista blanca aquí y no en el que llama, para que la
        consulta devuelva ya solo candidatos de verdad.
        """
        with self._cur() as c:
            return c.execute(
                """SELECT s.chat_id, s.user_id, s.username, s.first_name, s.join_ts,
                          b.title AS chat_title
                     FROM seen_users s
                     LEFT JOIN bot_chats b ON b.chat_id = s.chat_id
                    WHERE s.join_ts IS NOT NULL
                      AND s.join_ts > ?
                      AND s.msg_count = 0
                      AND s.whitelisted = 0
                 ORDER BY s.join_ts DESC
                    LIMIT ?""",
                (desde_ts, limite),
            ).fetchall()

    def record_join(
        self, chat_id: int, user_id: int, username: str | None,
        join_ts: float | None = None, via: str | None = None,
    ) -> None:
        """Registra la entrada de un user. `join_ts` debe ser la hora REAL del
        evento de Telegram (cmu.date), no la de proceso: el bot puede procesar
        el join con retraso y, si se usara time.time(), el delta join→primer
        mensaje saldría falsamente corto (falso positivo de jfm_delta)."""
        ts = join_ts if join_ts is not None else time.time()
        with self._cur() as c:
            c.execute(
                """
                INSERT INTO seen_users (chat_id, user_id, username, first_seen_ts, join_ts, join_via)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                  join_ts=COALESCE(seen_users.join_ts, excluded.join_ts),
                  join_via=COALESCE(excluded.join_via, seen_users.join_via),
                  username=COALESCE(excluded.username, seen_users.username)
                """,
                (chat_id, user_id, username, ts, ts, via),
            )

    def actualizar_nombre_visto(self, chat_id: int, user_id: int, nombre: str) -> None:
        """Guarda el nombre con el que se ve ahora mismo a esa persona.

        `first_name` solo se escribía al hablar, así que de quien aún no ha escrito
        no había con qué comparar: sin esto no se puede saber si alguien se cambió
        el nombre estando ya dentro, que es justo el truco de esta red.
        """
        with self._cur() as c:
            c.execute(
                "UPDATE seen_users SET first_name=? WHERE chat_id=? AND user_id=?",
                (nombre[:100], chat_id, user_id),
            )

    def marcar_verificado(self, chat_id: int, user_id: int, ts: float | None = None) -> None:
        """Deja constancia de que esta persona pasó la verificación en este chat.

        Existe porque `pending_verifications` se vacía al verificar: sin esto, el
        bot no tenía ningún sitio donde mirar y volvía a pedir el botón a quien ya
        lo había pulsado. Caso real (23-ago-2026): un miembro desde 2022 con 14
        mensajes borró un foro sin querer, se salió del grupo al hacerlo, y al
        volver se encontró la verificación otra vez «sin saber dónde ni cómo».
        """
        with self._cur() as c:
            c.execute(
                "UPDATE seen_users SET verified_ts=? WHERE chat_id=? AND user_id=?",
                (ts if ts is not None else time.time(), chat_id, user_id),
            )

    def ya_verificado(self, chat_id: int, user_id: int) -> bool:
        with self._cur() as c:
            row = c.execute(
                "SELECT verified_ts FROM seen_users WHERE chat_id=? AND user_id=?",
                (chat_id, user_id),
            ).fetchone()
        return bool(row and row["verified_ts"])

    def record_topweekly_msg(self, chat_id: int, user_id: int, length: int, cooldown_s: int = 10) -> None:
        """Inserta un mensaje en weekly_msg_log si el último del mismo user fue
        hace >cooldown_s segundos (anti-flood mínimo, 10s default)."""
        with self._cur() as c:
            row = c.execute(
                "SELECT ts FROM weekly_msg_log WHERE chat_id=? AND user_id=? "
                "ORDER BY ts DESC LIMIT 1",
                (chat_id, user_id),
            ).fetchone()
            now = time.time()
            if row and (now - row["ts"]) < cooldown_s:
                return
            c.execute(
                "INSERT INTO weekly_msg_log (chat_id, user_id, ts, length) VALUES (?, ?, ?, ?)",
                (chat_id, user_id, now, length),
            )

    def top_weekly(self, chat_id: int, since_ts: float, limit: int = 5) -> list[sqlite3.Row]:
        """Top users por count de msgs en la ventana. Devuelve user_id, count, last_name."""
        with self._cur() as c:
            return c.execute(
                """
                SELECT w.user_id, COUNT(*) AS cnt,
                       (SELECT first_name FROM seen_users s WHERE s.user_id = w.user_id LIMIT 1) AS first_name,
                       (SELECT username FROM seen_users s WHERE s.user_id = w.user_id LIMIT 1) AS username
                FROM weekly_msg_log w
                WHERE w.chat_id = ? AND w.ts >= ?
                GROUP BY w.user_id
                ORDER BY cnt DESC, w.user_id ASC
                LIMIT ?
                """,
                (chat_id, since_ts, limit),
            ).fetchall()

    def update_seen_first_name(self, chat_id: int, user_id: int, first_name: str | None) -> None:
        if not first_name:
            return
        with self._cur() as c:
            c.execute(
                "UPDATE seen_users SET first_name=? WHERE chat_id=? AND user_id=? AND (first_name IS NULL OR first_name != ?)",
                (first_name[:60], chat_id, user_id, first_name[:60]),
            )

    def update_last_message(self, chat_id: int, user_id: int, msg_id: int, text: str | None) -> None:
        """Guarda el último mensaje del user (truncado a 500 chars) para revisar tras bans."""
        with self._cur() as c:
            c.execute(
                "UPDATE seen_users SET last_msg_id=?, last_msg_text=?, last_msg_ts=?, "
                # COALESCE: solo escribe si está vacío. El primer mensaje es el
                # que explica por qué alguien entró, y se conserva intacto aunque
                # luego escriba mil veces.
                "       first_msg_text=COALESCE(first_msg_text, ?) "
                "WHERE chat_id=? AND user_id=?",
                (msg_id, (text or "")[:500], time.time(), (text or "")[:500] or None,
                 chat_id, user_id),
            )
        # Historial corto aparte: `seen_users` solo guarda el ÚLTIMO, y eso dejaba
        # los avisos de borrado en tanda sin nada que enseñar.
        self.guardar_mensaje_reciente(chat_id, user_id, msg_id, text)

    # Cuántos mensajes se guardan por persona y chat. `seen_users` solo retiene el
    # ÚLTIMO, y eso hacía que un lote de borrados llegara casi vacío: de ocho
    # mensajes borrados, siete no tenían texto que enseñar. Diez cubre de sobra un
    # borrado en tanda sin engordar la base (texto recortado a 500 caracteres).
    MAX_RECIENTES_POR_USUARIO = 10
    # Se purgan a la semana en el job nocturno: pasado ese plazo ya no hay nada
    # que investigar y el sitio se recupera.
    RECIENTES_DIAS = 7

    def guardar_mensaje_reciente(self, chat_id: int, user_id: int, msg_id: int,
                                 texto: str | None) -> None:
        """Añade el mensaje al historial corto de esa persona en ese chat."""
        with self._cur() as c:
            c.execute(
                "INSERT INTO mensajes_recientes (chat_id, user_id, msg_id, texto, ts) "
                "VALUES (?, ?, ?, ?, ?) ON CONFLICT(chat_id, msg_id) DO UPDATE SET "
                "  texto=excluded.texto, ts=excluded.ts",
                (chat_id, user_id, msg_id, (texto or "")[:500] or None, time.time()),
            )
            # Se recorta aquí y no en la purga nocturna para que la tabla no crezca
            # entre limpiezas con quien escribe mucho.
            c.execute(
                "DELETE FROM mensajes_recientes WHERE chat_id=? AND user_id=? AND msg_id NOT IN ("
                "  SELECT msg_id FROM mensajes_recientes WHERE chat_id=? AND user_id=? "
                "  ORDER BY ts DESC LIMIT ?)",
                (chat_id, user_id, chat_id, user_id, self.MAX_RECIENTES_POR_USUARIO),
            )

    def textos_recientes_de_otros(self, user_id: int, desde_ts: float) -> list[tuple[int, str]]:
        """(user_id, texto) de lo que han escrito LOS DEMÁS en cualquier chat desde
        `desde_ts`. Lo usa el detector de oleadas."""
        with self._cur() as c:
            filas = c.execute(
                "SELECT user_id, texto FROM mensajes_recientes "
                "WHERE user_id != ? AND ts > ? AND texto IS NOT NULL",
                (user_id, desde_ts),
            ).fetchall()
        return [(f["user_id"], f["texto"]) for f in filas]

    def registrar_enlace_bio(self, enlace: str, user_id: int) -> int:
        """Apunta que `user_id` lleva `enlace` en la bio y devuelve cuántas OTRAS
        cuentas lo llevan. Lo usa `bio_spam` para ver redes."""
        with self._cur() as c:
            c.execute(
                "INSERT OR IGNORE INTO bio_enlaces (enlace, user_id, ts) VALUES (?, ?, ?)",
                (enlace, user_id, time.time()),
            )
            fila = c.execute(
                "SELECT COUNT(*) FROM bio_enlaces WHERE enlace=? AND user_id != ?",
                (enlace, user_id),
            ).fetchone()
        return int(fila[0])

    def usuarios_conocidos(self) -> set[int]:
        """Las cuentas que el bot tiene vistas en algún chat (entrada o mensaje)."""
        with self._cur() as c:
            return {r[0] for r in c.execute("SELECT DISTINCT user_id FROM seen_users")}

    def bios_barridas(self, desde_ts: float = 0) -> set[int]:
        """Las cuentas cuya bio leyó el barrido semanal desde `desde_ts`."""
        with self._cur() as c:
            return {r[0] for r in c.execute("SELECT user_id FROM barrido_bios WHERE ts >= ?",
                                            (desde_ts,))}

    def marcar_bio_barrida(self, user_id: int) -> None:
        with self._cur() as c:
            c.execute("INSERT OR REPLACE INTO barrido_bios (user_id, ts) VALUES (?, ?)",
                      (user_id, time.time()))

    def historial(self, user_id: int) -> tuple[int, int]:
        """(mensajes en todos los chats, warns en todos los chats) de una cuenta."""
        with self._cur() as c:
            msgs = c.execute("SELECT COALESCE(SUM(msg_count), 0) FROM seen_users WHERE user_id=?",
                             (user_id,)).fetchone()[0]
            warns = c.execute("SELECT COUNT(*) FROM user_warns WHERE user_id=?",
                              (user_id,)).fetchone()[0]
        return int(msgs or 0), int(warns or 0)

    def ultimo_mensaje_ts(self, user_id: int) -> float | None:
        with self._cur() as c:
            fila = c.execute("SELECT MAX(last_msg_ts) FROM seen_users WHERE user_id=?",
                             (user_id,)).fetchone()
        return float(fila[0]) if fila and fila[0] else None

    def ultimo_mensaje_ts_fuera(self, user_id: int, chat_id: int) -> float | None:
        """El último mensaje en los DEMÁS grupos: el de `chat_id` ya lleva el de ahora."""
        with self._cur() as c:
            fila = c.execute("SELECT MAX(last_msg_ts) FROM seen_users WHERE user_id=? AND chat_id!=?",
                             (user_id, chat_id)).fetchone()
        return float(fila[0]) if fila and fila[0] else None

    def fichar_destino(self, destino: str, user_id: int, regla: str) -> None:
        with self._cur() as c:
            c.execute("INSERT OR IGNORE INTO destinos_spam (destino, user_id, regla, ts) "
                      "VALUES (?, ?, ?, ?)", (destino, user_id, regla, time.time()))

    def destinos_fichados(self) -> set[str]:
        with self._cur() as c:
            return {r[0] for r in c.execute("SELECT DISTINCT destino FROM destinos_spam")}

    def olvidar_destinos(self, user_id: int) -> int:
        with self._cur() as c:
            c.execute("DELETE FROM destinos_spam WHERE user_id=?", (user_id,))
            return c.rowcount

    def ultima_bio_vista(self, user_id: int) -> str | None:
        """La bio más reciente que dejó en `moderation_log` algún detector o el barrido."""
        with self._cur() as c:
            fila = c.execute(
                "SELECT json_extract(payload_json, '$.bio_preview') FROM moderation_log "
                "WHERE user_id=? AND json_extract(payload_json, '$.bio_preview') IS NOT NULL "
                "ORDER BY ts DESC LIMIT 1", (user_id,)).fetchone()
        return fila[0] if fila else None

    def hubo_accion_en(self, chat_id: int, message_id: int) -> bool:
        """¿Ya se castigó por ESE mensaje (ban, expulsión, mudo o borrado)?"""
        with self._cur() as c:
            row = c.execute(
                "SELECT 1 FROM moderation_log WHERE chat_id=? AND message_id=? "
                "AND action IN ('ban','kick','mute','delete') LIMIT 1",
                (chat_id, message_id),
            ).fetchone()
        return bool(row)

    def tiene_accion(self, user_id: int, rule: str) -> bool:
        """¿Hay ya una fila de `moderation_log` con esta regla para esta persona?"""
        with self._cur() as c:
            return c.execute("SELECT 1 FROM moderation_log WHERE user_id=? AND rule=? LIMIT 1",
                             (user_id, rule)).fetchone() is not None

    def textos_previos(self, chat_id: int, user_id: int, msg_id: int,
                       desde_ts: float) -> list[str]:
        """Lo que esta persona escribió en este chat antes de `msg_id`, desde
        `desde_ts`. Lo usa el detector de calentamiento."""
        with self._cur() as c:
            filas = c.execute(
                "SELECT texto FROM mensajes_recientes WHERE chat_id=? AND user_id=? "
                "AND msg_id != ? AND ts > ? ORDER BY ts",
                (chat_id, user_id, msg_id, desde_ts),
            ).fetchall()
        return [f["texto"] or "" for f in filas]

    def mensajes_para_limpiar(self, user_id: int, desde: float) -> dict[int, list[int]]:
        """{chat_id: [msg_id, …]} de lo que esa persona ha escrito y el bot conoce.

        Suma las dos fuentes: `mensajes_recientes` (todo lo que escribió, aunque no
        disparara nada) y `moderation_log` (lo que sí disparó). Con solo la segunda
        se quedaban en el grupo los mensajes que nadie llegó a juzgar.
        """
        fuera: dict[int, set[int]] = {}
        with self._cur() as c:
            for r in c.execute(
                "SELECT chat_id, msg_id AS mid FROM mensajes_recientes WHERE user_id=? AND ts>=? "
                "UNION SELECT chat_id, message_id AS mid FROM moderation_log "
                "WHERE user_id=? AND ts>=? AND message_id IS NOT NULL AND message_id>0",
                (user_id, desde, user_id, desde),
            ):
                fuera.setdefault(r["chat_id"], set()).add(int(r["mid"]))
        return {cid: sorted(ids) for cid, ids in fuera.items()}

    def ultimo_mensaje_de(self, chat_id: int, user_id: int) -> int | None:
        """Id del último mensaje guardado de esa persona en ese chat, o None."""
        with self._cur() as c:
            fila = c.execute(
                "SELECT msg_id FROM mensajes_recientes WHERE chat_id=? AND user_id=? "
                "ORDER BY ts DESC, msg_id DESC LIMIT 1", (chat_id, user_id)).fetchone()
        return int(fila["msg_id"]) if fila else None

    def mensaje_reciente(self, chat_id: int, msg_id: int):
        """(user_id, texto) de un mensaje guardado, o None si ya no se tiene."""
        with self._cur() as c:
            fila = c.execute(
                "SELECT user_id, texto FROM mensajes_recientes WHERE chat_id=? AND msg_id=?",
                (chat_id, msg_id),
            ).fetchone()
        return (fila["user_id"], fila["texto"]) if fila and fila["texto"] else None

    def purgar_mensajes_recientes(self) -> int:
        with self._cur() as c:
            return c.execute(
                "DELETE FROM mensajes_recientes WHERE ts < ?",
                (time.time() - self.RECIENTES_DIAS * 86400,),
            ).rowcount

    def record_message(
        self, chat_id: int, user_id: int, username: str | None,
        msg_ts: float | None = None,
    ) -> int:
        """Registra mensaje y devuelve msg_count POSTERIOR al incremento.

        `msg_ts` debe ser la hora REAL del mensaje (message.date), no la de
        proceso: first_msg_ts se compara con join_ts (también hora de evento)
        para el delta de jfm_delta. Mezclar relojes desvirtúa ese delta.
        """
        now = msg_ts if msg_ts is not None else time.time()
        with self._cur() as c:
            c.execute(
                """
                INSERT INTO seen_users (chat_id, user_id, username, first_seen_ts, first_msg_ts, msg_count)
                VALUES (?, ?, ?, ?, ?, 1)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                  msg_count = seen_users.msg_count + 1,
                  first_msg_ts = COALESCE(seen_users.first_msg_ts, excluded.first_msg_ts),
                  username = COALESCE(excluded.username, seen_users.username)
                """,
                (chat_id, user_id, username, now, now),
            )
            row = c.execute(
                "SELECT msg_count FROM seen_users WHERE chat_id=? AND user_id=?",
                (chat_id, user_id),
            ).fetchone()
        return int(row["msg_count"]) if row else 1

    def record_reaction(self, chat_id: int, user_id: int, message_id: int, new_emojis: list[str]) -> None:
        with self._cur() as c:
            c.execute(
                "INSERT INTO reaction_events (ts, chat_id, user_id, message_id, new_emojis) VALUES (?, ?, ?, ?, ?)",
                (time.time(), chat_id, user_id, message_id, json.dumps(new_emojis, ensure_ascii=False)),
            )
            c.execute(
                """
                INSERT INTO seen_users (chat_id, user_id, first_seen_ts, reaction_count)
                VALUES (?, ?, ?, 1)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                  reaction_count = seen_users.reaction_count + 1
                """,
                (chat_id, user_id, time.time()),
            )

    def reactions_in_window(self, user_id: int, since_ts: float) -> int:
        with self._cur() as c:
            row = c.execute(
                "SELECT COUNT(*) AS n FROM reaction_events WHERE user_id=? AND ts>=?",
                (user_id, since_ts),
            ).fetchone()
        return int(row["n"]) if row else 0

    def chats_con_reacciones(self, user_id: int) -> list[int]:
        """Los grupos donde se ha visto reaccionar a esta persona."""
        with self._cur() as c:
            return [r["chat_id"] for r in c.execute(
                "SELECT DISTINCT chat_id FROM reaction_events WHERE user_id=?", (user_id,))]

    def set_welcome_msg(self, chat_id: int, user_id: int, msg_id: int | None) -> None:
        """Recuerda qué mensaje es la bienvenida de este usuario en este chat."""
        with self._cur() as c:
            c.execute(
                "UPDATE seen_users SET welcome_msg_id=? WHERE chat_id=? AND user_id=?",
                (msg_id, chat_id, user_id),
            )

    def welcomes_pendientes(self, user_id: int) -> list[tuple[int, int]]:
        """(chat_id, welcome_msg_id) de las bienvenidas vivas de un usuario."""
        with self._cur() as c:
            filas = c.execute(
                "SELECT chat_id, welcome_msg_id FROM seen_users "
                "WHERE user_id=? AND welcome_msg_id IS NOT NULL",
                (user_id,),
            ).fetchall()
        return [(f["chat_id"], f["welcome_msg_id"]) for f in filas]

    def bienvenidas_de_baneados(self, limite: int = 50) -> list[tuple[int, int, int]]:
        """(chat_id, user_id, welcome_msg_id) de bienvenidas vivas de usuarios ya
        baneados. Red de seguridad: si el bot se reinicia antes de que corra el
        borrado programado, el job en memoria se pierde y el saludo se quedaría
        para siempre dando la bienvenida a un expulsado."""
        with self._cur() as c:
            filas = c.execute(
                "SELECT s.chat_id, s.user_id, s.welcome_msg_id FROM seen_users s "
                "JOIN banned_users b ON b.user_id = s.user_id "
                "WHERE s.welcome_msg_id IS NOT NULL AND b.revoked_at IS NULL "
                "LIMIT ?",
                (limite,),
            ).fetchall()
        return [(f["chat_id"], f["user_id"], f["welcome_msg_id"]) for f in filas]

    def mensajes_ultimos_dias(self, chat_id: int, user_id: int, dias: int = 30) -> int:
        """Cuántos mensajes ha escrito en los últimos N días en ese chat.

        Sale de `weekly_msg_log`, que se purga a los 31 días: pedir más que eso
        devolvería un número engañosamente bajo, así que se topa.
        """
        import time as _t
        dias = min(dias, 31)
        with self._cur() as c:
            fila = c.execute(
                "SELECT COUNT(*) AS n FROM weekly_msg_log "
                "WHERE chat_id=? AND user_id=? AND ts >= ?",
                (chat_id, user_id, _t.time() - dias * 86400),
            ).fetchone()
        return int(fila["n"]) if fila else 0

    def usuario_de_bienvenida(self, chat_id: int, msg_id: int) -> int | None:
        """¿De quién es este mensaje de bienvenida? Devuelve su user_id o None.

        Mira los dos sitios donde se guarda el id: `seen_users.welcome_msg_id`
        (todos los casos, incluido el modo limpio) y `pending_verifications`
        (mientras la verificación siga pendiente).
        """
        with self._cur() as c:
            fila = c.execute(
                "SELECT user_id FROM seen_users WHERE chat_id=? AND welcome_msg_id=?",
                (chat_id, msg_id),
            ).fetchone()
            if fila:
                return int(fila["user_id"])
            fila = c.execute(
                "SELECT user_id FROM pending_verifications "
                "WHERE chat_id=? AND welcome_msg_id=?",
                (chat_id, msg_id),
            ).fetchone()
        return int(fila["user_id"]) if fila else None

    def get_pref(self, key: str) -> bool | None:
        """Preferencia runtime: True/False si está guardada, None si no (usar default)."""
        with self._cur() as c:
            row = c.execute("SELECT enabled FROM bot_prefs WHERE pref_key=?", (key,)).fetchone()
        return None if row is None else bool(row["enabled"])

    def set_pref(self, key: str, enabled: bool) -> None:
        with self._cur() as c:
            c.execute(
                "INSERT INTO bot_prefs (pref_key, enabled) VALUES (?, ?) "
                "ON CONFLICT(pref_key) DO UPDATE SET enabled=excluded.enabled",
                (key, 1 if enabled else 0),
            )

    def get_text_pref(self, key: str) -> str | None:
        """Preferencia runtime de texto (p.ej. idioma). None si no está guardada."""
        with self._cur() as c:
            row = c.execute("SELECT value FROM bot_text_prefs WHERE pref_key=?", (key,)).fetchone()
        return None if row is None else row["value"]

    def set_text_pref(self, key: str, value: str) -> None:
        with self._cur() as c:
            c.execute(
                "INSERT INTO bot_text_prefs (pref_key, value) VALUES (?, ?) "
                "ON CONFLICT(pref_key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    def record_admin_ban(self, chat_id: int, admin_id: int, target_id: int, ts: float) -> None:
        """Registra un baneo manual hecho por un admin (para detección de abuse)."""
        with self._cur() as c:
            c.execute(
                "INSERT INTO admin_ban_events (ts, chat_id, admin_id, target_id) VALUES (?, ?, ?, ?)",
                (ts, chat_id, admin_id, target_id),
            )

    def admin_bans_in_window(self, chat_id: int, admin_id: int, since_ts: float) -> list[sqlite3.Row]:
        """Baneos de ese admin en ese chat desde since_ts (más recientes primero).
        Deduplica por target (un mismo usuario baneado 2 veces cuenta 1)."""
        with self._cur() as c:
            return c.execute(
                "SELECT target_id, MAX(ts) AS ts FROM admin_ban_events "
                "WHERE chat_id=? AND admin_id=? AND ts>=? "
                "GROUP BY target_id ORDER BY ts DESC",
                (chat_id, admin_id, since_ts),
            ).fetchall()

    def total_msgs_user(self, user_id: int) -> int:
        with self._cur() as c:
            row = c.execute(
                "SELECT COALESCE(SUM(msg_count),0) AS n FROM seen_users WHERE user_id=?",
                (user_id,),
            ).fetchone()
        return int(row["n"]) if row else 0

    def whitelist(self, chat_id: int, user_id: int) -> None:
        with self._cur() as c:
            c.execute(
                """
                INSERT INTO seen_users (chat_id, user_id, first_seen_ts, whitelisted)
                VALUES (?, ?, ?, 1)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET whitelisted=1
                """,
                (chat_id, user_id, time.time()),
            )

    def is_whitelisted(self, chat_id: int, user_id: int) -> bool:
        row = self.get_seen(chat_id, user_id)
        return bool(row and row["whitelisted"])

    # ------------- banned_users -------------

    def add_ban(
        self,
        user_id: int,
        reason: str,
        rule: str,
        banned_in_chat: int,
        federated: bool = True,
    ) -> None:
        with self._cur() as c:
            c.execute(
                """
                INSERT INTO banned_users (user_id, reason, rule, banned_at, banned_in_chat, federated)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                  reason=excluded.reason, rule=excluded.rule,
                  banned_at=excluded.banned_at, banned_in_chat=excluded.banned_in_chat,
                  federated=excluded.federated, revoked_at=NULL, revoked_by=NULL
                """,
                (user_id, reason, rule, time.time(), banned_in_chat, int(federated)),
            )

    def revoke_ban(self, user_id: int, revoked_by: int) -> None:
        with self._cur() as c:
            c.execute(
                "UPDATE banned_users SET revoked_at=?, revoked_by=? WHERE user_id=?",
                (time.time(), revoked_by, user_id),
            )

    def is_banned(self, user_id: int) -> bool:
        """¿Ban FEDERADO vigente? El ban de un solo grupo (warns con
        `warn_ban_federado=0`) no cuenta: si contara, al escribir o entrar en otro grupo
        se le federaba igual (auditoría, L57)."""
        with self._cur() as c:
            row = c.execute(
                "SELECT 1 FROM banned_users WHERE user_id=? AND revoked_at IS NULL "
                "AND COALESCE(federated, 1)=1",
                (user_id,),
            ).fetchone()
        return bool(row)

    # ------------- moderation_log -------------

    def log_action(
        self,
        chat_id: int,
        user_id: int | None,
        username: str | None,
        message_id: int | None,
        rule: str,
        action: str,
        score: int,
        mode: str,
        payload: dict[str, Any] | None = None,
    ) -> int:
        with self._cur() as c:
            c.execute(
                """
                INSERT INTO moderation_log (ts, chat_id, user_id, username, message_id, rule, action, score, mode, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    time.time(), chat_id, user_id, username, message_id,
                    rule, action, score, mode,
                    json.dumps(payload, ensure_ascii=False) if payload else None,
                ),
            )
            row = c.execute("SELECT last_insert_rowid() AS id").fetchone()
        return int(row["id"])

    def stats(self) -> dict[str, int]:
        with self._cur() as c:
            return {
                "chats": c.execute("SELECT COUNT(*) AS n FROM bot_chats WHERE am_admin=1").fetchone()["n"],
                "seen_users": c.execute("SELECT COUNT(*) AS n FROM seen_users").fetchone()["n"],
                "banned": c.execute("SELECT COUNT(*) AS n FROM banned_users WHERE revoked_at IS NULL").fetchone()["n"],
                "actions_24h": c.execute(
                    "SELECT COUNT(*) AS n FROM moderation_log WHERE ts >= ?",
                    (time.time() - 86400,),
                ).fetchone()["n"],
            }

    # ------------- cas cache -------------

    def cas_lookup(self, user_id: int, ttl: int) -> int | None:
        with self._cur() as c:
            row = c.execute(
                "SELECT offenses, checked_at FROM cas_cache WHERE user_id=?",
                (user_id,),
            ).fetchone()
        if not row:
            return None
        if time.time() - row["checked_at"] > ttl:
            return None
        return int(row["offenses"])

    def cas_store(self, user_id: int, offenses: int) -> None:
        with self._cur() as c:
            c.execute(
                """
                INSERT INTO cas_cache (user_id, offenses, checked_at) VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET offenses=excluded.offenses, checked_at=excluded.checked_at
                """,
                (user_id, offenses, time.time()),
            )

    def cas_ultima_respuesta(self) -> float | None:
        """Cuándo contestó CAS por última vez: solo se guarda lo que contesta (L65)."""
        with self._cur() as c:
            return c.execute("SELECT MAX(checked_at) FROM cas_cache").fetchone()[0]

    # ------------- username_map -------------

    def remember_username(self, username: str | None, user_id: int) -> None:
        """Guarda @usuario -> id. Una persona solo puede tener UN @usuario a la vez.

        Antes solo se resolvía el conflicto en un sentido (mismo alias, otra
        persona) y los alias VIEJOS se quedaban para siempre. Efecto real medido en
        producción: `/warn @anthony10a` resolvía a un id cuyo usuario actual es
        @Milagros90b, así que el admin escribía un nombre y el bot mencionaba otro,
        y warneaba a quien no era. Ahora al ver a alguien con su @usuario se borran
        sus alias anteriores.
        """
        if not username:
            return
        limpio = username.lower().lstrip("@")
        with self._cur() as c:
            c.execute(
                """
                INSERT INTO username_map (username_lower, user_id, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(username_lower) DO UPDATE SET user_id=excluded.user_id, updated_at=excluded.updated_at
                """,
                (limpio, user_id, time.time()),
            )
            c.execute(
                "DELETE FROM username_map WHERE user_id=? AND username_lower<>?",
                (user_id, limpio),
            )
            # Y refrescar el nombre en TODOS los chats. `record_message` solo lo
            # actualiza en el chat donde la persona escribe, así que quien participa
            # en un grupo y no en otro se quedaba con dos nombres distintos según
            # dónde se le mirara, y los avisos del segundo grupo la mencionaban con
            # el viejo. Solo toca las filas que difieren.
            c.execute(
                "UPDATE seen_users SET username=? "
                "WHERE user_id=? AND (username IS NULL OR lower(username)<>?)",
                (username.lstrip("@"), user_id, limpio),
            )

    def resolve_username(self, username: str) -> int | None:
        with self._cur() as c:
            row = c.execute(
                "SELECT user_id FROM username_map WHERE username_lower=?",
                (username.lower().lstrip("@"),),
            ).fetchone()
        return int(row["user_id"]) if row else None

    def known_user_in_chat(self, chat_id: int, user_id: int) -> bool:
        return self.get_seen(chat_id, user_id) is not None

    # ------------- suppressions -------------

    def suppress(self, user_id: int, rule: str, seconds: int) -> None:
        with self._cur() as c:
            c.execute(
                """
                INSERT INTO suppressions (user_id, rule, suppressed_until) VALUES (?, ?, ?)
                ON CONFLICT(user_id, rule) DO UPDATE SET suppressed_until=excluded.suppressed_until
                """,
                (user_id, rule, time.time() + seconds),
            )

    def is_suppressed(self, user_id: int, rule: str) -> bool:
        with self._cur() as c:
            row = c.execute(
                "SELECT suppressed_until FROM suppressions WHERE user_id=? AND rule=?",
                (user_id, rule),
            ).fetchone()
        return bool(row and row["suppressed_until"] > time.time())

    # ------------- queries para comandos admin -------------

    def recent_actions(self, limit: int = 20) -> list[sqlite3.Row]:
        with self._cur() as c:
            return c.execute(
                "SELECT * FROM moderation_log ORDER BY ts DESC LIMIT ?",
                (limit,),
            ).fetchall()

    def get_action(self, action_id: int) -> sqlite3.Row | None:
        with self._cur() as c:
            return c.execute(
                "SELECT * FROM moderation_log WHERE id=?",
                (action_id,),
            ).fetchone()

    def recent_message_texts(
        self, chat_id: int | None = None, limit: int = 300,
    ) -> list[sqlite3.Row]:
        """Últimos mensajes conocidos, para la vista previa de términos nuevos.

        Ojo con lo que devuelve: `seen_users` guarda UN mensaje por usuario (el
        último), no el historial del grupo. Es una muestra de conversación real
        y reciente, que es justo lo que hace falta para estimar cuánta gente
        legítima cazaría un término, pero no es un log completo.
        """
        sql = (
            "SELECT chat_id, user_id, first_name, username, last_msg_text "
            "FROM seen_users WHERE last_msg_text IS NOT NULL AND last_msg_text != ''"
        )
        params: list = []
        if chat_id is not None:
            sql += " AND chat_id=?"
            params.append(chat_id)
        sql += " ORDER BY last_msg_ts DESC LIMIT ?"
        params.append(max(1, limit))
        with self._cur() as c:
            return c.execute(sql, params).fetchall()

    # ------------- learning_samples -------------

    def add_sample(
        self,
        text_norm: str,
        text_hash: str,
        label: str,
        added_by: int,
        chat_id: int | None,
        source_user: int | None,
    ) -> bool:
        """Devuelve True si se insertó, False si era duplicado (hash+label ya existían)."""
        if label not in ("spam", "ham"):
            raise ValueError("label debe ser spam o ham")
        with self._cur() as c:
            try:
                c.execute(
                    """
                    INSERT INTO learning_samples
                      (text_norm, text_hash, label, added_by, chat_id, source_user, ts)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (text_norm, text_hash, label, added_by, chat_id, source_user, time.time()),
                )
                return True
            except sqlite3.IntegrityError:
                return False

    def list_samples(self, label: str, limit: int = 50, since_days: int | None = None) -> list[sqlite3.Row]:
        with self._cur() as c:
            sql = "SELECT * FROM learning_samples WHERE label=?"
            params: list = [label]
            if since_days:
                sql += " AND ts >= ?"
                params.append(time.time() - since_days * 86400)
            sql += " ORDER BY ts DESC LIMIT ?"
            params.append(limit)
            return c.execute(sql, params).fetchall()

    def sample_count(self) -> dict[str, int]:
        with self._cur() as c:
            return {
                "spam": c.execute("SELECT COUNT(*) AS n FROM learning_samples WHERE label='spam'").fetchone()["n"],
                "ham": c.execute("SELECT COUNT(*) AS n FROM learning_samples WHERE label='ham'").fetchone()["n"],
            }

    def delete_sample(self, sample_id: int) -> bool:
        with self._cur() as c:
            cur = c.execute("DELETE FROM learning_samples WHERE id=?", (sample_id,))
            return cur.rowcount > 0

    def recent_sample_texts(self, label: str, limit: int = 200, since_days: int = 90) -> list[str]:
        with self._cur() as c:
            rows = c.execute(
                "SELECT text_norm FROM learning_samples WHERE label=? AND ts >= ? ORDER BY ts DESC LIMIT ?",
                (label, time.time() - since_days * 86400, limit),
            ).fetchall()
        return [r["text_norm"] for r in rows]

    # --- autoaprendizaje (ver `autoaprendizaje.py`) -------------------------
    # `added_by = 0` marca lo que el bot aprendió SOLO; lo que marca el admin lleva
    # su id. Así lo automático se puede deshacer sin tocar lo que decidió él.

    def muestras_auto_desde(self, label: str, desde: float) -> int:
        with self._cur() as c:
            return c.execute(
                "SELECT COUNT(*) AS n FROM learning_samples "
                "WHERE label=? AND added_by=0 AND ts>=?", (label, desde),
            ).fetchone()["n"]

    def muestra_auto_de_usuario_desde(self, user_id: int, label: str, desde: float) -> bool:
        with self._cur() as c:
            return c.execute(
                "SELECT 1 FROM learning_samples WHERE source_user=? AND label=? "
                "AND added_by=0 AND ts>=? LIMIT 1", (user_id, label, desde),
            ).fetchone() is not None

    def olvidar_muestras(self, user_id: int, label: str, solo_auto: bool) -> int:
        """Borra las muestras de esa persona con esa etiqueta. Devuelve cuántas."""
        q = "DELETE FROM learning_samples WHERE source_user=? AND label=?"
        if solo_auto:
            q += " AND added_by=0"
        with self._cur() as c:
            return c.execute(q, (user_id, label)).rowcount

    def recortar_muestras_auto(self, label: str, maximo: int) -> int:
        """Deja solo las `maximo` automáticas más recientes de esa etiqueta."""
        with self._cur() as c:
            return c.execute(
                "DELETE FROM learning_samples WHERE label=? AND added_by=0 AND id NOT IN ("
                "  SELECT id FROM learning_samples WHERE label=? AND added_by=0 "
                "  ORDER BY ts DESC LIMIT ?)", (label, label, maximo),
            ).rowcount

    def textos_recientes_de(self, user_id: int, desde: float) -> list[tuple[int, int, str]]:
        """(chat_id, msg_id, texto) de lo que esa persona escribió, lo más nuevo primero."""
        with self._cur() as c:
            return [(r["chat_id"], r["msg_id"], r["texto"]) for r in c.execute(
                "SELECT chat_id, msg_id, texto FROM mensajes_recientes "
                "WHERE user_id=? AND ts>=? AND texto IS NOT NULL ORDER BY ts DESC",
                (user_id, desde))]

    def textos_legitimos(self, limite: int = 5000) -> list[str]:
        """Todo lo que se ha escrito en los grupos y NO es de un baneado vigente,
        más los ejemplos legítimos. Es «cómo se habla aquí»."""
        with self._cur() as c:
            baneados = "SELECT user_id FROM banned_users WHERE revoked_at IS NULL"
            filas = c.execute(
                f"SELECT texto AS x FROM mensajes_recientes WHERE texto IS NOT NULL "
                f"  AND user_id NOT IN ({baneados}) "
                f"UNION SELECT last_msg_text FROM seen_users WHERE last_msg_text IS NOT NULL "
                f"  AND user_id NOT IN ({baneados}) "
                f"UNION SELECT first_msg_text FROM seen_users WHERE first_msg_text IS NOT NULL "
                f"  AND user_id NOT IN ({baneados}) "
                f"UNION SELECT text_norm FROM learning_samples WHERE label='ham' "
                f"LIMIT ?", (limite,)).fetchall()
        return [f["x"] for f in filas if f["x"]]

    def el_bot_actuo_sobre(self, user_id: int, desde: float) -> bool:
        """¿El propio bot castigó o llevó a revisión a esa persona en esa ventana?"""
        with self._cur() as c:
            return c.execute(
                "SELECT 1 FROM moderation_log WHERE user_id=? AND ts>=? "
                "AND action IN ('ban','kick','mute','pending_review') "
                "AND rule NOT LIKE 'manual_%' LIMIT 1", (user_id, desde),
            ).fetchone() is not None

    # ------------- chat_settings -------------

    def get_chat_settings(self, chat_id: int) -> sqlite3.Row | None:
        with self._cur() as c:
            return c.execute("SELECT * FROM chat_settings WHERE chat_id=?", (chat_id,)).fetchone()

    def ensure_chat_settings(self, chat_id: int) -> None:
        # Modo LIMPIO por defecto para todo chat nuevo (independiente de la antigüedad
        # de la DB): verificación/bienvenida OFF, revisión de sospechosos por privado
        # ON. Se fija explícitamente aquí (no solo por el DEFAULT del schema) para que
        # también aplique en DBs antiguas donde las columnas ya existían con otro default.
        with self._cur() as c:
            c.execute(
                "INSERT OR IGNORE INTO chat_settings "
                "(chat_id, updated_at, verification_enabled, verification_review_suspicious, welcome_enabled) "
                "VALUES (?, ?, 0, 0, 0)",
                (chat_id, time.time()),
            )

    def update_chat_setting(self, chat_id: int, field: str, value) -> None:
        ALLOWED = {
            "welcome_text", "welcome_enabled", "welcome_button_text", "welcome_button_url",
            "welcome_delete_after_s",
            "rules_text", "warns_limit", "warns_action", "warn_quien", "warn_ban_federado", "ocr_enabled",
            "verification_enabled", "verification_suspicious_kick_h",
            "verification_suspicious_kick_minutes",
            "verification_reminder_hours", "verification_kick_after_reminder_hours",
            "verification_reminders_enabled", "verification_kick_normal",
            "verification_review_suspicious", "cleanservice",
            "topweekly_enabled", "quips_enabled", "soft_ban", "money_guard", "allowed_scripts", "verified_ttl_s",
            "review_level", "robada_mencion", "robada_admins", "robada_privado",
        }
        if field not in ALLOWED:
            raise ValueError(f"campo no permitido: {field}")
        self.ensure_chat_settings(chat_id)
        with self._cur() as c:
            c.execute(
                f"UPDATE chat_settings SET {field}=?, updated_at=? WHERE chat_id=?",
                (value, time.time(), chat_id),
            )

    # ------------- pending_verifications -------------

    def add_pending_verification(
        self, chat_id: int, user_id: int, welcome_msg_id: int | None,
        is_suspicious: bool,
    ) -> None:
        with self._cur() as c:
            c.execute(
                """
                INSERT INTO pending_verifications (chat_id, user_id, welcome_msg_id, joined_at, is_suspicious)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                  welcome_msg_id=excluded.welcome_msg_id,
                  joined_at=excluded.joined_at,
                  is_suspicious=excluded.is_suspicious,
                  verified_at=NULL
                """,
                (chat_id, user_id, welcome_msg_id, time.time(), int(is_suspicious)),
            )

    def mark_verified(self, chat_id: int, user_id: int) -> sqlite3.Row | None:
        with self._cur() as c:
            row = c.execute(
                "SELECT * FROM pending_verifications WHERE chat_id=? AND user_id=? AND verified_at IS NULL",
                (chat_id, user_id),
            ).fetchone()
            if not row:
                return None
            c.execute(
                "UPDATE pending_verifications SET verified_at=? WHERE chat_id=? AND user_id=?",
                (time.time(), chat_id, user_id),
            )
            return row

    def get_pending(self, chat_id: int, user_id: int) -> sqlite3.Row | None:
        with self._cur() as c:
            return c.execute(
                "SELECT * FROM pending_verifications WHERE chat_id=? AND user_id=? AND verified_at IS NULL",
                (chat_id, user_id),
            ).fetchone()

    def expired_suspicious_pending_minutes(self, minutes: int) -> list[sqlite3.Row]:
        """Suspicious users que llevan >minutes sin verificar (granularidad fina)."""
        with self._cur() as c:
            return c.execute(
                "SELECT * FROM pending_verifications "
                "WHERE verified_at IS NULL AND is_suspicious=1 AND joined_at <= ?",
                (time.time() - minutes * 60,),
            ).fetchall()

    def pending_needing_reminder(self, hours: int) -> list[sqlite3.Row]:
        """Pending users (cualquiera) que llevan >hours sin verificar y sin reminder enviado."""
        with self._cur() as c:
            return c.execute(
                "SELECT * FROM pending_verifications "
                "WHERE verified_at IS NULL AND reminder_sent_at IS NULL AND joined_at <= ?",
                (time.time() - hours * 3600,),
            ).fetchall()

    def pending_kick_after_reminder(self, hours: int) -> list[sqlite3.Row]:
        """Pending normales (no suspicious) que recibieron reminder hace >hours y siguen sin verificar."""
        with self._cur() as c:
            return c.execute(
                "SELECT * FROM pending_verifications "
                "WHERE verified_at IS NULL AND is_suspicious=0 "
                "  AND reminder_sent_at IS NOT NULL AND reminder_sent_at <= ?",
                (time.time() - hours * 3600,),
            ).fetchall()

    def pending_normal_past_hours(self, hours: int) -> list[sqlite3.Row]:
        """Pending normales (no suspicious) sin verificar desde hace >hours (para kick
        SIN recordatorio, cuando los recordatorios están desactivados)."""
        with self._cur() as c:
            return c.execute(
                "SELECT * FROM pending_verifications "
                "WHERE verified_at IS NULL AND is_suspicious=0 AND joined_at <= ?",
                (time.time() - hours * 3600,),
            ).fetchall()

    def mark_reminder_sent(self, chat_id: int, user_id: int, new_welcome_msg_id: int | None) -> None:
        with self._cur() as c:
            c.execute(
                "UPDATE pending_verifications SET reminder_sent_at=?, welcome_msg_id=? "
                "WHERE chat_id=? AND user_id=?",
                (time.time(), new_welcome_msg_id, chat_id, user_id),
            )

    def delete_pending(self, chat_id: int, user_id: int) -> None:
        with self._cur() as c:
            c.execute(
                "DELETE FROM pending_verifications WHERE chat_id=? AND user_id=?",
                (chat_id, user_id),
            )

    def delete_pending_de_mensaje(self, chat_id: int, user_id: int, welcome_msg_id: int) -> None:
        """Como `delete_pending`, pero solo si la fila es la de ese mensaje."""
        with self._cur() as c:
            c.execute(
                "DELETE FROM pending_verifications WHERE chat_id=? AND user_id=? AND welcome_msg_id=?",
                (chat_id, user_id, welcome_msg_id),
            )

    def bienvenidas_seguidas(self, chat_id: int) -> list[sqlite3.Row]:
        """Bienvenidas a la vista que tienen otra más nueva justo detrás, sin que
        nadie haya escrito entre las dos."""
        with self._cur() as c:
            filas = c.execute(
                "SELECT user_id, welcome_msg_id, verified_at FROM pending_verifications "
                "WHERE chat_id=? AND welcome_msg_id IS NOT NULL AND verified_at IS NOT NULL "
                "ORDER BY welcome_msg_id", (chat_id,)).fetchall()
            return [
                vieja for vieja, nueva in zip(filas, filas[1:])
                if c.execute(
                    "SELECT 1 FROM mensajes_recientes WHERE chat_id=? AND msg_id>? AND msg_id<? LIMIT 1",
                    (chat_id, vieja["welcome_msg_id"], nueva["welcome_msg_id"])).fetchone() is None
            ]

    def pending_welcomes_past_ttl(
        self, prompt_ttl_seconds: int, verified_ttl_seconds: int,
    ) -> list[sqlite3.Row]:
        """Pendings con welcome_msg_id cuyo welcome ya superó su TTL.

        Distingue dos vidas útiles (si no, el barrido borraba el welcome de un
        usuario YA verificado a joined_at+prompt_ttl, anulando el TTL largo del
        mensaje "verificación correcta"):
          - SIN verificar (prompt SOY HUMANO): joined_at + prompt_ttl.
          - Verificado (welcome editado / amistoso): verified_at + verified_ttl.

        Robusto ante reinicios: el auto-delete por jq.run_once vive en memoria y
        se pierde al reiniciar; este barrido desde DB lo recupera.
        """
        now = time.time()
        with self._cur() as c:
            return c.execute(
                # verified_at se devuelve para que quien barre pueda distinguir el
                # prompt del mensaje ya verificado (que puede tener TTL «nunca»).
                "SELECT chat_id, user_id, welcome_msg_id, verified_at FROM pending_verifications "
                "WHERE welcome_msg_id IS NOT NULL AND ("
                "  (verified_at IS NULL AND joined_at <= ?) "
                "  OR (verified_at IS NOT NULL AND verified_at <= ?)"
                ")",
                (now - prompt_ttl_seconds, now - verified_ttl_seconds),
            ).fetchall()

    def clear_welcome_msg_id(self, chat_id: int, user_id: int) -> None:
        """Marca el welcome como ya borrado (no reintentar en el próximo barrido)."""
        with self._cur() as c:
            c.execute(
                "UPDATE pending_verifications SET welcome_msg_id=NULL "
                "WHERE chat_id=? AND user_id=?",
                (chat_id, user_id),
            )

    # ------------- user_warns -------------

    def add_warn(self, user_id: int, chat_id: int, by_admin: int, reason: str | None) -> int:
        with self._cur() as c:
            c.execute(
                "INSERT INTO user_warns (user_id, chat_id, by_admin, reason, ts) VALUES (?, ?, ?, ?, ?)",
                (user_id, chat_id, by_admin, reason, time.time()),
            )
        return self.count_warns(user_id, chat_id)

    def count_warns(self, user_id: int, chat_id: int) -> int:
        with self._cur() as c:
            return c.execute(
                "SELECT COUNT(*) AS n FROM user_warns WHERE user_id=? AND chat_id=?",
                (user_id, chat_id),
            ).fetchone()["n"]

    def list_warns(self, user_id: int, chat_id: int) -> list[sqlite3.Row]:
        with self._cur() as c:
            return c.execute(
                "SELECT * FROM user_warns WHERE user_id=? AND chat_id=? ORDER BY ts ASC",
                (user_id, chat_id),
            ).fetchall()

    # ------------- gentle_warnings -------------

    def add_gentle_warning(self, chat_id: int, user_msg_id: int, bot_msg_id: int, user_id: int,
                           errata: list | None = None) -> None:
        with self._cur() as c:
            c.execute(
                "INSERT OR REPLACE INTO gentle_warnings (chat_id, user_msg_id, bot_msg_id, user_id, ts, errata) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (chat_id, user_msg_id, bot_msg_id, user_id, time.time(),
                 json.dumps(errata, ensure_ascii=False) if errata else None),
            )

    def olvidar_gentle_warning(self, chat_id: int, user_msg_id: int, bot_msg_id: int) -> None:
        """Borra la fila solo si sigue siendo la de ESE aviso del bot."""
        with self._cur() as c:
            c.execute("DELETE FROM gentle_warnings WHERE chat_id=? AND user_msg_id=? AND bot_msg_id=?",
                      (chat_id, user_msg_id, bot_msg_id))

    # ------------- borrados_pendientes -------------

    def apuntar_borrado(self, chat_id: int, message_id: int, vence: float) -> None:
        with self._cur() as c:
            c.execute("INSERT OR REPLACE INTO borrados_pendientes (chat_id, message_id, vence) "
                      "VALUES (?, ?, ?)", (chat_id, message_id, vence))

    def olvidar_borrado(self, chat_id: int, message_id: int) -> None:
        with self._cur() as c:
            c.execute("DELETE FROM borrados_pendientes WHERE chat_id=? AND message_id=?",
                      (chat_id, message_id))

    def borrados_vencidos(self, antes_de: float, limite: int = 50) -> list[sqlite3.Row]:
        with self._cur() as c:
            return c.execute(
                "SELECT chat_id, message_id, vence FROM borrados_pendientes "
                "WHERE vence <= ? ORDER BY vence LIMIT ?", (antes_de, limite)).fetchall()

    # ------------- revisiones_pendientes -------------

    def apuntar_revision(self, admin_chat_id: int, aviso_msg_id: int, user_id: int, texto: str) -> None:
        with self._cur() as c:
            c.execute("INSERT OR REPLACE INTO revisiones_pendientes "
                      "(admin_chat_id, aviso_msg_id, user_id, texto, ts) VALUES (?, ?, ?, ?, ?)",
                      (admin_chat_id, aviso_msg_id, user_id, texto, time.time()))

    def olvidar_revision(self, admin_chat_id: int, aviso_msg_id: int) -> None:
        with self._cur() as c:
            c.execute("DELETE FROM revisiones_pendientes WHERE admin_chat_id=? AND aviso_msg_id=?",
                      (admin_chat_id, aviso_msg_id))

    def pop_revisiones(self, user_id: int) -> list[sqlite3.Row]:
        """Los avisos de revisión abiertos de esa persona; se olvidan al devolverlos."""
        with self._cur() as c:
            filas = c.execute("SELECT admin_chat_id, aviso_msg_id, texto FROM revisiones_pendientes "
                              "WHERE user_id=? ORDER BY ts", (user_id,)).fetchall()
            if filas:
                c.execute("DELETE FROM revisiones_pendientes WHERE user_id=?", (user_id,))
        return filas

    # ------------- avisos_admin -------------

    def guardar_aviso_admin(self, chat_id: int, user_msg_id: int, admin_chat_id: int,
                            aviso_msg_id: int, publico_msg_id: int | None, texto: str | None) -> None:
        with self._cur() as c:
            c.execute(
                "INSERT OR REPLACE INTO avisos_admin (chat_id, user_msg_id, admin_chat_id, "
                "aviso_msg_id, publico_msg_id, texto, ts) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (chat_id, user_msg_id, admin_chat_id, aviso_msg_id, publico_msg_id, texto, time.time()),
            )

    def hay_aviso_admin(self, chat_id: int, user_msg_id: int) -> bool:
        with self._cur() as c:
            return c.execute("SELECT 1 FROM avisos_admin WHERE chat_id=? AND user_msg_id=?",
                             (chat_id, user_msg_id)).fetchone() is not None

    def pop_aviso_admin(self, chat_id: int, user_msg_id: int) -> sqlite3.Row | None:
        """Saca el aviso pendiente de ese mensaje (o None si no hay o ya se resolvió)."""
        with self._cur() as c:
            row = c.execute("SELECT * FROM avisos_admin WHERE chat_id=? AND user_msg_id=?",
                            (chat_id, user_msg_id)).fetchone()
            if row:
                c.execute("DELETE FROM avisos_admin WHERE chat_id=? AND user_msg_id=?",
                          (chat_id, user_msg_id))
        return row

    # ------------- avisos repartidos al equipo (L76) -------------

    def apuntar_copias(self, principal_chat: int, principal_msg: int,
                       copias: list[tuple[int, int]]) -> None:
        """Apunta el aviso principal y sus copias como un solo aviso."""
        ahora = time.time()
        filas = [(principal_chat, principal_msg, principal_chat, principal_msg, ahora)]
        filas += [(principal_chat, principal_msg, c, m, ahora) for c, m in copias]
        with self._cur() as c:
            c.executemany("INSERT OR REPLACE INTO avisos_copias (principal_chat, principal_msg, "
                          "chat_id, message_id, ts) VALUES (?, ?, ?, ?, ?)", filas)

    def principal_de_aviso(self, chat_id: int, message_id: int) -> tuple[int, int] | None:
        with self._cur() as c:
            row = c.execute("SELECT principal_chat, principal_msg FROM avisos_copias "
                            "WHERE chat_id=? AND message_id=?", (chat_id, message_id)).fetchone()
        return (row[0], row[1]) if row else None

    def copias_de_aviso(self, principal_chat: int, principal_msg: int) -> list[tuple[int, int]]:
        """Todos los mensajes del aviso, el principal incluido ([] si no tuvo copias)."""
        with self._cur() as c:
            filas = c.execute("SELECT chat_id, message_id FROM avisos_copias "
                              "WHERE principal_chat=? AND principal_msg=? ORDER BY ts, chat_id",
                              (principal_chat, principal_msg)).fetchall()
        return [(r[0], r[1]) for r in filas]

    def reclamar_aviso(self, chat_id: int, message_id: int, por: int, nombre: str,
                       ts: float) -> sqlite3.Row | None:
        """Apunta quién decide. None si es el primero; si no, la fila de quien ya decidió."""
        with self._cur() as c:
            n = c.execute("INSERT OR IGNORE INTO avisos_decididos (chat_id, message_id, por, "
                          "nombre, ts) VALUES (?, ?, ?, ?, ?)",
                          (chat_id, message_id, por, nombre, ts)).rowcount
            if n:
                return None
            return c.execute("SELECT * FROM avisos_decididos WHERE chat_id=? AND message_id=?",
                             (chat_id, message_id)).fetchone()

    def firmar_aviso(self, chat_id: int, message_id: int, texto: str) -> None:
        with self._cur() as c:
            c.execute("UPDATE avisos_decididos SET texto=? WHERE chat_id=? AND message_id=?",
                      (texto, chat_id, message_id))

    def decision_a_medias(self, chat_id: int, message_id: int) -> bool:
        """¿Alguien ha pulsado un botón de ese aviso y aún no está firmado?"""
        with self._cur() as c:
            return c.execute("SELECT 1 FROM avisos_decididos WHERE chat_id=? AND message_id=? "
                             "AND texto IS NULL", (chat_id, message_id)).fetchone() is not None

    # ------------- avisos que enlazan a un mensaje (L86) -------------

    def apuntar_enlace(self, aviso_chat: int, aviso_msg: int, chat_id: int, user_msg_id: int,
                       url: str, texto: str, botones: str | None) -> None:
        with self._cur() as c:
            c.execute("INSERT OR REPLACE INTO avisos_enlace (aviso_chat, aviso_msg, chat_id, "
                      "user_msg_id, url, texto, botones, ts) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                      (aviso_chat, aviso_msg, chat_id, user_msg_id, url, texto, botones, time.time()))

    def enlace_de_aviso(self, aviso_chat: int, aviso_msg: int) -> sqlite3.Row | None:
        with self._cur() as c:
            return c.execute("SELECT * FROM avisos_enlace WHERE aviso_chat=? AND aviso_msg=?",
                             (aviso_chat, aviso_msg)).fetchone()

    def enlaces_a_mensajes(self, chat_id: int, message_ids: list[int]) -> list[sqlite3.Row]:
        """Avisos que enlazan a alguno de esos mensajes y aún no dicen que se borró."""
        filas: list[sqlite3.Row] = []
        with self._cur() as c:
            for i in range(0, len(message_ids), 500):
                tanda = message_ids[i:i + 500]
                filas += c.execute(
                    "SELECT * FROM avisos_enlace WHERE chat_id=? AND borrado=0 AND user_msg_id IN "
                    f"({','.join('?' * len(tanda))})", (chat_id, *tanda)).fetchall()
        return filas

    def marcar_enlace_borrado(self, aviso_chat: int, aviso_msg: int) -> None:
        with self._cur() as c:
            c.execute("UPDATE avisos_enlace SET borrado=1 WHERE aviso_chat=? AND aviso_msg=?",
                      (aviso_chat, aviso_msg))

    def cambiar_enlace(self, aviso_chat: int, aviso_msg: int, texto: str | None,
                       botones: str | None) -> None:
        """El aviso se ha editado: `texto` None deja el que había; `botones` None, sin botones."""
        with self._cur() as c:
            c.execute("UPDATE avisos_enlace SET texto=COALESCE(?, texto), botones=? "
                      "WHERE aviso_chat=? AND aviso_msg=?", (texto, botones, aviso_chat, aviso_msg))

    def errata_pendiente(self, chat_id: int, user_msg_id: int) -> tuple[int, list] | None:
        """(bot_msg_id, [[escrito, sugerido], …]) si ese mensaje tiene una sugerencia viva."""
        with self._cur() as c:
            row = c.execute(
                "SELECT bot_msg_id, errata FROM gentle_warnings "
                "WHERE chat_id=? AND user_msg_id=? AND errata IS NOT NULL",
                (chat_id, user_msg_id),
            ).fetchone()
        if not row:
            return None
        try:
            return int(row["bot_msg_id"]), json.loads(row["errata"])
        except ValueError:
            return int(row["bot_msg_id"]), []

    def erratas_vencidas(self, antes_de: float) -> list[sqlite3.Row]:
        """Sugerencias de errata publicadas antes de `antes_de` (epoch)."""
        with self._cur() as c:
            return c.execute(
                "SELECT chat_id, user_msg_id, bot_msg_id FROM gentle_warnings "
                "WHERE errata IS NOT NULL AND ts < ?", (antes_de,),
            ).fetchall()

    def usernames_del_chat(self, chat_id: int) -> list[str]:
        """@usuario de quien el bot ha visto en ese chat, sin los baneados."""
        with self._cur() as c:
            rows = c.execute(
                "SELECT username FROM seen_users s WHERE chat_id=? AND username IS NOT NULL "
                "AND NOT EXISTS (SELECT 1 FROM banned_users b "
                "WHERE b.user_id=s.user_id AND b.revoked_at IS NULL)",
                (chat_id,),
            ).fetchall()
        return [r["username"] for r in rows]

    def pop_gentle_warning_by_user_msg(self, chat_id: int, user_msg_id: int) -> int | None:
        """Si existe, devuelve bot_msg_id y borra la fila. Para borrado en cascada."""
        with self._cur() as c:
            row = c.execute(
                "SELECT bot_msg_id FROM gentle_warnings WHERE chat_id=? AND user_msg_id=?",
                (chat_id, user_msg_id),
            ).fetchone()
            if not row:
                return None
            c.execute(
                "DELETE FROM gentle_warnings WHERE chat_id=? AND user_msg_id=?",
                (chat_id, user_msg_id),
            )
            return int(row["bot_msg_id"])

    # ------------- friendly_greeters -------------

    def upsert_friendly_greeter(
        self, user_id: int, username: str | None, reactions: list[str], added_by: int,
    ) -> None:
        with self._cur() as c:
            c.execute(
                """
                INSERT INTO friendly_greeters (user_id, username, reactions_json, added_by, ts)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                  username=excluded.username,
                  reactions_json=excluded.reactions_json,
                  added_by=excluded.added_by,
                  ts=excluded.ts
                """,
                (user_id, username, json.dumps(reactions, ensure_ascii=False), added_by, time.time()),
            )

    def remove_friendly_greeter(self, user_id: int) -> bool:
        with self._cur() as c:
            cur = c.execute("DELETE FROM friendly_greeters WHERE user_id=?", (user_id,))
            return cur.rowcount > 0

    def get_friendly_greeter(self, user_id: int) -> list[str] | None:
        """Devuelve la lista de reactions configurada para este user, o None si no es greeter."""
        with self._cur() as c:
            row = c.execute(
                "SELECT reactions_json FROM friendly_greeters WHERE user_id=?",
                (user_id,),
            ).fetchone()
        if not row:
            return None
        try:
            return json.loads(row["reactions_json"])
        except Exception:
            return []

    def list_friendly_greeters(self) -> list[sqlite3.Row]:
        with self._cur() as c:
            return c.execute(
                "SELECT user_id, username, reactions_json, ts FROM friendly_greeters ORDER BY ts DESC"
            ).fetchall()

    def pop_avisos_de_usuario(self, chat_id: int, user_id: int) -> list[int]:
        """Saca y devuelve los ids de TODOS los avisos del bot ligados a esa persona
        en ese chat (avisos suaves y «un admin lo revisará»)."""
        with self._cur() as c:
            filas = c.execute(
                "SELECT bot_msg_id FROM gentle_warnings WHERE chat_id=? AND user_id=?",
                (chat_id, user_id),
            ).fetchall()
            c.execute("DELETE FROM gentle_warnings WHERE chat_id=? AND user_id=?",
                      (chat_id, user_id))
        return [int(f["bot_msg_id"]) for f in filas]

    def delete_gentle_warning(self, chat_id: int, user_msg_id: int) -> None:
        with self._cur() as c:
            c.execute(
                "DELETE FROM gentle_warnings WHERE chat_id=? AND user_msg_id=?",
                (chat_id, user_msg_id),
            )

    # ------------- admin_reports -------------

    def add_admin_report(
        self,
        chat_id: int,
        reporter_msg_id: int,
        reporter_user_id: int,
        reporter_username: str | None,
        reported_msg_id: int | None,
        reported_user_id: int | None,
        bot_confirm_msg_id: int | None,
        thread_id: int | None = None,
    ) -> None:
        with self._cur() as c:
            c.execute(
                """
                INSERT OR REPLACE INTO admin_reports
                  (chat_id, reporter_msg_id, reporter_user_id, reporter_username,
                   reported_msg_id, reported_user_id, bot_confirm_msg_id, ts, thread_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (chat_id, reporter_msg_id, reporter_user_id, reporter_username,
                 reported_msg_id, reported_user_id, bot_confirm_msg_id, time.time(), thread_id),
            )

    def admin_report_existe(self, chat_id: int, reporter_msg_id: int) -> bool:
        """¿Ya se registró este @admin? (una edición no es un aviso nuevo)."""
        with self._cur() as c:
            return c.execute(
                "SELECT 1 FROM admin_reports WHERE chat_id=? AND reporter_msg_id=?",
                (chat_id, reporter_msg_id),
            ).fetchone() is not None

    def find_admin_report_by_reported(self, chat_id: int, reported_msg_id: int) -> sqlite3.Row | None:
        with self._cur() as c:
            return c.execute(
                "SELECT * FROM admin_reports WHERE chat_id=? AND reported_msg_id=? AND resolved_at IS NULL "
                "ORDER BY ts DESC LIMIT 1",
                (chat_id, reported_msg_id),
            ).fetchone()

    def resolve_admin_report(self, chat_id: int, reporter_msg_id: int) -> None:
        with self._cur() as c:
            c.execute(
                "UPDATE admin_reports SET resolved_at=? WHERE chat_id=? AND reporter_msg_id=?",
                (time.time(), chat_id, reporter_msg_id),
            )

    def mark_admin_report_action(self, chat_id: int, reported_msg_id: int, action: str) -> None:
        """Marca el action_taken del admin_report cuyo reported_msg_id coincide.

        Usado por cmd_warn / cmd_ban etc. para que el cascade thanks elija
        el template adecuado (warn → "avisado"; ban → "expulsado").
        """
        with self._cur() as c:
            c.execute(
                "UPDATE admin_reports SET action_taken=? "
                "WHERE chat_id=? AND reported_msg_id=? AND resolved_at IS NULL",
                (action, chat_id, reported_msg_id),
            )

    def user_trust_metrics(self, chat_id: int, user_id: int) -> tuple[int, float | None]:
        """Devuelve (msg_count, days_in_chat). Si nunca visto, (0, None)."""
        with self._cur() as c:
            row = c.execute(
                "SELECT msg_count, first_seen_ts FROM seen_users WHERE chat_id=? AND user_id=?",
                (chat_id, user_id),
            ).fetchone()
        if not row:
            return 0, None
        days = (time.time() - row["first_seen_ts"]) / 86400 if row["first_seen_ts"] else None
        return int(row["msg_count"] or 0), days

    def user_trust_score(self, chat_id: int, user_id: int) -> int:
        """Score de confianza 0-100 del user en ese chat.

        Componentes:
          - Whitelisted explícito → 100
          - Por mensajes vistos: min(msg_count * 1.0, 40)
          - Por días en grupo: min(days * 1.5, 30)
          - Bot vio el join (join_ts NOT NULL) → +10 (sabemos trayectoria limpia)
          - Por antigüedad de first_seen (>=30 días) → +20
          - Penalty por warns activos: -10 por warn (cap -40)

        Total típico: 0 (nuevo) a 80 (veterano). 100 solo con whitelist.

        Reglas downstream:
          - score >= 70 → muy confiable, solo actuar con reglas de severidad máxima
          - score >= 40 → confiable, degradar acción (ban→mute, kick→noop)
          - score < 40  → trato normal
        """
        with self._cur() as c:
            row = c.execute(
                "SELECT msg_count, first_seen_ts, join_ts, whitelisted "
                "FROM seen_users WHERE chat_id=? AND user_id=?",
                (chat_id, user_id),
            ).fetchone()
        if not row:
            return 0
        if row["whitelisted"]:
            return 100
        score = 0.0
        msgs = int(row["msg_count"] or 0)
        score += min(msgs * 1.0, 40)
        # La ANTIGÜEDAD solo cuenta si ha participado. Estar dentro sin hablar no
        # demuestra nada: es justo lo que hace una cuenta durmiente que espera su
        # momento. Caso real (26-sep-2026, Windows 11): «Miguel Angel» entró el
        # 24-jun, no escribió NADA en 3 meses y su primer mensaje fue un reenvío de
        # un bot con publicidad porno y un botón a yournsfwplace.top. Con 0 mensajes
        # tenía trust 61 (todo por días), así que el kick se convirtió en «¿qué
        # hago?» tres veces seguidas y el cuarto mensaje pasó sin preguntar.
        # Medido sobre las 15 decisiones que el trust ha ablandado: todas las de
        # gente con ≤3 mensajes acabaron en ban; las de quien participa, ninguna.
        # `msg_count` incluye el mensaje que se está juzgando, de ahí el +1.
        if msgs >= MIN_MSGS_PARA_ANTIGUEDAD and row["first_seen_ts"]:
            days = (time.time() - row["first_seen_ts"]) / 86400
            score += min(days * 1.5, 30)
            if days >= 30:
                score += 20
        if row["join_ts"]:
            score += 10
        # Warns activos restan
        with self._cur() as c:
            n_warns = c.execute(
                "SELECT COUNT(*) AS n FROM user_warns WHERE user_id=? AND chat_id=?",
                (user_id, chat_id),
            ).fetchone()["n"]
        score -= min(int(n_warns) * 10, 40)
        return max(0, min(100, int(round(score))))

    # ------------- flood_state (antiflood con revisión humana) -------------

    def flood_get(self, chat_id: int, user_id: int) -> sqlite3.Row | None:
        with self._cur() as c:
            return c.execute(
                "SELECT * FROM flood_state WHERE chat_id=? AND user_id=?",
                (chat_id, user_id),
            ).fetchone()

    def flood_is_human_confirmed(self, chat_id: int, user_id: int) -> bool:
        row = self.flood_get(chat_id, user_id)
        return bool(row and row["human_confirmed"])

    def flood_record_mute(self, chat_id: int, user_id: int, ts: float) -> tuple[int, bool, bool]:
        """Registra un mute por flood. Devuelve (mute_count, review_ya_enviado, human_confirmed)."""
        with self._cur() as c:
            c.execute(
                "INSERT INTO flood_state (chat_id, user_id, mute_count, last_mute_ts) "
                "VALUES (?, ?, 1, ?) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET "
                "mute_count = mute_count + 1, last_mute_ts = excluded.last_mute_ts",
                (chat_id, user_id, ts),
            )
            row = c.execute(
                "SELECT mute_count, review_sent, human_confirmed FROM flood_state WHERE chat_id=? AND user_id=?",
                (chat_id, user_id),
            ).fetchone()
        return int(row["mute_count"]), bool(row["review_sent"]), bool(row["human_confirmed"])

    def flood_mark_review_sent(self, chat_id: int, user_id: int) -> None:
        with self._cur() as c:
            c.execute(
                "UPDATE flood_state SET review_sent=1 WHERE chat_id=? AND user_id=?",
                (chat_id, user_id),
            )

    def flood_confirm_human(self, chat_id: int, user_id: int) -> None:
        """El admin marcó 'no es bot': más margen de flood en adelante."""
        with self._cur() as c:
            c.execute(
                "INSERT INTO flood_state (chat_id, user_id, human_confirmed, review_sent) "
                "VALUES (?, ?, 1, 1) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET human_confirmed=1, review_sent=1",
                (chat_id, user_id),
            )

    def remove_last_warn(self, user_id: int, chat_id: int) -> bool:
        with self._cur() as c:
            row = c.execute(
                "SELECT id FROM user_warns WHERE user_id=? AND chat_id=? ORDER BY ts DESC LIMIT 1",
                (user_id, chat_id),
            ).fetchone()
            if not row:
                return False
            c.execute("DELETE FROM user_warns WHERE id=?", (row["id"],))
            return True

    def reset_warns(self, user_id: int, chat_id: int) -> int:
        with self._cur() as c:
            cur = c.execute(
                "DELETE FROM user_warns WHERE user_id=? AND chat_id=?",
                (user_id, chat_id),
            )
            return cur.rowcount

    # ------------- welcome_buttons (múltiples botones por chat) -------------

    def list_welcome_buttons(self, chat_id: int) -> list[sqlite3.Row]:
        with self._cur() as c:
            return c.execute(
                "SELECT * FROM welcome_buttons WHERE chat_id=? ORDER BY position ASC, id ASC",
                (chat_id,),
            ).fetchall()

    def add_welcome_button(self, chat_id: int, text: str, url: str, same_row: bool = False) -> int:
        with self._cur() as c:
            row = c.execute(
                "SELECT COALESCE(MAX(position),-1)+1 AS p FROM welcome_buttons WHERE chat_id=?",
                (chat_id,),
            ).fetchone()
            pos = row["p"]
            c.execute(
                "INSERT INTO welcome_buttons (chat_id, position, text, url, same_row) VALUES (?, ?, ?, ?, ?)",
                (chat_id, pos, text, url, int(same_row)),
            )
            return c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

    def get_welcome_button(self, button_id: int) -> sqlite3.Row | None:
        with self._cur() as c:
            return c.execute(
                "SELECT * FROM welcome_buttons WHERE id=?", (button_id,),
            ).fetchone()

    def delete_welcome_buttons_like(self, chat_id: int, text: str, url: str) -> int:
        """Borra en `chat_id` los botones con ese mismo texto+URL. Devuelve cuántos."""
        with self._cur() as c:
            cur = c.execute(
                "DELETE FROM welcome_buttons WHERE chat_id=? AND text=? AND url=?",
                (chat_id, text, url),
            )
            return cur.rowcount

    def delete_welcome_button(self, button_id: int) -> bool:
        with self._cur() as c:
            cur = c.execute("DELETE FROM welcome_buttons WHERE id=?", (button_id,))
            return cur.rowcount > 0

    def clear_welcome_buttons(self, chat_id: int) -> int:
        with self._cur() as c:
            cur = c.execute("DELETE FROM welcome_buttons WHERE chat_id=?", (chat_id,))
            return cur.rowcount

    def migrate_legacy_welcome_button(self, chat_id: int) -> None:
        """Si chat_settings tiene welcome_button_text+url y welcome_buttons está vacío, migra."""
        s = self.get_chat_settings(chat_id)
        if not s or not s["welcome_button_text"] or not s["welcome_button_url"]:
            return
        existing = self.list_welcome_buttons(chat_id)
        if existing:
            return
        self.add_welcome_button(chat_id, s["welcome_button_text"], s["welcome_button_url"], same_row=False)
