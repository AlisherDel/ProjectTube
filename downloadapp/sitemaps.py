from django.contrib.sitemaps import Sitemap
from django.urls import reverse
from .models import ConvertedVideo

# Карта сайта страницы загрузки видео
class StaticViewSitemap(Sitemap):
    protocol = "https"
    changefreq = "weekly"
    priority = 0.5

    def items(self):
        return ["download_video"]

    def location(self, item):
        return reverse(item)

# Карта сайта страниц из базы данных
class VideoSitemap(Sitemap):
    protocol = "https"
    changefreq = "weekly"
    priority = 0.6

    def items(self):
        return ConvertedVideo.objects.all()

    def location(self, obj):
        # Если full_url хранит относительный путь
        # return obj.full_url

        # Если full_url хранит полный URL с http, заменяем на https
        return obj.full_url.replace("http://", "https://")
