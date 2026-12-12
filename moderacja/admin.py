from django.contrib import admin

from .models import HistoriaModeracji, Zgloszenie

admin.site.register(Zgloszenie)
admin.site.register(HistoriaModeracji)
