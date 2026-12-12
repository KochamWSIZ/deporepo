"""Modele aplikacji moderacja: zgłoszenia naruszeń oraz historia działań moderatorów."""

import uuid

from django.conf import settings
from django.db import models

from tresci.models import Komentarz, Post


class Zgloszenie(models.Model):
    class TypObiektu(models.TextChoices):
        POST = "post", "Post"
        KOMENTARZ = "komentarz", "Komentarz"
        UZYTKOWNIK = "uzytkownik", "Użytkownik"

    class Status(models.TextChoices):
        NOWE = "nowe", "Nowe"
        USUNIETO_TRESC = "usunieto_tresc", "Usunięto / ukryto treść"
        ZABLOKOWANO_AUTORA = "zablokowano_autora", "Zablokowano autora"
        ODRZUCONO = "odrzucono", "Odrzucono zgłoszenie"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zglaszajacy = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="wyslane_zgloszenia"
    )
    typ_obiektu = models.CharField(max_length=20, choices=TypObiektu.choices)
    post = models.ForeignKey(
        Post, on_delete=models.SET_NULL, null=True, blank=True, related_name="zgloszenia"
    )
    komentarz = models.ForeignKey(
        Komentarz, on_delete=models.SET_NULL, null=True, blank=True, related_name="zgloszenia"
    )
    zgloszony_uzytkownik = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="otrzymane_zgloszenia",
    )
    powod = models.TextField("Powód zgłoszenia", max_length=500)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.NOWE)
    rozpatrzyl = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rozpatrzone_zgloszenia",
    )
    notatka_moderatora = models.CharField(max_length=255, blank=True)
    utworzono = models.DateTimeField(auto_now_add=True)
    rozpatrzono = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Zgłoszenie"
        verbose_name_plural = "Zgłoszenia"
        ordering = ["-utworzono"]

    def __str__(self):
        return f"Zgłoszenie ({self.typ_obiektu}) od {self.zglaszajacy}"

    def autor_zgloszonej_tresci(self):
        if self.post:
            return self.post.autor
        if self.komentarz:
            return self.komentarz.autor
        return self.zgloszony_uzytkownik


class HistoriaModeracji(models.Model):
    """Dziennik wszystkich decyzji podjętych przez moderatorów i administratorów."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    moderator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="dzialania_moderacyjne",
    )
    akcja = models.CharField(max_length=100)
    cel_opis = models.CharField(max_length=255)
    zgloszenie = models.ForeignKey(
        Zgloszenie, on_delete=models.SET_NULL, null=True, blank=True, related_name="historia"
    )
    uzytkownik_dotyczacy = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="historia_moderacji_jako_cel",
    )
    utworzono = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Historia moderacji"
        verbose_name_plural = "Historia moderacji"
        ordering = ["-utworzono"]

    def __str__(self):
        return f"{self.moderator}: {self.akcja} ({self.utworzono:%Y-%m-%d %H:%M})"
