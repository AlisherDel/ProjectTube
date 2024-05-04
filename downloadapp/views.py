from django.shortcuts import render, redirect
from pytube import YouTube
from django.http import HttpResponse, FileResponse
from urllib.parse import urlparse, parse_qs
from pytube.exceptions import AgeRestrictedError
from .models import ConvertedVideo
from django.utils import timezone
from django.conf import settings
import os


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
        yt = YouTube(url)
        if itag:
            video = yt.streams.get_by_itag(itag)
            if 'video' in video.mime_type:
                filename = video.download(output_path=settings.MEDIA_ROOT + '/uploads/')
            elif 'audio' in video.mime_type:
                filename = video.download(output_path=settings.MEDIA_ROOT + '/audio/')
            if os.path.exists(filename):
                response = FileResponse(
                    open(filename, "rb"),
                    as_attachment=True,
                    filename=video.default_filename,
                )
                return response
        stream_info = [
            {
                "itag": stream.itag,
                "resolution": stream.resolution,
                "mime_type": stream.mime_type,
                "file_type": stream.mime_type.split("/")[-1],
                "filesize": stream.filesize,
            }
            for stream in yt.streams.filter(progressive=True)
        ]
        audio_streams = yt.streams.filter(only_audio=True)
        audio_stream_info = [
            {
                "itag": stream.itag,
                "abr": stream.abr,
                "mime_type": stream.mime_type,
                "file_type": stream.mime_type.split("/")[-1],
                "filesize": stream.filesize,
            }
            for stream in audio_streams
        ]
        context = {
            "url": url,
            "title": yt.title,
            "thumbnail_url": yt.thumbnail_url,
            "streams": stream_info,
            "audio_streams": audio_stream_info,
        }
        return render(request, "download_form.html", context)
    # Обработка ошибок
    except AgeRestrictedError:
        context = {
            "error": "Произошла ошибка, которая препятствует доступу к видео. Пожалуйста, попробуйте позже или с другим видео."
        }
        return render(request, "download_form.html", context)
    except Exception as e:
        context = {"error": f"Произошла ошибка: {e}"}
        return render(request, "download_form.html", context)
