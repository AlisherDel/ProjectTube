from django.shortcuts import render, redirect
from django.http import FileResponse
from urllib.parse import urlparse, parse_qs
from .models import ConvertedVideo
from django.utils import timezone
from django.conf import settings
import yt_dlp
import os
from moviepy.editor import VideoFileClip, AudioFileClip

def get_client_ip(request):
    """Получение IP-адреса клиента из запроса"""
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        ip = x_forwarded_for.split(",")[0]
    else:
        ip = request.META.get("REMOTE_ADDR")
    return ip

def download_video(request):
    itag = request.GET.get("itag")
    video_id = request.GET.get("v")

    if video_id:
        full_url = f"/?v={video_id}"  # Формируем ссылку
        # Сохраняем или обновляем информацию о ссылке
        ConvertedVideo.objects.update_or_create(
            full_url=full_url,
            defaults={"accessed_at": timezone.now(), "user_ip": get_client_ip(request)},
        )
        url = f"https://www.youtube.com/watch?v={video_id}"
    else:
        url = request.GET.get("url")
        if not url:
            return render(request, "download_form.html")

        # Проверяем наличие подходящего хоста и пути URL.
        parsed_url = urlparse(url)
        domain = parsed_url.netloc
        path = parsed_url.path

        # Поддержка стандартных ссылок YouTube, коротких ссылок и ссылок на shorts
        if domain in ["www.youtube.com", "youtube.com"] and "watch" in path:
            video_id = parse_qs(parsed_url.query).get("v", [None])[0]
        elif domain == "youtu.be":
            video_id = path.split("/")[1]
        elif "shorts" in path:
            video_id = path.split("/")[-1]
        elif domain == "www.youtubekids.com":
            video_id = parse_qs(parsed_url.query).get("v", [None])[0]
        elif domain == "music.youtube.com":
            video_id = parse_qs(parsed_url.query).get("v", [None])[0]

        if not video_id:
            context = {
                "error": "Пожалуйста, введите правильную ссылку на видео YouTube."
            }
            return render(request, "download_form.html", context)

        # Перенаправляем на URL с сокращённым параметром
        redirect_url = f"/?v={video_id}"
        if itag:
            redirect_url += f"&itag={itag}"
        return redirect(redirect_url)

    try:
        ydl_opts = {
            "format": f"{itag}" if itag else "best",
            "outtmpl": settings.MEDIA_ROOT + "/%(extractor)s/%(id)s/%(title)s.%(ext)s",
            "noplaylist": True,
            "quiet": True,
            "proxy": 'socks5://delihassanov:znVouWiMfZ@45.134.15.145:50101',
            "geo_bypass": True,
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info_dict = ydl.extract_info(url, download=False)
            title = info_dict.get('title', None)
            thumbnail_url = info_dict.get('thumbnail', None)
            formats = info_dict.get('formats', None)

            if not formats:
                context = {"error": "Не удалось получить форматы для этого видео."}
                return render(request, "download_form.html", context)

            # Фильтрация форматов по типу файла и размеру файла
            video_formats = [
                f
                for f in formats
                if f.get("vcodec") != "none"
                and f.get("ext") == "mp4"
                and f.get("filesize") is not None
                and f.get("filesize") > 0
            ]
            audio_formats = [
                f
                for f in formats
                if f.get("acodec") != "none"
                and f.get("vcodec") == "none"
                and f.get("ext") in ["m4a", "webm"]
            ]

            # Логирование для отладки
            print(f"Video formats: {video_formats}")
            print(f"Audio formats: {audio_formats}")

            # Удаление дублирующихся разрешений
            unique_video_formats = []
            seen_resolutions = set()
            for vf in video_formats:
                resolution = vf.get("resolution")
                if resolution not in seen_resolutions:
                    seen_resolutions.add(resolution)
                    unique_video_formats.append(vf)

            if not unique_video_formats:
                context = {"error": "Нет доступных видеоформатов для этого видео."}
                return render(request, "download_form.html", context)

            if itag:
                selected_format = next(
                    (f for f in formats if f["format_id"] == itag), None
                )
                if selected_format:
                    # Определяем путь для сохранения в зависимости от типа контента
                    if selected_format.get("vcodec") != "none":
                        ydl_opts["outtmpl"] = (
                            settings.MEDIA_ROOT + "/uploads/%(title)s.%(ext)s"
                        )
                    else:
                        ydl_opts["outtmpl"] = (
                            settings.MEDIA_ROOT + "/audio/%(title)s.%(ext)s"
                        )

                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        # Скачиваем видео или аудио
                        ydl.download([url])
                        filename = ydl.prepare_filename(info_dict)

                        if selected_format.get("vcodec") != "none":
                            # Это видео, загружаем аудиодорожку
                            audio_format = audio_formats[0] if audio_formats else None
                            if audio_format:
                                audio_itag = audio_format["format_id"]
                                audio_url = f"{url}&itag={audio_itag}"
                                audio_filename = os.path.splitext(filename)[0] + ".m4a"
                                ydl_opts["format"] = f"{audio_itag}"
                                ydl_opts["outtmpl"] = audio_filename
                                with yt_dlp.YoutubeDL(ydl_opts) as ydl_audio:
                                    ydl_audio.download([audio_url])

                                # Объединение видео и аудио
                                if os.path.exists(filename) and os.path.exists(audio_filename):
                                    video_clip = VideoFileClip(filename)
                                    audio_clip = AudioFileClip(audio_filename)
                                    final_clip = video_clip.set_audio(audio_clip)
                                    final_filename = os.path.splitext(filename)[0] + "_final.mp4"
                                    final_clip.write_videofile(
                                        final_filename,
                                        codec="libx264",
                                        audio_codec="aac",
                                    )
                                    video_clip.close()
                                    audio_clip.close()
                                    os.remove(filename)
                                    os.remove(audio_filename)

                                    if os.path.exists(final_filename):
                                        response = FileResponse(
                                            open(final_filename, "rb"),
                                            as_attachment=True,
                                            filename=os.path.basename(final_filename),
                                        )
                                        return response
                        else:
                            # Это аудио, конвертируем в mp3
                            if selected_format.get("ext") == "m4a":
                                mp3_filename = os.path.splitext(filename)[0] + ".mp3"
                                audio = AudioFileClip(filename)
                                audio.write_audiofile(mp3_filename, codec="mp3")
                                audio.close()
                                os.remove(filename)  # Удаляем оригинальный m4a файл
                                filename = mp3_filename
                            if os.path.exists(filename):
                                response = FileResponse(
                                    open(filename, "rb"),
                                    as_attachment=True,
                                    filename=os.path.basename(filename),
                                )
                                return response

            # Удаление дубликатов аудиоформатов
            unique_audio_formats = []
            seen_audio_formats = set()
            for af in audio_formats:
                key = (af.get("abr"), af.get("ext"))
                if key not in seen_audio_formats:
                    seen_audio_formats.add(key)
                    unique_audio_formats.append(af)

            # Сортировка аудиоформатов по типу файла и битрейту
            unique_audio_formats.sort(key=lambda x: (x.get("ext"), x.get("abr")))

            # Фильтрация для оставления только одного формата mp3 и одного формата webm с наивысшим качеством
            highest_quality_audio = []
            for ext in ["m4a", "webm"]:
                highest_quality = max(
                    (f for f in unique_audio_formats if f["ext"] == ext),
                    key=lambda x: x["filesize"],
                    default=None,
                )
                if highest_quality:
                    highest_quality_audio.append(highest_quality)

            stream_info = [
                {
                    "itag": f["format_id"],
                    "resolution": f.get("resolution"),
                    "mime_type": f["ext"],
                    "file_type": f["ext"],
                    "filesize": f.get(
                        "filesize", "N/A"
                    ),  # Используем 'N/A', если 'filesize' отсутствует
                }
                for f in unique_video_formats
            ]
            audio_stream_info = [
                {
                    "itag": f["format_id"],
                    "abr": f.get("abr"),
                    "mime_type": "mp3" if f["ext"] == "m4a" else f["ext"],
                    "file_type": "mp3" if f["ext"] == "m4a" else f["ext"],
                    "filesize": f.get(
                        "filesize", "N/A"
                    ),  # Используем 'N/A', если 'filesize' отсутствует
                }
                for f in highest_quality_audio
            ]

            context = {
                "url": url,
                "title": title,
                "thumbnail_url": thumbnail_url,
                "streams": stream_info,
                "audio_streams": audio_stream_info,
            }
            return render(request, "download_form.html", context)

    except yt_dlp.utils.DownloadError as e:
        context = {
            "error": "Произошла ошибка, которая препятствует доступу к видео. Пожалуйста, попробуйте позже или с другим видео."
        }
        return render(request, "download_form.html", context)
    except Exception as e:
        context = {"error": f"Произошла ошибка: {e}"}
        return render(request, "download_form.html", context)
