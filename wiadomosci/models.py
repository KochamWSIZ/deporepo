"""
Modele aplikacji wiadomosci: prywatne rozmowy 1 na 1 oraz wiadomości.
Dostęp mają wyłącznie dwaj uczestnicy rozmowy (bez administratora i moderatora).
"""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class RozmowaQuerySet(models.QuerySet):
    """
    Ścisłe zawężenie rozmów wyłącznie do jej dwóch uczestników.
    Nawet administrator i moderator nie mają dostępu do cudzych rozmów prywatnych.
    """

    def widoczne_dla(self, user):
        if not user or not user.is_authenticated or user.czy_zablokowany():
            return self.none()
        return self.filter(Q(uczestnik1=user) | Q(uczestnik2=user))


class Rozmowa(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    uczestnik1 = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="rozmowy_jako_pierwszy"
    )
    uczestnik2 = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="rozmowy_jako_drugi"
    )
    utworzono = models.DateTimeField(auto_now_add=True)
    zaktualizowano = models.DateTimeField(auto_now=True)

    objects = RozmowaQuerySet.as_manager()

    class Meta:
        verbose_name = "Rozmowa"
        verbose_name_plural = "Rozmowy"
        ordering = ["-zaktualizowano"]
        constraints = [
            models.UniqueConstraint(
                fields=["uczestnik1", "uczestnik2"], name="unikalna_rozmowa_1_na_1"
            )
        ]

    @staticmethod
    def _uporzadkuj(u1, u2):
        return (u1, u2) if str(u1.id) < str(u2.id) else (u2, u1)

    @classmethod
    def pobierz_lub_utworz(cls, u1, u2):
        pierwszy, drugi = cls._uporzadkuj(u1, u2)
        rozmowa, _ = cls.objects.get_or_create(uczestnik1=pierwszy, uczestnik2=drugi)
        return rozmowa

    def drugi_uczestnik(self, user):
        return self.uczestnik2 if self.uczestnik1_id == user.id else self.uczestnik1

    def __str__(self):
        return f"Rozmowa {self.uczestnik1} <-> {self.uczestnik2}"


class Wiadomosc(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    rozmowa = models.ForeignKey(Rozmowa, on_delete=models.CASCADE, related_name="wiadomosci")
    nadawca = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="wyslane_wiadomosci"
    )
    tresc = models.TextField("Treść wiadomości", max_length=2000)
    przeczytana = models.BooleanField(default=False)
    utworzono = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Wiadomość"
        verbose_name_plural = "Wiadomości"
        ordering = ["utworzono"]

    def __str__(self):
        return f"Wiadomość od {self.nadawca} ({self.utworzono:%Y-%m-%d %H:%M})"
