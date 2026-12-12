"""
Modele aplikacji tresci: Post, Komentarz oraz Polubienie (z obsługą reakcji emoji)
wraz z QuerySetami wymuszającymi reguły widoczności i ochrony przed IDOR.
"""

import re
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from grupy.models import CzlonkostwoGrupy, Grupa
from konta.models import BlokadaUzytkownika, Znajomosc
from portal.validators import waliduj_obraz_uzytkownika


def sciezka_zdjecia_posta(instance, filename):
    """Zapisuje zdjęcie posta w chronionym katalogu z losowym UUID."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    return f"chronione/posty/{instance.autor_id}/{uuid.uuid4()}.{ext}"


class PostQuerySet(models.QuerySet):
    """QuerySet wymuszający kontrolę widoczności i edycji postów dla zalogowanego użytkownika."""

    def widoczne_dla(self, user):
        if not user or not user.is_authenticated or user.czy_zablokowany():
            return self.none()

        wykluczeni = BlokadaUzytkownika.pobierz_id_wykluczonych(user)
        znajomi_ids = Znajomosc.pobierz_id_znajomych(user)
        widoczne_grupy = Grupa.objects.widoczne_dla(user)

        warunek_bez_grupy = Q(grupa__isnull=True) & (
            Q(widocznosc=Post.Widocznosc.PUBLICZNY)
            | Q(autor=user)
            | (Q(widocznosc=Post.Widocznosc.ZNAJOMI) & Q(autor_id__in=znajomi_ids))
        )
        warunek_grupowy = Q(grupa__isnull=False) & Q(grupa__in=widoczne_grupy)

        return (
            self.filter(ukryty=False)
            .exclude(autor_id__in=wykluczeni)
            .filter(warunek_bez_grupy | warunek_grupowy)
            .distinct()
        )

    def edytowalne_przez(self, user):
        if not user or not user.is_authenticated or user.czy_zablokowany():
            return self.none()
        return self.widoczne_dla(user).filter(autor=user)

    def usuwalne_przez(self, user):
        if not user or not user.is_authenticated or user.czy_zablokowany():
            return self.none()
        warunek = Q(autor=user) | Q(grupa__zalozyciel=user)
        if user.czy_moderator():
            warunek |= Q(grupa__isnull=True, widocznosc=Post.Widocznosc.PUBLICZNY) | Q(
                grupa__typ=Grupa.Typ.PUBLICZNA
            )
        return self.widoczne_dla(user).filter(warunek).distinct()


class Post(models.Model):
    class Widocznosc(models.TextChoices):
        PUBLICZNY = "publiczny", "Publiczny"
        ZNAJOMI = "znajomi", "Tylko dla znajomych"
        TYLKO_JA = "tylko_ja", "Tylko ja"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="posty"
    )
    grupa = models.ForeignKey(
        Grupa, on_delete=models.CASCADE, null=True, blank=True, related_name="posty"
    )
    tresc = models.TextField("Treść posta", max_length=2000)
    zdjecie = models.ImageField(
        "Zdjęcie (opcjonalnie)",
        upload_to=sciezka_zdjecia_posta,
        blank=True,
        null=True,
        validators=[waliduj_obraz_uzytkownika],
    )
    widocznosc = models.CharField(
        "Widoczność",
        max_length=20,
        choices=Widocznosc.choices,
        default=Widocznosc.PUBLICZNY,
    )
    ukryty = models.BooleanField("Ukryty przez moderatora", default=False)
    utworzono = models.DateTimeField(auto_now_add=True)
    zaktualizowano = models.DateTimeField(auto_now=True)

    objects = PostQuerySet.as_manager()

    class Meta:
        verbose_name = "Post"
        verbose_name_plural = "Posty"
        ordering = ["-utworzono"]

    def __str__(self):
        return f"Post {self.autor} ({self.widocznosc})"

    def hashtagi(self):
        """Zwraca listę unikalnych hashtagów znalezionych w treści posta."""
        znalezione = re.findall(r"#([a-zA-Z0-9_ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]{2,30})", self.tresc or "")
        unikalne = []
        widziane = set()
        for tag in znalezione:
            klucz = tag.lower()
            if klucz not in widziane:
                widziane.add(klucz)
                unikalne.append(tag)
        return unikalne

    def czy_polubiony_przez(self, user):
        if not user or not user.is_authenticated:
            return False
        return self.polubienia.filter(uzytkownik=user).exists()

    def reakcja_uzytkownika(self, user):
        if not user or not user.is_authenticated:
            return None
        return self.polubienia.filter(uzytkownik=user).first()


class KomentarzQuerySet(models.QuerySet):
    def widoczne_dla(self, user):
        if not user or not user.is_authenticated or user.czy_zablokowany():
            return self.none()
        wykluczeni = BlokadaUzytkownika.pobierz_id_wykluczonych(user)
        return (
            self.filter(ukryty=False, post__in=Post.objects.widoczne_dla(user))
            .exclude(autor_id__in=wykluczeni)
        )

    def usuwalne_przez(self, user):
        if not user or not user.is_authenticated or user.czy_zablokowany():
            return self.none()
        warunek = Q(autor=user) | Q(post__autor=user) | Q(post__grupa__zalozyciel=user)
        if user.czy_moderator():
            warunek |= Q(post__grupa__isnull=True, post__widocznosc=Post.Widocznosc.PUBLICZNY) | Q(
                post__grupa__typ=Grupa.Typ.PUBLICZNA
            )
        return self.widoczne_dla(user).filter(warunek).distinct()


class Komentarz(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="komentarze")
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="komentarze"
    )
    tresc = models.TextField("Komentarz", max_length=1000)
    ukryty = models.BooleanField("Ukryty przez moderatora", default=False)
    utworzono = models.DateTimeField(auto_now_add=True)

    objects = KomentarzQuerySet.as_manager()

    class Meta:
        verbose_name = "Komentarz"
        verbose_name_plural = "Komentarze"
        ordering = ["utworzono"]

    def __str__(self):
        return f"Komentarz {self.autor} do {self.post_id}"


class Polubienie(models.Model):
    class Reakcja(models.TextChoices):
        LUBIE = "like", "👍 Lubię"
        SERCE = "serce", "❤️ Super"
        SMIECH = "smiech", "😂 Haha"
        WOW = "wow", "😮 Wow"
        SMUTEK = "smutek", "😢 Przykro mi"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="polubienia")
    uzytkownik = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="polubienia"
    )
    reakcja = models.CharField(
        max_length=16, choices=Reakcja.choices, default=Reakcja.LUBIE
    )
    utworzono = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Polubienie"
        verbose_name_plural = "Polubienia"
        constraints = [
            models.UniqueConstraint(
                fields=["post", "uzytkownik"], name="jedno_polubienie_na_post"
            )
        ]

    def __str__(self):
        return f"{self.uzytkownik} -> {self.post_id} ({self.reakcja})"
