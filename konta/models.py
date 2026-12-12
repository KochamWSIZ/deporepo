"""
Modele aplikacji konta: użytkownik z rolą i UUID, znajomości, zaproszenia,
blokady użytkowników, obserwacje oraz rejestr audytu bezpieczeństwa.
"""

import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.utils import timezone

from portal.validators import waliduj_obraz_uzytkownika


def sciezka_avatara(instance, filename):
    """Zapisuje awatar pod bezpieczną ścieżką z losowym UUID w nazwie pliku."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "png"
    return f"chronione/awatary/{instance.id}/{uuid.uuid4()}.{ext}"


class Uzytkownik(AbstractUser):
    """
    Niestandardowy model użytkownika z identyfikatorem UUID, rolą systemową,
    ustawieniami prywatności profilu oraz obsługą czasowej/stałej blokady.
    """

    class Rola(models.TextChoices):
        UZYTKOWNIK = "uzytkownik", "Użytkownik"
        MODERATOR = "moderator", "Moderator"
        ADMIN = "admin", "Administrator"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField("Adres e-mail", unique=True)
    rola = models.CharField(
        "Rola",
        max_length=20,
        choices=Rola.choices,
        default=Rola.UZYTKOWNIK,
    )
    avatar = models.ImageField(
        "Awatar",
        upload_to=sciezka_avatara,
        blank=True,
        null=True,
        validators=[waliduj_obraz_uzytkownika],
    )
    opis = models.TextField("Opis profilu", max_length=500, blank=True)
    miasto = models.CharField("Miasto", max_length=100, blank=True)
    data_urodzenia = models.DateField("Data urodzenia", blank=True, null=True)
    profil_publiczny = models.BooleanField(
        "Profil publiczny",
        default=True,
        help_text="Odznaczenie powoduje ukrycie szczegółów profilu przed osobami spoza grona znajomych.",
    )
    zablokowany_do = models.DateTimeField("Zablokowany do", blank=True, null=True)
    blokada_stala = models.BooleanField("Blokada stała", default=False)
    blokada_powod = models.CharField("Powód blokady", max_length=255, blank=True)
    ostatnia_aktywnosc = models.DateTimeField("Ostatnia aktywność", blank=True, null=True)

    class Meta:
        verbose_name = "Użytkownik"
        verbose_name_plural = "Użytkownicy"
        ordering = ["username"]

    def __str__(self):
        return self.username

    def czy_admin(self):
        return self.rola == self.Rola.ADMIN or self.is_superuser

    def czy_moderator(self):
        return self.rola in (self.Rola.MODERATOR, self.Rola.ADMIN) or self.is_superuser

    def czy_zablokowany(self):
        if not self.is_active or self.blokada_stala:
            return True
        if self.zablokowany_do is not None and self.zablokowany_do > timezone.now():
            return True
        return False

    def czy_online(self):
        if self.ostatnia_aktywnosc is None:
            return False
        return (timezone.now() - self.ostatnia_aktywnosc).total_seconds() <= 300

    def czy_znajomy(self, inny_uzytkownik):
        if not inny_uzytkownik or not getattr(inny_uzytkownik, "is_authenticated", False):
            return False
        if self.pk == inny_uzytkownik.pk:
            return True
        return Znajomosc.czy_sa_znajomymi(self, inny_uzytkownik)

    def czy_zablokowal(self, inny_uzytkownik):
        if not inny_uzytkownik or not getattr(inny_uzytkownik, "is_authenticated", False):
            return False
        return BlokadaUzytkownika.objects.filter(
            blokujacy=self, zablokowany=inny_uzytkownik
        ).exists()

    def czy_zablokowany_przez(self, inny_uzytkownik):
        if not inny_uzytkownik or not getattr(inny_uzytkownik, "is_authenticated", False):
            return False
        return BlokadaUzytkownika.objects.filter(
            blokujacy=inny_uzytkownik, zablokowany=self
        ).exists()


class Znajomosc(models.Model):
    """Symetryczna relacja znajomości między dwoma użytkownikami (uporządkowana po UUID)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    uzytkownik1 = models.ForeignKey(
        Uzytkownik, on_delete=models.CASCADE, related_name="znajomosci_jako_pierwszy"
    )
    uzytkownik2 = models.ForeignKey(
        Uzytkownik, on_delete=models.CASCADE, related_name="znajomosci_jako_drugi"
    )
    utworzono = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Znajomość"
        verbose_name_plural = "Znajomości"
        constraints = [
            models.UniqueConstraint(
                fields=["uzytkownik1", "uzytkownik2"], name="unikalna_znajomosc"
            )
        ]

    @staticmethod
    def _uporzadkuj(u1, u2):
        return (u1, u2) if str(u1.id) < str(u2.id) else (u2, u1)

    @classmethod
    def utworz_znajomosc(cls, u1, u2):
        if u1.pk == u2.pk:
            return None
        pierwszy, drugi = cls._uporzadkuj(u1, u2)
        obj, _ = cls.objects.get_or_create(uzytkownik1=pierwszy, uzytkownik2=drugi)
        return obj

    @classmethod
    def usun_znajomosc(cls, u1, u2):
        pierwszy, drugi = cls._uporzadkuj(u1, u2)
        cls.objects.filter(uzytkownik1=pierwszy, uzytkownik2=drugi).delete()

    @classmethod
    def czy_sa_znajomymi(cls, u1, u2):
        if u1.pk == u2.pk:
            return True
        pierwszy, drugi = cls._uporzadkuj(u1, u2)
        return cls.objects.filter(uzytkownik1=pierwszy, uzytkownik2=drugi).exists()

    @classmethod
    def pobierz_id_znajomych(cls, user):
        if not user or not user.is_authenticated:
            return set()
        pary = cls.objects.filter(Q(uzytkownik1=user) | Q(uzytkownik2=user)).values_list(
            "uzytkownik1_id", "uzytkownik2_id"
        )
        znajomi = set()
        for id1, id2 in pary:
            znajomi.add(id2 if id1 == user.id else id1)
        return znajomi


class ZaproszenieDoZnajomychQuerySet(models.QuerySet):
    def widoczne_dla(self, user):
        if not user or not user.is_authenticated:
            return self.none()
        return self.filter(Q(od_uzytkownika=user) | Q(do_uzytkownika=user))

    def do_akceptacji_przez(self, user):
        if not user or not user.is_authenticated:
            return self.none()
        return self.filter(do_uzytkownika=user, status=ZaproszenieDoZnajomych.Status.OCZEKUJACE)


class ZaproszenieDoZnajomych(models.Model):
    """Zaproszenie do grona znajomych."""

    class Status(models.TextChoices):
        OCZEKUJACE = "oczekujace", "Oczekujące"
        ZAAKCEPTOWANE = "zaakceptowane", "Zaakceptowane"
        ODRZUCONE = "odrzucone", "Odrzucone"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    od_uzytkownika = models.ForeignKey(
        Uzytkownik, on_delete=models.CASCADE, related_name="wyslane_zaproszenia"
    )
    do_uzytkownika = models.ForeignKey(
        Uzytkownik, on_delete=models.CASCADE, related_name="odebrane_zaproszenia"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OCZEKUJACE)
    utworzono = models.DateTimeField(auto_now_add=True)
    zaktualizowano = models.DateTimeField(auto_now=True)

    objects = ZaproszenieDoZnajomychQuerySet.as_manager()

    class Meta:
        verbose_name = "Zaproszenie do znajomych"
        verbose_name_plural = "Zaproszenia do znajomych"
        ordering = ["-utworzono"]


class BlokadaUzytkownika(models.Model):
    """Blokada innego użytkownika: blokowany nie widzi profilu, postów i nie może pisać."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    blokujacy = models.ForeignKey(
        Uzytkownik, on_delete=models.CASCADE, related_name="zablokowani_uzytkownicy"
    )
    zablokowany = models.ForeignKey(
        Uzytkownik, on_delete=models.CASCADE, related_name="zablokowany_przez_uzytkownikow"
    )
    utworzono = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Blokada użytkownika"
        verbose_name_plural = "Blokady użytkowników"
        constraints = [
            models.UniqueConstraint(
                fields=["blokujacy", "zablokowany"], name="unikalna_blokada_uzytkownika"
            )
        ]

    @classmethod
    def pobierz_id_wykluczonych(cls, user):
        """Zwraca UUID użytkowników, którzy zablokowali `user` lub zostali przez niego zablokowani."""
        if not user or not user.is_authenticated:
            return set()
        relacje = cls.objects.filter(Q(blokujacy=user) | Q(zablokowany=user)).values_list(
            "blokujacy_id", "zablokowany_id"
        )
        wykluczeni = set()
        for b_id, z_id in relacje:
            wykluczeni.add(z_id if b_id == user.id else b_id)
        return wykluczeni

    @classmethod
    def czy_istnieje_blokada_miedzy(cls, u1, u2):
        if not u1 or not u2:
            return False
        return cls.objects.filter(
            Q(blokujacy=u1, zablokowany=u2) | Q(blokujacy=u2, zablokowany=u1)
        ).exists()


class Obserwacja(models.Model):
    """Jednokierunkowe obserwowanie innego użytkownika bez konieczności zaproszenia."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    obserwujacy = models.ForeignKey(
        Uzytkownik, on_delete=models.CASCADE, related_name="obserwowani"
    )
    obserwowany = models.ForeignKey(
        Uzytkownik, on_delete=models.CASCADE, related_name="obserwujacy"
    )
    utworzono = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Obserwacja"
        verbose_name_plural = "Obserwacje"
        constraints = [
            models.UniqueConstraint(
                fields=["obserwujacy", "obserwowany"], name="unikalna_obserwacja"
            )
        ]


class LogAudytu(models.Model):
    """Rejestr zdarzeń bezpieczeństwa: odmowy dostępu, zmiany ról oraz blokady."""

    class Akcja(models.TextChoices):
        ODMOWA_DOSTEPU = "odmowa_dostepu", "Odmowa dostępu (403)"
        ZMIANA_ROLI = "zmiana_roli", "Zmiana roli"
        BLOKADA_KONTA = "blokada_konta", "Blokada / odblokowanie konta"
        BLOKADA_RELACJI = "blokada_relacji", "Blokada użytkownika"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    uzytkownik = models.ForeignKey(
        Uzytkownik, on_delete=models.SET_NULL, null=True, blank=True, related_name="logi_audytu"
    )
    akcja = models.CharField(max_length=40, choices=Akcja.choices)
    obiekt_typ = models.CharField(max_length=60, blank=True)
    obiekt_id = models.CharField(max_length=64, blank=True)
    adres_ip = models.GenericIPAddressField(null=True, blank=True)
    szczegoly = models.CharField(max_length=255, blank=True)
    utworzono = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Log audytu"
        verbose_name_plural = "Logi audytu"
        ordering = ["-utworzono"]

    def __str__(self):
        kto = self.uzytkownik.username if self.uzytkownik else "anonim"
        return f"[{self.utworzono:%Y-%m-%d %H:%M}] {self.akcja} ({kto})"
