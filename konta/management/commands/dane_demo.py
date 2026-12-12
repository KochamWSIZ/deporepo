"""
Komenda `python manage.py dane_demo` tworząca konta testowe dla wszystkich ról
oraz przykładowe treści do demonstracji i weryfikacji scenariuszy bezpieczeństwa.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from grupy.models import CzlonkostwoGrupy, Grupa
from konta.models import Uzytkownik, ZaproszenieDoZnajomych, Znajomosc
from moderacja.models import Zgloszenie
from powiadomienia.models import Powiadomienie
from tresci.models import Komentarz, Polubienie, Post
from wiadomosci.models import Rozmowa, Wiadomosc


class Command(BaseCommand):
    help = "Tworzy konta testowe (admin, moderator, 3 użytkowników) i przykładowe dane demo."

    @transaction.atomic
    def handle(self, *args, **options):
        konta_spec = [
            ("admin_demo", "admin@krag.local", "BezpieczneHasloAdmin!2026", Uzytkownik.Rola.ADMIN, True, "Warszawa", "Administrator portalu Krąg."),
            ("moderator_demo", "moderator@krag.local", "BezpieczneHasloMod!2026", Uzytkownik.Rola.MODERATOR, True, "Kraków", "Moderator dbający o porządek."),
            ("anna", "anna@krag.local", "BezpieczneHasloAnna!2026", Uzytkownik.Rola.UZYTKOWNIK, True, "Gdańsk", "Lubię fotografię i bezpieczeństwo aplikacji webowych."),
            ("bartek", "bartek@krag.local", "BezpieczneHasloBartek!2026", Uzytkownik.Rola.UZYTKOWNIK, False, "Wrocław", "Programista Pythona i fan górskich wędrówek."),
            ("celina", "celina@krag.local", "BezpieczneHasloCelina!2026", Uzytkownik.Rola.UZYTKOWNIK, True, "Poznań", "Projektuję interfejsy użytkownika."),
        ]

        utworzeni = {}
        for login, email, haslo, rola, publiczny, miasto, opis in konta_spec:
            user, created = Uzytkownik.objects.get_or_create(
                username=login,
                defaults={
                    "email": email,
                    "rola": rola,
                    "profil_publiczny": publiczny,
                    "miasto": miasto,
                    "opis": opis,
                    "is_staff": rola == Uzytkownik.Rola.ADMIN,
                    "is_superuser": rola == Uzytkownik.Rola.ADMIN,
                },
            )
            if created:
                user.set_password(haslo)
                user.save()
            utworzeni[login] = user

        anna = utworzeni["anna"]
        bartek = utworzeni["bartek"]
        celina = utworzeni["celina"]

        # Relacje: anna i bartek są znajomymi; celina wysłała zaproszenie do anny
        Znajomosc.utworz_znajomosc(anna, bartek)
        ZaproszenieDoZnajomych.objects.get_or_create(
            od_uzytkownika=celina,
            do_uzytkownika=anna,
            defaults={"status": ZaproszenieDoZnajomych.Status.OCZEKUJACE},
        )

        # Przykładowe posty o różnej widoczności
        if not Post.objects.filter(autor=anna).exists():
            post_publiczny = Post.objects.create(
                autor=anna,
                tresc="Cześć wszystkim w Kręgu! Pierwszy publiczny wpis o #bezpieczenstwo i #django.",
                widocznosc=Post.Widocznosc.PUBLICZNY,
            )
            Post.objects.create(
                autor=anna,
                tresc="Wpis tylko dla znajomych — widzi go Bartek, ale nie widzi Celina.",
                widocznosc=Post.Widocznosc.ZNAJOMI,
            )
            Post.objects.create(
                autor=anna,
                tresc="Moje prywatne notatki tylko dla mnie (widoczność: tylko ja).",
                widocznosc=Post.Widocznosc.TYLKO_JA,
            )
            Post.objects.create(
                autor=bartek,
                tresc="Pozdrowienia ze szlaku! Ten wpis widzą wyłącznie znajomi Bartka.",
                widocznosc=Post.Widocznosc.ZNAJOMI,
            )
            Komentarz.objects.create(
                post=post_publiczny,
                autor=bartek,
                tresc="Super wpis! Witamy na pokładzie.",
            )
            Polubienie.objects.get_or_create(
                post=post_publiczny,
                uzytkownik=bartek,
                defaults={"reakcja": Polubienie.Reakcja.SERCE},
            )

        # Grupa publiczna i grupa prywatna
        grupa_pub, _ = Grupa.objects.get_or_create(
            nazwa="Miłośnicy Pythona i Django",
            defaults={
                "opis": "Otwarta grupa dyskusyjna dla programistów webowych.",
                "typ": Grupa.Typ.PUBLICZNA,
                "zalozyciel": anna,
            },
        )
        CzlonkostwoGrupy.objects.get_or_create(
            grupa=grupa_pub, uzytkownik=anna, defaults={"status": CzlonkostwoGrupy.Status.CZLONEK}
        )
        CzlonkostwoGrupy.objects.get_or_create(
            grupa=grupa_pub, uzytkownik=celina, defaults={"status": CzlonkostwoGrupy.Status.CZLONEK}
        )

        grupa_pryw, created_pryw = Grupa.objects.get_or_create(
            nazwa="Tajny Projekt Zespołowy",
            defaults={
                "opis": "Zamknięta grupa robocza tylko dla zaproszonych członków.",
                "typ": Grupa.Typ.PRYWATNA,
                "zalozyciel": bartek,
            },
        )
        CzlonkostwoGrupy.objects.get_or_create(
            grupa=grupa_pryw, uzytkownik=bartek, defaults={"status": CzlonkostwoGrupy.Status.CZLONEK}
        )
        CzlonkostwoGrupy.objects.get_or_create(
            grupa=grupa_pryw, uzytkownik=anna, defaults={"status": CzlonkostwoGrupy.Status.CZLONEK}
        )
        if created_pryw:
            Post.objects.create(
                autor=bartek,
                grupa=grupa_pryw,
                tresc="Poufna dyskusja w grupie prywatnej — Celina nie ma tu dostępu.",
                widocznosc=Post.Widocznosc.ZNAJOMI,
            )

        # Prywatna rozmowa 1 na 1 między Anną i Bartkiem
        rozmowa = Rozmowa.pobierz_lub_utworz(anna, bartek)
        if not rozmowa.wiadomosci.exists():
            Wiadomosc.objects.create(
                rozmowa=rozmowa,
                nadawca=anna,
                tresc="Cześć Bartek, to nasza prywatna wiadomość 1 na 1.",
            )
            Wiadomosc.objects.create(
                rozmowa=rozmowa,
                nadawca=bartek,
                tresc="Hej Anna! Nawet administrator nie ma wglądu w tę rozmowę.",
            )

        # Przykładowe zgłoszenie dla moderatora
        if not Zgloszenie.objects.exists():
            post_celiny, _ = Post.objects.get_or_create(
                autor=celina,
                tresc="Przykładowy wpis z podejrzanym linkiem reklamowym do sprawdzenia.",
                widocznosc=Post.Widocznosc.PUBLICZNY,
            )
            Zgloszenie.objects.create(
                zglaszajacy=anna,
                typ_obiektu=Zgloszenie.TypObiektu.POST,
                post=post_celiny,
                powod="Podejrzenie spamu w treści publicznej.",
            )

        Powiadomienie.utworz(
            odbiorca=anna,
            nadawca=celina,
            typ=Powiadomienie.Typ.ZAPROSZENIE,
            tresc="celina wysłała Ci zaproszenie do znajomych.",
            link="/znajomi/",
        )

        self.stdout.write(self.style.SUCCESS("Dane demo zostały utworzone pomyślnie."))
