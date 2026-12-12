"""Modele aplikacji powiadomienia."""

import uuid

from django.conf import settings
from django.db import models


class PowiadomienieQuerySet(models.QuerySet):
    def widoczne_dla(self, user):
        if not user or not user.is_authenticated:
            return self.none()
        return self.filter(odbiorca=user)


class Powiadomienie(models.Model):
    class Typ(models.TextChoices):
        ZAPROSZENIE = "zaproszenie", "Zaproszenie do znajomych"
        AKCEPTACJA = "akceptacja", "Akceptacja zaproszenia"
        KOMENTARZ = "komentarz", "Nowy komentarz"
        POLUBIENIE = "polubienie", "Nowa reakcja"
        WIADOMOSC = "wiadomosc", "Nowa wiadomość"
        GRUPA = "grupa", "Aktywność w grupie"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    odbiorca = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="powiadomienia"
    )
    nadawca = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="wyslane_powiadomienia",
    )
    typ = models.CharField(max_length=20, choices=Typ.choices)
    tresc = models.CharField(max_length=255)
    link = models.CharField(max_length=255, blank=True)
    przeczytane = models.BooleanField(default=False)
    utworzono = models.DateTimeField(auto_now_add=True)

    objects = PowiadomienieQuerySet.as_manager()

    class Meta:
        verbose_name = "Powiadomienie"
        verbose_name_plural = "Powiadomienia"
        ordering = ["-utworzono"]

    @classmethod
    def utworz(cls, odbiorca, typ, tresc, link="", nadawca=None):
        if nadawca and odbiorca.pk == nadawca.pk:
            return None
        return cls.objects.create(
            odbiorca=odbiorca, nadawca=nadawca, typ=typ, tresc=tresc[:255], link=link[:255]
        )
