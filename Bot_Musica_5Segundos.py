import asyncio
import logging
import os
import re
import shutil
import tempfile
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from telegram.request import HTTPXRequest
from yt_dlp import YoutubeDL

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
YTDLP_PLAYER_CLIENTS = os.environ.get(
    "YTDLP_PLAYER_CLIENTS", "default,-web_embedded"
).strip()
YTDLP_COOKIES = os.environ.get("YTDLP_COOKIES", "").strip() or None
MAX_FILE_SIZE = 50 * 1024 * 1024
MAX_PLAYLIST_ITEMS = 120

# Tiempos de espera (segundos) para reducir bloqueos/saltos por ráfagas
DELAY_INICIAL_SEGUNDOS = 10
DELAY_ENTRE_ITEMS_SEGUNDOS = 20

user_cancel_flags: dict[int, bool] = {}


def limpiar_titulo(titulo: str, artista: str) -> str:
    nombre = re.sub(r"[\(\[\{].*?[\)\]\}]", "", titulo or "")
    basura = (
        r"\b(official|video|clip|lyrics|lyric|audio|visualizer|hd|4k|"
        r"music|track|official video|music video|full audio)\b"
    )
    nombre = re.sub(basura, "", nombre, flags=re.IGNORECASE)
    if artista and artista != "Artista Desconocido":
        nombre = re.sub(re.escape(artista), "", nombre, flags=re.IGNORECASE)
    nombre = re.sub(r"[^\w\s-]", "", nombre)
    limpio = " ".join(nombre.split()).strip()
    return limpio or "Cancion"


def progress_hook(d: dict, user_id: int) -> None:
    if user_cancel_flags.get(user_id, False):
        raise Exception("DESCARGA_CANCELADA_POR_USUARIO")


def base_ydl_opts(user_id: int, outtmpl: str, extra: dict | None = None) -> dict:
    opts: dict = {
        "outtmpl": outtmpl,
        "quiet": True,
        "no_warnings": False,
        "sleep_interval": 2,
        "max_sleep_interval": 5,
        "progress_hooks": [lambda d: progress_hook(d, user_id)],
    }
    if YTDLP_PLAYER_CLIENTS:
        clientes = [c.strip() for c in YTDLP_PLAYER_CLIENTS.split(",") if c.strip()]
        if clientes:
            opts["extractor_args"] = {"youtube": {"player_client": clientes}}
    if YTDLP_COOKIES and os.path.exists(YTDLP_COOKIES):
        opts["cookiefile"] = YTDLP_COOKIES
    if extra:
        opts.update(extra)
    return opts

async def esperar_cancelable(
    msg_estado,
    user_id: int,
    segundos: int,
    prefijo_texto: str,
) -> bool:
    """Espera `segundos` revisando si el usuario canceló. Devuelve True si sigue activo."""
    restante = segundos
    while restante > 0:
        if user_cancel_flags.get(user_id, False):
            return False
        await msg_estado.edit_text(f"{prefijo_texto} ({restante}s)...")
        paso = min(1, restante)
        await asyncio.sleep(paso)
        restante -= paso
    return not user_cancel_flags.get(user_id, False)


def obtener_links_playlist_o_video(url_o_texto: str, user_id: int) -> list[str]:
    if "playlist" in url_o_texto or "list=" in url_o_texto:
        opts = base_ydl_opts(
            user_id,
            "%(id)s.%(ext)s",
            {"extract_flat": True},
        )
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url_o_texto, download=False)
            entries = info.get("entries") if isinstance(info, dict) else None
            if entries:
                links = []
                for e in entries:
                    if not e:
                        continue
                    url = e.get("url") or e.get("id")
                    if not url:
                        continue
                    links.append(
                        url
                        if str(url).startswith("http")
                        else f"https://www.youtube.com/watch?v={url}"
                    )
                if links:
                    return links
    return [url_o_texto]


def _resolver_archivo_generado(tmpdir: str, prefijo: str, ext_esperada: str) -> str | None:
    objetivo = os.path.join(tmpdir, f"{prefijo}.{ext_esperada}")
    if os.path.exists(objetivo):
        return objetivo
    for archivo in os.listdir(tmpdir):
        if archivo.startswith(prefijo) and not archivo.endswith(
            (".webp", ".jpg", ".jpeg", ".png")
        ):
            return os.path.join(tmpdir, archivo)
    return None


def descargar_media_individual(
    busqueda: str,
    tipo: str,
    user_id: int,
) -> tuple[str | None, str | None, str, str]:
    es_url = busqueda.startswith(("http://", "https://"))
    query_audio = busqueda if es_url else f"ytsearch1:{busqueda} topic"
    query_video = busqueda if es_url else f"ytsearch1:{busqueda} official music video"

    mp3_path: str | None = None
    mp4_path: str | None = None
    titulo_limpio = "Cancion"
    artista = "Artista Desconocido"
    ultimo_error: Exception | None = None

    with tempfile.TemporaryDirectory() as tmpdir:
        # 1. AUDIO (MP3) con fallback a YouTube normal si falla el intento tipo Topic/Music
        if tipo in ("audio", "ambos"):
            consultas_audio = (
                [busqueda]
                if es_url
                else [
                    f"ytsearch1:{busqueda} topic",
                    f"ytsearch1:{busqueda}",
                    f"ytsearch1:{busqueda} official audio",
                ]
            )
            generado_mp3: str | None = None
            ultimo_error_audio: Exception | None = None

            for idx_q, query_actual in enumerate(consultas_audio, 1):
                for archivo in os.listdir(tmpdir):
                    if archivo.startswith("audio") or archivo.endswith(
                        (".webp", ".jpg", ".jpeg", ".png")
                    ):
                        try:
                            os.remove(os.path.join(tmpdir, archivo))
                        except OSError:
                            pass

                opts_mp3 = base_ydl_opts(
                    user_id,
                    os.path.join(tmpdir, "audio.%(ext)s"),
                    {
                        "format": "bestaudio/best",
                        "writethumbnail": True,
                        "addmetadata": True,
                        "postprocessors": [
                            {
                                "key": "FFmpegExtractAudio",
                                "preferredcodec": "mp3",
                                "preferredquality": "192",
                            },
                            {"key": "FFmpegMetadata"},
                            {"key": "EmbedThumbnail"},
                        ],
                    },
                )
                try:
                    with YoutubeDL(opts_mp3) as ydl:
                        info = ydl.extract_info(query_actual, download=True)
                        data = (
                            info["entries"][0]
                            if isinstance(info, dict) and info.get("entries")
                            else info
                        )
                        if isinstance(data, dict):
                            artista = (
                                data.get("artist")
                                or data.get("uploader")
                                or "Artista Desconocido"
                            )
                            titulo_limpio = limpiar_titulo(
                                data.get("title", "Cancion"), artista
                            )
                    generado_mp3 = _resolver_archivo_generado(tmpdir, "audio", "mp3")
                    if generado_mp3 and os.path.exists(generado_mp3):
                        break
                except Exception as e:
                    if "DESCARGA_CANCELADA_POR_USUARIO" in str(e):
                        raise
                    ultimo_error_audio = e
                    logger.warning(
                        "Intento de audio %d falló (%s): %s",
                        idx_q,
                        query_actual,
                        e,
                    )

            if generado_mp3:
                mp3_path = f"{titulo_limpio}.mp3"
                if os.path.exists(mp3_path):
                    os.remove(mp3_path)
                shutil.move(generado_mp3, mp3_path)
            elif tipo == "audio":
                raise RuntimeError(
                    f"No se pudo generar el archivo MP3: {ultimo_error_audio or 'sin resultados'}"
                )
                
        # 2. VIDEO (MP4) con respaldo de calidad y límite de 50 MB
        if tipo in ("video", "ambos"):
            calidades = [
                "bv*[height<=1080]+ba/b[height<=1080]/b",
                "bv*[height<=720]+ba/b[height<=720]/b",
                "bv*[height<=480]+ba/b[height<=480]/b",
                "bv*[height<=360]+ba/b[height<=360]/b",
            ]
            seleccionado: str | None = None

            for fmt in calidades:
                for f in os.listdir(tmpdir):
                    if f.startswith("video"):
                        try:
                            os.remove(os.path.join(tmpdir, f))
                        except OSError:
                            pass

                opts_mp4 = base_ydl_opts(
                    user_id,
                    os.path.join(tmpdir, "video.%(ext)s"),
                    {
                        "format": fmt,
                        "merge_output_format": "mp4",
                        "writethumbnail": True,
                        "addmetadata": True,
                        "postprocessors": [
                            {"key": "FFmpegMetadata"},
                            {"key": "EmbedThumbnail"},
                        ],
                    },
                )
                try:
                    with YoutubeDL(opts_mp4) as ydl:
                        info = ydl.extract_info(query_video, download=True)
                        data = (
                            info["entries"][0]
                            if isinstance(info, dict) and "entries" in info
                            else info
                        )
                        if isinstance(data, dict):
                            artista_vid = (
                                data.get("artist")
                                or data.get("uploader")
                                or artista
                            )
                            titulo_limpio = limpiar_titulo(
                                data.get("title", titulo_limpio), artista_vid
                            )
                except Exception as e:
                    if "DESCARGA_CANCELADA_POR_USUARIO" in str(e):
                        raise
                    ultimo_error = e
                    continue

                generado_mp4 = _resolver_archivo_generado(tmpdir, "video", "mp4")
                if generado_mp4 and os.path.exists(generado_mp4):
                    if os.path.getsize(generado_mp4) <= MAX_FILE_SIZE:
                        seleccionado = generado_mp4
                        break
                    seleccionado = generado_mp4

            if seleccionado and os.path.exists(seleccionado):
                mp4_path = f"{titulo_limpio}.mp4"
                if os.path.exists(mp4_path):
                    os.remove(mp4_path)
                shutil.move(seleccionado, mp4_path)
            elif tipo == "video":
                raise RuntimeError(
                    f"No se pudo descargar el MP4: {ultimo_error or 'sin formatos'}"
                )

    return mp3_path, mp4_path, titulo_limpio, artista


async def comando_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    teclado = [
        [
            InlineKeyboardButton("🎵 Solo Audio (MP3)", callback_data="opcion_audio"),
            InlineKeyboardButton("🎬 Solo Video (MP4)", callback_data="opcion_video"),
        ],
        [InlineKeyboardButton("🎵🎬 Ambos", callback_data="opcion_ambos")],
    ]
    await update.message.reply_text(
        "¡Qué onda! 👋 Selecciona tu formato por defecto:",
        reply_markup=InlineKeyboardMarkup(teclado),
    )


async def comando_stop(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    user_cancel_flags[user_id] = True
    await update.message.reply_text("⛔ Cancelando proceso...")


async def manejar_opciones_boton(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    await query.answer()
    formato = query.data.replace("opcion_", "")
    context.user_data["formato"] = formato
    await query.edit_message_text(
        f"✅ Modo por defecto: *{formato.upper()}*\n\n"
        f"💡 _Tip: Usa `/mp3 canción` o `/mp4 canción` para forzar un formato puntual._",
        parse_mode="Markdown",
    )


async def ejecutar_descarga(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    texto_busqueda: str,
    formato_forzado: str | None = None,
) -> None:
    user_id = update.effective_user.id
    user_cancel_flags[user_id] = False

    formato = formato_forzado or context.user_data.get("formato", "ambos")
    msg_estado = await update.message.reply_text(f"🔍 Preparando ({formato.upper()})...")

    # Espera inicial antes de buscar y descargar (video o playlist)
    if not await esperar_cancelable(
        msg_estado,
        user_id,
        DELAY_INICIAL_SEGUNDOS,
        f"⏳ Esperando antes de buscar ({formato.upper()})",
    ):
        await msg_estado.edit_text("⛔ Proceso cancelado por ti compa.")
        return

    try:
        links = await asyncio.to_thread(
            obtener_links_playlist_o_video, texto_busqueda, user_id
        )
    except Exception as e:
        await msg_estado.edit_text(f"❌ Error al leer el enlace: {e}")
        return

    links = links[:MAX_PLAYLIST_ITEMS]
    total = len(links)
    cancelado = False

    for i, link in enumerate(links, 1):
        if user_cancel_flags.get(user_id):
            cancelado = True
            break

        # Pausa entre canciones/videos en playlists para reducir saltos por rate limit
        if i > 1 and DELAY_ENTRE_ITEMS_SEGUNDOS > 0:
            if not await esperar_cancelable(
                msg_estado,
                user_id,
                DELAY_ENTRE_ITEMS_SEGUNDOS,
                f"⏳ Pausa antes de [{i}/{total}]",
            ):
                cancelado = True
                break

        mp3, mp4 = None, None
        try:
            await msg_estado.edit_text(
                f"📥 Descargando [{i}/{total}] ({formato.upper()})..."
            )
            mp3, mp4, titulo, artista = await asyncio.to_thread(
                descargar_media_individual, link, formato, user_id
            )

            await msg_estado.edit_text(f"📤 Subiendo [{i}/{total}]: {titulo}")

            if mp3 and os.path.exists(mp3):
                size_mb = os.path.getsize(mp3) / (1024 * 1024)
                if os.path.getsize(mp3) > MAX_FILE_SIZE:
                    await update.message.reply_text(
                        f"⚠️ {titulo}.mp3 pesa {size_mb:.1f} MB y supera los 50 MB de Telegram."
                    )
                else:
                    with open(mp3, "rb") as audio_file:
                        await update.message.reply_audio(
                            audio=audio_file,
                            title=titulo,
                            performer=artista,
                            caption=f"🎵 {titulo}",
                        )

            if mp4 and os.path.exists(mp4):
                size_mb = os.path.getsize(mp4) / (1024 * 1024)
                if os.path.getsize(mp4) > MAX_FILE_SIZE:
                    await update.message.reply_text(
                        f"⚠️ {titulo}.mp4 pesa {size_mb:.1f} MB y supera los 50 MB de Telegram."
                    )
                else:
                    with open(mp4, "rb") as video_file:
                        await update.message.reply_video(
                            video=video_file,
                            caption=f"🎬 {titulo}",
                        )

        except Exception as e:
            if "DESCARGA_CANCELADA_POR_USUARIO" in str(e):
                cancelado = True
                break
            logger.exception("Error descargando %s", link)
            await update.message.reply_text(f"❌ Error en [{i}] ({titulo}): {e}")
        finally:
            for ruta in (mp3, mp4):
                if ruta and os.path.exists(ruta):
                    try:
                        os.remove(ruta)
                    except OSError:
                        pass

    if cancelado:
        await msg_estado.edit_text("⛔ Proceso cancelado por ti compa.")
    else:
        await msg_estado.edit_text("✅ ¡Proceso finalizado!")


async def procesar_mensaje(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await ejecutar_descarga(update, context, update.message.text)


async def comando_mp3(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    texto = " ".join(context.args) if context.args else ""
    if not texto and update.message.reply_to_message and update.message.reply_to_message.text:
        texto = update.message.reply_to_message.text
    if not texto:
        await update.message.reply_text(
            "⚠️ Pon la canción o enlace después del comando.\n\nEjemplo: `/mp3 Shakira Soltera`",
            parse_mode="Markdown",
        )
        return
    await ejecutar_descarga(update, context, texto, formato_forzado="audio")


async def comando_mp4(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    texto = " ".join(context.args) if context.args else ""
    if not texto and update.message.reply_to_message and update.message.reply_to_message.text:
        texto = update.message.reply_to_message.text
    if not texto:
        await update.message.reply_text(
            "⚠️ Pon la canción o enlace después del comando.\n\nEjemplo: `/mp4 Shakira Soltera`",
            parse_mode="Markdown",
        )
        return
    await ejecutar_descarga(update, context, texto, formato_forzado="video")


def main() -> None:
    if not TOKEN:
        raise RuntimeError(
            "Falta TELEGRAM_TOKEN en variables de entorno. "
            "Revoca el token anterior en @BotFather y exporta TELEGRAM_TOKEN."
        )

    request = HTTPXRequest(
        connect_timeout=120.0, read_timeout=120.0, write_timeout=120.0
    )
    app = Application.builder().token(TOKEN).request(request).build()

    app.add_handler(CommandHandler("start", comando_start))
    app.add_handler(CommandHandler("stop", comando_stop))
    app.add_handler(CommandHandler("mp3", comando_mp3))
    app.add_handler(CommandHandler("mp4", comando_mp4))
    app.add_handler(CallbackQueryHandler(manejar_opciones_boton))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, procesar_mensaje))

    logger.info("Bot activo...")
    app.run_polling()


if __name__ == "__main__":
    main()