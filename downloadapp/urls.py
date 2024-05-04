from django.urls import path
from .views import download_video
from django.views.static import serve
from django.conf import settings
from django.conf.urls.static import static

from django.contrib.sitemaps.views import sitemap
from .sitemaps import StaticViewSitemap, VideoSitemap

sitemaps = {
    "static": StaticViewSitemap,
    "videos": VideoSitemap,
}

urlpatterns = [
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap"),
    path("", download_video, name="download_video"),
    # Добавляем путь для robots.txt
    path(
        "robots.txt",
        serve,
        {"path": "robots.txt", "document_root": settings.STATIC_ROOT},
    ),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
