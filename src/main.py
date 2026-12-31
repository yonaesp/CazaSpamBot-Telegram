"""Bot Antispam Telegram (CazaSpamBot) — entry point."""
from __future__ import annotations

import faulthandler
import logging
import os
import signal
from pathlib import Path

import aiohttp
from telegram import Update
from telegram.ext import (
    AIORateLimiter,
    Application,
    CallbackQueryHandler,
    ChatMemberHandler,
    CommandHandler,
    MessageHandler,
    MessageReactionHandler,
    TypeHandler,
    filters,
)

from . import actualizaciones, admin, barrido_bios, borrado_diferido, cas_vigia, chat_picker, cuenta_robada, cuenta_secundaria, chat_settings_cmd, config_panel, errata_mencion, group_clean, lang_cmd, maintenance, mensaje_rico, notify_prefs, quienfue_cmd, recien_llegados, scan_cmd, scanuser_cmd, telethon_bridge, topweekly, verification, vigia_cuelgue, warns_mod
from .config import load_config
from .db import DB
from .handlers import (
    on_readmision_callback,
    on_equipo_extender_callback,
    on_no_era_spam_callback,
    on_manual_ban_callback,
    on_trust_notice_callback,
    on_chat_member,
    on_edited_message,
    on_message,
    on_message_reaction,
    on_my_chat_member,
    on_service_message,
)
from .i18n import t
from .notifier import Notifier
from .reporter import SpamReporter
from .version import __version__


def _warn_telethon_requirements(cfg, telethon_ready: bool) -> None:
    """Avisa si hay opciones ACTIVADAS que requieren la cuenta Telethon (opcional)
    pero Telethon no está disponible. Esas opciones se quedan desactivadas de facto.

    Es el momento "al querer activarlas se avisa": el usuario pone la opción en
    .env, arranca, y ve el aviso de que falta configurar Telethon.
    """
    if telethon_ready:
        return
    log = logging.getLogger("antispam")
    faltan: list[str] = []
    if cfg.report_before_ban:
        faltan.append("REPORT_BEFORE_BAN (reportes oficiales de spam)")
    if os.getenv("NOTIFY_SELF_DELETES", "false").strip().lower() in ("1", "true", "yes", "on"):
        faltan.append("NOTIFY_SELF_DELETES (saber quién borró un mensaje, vía admin_log)")
    if not faltan:
        return
    log.warning(
        "OPCIONES QUE REQUIEREN LA CUENTA TELETHON (opcional) están activadas pero "
        "Telethon no está disponible → se quedan DESACTIVADAS: %s. Para usarlas: pon "
        "TELETHON_ENABLED=true, configura TG_API_ID/TG_API_HASH y genera la sesión con "
        "scripts/telethon_login.py (crea data/telethon.session).",
        "; ".join(faltan),
    )


async def _register_bot_commands(app: Application, cfg) -> None:
    """Publica el menú de comandos y cachea los nombres de comando registrados (para
    la auto-limpieza de comandos en grupos)."""
    names: set[str] = set()
    for handlers in app.handlers.values():
        for h in handlers:
            if isinstance(h, CommandHandler):
                names |= set(h.commands)
    app.bot_data["command_names"] = names
    await group_clean.apply_command_menu(app.bot, cfg, app.bot_data["db"])


def _parada_unica():
    """Manejador de las señales de parada: la primera apaga, las demás se ignoran.

    Con el de PTB, una segunda señal a mitad del apagado lo abortaba: al reiniciar la
    máquina llegan dos SIGTERM casi a la vez (el de Podman y el de systemd) y el bot
    salía sin procesar lo que tenía en cola ni cerrar nada («coroutine 'Updater.stop'
    was never awaited», 9-nov-2026, L61).
    """
    visto = {"n": 0}

    def _parar() -> None:
        visto["n"] += 1
        if visto["n"] > 1:
            logging.getLogger("antispam").warning(
                "señal de parada repetida (%d): ya me estoy apagando, se ignora", visto["n"])
            return
        raise SystemExit

    return _parar


def _una_sola_parada() -> None:
    """Sustituye en el bucle en marcha los manejadores que puso `run_polling`."""
    import asyncio
    parar = _parada_unica()
    try:
        bucle = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGABRT):
            bucle.add_signal_handler(sig, parar)
    except (NotImplementedError, RuntimeError, ValueError) as exc:  # Windows, hilo que no es el principal
        logging.getLogger("antispam").debug("señales de parada sin cambiar: %s", exc)


async def _post_init(app: Application) -> None:
    cfg = app.bot_data["cfg"]
    _una_sola_parada()
    # Idioma global: pref guardada > env BOT_LANG / locale del sistema > 'es'.
    lang = lang_cmd.resolve_and_apply(app.bot_data["db"])
    logging.getLogger("antispam").info("Idioma del bot: %s", lang)
    app.bot_data["http"] = aiohttp.ClientSession()
    app.bot_data["notifier"] = Notifier(
        external_notify_token=cfg.external_notify_token,
        notify_chat_id=cfg.admin_notify_chat_id or cfg.external_notify_chat_id,
        enabled=cfg.external_notify_enabled,
    )
    # Master switch: si TELETHON_ENABLED=false, el reporter NO conecta el cliente
    # Telethon. Todo lo que dependa de él (bio_spam, photos_batch, señales de
    # perfil, reportes oficiales, get_participants, bridge) degrada vía los
    # guards `if client is not None`. Los detectores Bot-API siguen activos.
    reporter = SpamReporter(
        telethon_enabled=cfg.telethon_enabled,
        reporting_enabled=cfg.report_before_ban,
        rate_per_hour=cfg.reporter_rate_per_hour,
        rate_per_day=cfg.reporter_rate_per_day,
    )
    if cfg.telethon_enabled:
        await reporter.start()
    else:
        logging.getLogger("antispam").warning(
            "TELETHON_ENABLED=false → bot SOLO con Bot API. Desactivadas las funciones "
            "que requieren la cuenta Telethon (opcional): bio_spam, photos_batch, señales "
            "de perfil, reportes oficiales, aviso de quién borró un mensaje, get_participants."
        )
    app.bot_data["reporter"] = reporter

    # Avisos claros si hay opciones que REQUIEREN Telethon activadas sin que esté
    # disponible (se quedan desactivadas de facto).
    _warn_telethon_requirements(cfg, telethon_ready=reporter.is_ready())

    # Telethon bridge: listener MessageDeleted para borrar avisos en cascada.
    # get_client() devuelve el cliente aunque los reportes estén desactivados.
    client = reporter.get_client()
    if client is not None:
        try:
            # Se le pasa un contexto mínimo para que el listener de cambios de
            # nombre pueda lanzar la revisión: necesita `bot`, `bot_data` y la
            # cola de trabajos, exactamente lo mismo que usa el barrido.
            from types import SimpleNamespace
            _ctx_bridge = SimpleNamespace(
                bot=app.bot, bot_data=app.bot_data, application=app)
            telethon_bridge.attach(client, app.bot, app.bot_data["db"], context=_ctx_bridge)
            logging.getLogger("antispam").info("Telethon bridge MessageDeleted listener atachado")
        except Exception as exc:
            logging.getLogger("antispam").warning("Telethon bridge falló: %s", exc)

    me = await app.bot.get_me()
    logging.getLogger("antispam").info(
        "Bot @%s (id=%s) listo. v%s. Modo=%s. Privacy=%s. Telethon=%s. Reportes=%s",
        me.username, me.id, __version__, cfg.mode,
        "off" if me.can_read_all_group_messages else "ON (¡desactiva en BotFather!)",
        "conectado" if reporter.is_ready() else "off",
        "activos" if reporter.reporting_ready() else "off",
    )
    await _register_bot_commands(app, cfg)
    # Perfil del bot: que quien lo encuentre sepa que es de código abierto y que
    # en su grupo no va a funcionar. Ver `publico`.
    from . import publico
    await publico.poner_descripcion(app.bot)
    if app.job_queue:
        app.job_queue.run_repeating(_heartbeat_job, interval=30, first=1)
        # Si el bucle se cuelga, el proceso sale y el contenedor se relanza (L61). Se
        # arranca aquí, con el latido ya programado: sin cola de trabajos no hay latido.
        vigia_cuelgue.arrancar()
        app.job_queue.run_once(_informar_cuelgue_job, when=45)
        # Cada 5 min: borrados programados que un reinicio dejó sin su job (L61).
        app.job_queue.run_repeating(borrado_diferido.barrido_job, interval=300, first=50)
        # Cada 15 min: cleanup verificaciones (3 tiers: kick suspicious 30min +
        # reminder normal 3h + kick post-reminder +6h). 15min basta: el plazo mínimo es 30min.
        app.job_queue.run_repeating(verification.cleanup_job, interval=900, first=60)
        # Cada 15 min: repaso a quien entró hace poco y AÚN NO HA ESCRITO. Es la
        # ventana ciega entre las dos miradas del bot (entrar y escribir), y ahí le
        # da tiempo a un spammer a que lols.bot lo fiche (medido: de 1 h 35 min a
        # 27 h después de entrar) o a cambiarse el nombre una vez verificado.
        app.job_queue.run_repeating(recien_llegados.revisar_job, interval=900, first=180)
        # Cada minuto: ¿alguien que entró en las últimas 24 h y no ha escrito se ha
        # puesto foto, @ o bio? Es Bot API (`getChat`), no gasta la cuenta
        # secundaria; el cambio solo dispara la revisión de siempre (L63).
        app.job_queue.run_repeating(recien_llegados.vigilar_armado_job,
                                    interval=recien_llegados.ARMADO_CADA_S, first=90)
        # Cada 5 min: sugerencias «¿quizás te referías a @x?» vencidas que un
        # reinicio dejó sin su borrado programado.
        app.job_queue.run_repeating(errata_mencion.barrido_job, interval=300, first=120)
        # Versiones (L51): al minuto, cómo fue la actualización que acaba de hacer
        # update.sh; a los 10 min y cada día, si hay una versión nueva que avisar.
        app.job_queue.run_once(actualizaciones.informar_job, when=60)
        app.job_queue.run_repeating(actualizaciones.comprobar_job, interval=86400, first=600,
                                    name="actualizaciones")
        # CAS (L65): a los 90 s y cada 6 h, que la lista contesta de verdad. Su API pide
        # clave desde nov-2026 y un rechazo se tomaba por «limpio» sin avisar a nadie.
        app.job_queue.run_repeating(cas_vigia.comprobar_job, interval=cas_vigia.CADA_S, first=90,
                                    name="cas_vigia")
        # Cada 24h: cleanup nightly de tablas viejas (reaction_events, gentle_warnings,
        # pending_verifications, cas_cache, suppressions)
        app.job_queue.run_repeating(maintenance.cleanup_nightly_job, interval=86400, first=3600)
        # Cada 24 h (y a los 5 min): nadie mete a la cuenta secundaria en grupos ajenos (L59).
        if reporter.get_client() is not None:
            app.job_queue.run_repeating(cuenta_secundaria.vigilar_job, interval=86400, first=300,
                                        name="cuenta_secundaria")
            # Cada 5 min: si Telethon se rindió reconectando, se vuelve a conectar (L61).
            app.job_queue.run_repeating(_telethon_vivo_job, interval=300, first=240,
                                        name="telethon_vivo")
        # Top semanal: domingo 20:00 Europe/Madrid (weekday 6)
        from datetime import time as _dt_time
        app.job_queue.run_daily(
            topweekly.weekly_top_job,
            time=_dt_time(hour=20, minute=0, tzinfo=topweekly.TZ_MADRID),
            days=(6,),  # 6 = domingo en PTB JobQueue
            name="topweekly",
        )
        # Barrido de bios: sábado 11:00 Madrid (weekday 5), de día porque lo que caza
        # pide decisión y suena. Lee a quien el bot no tiene visto (L49).
        app.job_queue.run_daily(
            barrido_bios.barrido_job,
            time=_dt_time(hour=11, minute=0, tzinfo=topweekly.TZ_MADRID),
            days=(5,),
            name="barrido_bios",
        )


async def _post_shutdown(app: Application) -> None:
    rep = app.bot_data.get("reporter")
    if rep:
        await rep.stop()
    sess = app.bot_data.get("http")
    if sess:
        await sess.close()
    db = app.bot_data.get("db")
    if db:
        db.close()


_HEARTBEAT_PATH = Path("/app/data/heartbeat")


async def _heartbeat_job(context) -> None:
    """Toca un fichero cada 30s para el healthcheck del docker-compose."""
    vigia_cuelgue.latido()
    try:
        _HEARTBEAT_PATH.parent.mkdir(parents=True, exist_ok=True)
        _HEARTBEAT_PATH.touch()
    except OSError:
        pass


async def _informar_cuelgue_job(context) -> None:
    """Al arrancar: si el vigía mató al proceso por un cuelgue, se le cuenta al admin."""
    cuando = vigia_cuelgue.cuelgue_anterior()
    if cuando is None:
        return
    from . import fechas
    log = logging.getLogger("antispam")
    log.warning("arranque tras un cuelgue del bucle de eventos (%s)", fechas.cuando(cuando))
    cfg = context.bot_data.get("cfg")
    admin_id = getattr(cfg, "admin_notify_chat_id", 0) if cfg else 0
    if not admin_id:
        return
    try:
        await context.bot.send_message(
            chat_id=admin_id, text=t("main.cuelgue", cuando=fechas.cuando(cuando)),
            parse_mode="HTML",
            disable_notification=notify_prefs.sin_sonido(context.bot_data.get("db"), importante=True),
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("no se pudo avisar del cuelgue: %s", exc)


# Comprobaciones seguidas con Telethon caído antes de avisar (3 × 5 min).
_TELETHON_AVISAR_A = 3


async def _telethon_vivo_job(context) -> None:
    """Reconecta la cuenta secundaria si se cayó, y avisa si no vuelve (L61).

    Telethon reintenta la conexión unas pocas veces y, si no lo consigue, se queda
    desconectado hasta el siguiente reinicio: la bio, las fotos y los reportes se
    apagaban sin decir nada.
    """
    rep = context.bot_data.get("reporter")
    if rep is None or rep.get_client() is None:
        return
    log = logging.getLogger("antispam")
    viva = await rep.asegurar_conexion()
    caidas = context.bot_data.get("_telethon_caidas", 0)
    if viva:
        if caidas >= _TELETHON_AVISAR_A:
            await _avisar_telethon_vuelve(context)
        if caidas:
            log.info("Telethon: la cuenta secundaria vuelve a estar conectada")
        context.bot_data["_telethon_caidas"] = 0
        return
    caidas += 1
    context.bot_data["_telethon_caidas"] = caidas
    log.warning("Telethon: la cuenta secundaria sigue desconectada (%d comprobaciones)", caidas)
    if caidas == _TELETHON_AVISAR_A:
        await _avisar_telethon_caida(context)


async def _avisar_telethon_caida(context) -> None:
    """Suena: sin la cuenta secundaria no se leen bios ni fotos ni se reporta."""
    cfg = context.bot_data.get("cfg")
    admin_id = getattr(cfg, "admin_notify_chat_id", 0) if cfg else 0
    if not admin_id:
        return
    try:
        await context.bot.send_message(
            chat_id=admin_id, text=t("main.telethon_caida"), parse_mode="HTML",
            disable_notification=notify_prefs.sin_sonido(context.bot_data.get("db"), importante=True),
        )
    except Exception as exc:  # noqa: BLE001
        logging.getLogger("antispam").warning("no se pudo avisar de la caída de Telethon: %s", exc)


async def _avisar_telethon_vuelve(context) -> None:
    cfg = context.bot_data.get("cfg")
    admin_id = getattr(cfg, "admin_notify_chat_id", 0) if cfg else 0
    if not admin_id:
        return
    try:
        await context.bot.send_message(
            chat_id=admin_id, text=t("main.telethon_vuelve"), parse_mode="HTML",
            disable_notification=notify_prefs.sin_sonido(context.bot_data.get("db"), importante=False),
        )
    except Exception as exc:  # noqa: BLE001
        logging.getLogger("antispam").warning("no se pudo avisar de la vuelta de Telethon: %s", exc)


# «Conflict: terminated by other getUpdates request» (L77). Telegram lo da cuando dos
# lecturas con el mismo token se pisan. Uno suelto sale tras un corte de red: el 14-dic,
# tras un minuto sin internet en el N100, cuatro bots con cuatro tokens distintos lo dieron
# en el mismo segundo, y el sondeo siguió solo. Con otra
# copia de verdad se repite cada pocos segundos, porque cada una corta a la otra; mientras
# tanto, cada copia recibe solo parte de los mensajes y deja pasar spam.
_CONFLICTO_VENTANA_S = 300
_CONFLICTO_MIN = 3
_CONFLICTO_AVISO_CADA_S = 3600


def _conflictos_recientes(bot_data: dict, ahora: float) -> int:
    """Apunta un conflicto y dice cuántos van en la ventana."""
    recientes = [x for x in bot_data.get("_conflictos", []) if ahora - x < _CONFLICTO_VENTANA_S]
    recientes.append(ahora)
    bot_data["_conflictos"] = recientes
    return len(recientes)


# Errores de Telegram que se entienden (L78, 14-dic: «estaría bien que el mensaje se
# explique mejor […] y que diga en qué afecta, si se debe reiniciar, si contactar en
# github»): (trozo del texto, clave de la explicación, ¿es un fallo del bot?).
_ERRORES_CONOCIDOS = (
    ("query is too old", "query_vieja", False),
    ("not enough rights", "sin_permisos", False),
    ("have no rights", "sin_permisos", False),
    ("need administrator rights", "sin_permisos", False),
    ("chat_admin_required", "sin_permisos", False),
    ("chat not found", "chat_no_existe", False),
    ("bot was kicked", "chat_no_existe", False),
    ("bot was blocked by the user", "bloqueado", False),
    ("bot can't initiate conversation", "bloqueado", False),
    ("user is deactivated", "bloqueado", False),
    ("can't parse entities", "formato_roto", True),
    ("message is too long", "muy_largo", True),
    ("message to delete not found", "ya_borrado", False),
    ("message can't be deleted", "ya_borrado", False),
    ("message to edit not found", "ya_borrado", False),
    ("database is locked", "base_ocupada", False),
)


def _explicar_error(err) -> tuple[str, bool]:
    """(clave de la explicación, ¿es un fallo del bot?)."""
    texto = str(err).lower()
    for trozo, clave, del_bot in _ERRORES_CONOCIDOS:
        if trozo in texto:
            return clave, del_bot
    return "desconocido", True


def _donde_del_error(update, context) -> tuple[str, str]:
    """(dónde pasó, en palabras; y su tipo: mensaje | tarea | lectura)."""
    import html as _html

    from telegram import Update as _Update
    if isinstance(update, _Update):
        chat = update.effective_chat
        if update.callback_query is not None:
            return t("main.err.donde.boton"), "mensaje"
        if chat is not None and chat.type in ("group", "supergroup", "channel"):
            return t("main.err.donde.grupo", grupo=_html.escape(chat.title or str(chat.id))), "mensaje"
        if chat is not None and chat.type == "private":
            return t("main.err.donde.privado"), "mensaje"
        return t("main.err.donde.otro"), "mensaje"
    job = getattr(context, "job", None)
    if job is not None:
        nombre = getattr(job, "name", None)
        return t("main.err.donde.tarea", tarea=_html.escape(nombre if isinstance(nombre, str) else "?")), "tarea"
    return t("main.err.donde.lectura"), "lectura"


def _sin_datos(texto: str) -> str:
    """El texto de un error sin ids ni @usuarios, para mandarlo fuera."""
    import re
    texto = re.sub(r"-?\d{6,}", "<id>", texto)
    return re.sub(r"@\w{3,}", "@<usuario>", texto)


def _enlace_issue(err, tipo: str) -> str | None:
    """Un issue de GitHub ya rellenado con lo técnico, o None si no hay repo en GitHub."""
    import traceback
    from urllib.parse import quote

    from . import publico
    from .version import __version__
    base = publico.repo_url().rstrip("/")
    if not base.startswith("https://github.com/"):
        return None
    sitio = "?"
    for f in reversed(traceback.extract_tb(err.__traceback__) if err.__traceback__ else []):
        if "/src/" in f.filename.replace("\\", "/"):
            sitio = f"src/{f.filename.replace(chr(92), '/').split('/src/')[-1]}:{f.lineno} ({f.name})"
            break
    msg = _sin_datos(str(err))[:200]
    titulo = f"{type(err).__name__}: {msg[:80]}"
    lugar = {"mensaje": "handling an update", "tarea": "scheduled task", "lectura": "polling"}.get(tipo, tipo)
    cuerpo = (f"Version: {__version__}\nWhere: {lugar}\nError: {type(err).__name__}: {msg}\n"
              f"Code: {sitio}\n\n")
    return f"{base}/issues/new?title={quote(titulo)}&body={quote(cuerpo)}"


def _texto_error(update, context, err) -> str:
    """El aviso de un error inesperado: dónde, qué, en qué afecta, si reiniciar y si avisar."""
    import html as _html
    donde, tipo = _donde_del_error(update, context)
    clave, del_bot = _explicar_error(err)
    if not del_bot:
        avisar = t("main.err.avisar.no")
    else:
        url = _enlace_issue(err, tipo)
        avisar = (t("main.err.avisar.si", url=_html.escape(url, quote=True)) if url
                  else t("main.err.avisar.si_sin_url"))
    return t(
        "main.internal_error",
        donde=donde,
        que=t(f"main.err.que.{clave}"),
        error_type=_html.escape(type(err).__name__),
        error_msg=_html.escape(str(err))[:300],
        afecta=t(f"main.err.afecta.{tipo}"),
        avisar=avisar,
    )


async def _on_error(update: object, context) -> None:
    """Error handler global: captura excepciones NO atrapadas en handlers y jobs.

    - Red transitoria (NetworkError/TimedOut/RetryAfter): el bot se recupera solo
      con el polling; log breve sin traceback para no ensuciar.
    - Conflicto de lectura (`Conflict`): uno suelto, WARNING; repetido, otra copia del
      bot lee con el mismo token y se avisa con un texto que dice qué hacer (L77).
    - Error inesperado: traceback completo + aviso al admin con cooldown de 10 min
      (para no spamear si algo entra en bucle). El bot sigue vivo.
    """
    import html as _html
    import time as _t

    from telegram.error import BadRequest, Conflict, NetworkError, RetryAfter, TimedOut
    elog = logging.getLogger("antispam")
    err = context.error
    # `BadRequest` hereda de `NetworkError` en PTB, pero no es la red: es un mensaje mal
    # hecho («Can't parse entities», «chat not found»). Se trataba como red transitoria,
    # sin traceback ni aviso: el fallo mudo de L55 (auditoría, L57).
    if isinstance(err, (NetworkError, TimedOut, RetryAfter)) and not isinstance(err, BadRequest):
        elog.warning("Red transitoria (%s): %s", type(err).__name__, err)
        return
    now = _t.time()
    if isinstance(err, Conflict):
        n = _conflictos_recientes(context.bot_data, now)
        if n < _CONFLICTO_MIN:
            elog.warning("Conflicto de lectura (%d en %d min; el sondeo sigue): %s",
                         n, _CONFLICTO_VENTANA_S // 60, err)
            return
        elog.error("Otra copia del bot lee con el mismo token: %d conflictos en %d min",
                   n, _CONFLICTO_VENTANA_S // 60)
        texto = t("main.conflicto", n=n, min=_CONFLICTO_VENTANA_S // 60)
        marca, cada = "_last_conflicto_dm", _CONFLICTO_AVISO_CADA_S
    else:
        elog.error("Excepción no capturada en handler/job", exc_info=err)
        try:
            texto = _texto_error(update, context, err)
        except Exception as exc:  # noqa: BLE001 — explicar nunca deja sin aviso
            elog.warning("no se pudo explicar el error: %s", exc)
            texto = _html.escape(f"{type(err).__name__}: {err}")[:300]
        marca, cada = "_last_error_dm", 600
    try:
        cfg = context.bot_data.get("cfg")
        admin_id = getattr(cfg, "admin_notify_chat_id", 0) if cfg else 0
        if not admin_id:
            return
        if now - context.bot_data.get(marca, 0) < cada:
            return
        context.bot_data[marca] = now
        await context.bot.send_message(
            chat_id=admin_id,
            text=texto,
            parse_mode="HTML",
            disable_notification=notify_prefs.sin_sonido(context.bot_data.get("db"), importante=True),
        )
    except Exception:  # noqa: BLE001 — nunca dejar que el error handler lance
        pass


def main() -> int:
    # Una caída en código nativo (sqlite, la librería de cifrado) deja al menos la traza.
    faulthandler.enable()
    cfg = load_config()
    logging.basicConfig(
        level=getattr(logging, cfg.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s — %(message)s",
    )
    # httpx loguea a INFO la URL COMPLETA de cada petición, que en la Bot API
    # incluye el TELEGRAM_BOT_TOKEN (…/bot<token>/getUpdates). Subimos su nivel a
    # WARNING para que el token NO acabe en los logs (regla "sin secretos en logs")
    # y de paso quitamos el ruido de una línea por cada poll.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    # apscheduler loguea a INFO cada ejecución de job (el _heartbeat_job cada 30s =
    # ~5.700 líneas/día de puro ruido). A WARNING para dejar el log legible.
    logging.getLogger("apscheduler").setLevel(logging.WARNING)
    log = logging.getLogger("antispam")
    log.info("CazaSpamBot arrancando en modo=%s", cfg.mode)

    # El contenedor corre sin root (uid 10112 por defecto). Si ./data no es suyo,
    # SQLite falla con un «unable to open database file» que no dice qué pasa.
    # Le pasará a cualquiera que instale sin el paso del chown: mejor decirlo claro.
    _datos = os.path.dirname(os.path.abspath(cfg.db_path)) or "."
    if os.path.isdir(_datos) and not os.access(_datos, os.W_OK):
        log.error(
            "No puedo escribir en %s (uid=%s). Dale la carpeta al usuario del contenedor: "
            "sudo chown -R %s:%s data config/blacklist/custom",
            _datos, os.getuid(), os.getuid(), os.getgid())
        return 1

    db = DB(cfg.db_path)
    # El modo elegido con /shadow MANDA sobre el .env. Antes solo se cambiaba en
    # memoria: pasabas a activo, reiniciabas (que es el flujo normal para recargar
    # código) y el bot volvía a shadow SIN DECIR NADA, o sea sin moderar nada
    # mientras tú creías que sí. Patrón NULL = hereda: si nunca se tocó /shadow,
    # el .env sigue mandando.
    _pref_shadow = db.get_pref("mode_shadow")
    if _pref_shadow is not None:
        _modo = "shadow" if _pref_shadow else "active"
        if _modo != cfg.mode:
            log.warning("Modo %s tomado de /shadow (el .env decía %s)", _modo, cfg.mode)
        object.__setattr__(cfg, "mode", _modo)

    app = (
        Application.builder()
        .token(cfg.telegram_bot_token)
        # Timeouts generosos: en el arranque, PTB hace get_me() y en redes lentas
        # los 5s por defecto se exceden → TimedOut y el proceso muere (recuperado
        # por restart:unless-stopped, pero deja un traceback feo). Subirlos evita
        # el crash sin penalizar nada (solo afecta cuando la red va lenta).
        .connect_timeout(30)
        .read_timeout(30)
        .write_timeout(30)
        .pool_timeout(10)
        # Rate limiter: sin él, un 429 (RetryAfter) durante un ban federado se
        # capturaba como TelegramError normal en federation.py y el ban se PERDÍA en
        # silencio, sin reintento. max_retries viene a 0 por defecto: hay que pedirlo.
        # group_max_rate=0 desactiva el límite por grupo A PROPÓSITO: ese límite (20/min)
        # es de MENSAJES a un grupo, no de acciones de admin, y aplicarlo a banChatMember
        # encolaría los bans justo durante una raid, que es cuando más urgen. Se mantiene
        # el global de 30/s, que es el límite real de la Bot API.
        .rate_limiter(AIORateLimiter(group_max_rate=0, max_retries=3))
        .post_init(_post_init)
        .post_shutdown(_post_shutdown)
        .build()
    )
    app.bot_data["cfg"] = cfg
    app.bot_data["db"] = db

    # Antes que nada: los mensajes del editor nuevo llegan sin `text` (L90). En su propio
    # grupo, para que los filtros y comandos de abajo ya los vean como mensajes normales.
    app.add_handler(TypeHandler(Update, mensaje_rico.al_llegar), group=-1)

    # Comandos admin (en DMs y grupos, solo admin pasa).
    app.add_handler(CommandHandler("start", admin.cmd_start_entrada))
    app.add_handler(CommandHandler("help", admin.cmd_help))
    # /comandos: comando público accesible para CUALQUIER usuario (no solo admin)
    app.add_handler(CommandHandler("comandos", admin.cmd_comandos))
    app.add_handler(CommandHandler("commands", admin.cmd_comandos))  # alias en inglés
    app.add_handler(CommandHandler("stats", admin.cmd_stats))
    app.add_handler(CommandHandler("chats", admin.cmd_chats))
    app.add_handler(CommandHandler("recent", admin.cmd_recent))
    app.add_handler(CommandHandler("alertas", admin.cmd_alertas))
    app.add_handler(CommandHandler("alerts", admin.cmd_alertas))  # alias en inglés
    app.add_handler(CommandHandler("shadow", admin.cmd_shadow))
    app.add_handler(CommandHandler("ban", admin.cmd_ban))
    app.add_handler(CommandHandler("federban", admin.cmd_ban))  # alias retrocompatible
    app.add_handler(CommandHandler("unban", admin.cmd_unban))
    app.add_handler(CommandHandler("whitelist", admin.cmd_whitelist))
    app.add_handler(CommandHandler("notspam", admin.cmd_notspam))
    app.add_handler(CommandHandler("spam", admin.cmd_spam))
    app.add_handler(CommandHandler("legal", admin.cmd_legal))
    app.add_handler(CommandHandler("ham", admin.cmd_ham))  # alias retro
    app.add_handler(CommandHandler("samples", admin.cmd_samples))
    app.add_handler(CommandHandler("forget", admin.cmd_forget))
    app.add_handler(CommandHandler("scan", scan_cmd.cmd_scan))
    app.add_handler(CommandHandler("scanuser", scanuser_cmd.cmd_scanuser))
    app.add_handler(CommandHandler("quienfue", quienfue_cmd.cmd_quienfue))
    app.add_handler(CommandHandler("whodidit", quienfue_cmd.cmd_quienfue))  # alias en
    app.add_handler(CommandHandler("analizarusuario", scanuser_cmd.cmd_scanuser))  # alias es
    app.add_handler(CommandHandler("analizar", scan_cmd.cmd_scan))  # alias
    app.add_handler(CommandHandler("setgreeter", admin.cmd_setgreeter))
    app.add_handler(CommandHandler("rmgreeter", admin.cmd_rmgreeter))
    app.add_handler(CommandHandler("listgreeters", admin.cmd_listgreeters))
    app.add_handler(CommandHandler("greeters", admin.cmd_listgreeters))  # alias
    app.add_handler(CommandHandler("top", admin.cmd_top))
    app.add_handler(CommandHandler("topweekly", admin.cmd_topweekly))

    # Welcome / rules / cleanservice
    app.add_handler(CommandHandler("welcome", chat_settings_cmd.cmd_welcome))
    app.add_handler(CommandHandler("setwelcome", chat_settings_cmd.cmd_setwelcome))
    app.add_handler(CommandHandler("resetwelcome", chat_settings_cmd.cmd_resetwelcome))
    app.add_handler(CommandHandler("rules", chat_settings_cmd.cmd_rules))
    app.add_handler(CommandHandler("setrules", chat_settings_cmd.cmd_setrules))
    app.add_handler(CommandHandler("cleanservice", chat_settings_cmd.cmd_cleanservice))
    app.add_handler(CommandHandler("verificacion", chat_settings_cmd.cmd_verificacion))
    app.add_handler(CommandHandler("verification", chat_settings_cmd.cmd_verificacion))  # alias
    app.add_handler(CommandHandler("config", config_panel.cmd_config))
    app.add_handler(CommandHandler("ajustes", config_panel.cmd_config))  # alias
    app.add_handler(CommandHandler("panel", config_panel.cmd_config))  # alias
    app.add_handler(CommandHandler("quips", config_panel.cmd_quips))
    app.add_handler(CommandHandler("frases", config_panel.cmd_quips))  # alias
    app.add_handler(CommandHandler("sync", config_panel.cmd_sync))
    app.add_handler(CommandHandler("sincronizar", config_panel.cmd_sync))  # alias
    app.add_handler(CommandHandler("limpieza", group_clean.cmd_limpieza))
    app.add_handler(CommandHandler("groupclean", group_clean.cmd_limpieza))  # alias en inglés
    # "grouplean" era una errata de "groupclean". Se mantiene por si alguien la
    # tenía en un guion: quitarla solo rompería, y no cuesta nada dejarla.
    app.add_handler(CommandHandler("grouplean", group_clean.cmd_limpieza))
    app.add_handler(CommandHandler("cleanup", group_clean.cmd_limpieza))  # alias en inglés
    app.add_handler(CommandHandler("idioma", lang_cmd.cmd_idioma))
    app.add_handler(CommandHandler("language", lang_cmd.cmd_idioma))  # alias
    app.add_handler(CommandHandler("setwelcomebutton", chat_settings_cmd.cmd_setwelcomebutton))
    app.add_handler(CommandHandler("welcomebuttons", chat_settings_cmd.cmd_welcomebuttons))
    app.add_handler(CommandHandler("rmwelcomebutton", chat_settings_cmd.cmd_rmwelcomebutton))
    app.add_handler(CommandHandler("clearwelcomebuttons", chat_settings_cmd.cmd_clearwelcomebuttons))
    app.add_handler(CommandHandler("testwelcome", chat_settings_cmd.cmd_testwelcome))

    # Warns (estilo Rose)
    app.add_handler(CommandHandler("warn", warns_mod.cmd_warn))
    app.add_handler(CommandHandler("warns", warns_mod.cmd_warns))
    app.add_handler(CommandHandler("rmwarn", warns_mod.cmd_rmwarn))
    app.add_handler(CommandHandler("resetwarns", warns_mod.cmd_resetwarns))
    app.add_handler(CommandHandler("warnlimit", warns_mod.cmd_warnlimit))
    app.add_handler(CommandHandler("robadas", cuenta_robada.cmd_robadas))
    app.add_handler(CommandHandler("warnaction", warns_mod.cmd_warnaction))

    # Callback de verificación
    app.add_handler(CallbackQueryHandler(verification.on_callback, pattern=r"^verify:"))
    # Callback del chat picker (comandos por DM)
    chat_picker.register("stats", admin._stats_picker_handler)
    chat_picker.register("welcome", chat_settings_cmd._welcome_picker_handler)
    chat_picker.register("rules", chat_settings_cmd._rules_picker_handler)
    chat_picker.register("welcomebuttons", chat_settings_cmd._welcomebuttons_picker_handler)
    chat_picker.register("testwelcome", chat_settings_cmd._testwelcome_picker_handler)
    chat_picker.register("top", admin._top_picker_handler)
    app.add_handler(CallbackQueryHandler(chat_picker.on_pick_callback, pattern=r"^pick:"))
    app.add_handler(CallbackQueryHandler(admin.on_topweekly_callback, pattern=r"^twk:"))
    # Preferencias de avisos (botón 🔕 Silenciar + toggles de /alertas)
    app.add_handler(CallbackQueryHandler(admin.on_notifpref_callback, pattern=r"^npref:"))
    app.add_handler(CallbackQueryHandler(admin.on_equipo_mio_callback, pattern=r"^eqme:"))
    app.add_handler(CallbackQueryHandler(on_equipo_extender_callback, pattern=r"^eqext:"))
    app.add_handler(CallbackQueryHandler(on_no_era_spam_callback, pattern=r"^nospam:"))
    # Callback de review de spam (botones ✅ Legítimo / ❌ Spam en DM admin)
    from .handlers import on_pending_review_callback
    app.add_handler(CallbackQueryHandler(on_pending_review_callback, pattern=r"^prev:"))
    from . import autoaprendizaje
    app.add_handler(CallbackQueryHandler(autoaprendizaje.on_callback, pattern=r"^rprop:"))
    app.add_handler(CallbackQueryHandler(on_trust_notice_callback, pattern=r"^tnote:"))
    app.add_handler(CallbackQueryHandler(on_readmision_callback, pattern=r"^readm:"))
    app.add_handler(CallbackQueryHandler(on_manual_ban_callback, pattern=r"^mban:"))
    # Callback de antiflood (botones ✅ No es bot / ❌ Es bot en DM admin)
    from .handlers import on_flood_callback
    app.add_handler(CallbackQueryHandler(on_flood_callback, pattern=r"^flood:"))
    # Callback de anti-abuse de admins (botones ↩️ Deshacer / ✅ Legítimo)
    from .handlers import on_abuse_callback
    app.add_handler(CallbackQueryHandler(on_abuse_callback, pattern=r"^abuse:"))
    # Callback de revisión de sospechosos (botones ✅ Permitir / 🔨 Banear)
    app.add_handler(CallbackQueryHandler(admin.on_suspicious_review_callback, pattern=r"^susrev:"))
    app.add_handler(CallbackQueryHandler(cuenta_robada.on_callback, pattern=r"^robada:"))
    app.add_handler(CallbackQueryHandler(config_panel.on_callback, pattern=r"^cfg:"))
    app.add_handler(CallbackQueryHandler(group_clean.on_clean_callback, pattern=r"^clean:"))

    # Tracking de membership del bot.
    app.add_handler(ChatMemberHandler(on_my_chat_member, ChatMemberHandler.MY_CHAT_MEMBER))
    # Tracking de joins de otros usuarios.
    app.add_handler(ChatMemberHandler(on_chat_member, ChatMemberHandler.CHAT_MEMBER))

    # Mensajes de servicio (X se unió, X salió, etc.) — cleanservice
    app.add_handler(MessageHandler(
        (filters.ChatType.GROUPS | filters.ChatType.SUPERGROUP)
        & filters.StatusUpdate.ALL,
        on_service_message,
    ))
    # Mensajes NUEVOS en grupos (excluye comandos, ya capturados arriba).
    # UpdateType.MESSAGE es CLAVE: sin él este filtro también matchea los EDITADOS,
    # y como on_message se registra antes que on_edited_message (mismo grupo), los
    # editados los procesaría on_message como si fueran nuevos (inflando msg_count,
    # antiflood y topweekly) y on_edited_message quedaría muerto (RESCAN ignorado).
    app.add_handler(MessageHandler(
        filters.UpdateType.MESSAGE
        & (filters.ChatType.GROUPS | filters.ChatType.SUPERGROUP)
        & ~filters.COMMAND & ~filters.StatusUpdate.ALL,
        on_message,
    ))
    # Mensajes EDITADOS — anti edit-attack
    app.add_handler(MessageHandler(
        (filters.ChatType.GROUPS | filters.ChatType.SUPERGROUP)
        & ~filters.COMMAND & ~filters.StatusUpdate.ALL
        & filters.UpdateType.EDITED_MESSAGE,
        on_edited_message,
    ))
    # Mensajes privados no-comando: admin recibe hint, otros se ignoran silenciosamente.
    app.add_handler(MessageHandler(
        filters.ChatType.PRIVATE & ~filters.COMMAND,
        admin.on_private_message,
    ))

    # Reacciones.
    app.add_handler(MessageReactionHandler(on_message_reaction))

    # Auto-limpieza de comandos del bot en grupos (grupo de handlers aparte para que
    # corra ADEMÁS del CommandHandler que ya procesó el comando): borra el mensaje de
    # comando para no ensuciar ni tentar a los usuarios a re-enviarlo tocándolo.
    app.add_handler(MessageHandler(
        (filters.ChatType.GROUPS | filters.ChatType.SUPERGROUP) & filters.COMMAND,
        group_clean.on_group_command_message,
    ), group=1)

    # Error handler global: captura excepciones no atrapadas en cualquier handler
    # o job (red transitoria → log breve; error real → traceback + aviso al admin).
    app.add_error_handler(_on_error)

    # Lanza el polling pidiendo TODOS los update types relevantes.
    allowed = [
        "message", "edited_message",
        "callback_query", "chat_member", "my_chat_member",
        "message_reaction", "message_reaction_count",
    ]
    log.info("Polling con allowed_updates=%s", allowed)
    app.run_polling(allowed_updates=allowed, drop_pending_updates=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
