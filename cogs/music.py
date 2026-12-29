from ..core import access as access8
import logging
import discord as d
import asyncio


class Track(d.AudioSource):
    def __init__(self, data):
        import miniaudio

        self.data = data
        self.frames = miniaudio.stream_memory(
            data, sample_rate=48000, frames_to_read=960
        )

    def read(self):
        chunk = next(self.frames, None)
        return chunk.tobytes().ljust(3840, b"\0") if chunk else b""

    def cleanup(self):
        self.frames.close()


from urllib.parse import urlsplit
from pathlib import Path
import ipaddress, socket, os, shutil, subprocess
from typing import Optional

hosts = {
    "youtube.com",
    "www.youtube.com",
    "music.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "soundcloud.com",
    "on.soundcloud.com",
    "m.soundcloud.com",
    "www.soundcloud.com",
    "vk.com",
    "m.vk.com",
    "vkvideo.ru",
    "www.vkvideo.ru",
    "music.yandex.ru",
    "music.yandex.kz",
    "music.yandex.by",
    "music.yandex.com",
    "vimeo.com",
    "www.vimeo.com",
    "bandcamp.com",
    "www.mixcloud.com",
    "rutube.ru",
}


def query(text):
    text = text.strip()
    if not text or len(text) > 500 or any(x in text for x in ("\r", "\n", "\\")):
        raise ValueError("Укажите ссылку или название трека.")
    if "://" not in text:
        return "ytsearch1:" + text
    u = urlsplit(text)
    if (
        u.scheme != "https"
        or u.port not in (443, None)
        or u.username != None
        or not (u.hostname in hosts or (u.hostname or "").endswith(".bandcamp.com"))
    ):
        raise ValueError(
            "Нужна публичная HTTPS-ссылка поддерживаемой площадки или название песни."
        )
    if u.hostname.startswith("music.yandex.") and "/album/" not in u.path:
        raise ValueError(
            "Укажите ссылку Яндекс Музыки вида /album/…/track/… или название песни."
        )
    return text


def ffmpeg():
    if os.name == "nt" and Path("runtime/imageio_ffmpeg/binaries").is_dir():
        return str(
            next(Path("runtime/imageio_ffmpeg/binaries").glob("ffmpeg*.exe")).resolve()
        )
    import imageio_ffmpeg
    return shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()


class Quiet:
    def debug(self, *a, **kw):
        logging.debug("Получено диагностическое событие медиаплеера")

    error = warning = debug


def resolve(text):
    import yt_dlp

    source = query(text)
    opts = dict(
        quiet=True,
        logger=Quiet(),
        noplaylist=True,
        playlistend=1,
        format="bestaudio/best",
        socket_timeout=10,
        retries=1,
        extractor_retries=1,
        cachedir=False,
        enable_file_urls=False,
        allowed_extractors=["default", "-generic"],
        js_runtimes=(
            {"node": {"path": str(Path("tools/node.exe").resolve())}}
            if os.name == "nt" and Path("tools/node.exe").is_file()
            else {"node": {}}
        ),
    )
    with yt_dlp.YoutubeDL(opts) as y:
        data = y.extract_info(source, download=False)
        if data and "entries" in data:
            data = next((x for x in data["entries"] if x), None)
    if not data or data.get("has_drm"):
        raise ValueError("Нет открытого аудиопотока.")
    url = data.get("url", "")
    p = urlsplit(url)
    if (
        p.scheme not in ("http", "https")
        or not p.hostname
        or p.username != None
        or p.port not in (None, 80, 443)
    ):
        raise ValueError("Неподдерживаемый поток.")
    if not all(
        ipaddress.ip_address(a[4][0]).is_global
        for a in socket.getaddrinfo(p.hostname, 443)
    ):
        raise ValueError("Неподдерживаемый адрес.")
    return url, str(data.get("title") or "Музыка")[:140]


playing = asyncio.Lock()


def register(tree, allowed):
    @tree.command(
        name="play",
        description="Название песни, публичная ссылка на трек или аудиофайл",
    )
    @d.app_commands.describe(
        query="Название или HTTPS-ссылка на один трек",
        audio="Можно вместо ссылки прикрепить файл",
    )
    async def play(
        i: d.Interaction,
        query: Optional[str] = None,
        audio: Optional[d.Attachment] = None,
    ):
        await i.response.defer(ephemeral=True, thinking=True)
        say = i.followup.send
        access8.authorize(access8.state, i, "play")
        if not allowed(i):
            return await say("Зайдите в голосовой канал «Музыка».")
        if bool(query) == bool(audio):
            return await say(
                "Укажите название или ссылку в query либо один файл в audio."
            )
        if playing.locked():
            return await say("Уже загружаю другой трек.")
        async with playing:
            vc = i.guild.voice_client
            src = None
            if vc and (vc.is_playing() or vc.is_paused()):
                return await say("Уже играет трек. Нажмите «Остановить» в чате канала.")
            try:
                if audio:
                    if (
                        audio.size > 12 * 1024 * 1024
                        or not audio.filename.lower().endswith(
                            (".mp3", ".wav", ".flac", ".ogg")
                        )
                    ):
                        return await say(
                            "Поддерживаются MP3, WAV, FLAC и OGG до 12 МБ."
                        )
                    name = audio.filename
                    src = await asyncio.to_thread(Track, await audio.read())
                else:
                    url, name = await asyncio.wait_for(
                        asyncio.to_thread(resolve, query), 60
                    )
                if not allowed(i):
                    return await say("Нужно оставаться в «Музыке».")
                access8.authorize(access8.state, i, "play")
                vc = i.guild.voice_client
                if vc and (vc.channel != i.user.voice.channel or vc.is_playing() or vc.is_paused()):
                    return await say("Голосовое подключение занято. Завершите предыдущую сессию.")
                if not vc:
                    vc = await i.user.voice.channel.connect(self_deaf=True)
                    if not allowed(i) or i.user.voice.channel != vc.channel:
                        await vc.disconnect()
                        return await say("Голосовой канал изменился. Повторите команду.")
                if not audio:
                    src = d.FFmpegPCMAudio(
                        url,
                        executable=ffmpeg(),
                        before_options="-nostdin -protocol_whitelist https,http,tcp,tls,crypto -rw_timeout 15000000",
                        options="-vn",
                        stderr=subprocess.DEVNULL,
                    )
                vc.play(src)
                src = None
                await say("Воспроизведение · " + d.utils.escape_markdown(name))
            except TimeoutError:
                await say(
                    "За отведённое время трек не загрузился. Повторите запрос или выберите другой источник."
                )
            except d.Forbidden:
                await say(
                    "Discord запретил подключение. Проверьте права бота подключаться и говорить в «Музыке»."
                )
            except ValueError as ex:
                await say(str(ex)[:250])
            except Exception as exc:
                logging.warning("Музыка %s", type(exc).__name__)
                await say(
                    "Не удалось открыть трек. Проверьте доступность ссылки без входа, регион и права на голосовой канал. Попробуйте название песни."
                )
            finally:
                if src:
                    src.cleanup()
