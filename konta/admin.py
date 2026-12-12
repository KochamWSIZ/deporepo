from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import BlokadaUzytkownika, LogAudytu, Obserwacja, Uzytkownik, ZaproszenieDoZnajomych, Znajomosc


@admin.register(Uzytkownik)
class UzytkownikAdmin(UserAdmin):
    list_display = ("username", "email", "rola", "profil_publiczny", "is_active")
    fieldsets = UserAdmin.fieldsets + (
        ("Portal społecznościowy", {"fields": ("rola", "avatar", "opis", "miasto", "data_urodzenia", "profil_publiczny", "zablokowany_do", "blokada_stala", "blokada_powod")}),
    )


admin.site.register(Znajomosc)
admin.site.register(ZaproszenieDoZnajomych)
admin.site.register(BlokadaUzytkownika)
admin.site.register(Obserwacja)
admin.site.register(LogAudytu)
