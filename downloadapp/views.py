from django.shortcuts import render, redirect
from django.http import FileResponse
from urllib.parse import urlparse, parse_qs
from .models import ConvertedVideo
from django.utils import timezone
from django.conf import settings
from django.utils.text import slugify
import yt_dlp
import os
import subprocess
import threading
import uuid
import time

def get_client_ip(request):
    """Получение IP-адреса клиента из запроса"""
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        ip = x_forwarded_for.split(",")[0]
    else:
        ip = request.META.get("REMOTE_ADDR")
    return ip

def get_audio_codec(file_path):
    """Определение аудио кодека файла с помощью ffprobe"""
    command = [
        'ffprobe',
        '-v', 'error',
        '-select_streams', 'a:0',
        '-show_entries', 'stream=codec_name',
        '-of', 'default=noprint_wrappers=1:nokey=1',
        file_path
    ]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    codec = result.stdout.decode().strip()
    return codec

def delayed_remove(filename, delay=60):
    """Удаление файла с задержкой"""
    time.sleep(delay)
    if os.path.exists(filename):
        os.remove(filename)

def download_video(request):
    itag = request.GET.get("itag")
    if itag is not None:
        itag = str(itag)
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
            video_id = path.strip("/")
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
        # Создание директорий, если они не существуют
        uploads_dir = os.path.join(settings.MEDIA_ROOT, "uploads")
        audio_dir = os.path.join(settings.MEDIA_ROOT, "audio")
        os.makedirs(uploads_dir, exist_ok=True)
        os.makedirs(audio_dir, exist_ok=True)

        # Общие опции для yt_dlp (используются только для извлечения информации)
        ydl_opts_info = {
            "outtmpl": os.path.join(settings.MEDIA_ROOT, "%(id)s_%(format_id)s.%(ext)s"),
            "noplaylist": True,
            "quiet": True,
            "geo_bypass": True,
        }

        with yt_dlp.YoutubeDL(ydl_opts_info) as ydl:
            info_dict = ydl.extract_info(url, download=False)
            title = info_dict.get('title', None)
            thumbnail_url = info_dict.get('thumbnail', None)
            formats = info_dict.get('formats', None)

            if not formats:
                context = {"error": "Не удалось получить форматы для этого видео."}
                return render(request, "download_form.html", context)

            # Фильтрация видеоформатов
            video_formats = [
                f for f in formats
                if f.get("vcodec") != "none"
                and f.get("ext") in ["mp4", "webm"]
                and f.get("filesize") is not None
                and f.get("filesize") > 0
                and not (f.get("ext") == "webm" and f.get("height", 0) > 1080)
            ]

            # Фильтрация аудиоформатов
            audio_formats = [
                f for f in formats
                if f.get("acodec") != "none"
                and f.get("vcodec") == "none"
                and f.get("filesize") is not None
                and f.get("filesize") > 0
            ]

            # Удаление дублирующихся разрешений
            unique_video_formats = []
            seen_resolutions = set()
            for vf in video_formats:
                resolution = vf.get("height")
                if resolution not in seen_resolutions:
                    seen_resolutions.add(resolution)
                    unique_video_formats.append(vf)

            # Сортировка видеоформатов по разрешению
            unique_video_formats.sort(key=lambda x: x.get("height", 0), reverse=True)

            if not unique_video_formats:
                context = {"error": "Нет доступных видеоформатов для этого видео."}
                return render(request, "download_form.html", context)

            if itag:
                # Преобразуем itag в строку для корректного сравнения
                itag = str(itag)

                selected_format = next(
                    (f for f in formats if str(f["format_id"]) == itag), None
                )

                if not selected_format:
                    context = {"error": "Выбранный формат недоступен для этого видео."}
                    return render(request, "download_form.html", context)

                # Генерируем уникальный идентификатор для имени файла
                unique_id = uuid.uuid4().hex[:8]
                safe_title = f"{slugify(title)}_{unique_id}" or "video"

                if selected_format.get("vcodec") != "none":
                    # Видео формат (может содержать аудио или нет)
                    # Выбираем лучший аудиоформат с кодеком AAC, если возможно
                    aac_audio_formats = [f for f in audio_formats if 'aac' in f.get('acodec', '')]

                    if aac_audio_formats:
                        best_audio_format = max(aac_audio_formats, key=lambda x: x.get('abr', 0))
                    elif audio_formats:
                        best_audio_format = max(audio_formats, key=lambda x: x.get('abr', 0))
                    else:
                        context = {"error": "Нет доступных аудиоформатов для этого видео."}
                        return render(request, "download_form.html", context)

                    best_audio_itag = best_audio_format['format_id']

                    # Опции для скачивания видео
                    video_ydl_opts = {
                        "outtmpl": os.path.join(uploads_dir, f"{unique_id}_%(id)s_%(format_id)s.%(ext)s"),
                        "noplaylist": True,
                        "quiet": True,
                        "geo_bypass": True,
                        'format': itag,
                    }

                    # Опции для скачивания аудио
                    audio_ydl_opts = {
                        "outtmpl": os.path.join(audio_dir, f"{unique_id}_%(id)s_%(format_id)s.%(ext)s"),
                        "noplaylist": True,
                        "quiet": True,
                        "geo_bypass": True,
                        'format': best_audio_itag,
                    }

                    # Переменные для хранения имён файлов
                    video_filename = None
                    audio_filename = None

                    # Функции для скачивания видео и аудио
                    def download_video_part():
                        nonlocal video_filename
                        try:
                            with yt_dlp.YoutubeDL(video_ydl_opts) as ydl_video:
                                result = ydl_video.extract_info(url, download=True)
                                ext = result.get('ext', 'mp4')
                                video_filename = os.path.join(uploads_dir, f"{unique_id}_{result['id']}_{result['format_id']}.{ext}")
                                print(f"Downloaded video filename: {video_filename}")
                        except Exception as e:
                            print(f"Error downloading video: {e}")
                            raise

                    def download_audio_part():
                        nonlocal audio_filename
                        try:
                            with yt_dlp.YoutubeDL(audio_ydl_opts) as ydl_audio:
                                result = ydl_audio.extract_info(url, download=True)
                                ext = result.get('ext', 'm4a')
                                audio_filename = os.path.join(audio_dir, f"{unique_id}_{result['id']}_{result['format_id']}.{ext}")
                                print(f"Downloaded audio filename: {audio_filename}")
                        except Exception as e:
                            print(f"Error downloading audio: {e}")
                            raise

                    # Проверяем, есть ли аудио в выбранном видеоформате
                    if selected_format.get("acodec") == "none":
                        # Скачиваем видео и аудио в параллельных потоках
                        try:
                            video_thread = threading.Thread(target=download_video_part)
                            audio_thread = threading.Thread(target=download_audio_part)
                            video_thread.start()
                            audio_thread.start()
                            video_thread.join()
                            audio_thread.join()
                        except Exception as e:
                            context = {"error": f"Ошибка при скачивании видео или аудио: {e}"}
                            return render(request, "download_form.html", context)

                        # Логирование для отладки
                        print(f"video_filename: {video_filename}")
                        print(f"audio_filename: {audio_filename}")

                        # Проверяем, что файлы скачаны и не пусты
                        if not video_filename or not os.path.exists(video_filename) or os.path.getsize(video_filename) == 0:
                            context = {"error": "Видео файл не был скачан или повреждён."}
                            return render(request, "download_form.html", context)

                        if not audio_filename or not os.path.exists(audio_filename) or os.path.getsize(audio_filename) == 0:
                            context = {"error": "Аудио файл не был скачан или повреждён."}
                            return render(request, "download_form.html", context)

                        # Определяем кодек аудио файла
                        audio_codec = get_audio_codec(audio_filename)
                        print(f"Audio codec: {audio_codec}")

                        # Проверяем, совместим ли аудио кодек с контейнером MP4
                        if audio_codec in ['aac', 'mp3']:
                            audio_codec_option = 'copy'
                        else:
                            audio_codec_option = 'aac'

                        # Объединяем видео и аудио
                        final_filename = os.path.join(uploads_dir, f"{safe_title}_{itag}.mp4")
                        command = [
                            'ffmpeg',
                            '-y',
                            '-v', 'error',
                            '-i', video_filename,
                            '-i', audio_filename,
                            '-map', '0:v:0',
                            '-map', '1:a:0',
                            '-c:v', 'copy',
                            '-c:a', audio_codec_option,
                            final_filename
                        ]
                        process = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                        if process.returncode != 0:
                            ffmpeg_error = process.stderr.decode()
                            print(f"FFmpeg error: {ffmpeg_error}")
                            context = {"error": f"Ошибка при объединении видео и аудио: {ffmpeg_error}"}
                            return render(request, "download_form.html", context)

                        # Удаляем исходные файлы с задержкой
                        threading.Thread(target=delayed_remove, args=(video_filename,)).start()
                        threading.Thread(target=delayed_remove, args=(audio_filename,)).start()
                    else:
                        # Видео уже содержит аудио
                        try:
                            download_video_part()
                        except Exception as e:
                            context = {"error": f"Ошибка при скачивании видео: {e}"}
                            return render(request, "download_form.html", context)

                        final_filename = os.path.join(uploads_dir, f"{safe_title}_{itag}.mp4")
                        # Переименовываем скачанный файл, если необходимо
                        if video_filename and video_filename != final_filename:
                            os.rename(video_filename, final_filename)

                        # Удаляем исходный файл с задержкой
                        threading.Thread(target=delayed_remove, args=(video_filename,)).start()

                    # Отправляем файл пользователю
                    if final_filename and os.path.exists(final_filename):
                        response = FileResponse(
                            open(final_filename, "rb"),
                            as_attachment=True,
                            filename=os.path.basename(final_filename),
                        )
                        # Удаляем файл после отправки с задержкой
                        threading.Thread(target=delayed_remove, args=(final_filename,)).start()
                        return response
                    else:
                        context = {"error": "Не удалось обработать видео."}
                        return render(request, "download_form.html", context)

                elif selected_format.get("acodec") != "none" and selected_format.get("vcodec") == "none":
                    # Аудио формат
                    unique_id = uuid.uuid4().hex[:8]
                    safe_title = f"{slugify(title)}_{unique_id}" or "audio"

                    audio_ydl_opts = {
                        "outtmpl": os.path.join(audio_dir, f"{unique_id}_%(id)s_%(format_id)s.%(ext)s"),
                        "noplaylist": True,
                        "quiet": True,
                        "geo_bypass": True,
                        'format': itag,
                    }
                    try:
                        with yt_dlp.YoutubeDL(audio_ydl_opts) as ydl_audio:
                            result = ydl_audio.extract_info(url, download=True)
                            ext = result.get('ext', 'm4a')
                            audio_filename = os.path.join(audio_dir, f"{unique_id}_{result['id']}_{result['format_id']}.{ext}")
                            print(f"Downloaded audio filename: {audio_filename}")
                    except Exception as e:
                        context = {"error": f"Ошибка при скачивании аудио: {e}"}
                        return render(request, "download_form.html", context)

                    if not audio_filename or not os.path.exists(audio_filename) or os.path.getsize(audio_filename) == 0:
                        context = {"error": "Аудио файл не был скачан или повреждён."}
                        return render(request, "download_form.html", context)

                    # Проверяем, нужно ли конвертировать в mp3
                    if selected_format['ext'] == 'm4a':
                        mp3_filename = os.path.join(audio_dir, f"{safe_title}_{itag}.mp3")
                        command = [
                            'ffmpeg',
                            '-y',
                            '-v', 'error',
                            '-i', audio_filename,
                            '-c:a', 'libmp3lame',
                            mp3_filename
                        ]
                        process = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                        if process.returncode != 0:
                            ffmpeg_error = process.stderr.decode()
                            print(f"FFmpeg error: {ffmpeg_error}")
                            context = {"error": f"Ошибка при конвертации аудио в mp3: {ffmpeg_error}"}
                            return render(request, "download_form.html", context)

                        os.remove(audio_filename)
                        audio_filename = mp3_filename
                    else:
                        # Для других форматов (например, webm), переименовываем файл с использованием safe_title
                        new_audio_filename = os.path.join(audio_dir, f"{safe_title}_{itag}.{selected_format['ext']}")
                        if audio_filename and audio_filename != new_audio_filename:
                            os.rename(audio_filename, new_audio_filename)
                            audio_filename = new_audio_filename

                    # Отправляем аудио пользователю
                    if audio_filename and os.path.exists(audio_filename):
                        response = FileResponse(
                            open(audio_filename, "rb"),
                            as_attachment=True,
                            filename=os.path.basename(audio_filename),
                        )
                        # Удаляем файл после отправки с задержкой
                        threading.Thread(target=delayed_remove, args=(audio_filename,)).start()
                        return response
                    else:
                        context = {"error": "Не удалось скачать аудио."}
                        return render(request, "download_form.html", context)
                else:
                    context = {"error": "Выбранный формат недоступен."}
                    return render(request, "download_form.html", context)
            else:
                # Если itag не указан, отображаем список доступных форматов
                # Удаление дублирующихся аудиоформатов
                unique_audio_formats = []
                seen_audio_formats = set()
                for af in audio_formats:
                    key = (af.get("abr"), af.get("ext"))
                    if key not in seen_audio_formats:
                        seen_audio_formats.add(key)
                        unique_audio_formats.append(af)

                # Сортировка аудиоформатов по битрейту
                unique_audio_formats.sort(key=lambda x: x.get("abr", 0), reverse=True)

                # Оставляем только 2 лучших формата webm
                webm_audio_formats = [f for f in unique_audio_formats if f["ext"] == "webm"]
                top_2_webm_formats = webm_audio_formats[:2]

                # Объединяем обратно с остальными аудиоформатами (например, m4a)
                other_audio_formats = [f for f in unique_audio_formats if f["ext"] != "webm"]
                unique_audio_formats = top_2_webm_formats + other_audio_formats

                # Подготовка информации о потоках для отображения
                stream_info = [
                    {
                        "itag": f["format_id"],
                        "resolution": f.get("resolution") or f"{f.get('width')}x{f.get('height')}",
                        "mime_type": f["ext"],
                        "file_type": f["ext"],
                        "filesize": f.get("filesize", "N/A"),
                    }
                    for f in unique_video_formats
                ]
                audio_stream_info = [
                    {
                        "itag": f["format_id"],
                        "abr": f.get("abr"),
                        "mime_type": "mp3" if f["ext"] == "m4a" else f["ext"],
                        "file_type": "mp3" if f["ext"] == "m4a" else f["ext"],
                        "filesize": f.get("filesize", "N/A"),
                    }
                    for f in unique_audio_formats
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
            "error": "К сожалению, произошла ошибка, и доступ к видео невозможен. Пожалуйста, проверьте правильность ссылки или попробуйте выбрать другое видео."
        }
        return render(request, "download_form.html", context)
    except Exception as e:
        context = {"error": f"Произошла ошибка: {e}"}
        return render(request, "download_form.html", context)
