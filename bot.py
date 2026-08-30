import os
import re
import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
)
from telegram.request import HTTPXRequest
from yt_dlp import YoutubeDL

TOKEN = '8755717151:AAGHVZOBRt1sOkq0R7b3pE_-2Cgh1673ef8'
MAX_FILE_SIZE = 50 * 1024 * 1024 

user_cancel_flags = {}

def limpiar_titulo(titulo: str, artista: str) -> str:
    nombre = re.sub(r'[\(\[\{].*?[\)\]\}]', '', titulo)
    basura = r'\b(official|video|clip|lyrics|lyric|audio|visualizer|hd|4k|music|track|official video|music video|full audio)\b'
    nombre = re.sub(basura, '', nombre, flags=re.IGNORECASE)
    if artista and artista != "Artista Desconocido":
        nombre = re.sub(re.escape(artista), '', nombre, flags=re.IGNORECASE)
    nombre = re.sub(r'[^\w\s-]', '', nombre)
    return " ".join(nombre.split()).strip() or "Cancion"

def progress_hook(d, user_id):
    if user_cancel_flags.get(user_id, False):
        raise Exception("DESCARGA_CANCELADA_POR_USUARIO")

def obtener_links_playlist_o_video(url_o_texto: str) -> list[str]:
    if 'playlist' in url_o_texto or 'list=' in url_o_texto:
        ydl_opts = {'extract_flat': True, 'quiet': True, 'extractor_args': {'youtube': {'player_client': ['android', 'web']}}}
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url_o_texto, download=False)
            if 'entries' in info:
                return [e['url'] if e['url'].startswith('http') else f"https://www.youtube.com/watch?v={e['url']}" for e in info['entries'] if e]
    return [url_o_texto]

def descargar_media_individual(busqueda: str, tipo: str, user_id: int) -> tuple[str | None, str | None, str, str]:
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36'}
    youtube_args = {'extractor_args': {'youtube': {'player_client': ['android', 'web']}}}
    
    is_url = busqueda.startswith(('http://', 'https://'))
    query_audio = busqueda if is_url else f"ytsearch1:{busqueda} official audio"
    query_video = busqueda if is_url else f"ytsearch1:{busqueda} official music video"
    
    hook = lambda d: progress_hook(d, user_id)
    mp3_path, mp4_path, titulo_limpio, artista = None, None, "Cancion", "Artista"

    # 1. DESCARGA MP3
    if tipo in ['audio', 'ambos']:
        with YoutubeDL({'quiet': True, 'http_headers': headers, **youtube_args}) as ydl:
            info = ydl.extract_info(query_audio, download=False)
            data = info['entries'][0] if 'entries' in info else info
            titulo_limpio = limpiar_titulo(data.get('title', 'Cancion'), data.get('artist') or data.get('uploader') or "Artista Desconocido")
            artista = data.get('artist') or data.get('uploader') or "Artista Desconocido"
            url_a_bajar = data.get('webpage_url')

        temp_base = f"temp_{user_id}"
        opts_mp3 = {
            'format': 'bestaudio/best', 'outtmpl': f"{temp_base}.%(ext)s", 'writethumbnail': True, 'embedthumbnail': True, 'addmetadata': True,
            'postprocessors': [{'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3', 'preferredquality': '192'}, {'key': 'FFmpegMetadata'}, {'key': 'EmbedThumbnail'}],
            'quiet': True, 'http_headers': headers, 'progress_hooks': [hook], **youtube_args
        }
        with YoutubeDL(opts_mp3) as ydl: ydl.download([url_a_bajar])
        if os.path.exists(f"{temp_base}.mp3"):
            mp3_path = f"{titulo_limpio}.mp3"
            if os.path.exists(mp3_path): os.remove(mp3_path)
            os.rename(f"{temp_base}.mp3", mp3_path)

    # 2. DESCARGA MP4 CON ADAPTACIÓN INTELIGENTE DE CALIDAD
    if tipo in ['video', 'ambos']:
        with YoutubeDL({'quiet': True, 'http_headers': headers, **youtube_args}) as ydl:
            info = ydl.extract_info(query_video, download=False)
            data = info['entries'][0] if 'entries' in info else info
            titulo_limpio = limpiar_titulo(data.get('title', 'Cancion'), data.get('artist') or data.get('uploader') or "Artista Desconocido")
            url_a_bajar = data.get('webpage_url')

        temp_mp4 = f"temp_{user_id}.mp4"
        
        # Cascada de resoluciones: intenta 1080p, si pesa mucho baja a 720p, 480p, etc.
        calidades = [
            'bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=1080]+bestaudio/best[ext=mp4]/best',
            'bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=720]+bestaudio/best[ext=mp4]/best',
            'bestvideo[height<=480][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=480]+bestaudio/best[ext=mp4]/best',
            'bestvideo[height<=360][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=360]+bestaudio/best[ext=mp4]/best',
        ]

        for fmt in calidades:
            if os.path.exists(temp_mp4):
                os.remove(temp_mp4)

            opts_mp4 = {
                'format': fmt,
                'outtmpl': temp_mp4,
                'writethumbnail': True,
                'embedthumbnail': True,
                'addmetadata': True,
                'postprocessors': [{'key': 'FFmpegMetadata'}, {'key': 'EmbedThumbnail'}],
                'quiet': True,
                'http_headers': headers,
                'progress_hooks': [hook],
                **youtube_args
            }
            try:
                with YoutubeDL(opts_mp4) as ydl:
                    ydl.download([url_a_bajar])
            except Exception as e:
                if "DESCARGA_CANCELADA_POR_USUARIO" in str(e):
                    raise e
                continue

            # Si el video descargado pesa 48.5 MB o menos, nos quedamos con él
            if os.path.exists(temp_mp4) and os.path.getsize(temp_mp4) <= 48.5 * 1024 * 1024:
                break
            elif os.path.exists(temp_mp4):
                # Si se pasó de peso, lo borramos y la siguiente vuelta prueba con menor resolución
                os.remove(temp_mp4)

        if os.path.exists(temp_mp4):
            mp4_path = f"{titulo_limpio}.mp4"
            if os.path.exists(mp4_path): os.remove(mp4_path)
            os.rename(temp_mp4, mp4_path)

    return mp3_path, mp4_path, titulo_limpio, artista

async def comando_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    teclado = [
        [InlineKeyboardButton("🎵 Solo Audio (MP3)", callback_data='opcion_audio'), InlineKeyboardButton("🎬 Solo Video (MP4)", callback_data='opcion_video')],
        [InlineKeyboardButton("🎵🎬 Ambos", callback_data='opcion_ambos')]
    ]
    await update.message.reply_text("¡Qué onda! 👋 Selecciona tu formato por defecto:", reply_markup=InlineKeyboardMarkup(teclado))

async def comando_stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_cancel_flags[user_id] = True
    await update.message.reply_text("⛔ Cancelando proceso...")

async def manejar_opciones_boton(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data['formato'] = query.data.replace('opcion_', '')
    await query.edit_message_text(
        f"✅ Modo por defecto: *{context.user_data['formato'].upper()}*\n\n"
        f"💡 _Tip: Puedes forzar un formato temporal usando `/mp3 canción` o `/mp4 canción` sin cambiar esta preferencia._",
        parse_mode='Markdown'
    )

async def ejecutar_descarga(update: Update, context: ContextTypes.DEFAULT_TYPE, texto_busqueda: str, formato_forzado: str = None):
    user_id = update.effective_user.id
    user_cancel_flags[user_id] = False
    
    formato = formato_forzado or context.user_data.get('formato', 'ambos')
    msg_estado = await update.message.reply_text(f"🔍 Analizando ({formato.upper()})...")

    links = obtener_links_playlist_o_video(texto_busqueda)[:18]
    total = len(links)

    for i, link in enumerate(links, 1):
        if user_cancel_flags.get(user_id): break
        try:
            await msg_estado.edit_text(f"📥 Descargando [{i}/{total}] ({formato.upper()})...")
            mp3, mp4, titulo, artista = descargar_media_individual(link, formato, user_id)
            await msg_estado.edit_text(f"📤 Subiendo [{i}/{total}]: {titulo}")
            
            if mp3 and os.path.exists(mp3):
                if os.path.getsize(mp3) > MAX_FILE_SIZE: await update.message.reply_text(f"⚠️ {titulo}.mp3 excede los 50MB de Telegram.")
                else: await update.message.reply_audio(audio=open(mp3, 'rb'), title=titulo, performer=artista, caption=f"🎵 {titulo}")
            if mp4 and os.path.exists(mp4):
                if os.path.getsize(mp4) > MAX_FILE_SIZE: await update.message.reply_text(f"⚠️ {titulo}.mp4 no se pudo optimizar a menos de 50MB.")
                else: await update.message.reply_video(video=open(mp4, 'rb'), caption=f"🎬 {titulo}")
        except Exception as e: await update.message.reply_text(f"❌ Error en [{i}]: {e}")
        finally:
            if mp3 and os.path.exists(mp3): os.remove(mp3)
            if mp4 and os.path.exists(mp4): os.remove(mp4)
            
    await msg_estado.edit_text("✅ ¡Proceso finalizado!")

async def procesar_mensaje(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await ejecutar_descarga(update, context, update.message.text)

async def comando_mp3(update: Update, context: ContextTypes.DEFAULT_TYPE):
    texto = " ".join(context.args) if context.args else ""
    if not texto and update.message.reply_to_message and update.message.reply_to_message.text:
        texto = update.message.reply_to_message.text

    if not texto:
        await update.message.reply_text("⚠️ Pon la canción o enlace después del comando.\n\nEjemplo: `/mp3 Shakira Soltera`", parse_mode='Markdown')
        return

    await ejecutar_descarga(update, context, texto, formato_forzado='audio')

async def comando_mp4(update: Update, context: ContextTypes.DEFAULT_TYPE):
    texto = " ".join(context.args) if context.args else ""
    if not texto and update.message.reply_to_message and update.message.reply_to_message.text:
        texto = update.message.reply_to_message.text

    if not texto:
        await update.message.reply_text("⚠️ Pon la canción o enlace después del comando.\n\nEjemplo: `/mp4 Shakira Soltera`", parse_mode='Markdown')
        return

    await ejecutar_descarga(update, context, texto, formato_forzado='video')

def main():
    request = HTTPXRequest(connect_timeout=120.0, read_timeout=120.0, write_timeout=120.0)
    app = Application.builder().token(TOKEN).request(request).build()
    
    app.add_handler(CommandHandler("start", comando_start))
    app.add_handler(CommandHandler("stop", comando_stop))
    app.add_handler(CommandHandler("mp3", comando_mp3))
    app.add_handler(CommandHandler("mp4", comando_mp4))
    
    app.add_handler(CallbackQueryHandler(manejar_opciones_boton))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, procesar_mensaje))
    
    print("Bot activo (Video en Full HD con ajuste dinámico a 50MB)...")
    app.run_polling()

if __name__ == '__main__':
    main()