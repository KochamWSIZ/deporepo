"""
Modele aplikacji grupy: grupy publiczne i prywatne oraz członkostwa.
"""

import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q

from konta.models import BlokadaUzytkownika


class GrupaQuerySet(models.QuerySet):
    """QuerySet wymuszający kontrolę widoczności grup prywatnych."""

    def widoczne_dla(self, user):
        if not user or not user.is_authenticated:
            return self.none()
        wykluczeni = BlokadaUzytkownika.pobierz_id_wykluczonych(user)
        qs = self.exclude(zalozyciel_id__in=wykluczeni)
        if user.czy_admin():
            return qs
        return qs.filter(
            Q(typ=Grupa.Typ.PUBLICZNA)
            | Q(zalozyciel=user)
            | Q(
                czlonkostwa__uzytkownik=user,
                czlonkostwa__status=CzlonkostwoGrupy.Status.CZLONEK,
            )
        ).distinct()

    def do_dolaczenia_przez(self, user):
        """Grupy widoczne na liście do wysłania prośby o dołączenie (bez treści i członków)."""
        if not user or not user.is_authenticated:
            return self.none()
        wykluczeni = BlokadaUzytkownika.pobierz_id_wykluczonych(user)
        return self.exclude(zalozyciel_id__in=wykluczeni)

    def zarzadzane_przez(self, user):
        if not user or not user.is_authenticated:
            return self.none()
        if user.czy_admin():
            return self
        return self.filter(zalozyciel=user)


class Grupa(models.Model):
    class Typ(models.TextChoices):
        PUBLICZNA = "publiczna", "Publiczna"
        PRYWATNA = "prywatna", "Prywatna"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nazwa = models.CharField("Nazwa grupy", max_length=120)
    opis = models.TextField("Opis grupy", max_length=500, blank=True)
    typ = models.CharField("Typ grupy", max_length=20, choices=Typ.choices, default=Typ.PUBLICZNA)
    zalozyciel = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="zalozone_grupy"
    )
    utworzono = models.DateTimeField(auto_now_add=True)

    objects = GrupaQuerySet.as_manager()

    class Meta:
        verbose_name = "Grupa"
        verbose_name_plural = "Grupy"
        ordering = ["-utworzono"]

    def __str__(self):
        return self.nazwa

    def czy_czlonek(self, user):
        if not user or not user.is_authenticated:
            return False
        if self.zalozyciel_id == user.id:
            return True
        return self.czlonkostwa.filter(
            uzytkownik=user, status=CzlonkostwoGrupy.Status.CZLONEK
        ).exists()

    def liczba_czlonkow(self):
        return self.czlonkostwa.filter(status=CzlonkostwoGrupy.Status.CZLONEK).count()


class CzlonkostwoGrupyQuerySet(models.QuerySet):
    def zarzadzane_przez(self, user):
        if not user or not user.is_authenticated:
            return self.none()
        if user.czy_admin():
            return self
        return self.filter(grupa__zalozyciel=user)


class CzlonkostwoGrupy(models.Model):
    class Status(models.TextChoices):
        CZLONEK = "czlonek", "Członek"
        OCZEKUJACE = "oczekujace", "Oczekujące na akceptację"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    grupa = models.ForeignKey(Grupa, on_delete=models.CASCADE, related_name="czlonkostwa")
    uzytkownik = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="czlonkostwa_grup"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.CZLONEK)
    utworzono = models.DateTimeField(auto_now_add=True)

    objects = CzlonkostwoGrupyQuerySet.as_manager()

    class Meta:
        verbose_name = "Członkostwo w grupie"
        verbose_name_plural = "Członkostwa w grupach"
        constraints = [
            models.UniqueConstraint(
                fields=["grupa", "uzytkownik"], name="unikalne_czlonkostwo_grupy"
            )
        ]

    def __str__(self):
        return f"{self.uzytkownik} -> {self.grupa} ({self.status})"
