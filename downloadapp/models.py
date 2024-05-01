from django.db import models

class ConvertedVideo(models.Model):
    full_url = models.URLField(max_length=200, unique=True)  # Поле для хранения полной ссылки
    accessed_at = models.DateTimeField(auto_now_add=True)
    user_ip = models.CharField(max_length=20, blank=True, null=True)