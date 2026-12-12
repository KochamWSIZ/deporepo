"""
Kompleksowe testy bezpieczeństwa (IDOR, odmowa 403 bez ujawniania danych,
mass assignment, kontrola dostępu do plików, moderacja, blokowanie, pamięć podręczna)
oraz testy wymagań funkcjonalnych.
"""

import io
import os
import shutil
import tempfile
import uuid

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from grupy.models import CzlonkostwoGrupy, Grupa
from konta.models import BlokadaUzytkownika, LogAudytu, Uzytkownik, ZaproszenieDoZnajomych, Znajomosc
from konta.uprawnienia import KOMUNIKAT_ODMOWY
from moderacja.models import HistoriaModeracji, Zgloszenie
from tresci.models import Komentarz, Polubienie, Post
from wiadomosci.models import Rozmowa, Wiadomosc


def utworz_testowy_obraz(nazwa="test.png", format_obrazu="PNG"):
    bufor = io.BytesIO()
    img = Image.new("RGB", (32, 32), color=(40, 120, 200))
    img.save(bufor, format=format_obrazu)
    bufor.seek(0)
    typ = "image/png" if format_obrazu == "PNG" else "image/jpeg"
    return SimpleUploadedFile(nazwa, bufor.read(), content_type=typ)


class BezpieczenstwoDostepuTests(TestCase):
    """Testy wszystkich 14 scenariuszy bezpieczeństwa oraz dodatkowych reguł ochrony danych."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.temp_media = tempfile.mkdtemp()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.temp_media, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.media_override = override_settings(MEDIA_ROOT=self.temp_media)
        self.media_override.enable()
        self.addCleanup(self.media_override.disable)

        self.haslo = "BezpieczneHaslo123!"
        self.u_a = Uzytkownik.objects.create_user(
            username="uzytkownik_a",
            email="a@example.com",
            password=self.haslo,
            rola=Uzytkownik.Rola.UZYTKOWNIK,
            profil_publiczny=True,
        )
        self.u_b = Uzytkownik.objects.create_user(
            username="uzytkownik_b",
            email="b@example.com",
            password=self.haslo,
            rola=Uzytkownik.Rola.UZYTKOWNIK,
            profil_publiczny=False,
            miasto="TajneMiastoB",
            opis="SekretnyOpisB",
        )
        self.u_c = Uzytkownik.objects.create_user(
            username="uzytkownik_c",
            email="c@example.com",
            password=self.haslo,
            rola=Uzytkownik.Rola.UZYTKOWNIK,
            profil_publiczny=True,
        )
        self.moderator = Uzytkownik.objects.create_user(
            username="mod_test",
            email="mod@example.com",
            password=self.haslo,
            rola=Uzytkownik.Rola.MODERATOR,
        )
        self.admin = Uzytkownik.objects.create_user(
            username="admin_test",
            email="admin@example.com",
            password=self.haslo,
            rola=Uzytkownik.Rola.ADMIN,
        )

        # B i C są znajomymi; A nie jest znajomym B ani C
        Znajomosc.utworz_znajomosc(self.u_b, self.u_c)

        self.post_tylko_ja_b = Post.objects.create(
            autor=self.u_b,
            tresc="SekretTylkoJaUzytkownikaB",
            widocznosc=Post.Widocznosc.TYLKO_JA,
            zdjecie=utworz_testowy_obraz("tajne_tylko_ja.png"),
        )
        self.post_znajomi_b = Post.objects.create(
            autor=self.u_b,
            tresc="SekretDlaZnajomychUzytkownikaB",
            widocznosc=Post.Widocznosc.ZNAJOMI,
            zdjecie=utworz_testowy_obraz("tajne_znajomi.png"),
        )
        self.post_publiczny_b = Post.objects.create(
            autor=self.u_b,
            tresc="PublicznyWpisUzytkownikaB",
            widocznosc=Post.Widocznosc.PUBLICZNY,
        )

        self.grupa_prywatna = Grupa.objects.create(
            nazwa="GrupaPrywatnaBC",
            opis="TajnyOpisGrupyBC",
            typ=Grupa.Typ.PRYWATNA,
            zalozyciel=self.u_b,
        )
        CzlonkostwoGrupy.objects.create(
            grupa=self.grupa_prywatna, uzytkownik=self.u_b, status=CzlonkostwoGrupy.Status.CZLONEK
        )
        CzlonkostwoGrupy.objects.create(
            grupa=self.grupa_prywatna, uzytkownik=self.u_c, status=CzlonkostwoGrupy.Status.CZLONEK
        )
        self.post_grupa_prywatna = Post.objects.create(
            autor=self.u_b,
            grupa=self.grupa_prywatna,
            tresc="SekretnyPostWGrupiePrywatnej",
            widocznosc=Post.Widocznosc.ZNAJOMI,
        )

        self.rozmowa_bc = Rozmowa.pobierz_lub_utworz(self.u_b, self.u_c)
        self.wiadomosc_bc = Wiadomosc.objects.create(
            rozmowa=self.rozmowa_bc,
            nadawca=self.u_b,
            tresc="TajnaWiadomoscMiedzyBiC",
        )

    def assertOdmowaBezDanych(self, response, zakazane_teksty=None):
        """Sprawdza status 403, neutralny komunikat odmowy oraz brak wycieku danych w odpowiedzi."""
        self.assertEqual(response.status_code, 403)
        tresc = response.content.decode("utf-8", errors="ignore")
        self.assertIn(KOMUNIKAT_ODMOWY, tresc)
        for tekst in zakazane_teksty or []:
            self.assertNotIn(tekst, tresc)

    # Scenariusz 1
    def test_01_post_tylko_ja_innego_uzytkownika_zwraca_403_bez_tresci(self):
        self.client.force_login(self.u_a)
        resp = self.client.get(reverse("tresci:szczegoly_posta", args=[self.post_tylko_ja_b.pk]))
        self.assertOdmowaBezDanych(resp, ["SekretTylkoJaUzytkownikaB", "uzytkownik_b"])

    # Scenariusz 2
    def test_02_post_znajomi_nieznajomego_zwraca_403(self):
        self.client.force_login(self.u_a)
        resp = self.client.get(reverse("tresci:szczegoly_posta", args=[self.post_znajomi_b.pk]))
        self.assertOdmowaBezDanych(resp, ["SekretDlaZnajomychUzytkownikaB"])

    def test_02b_post_znajomi_widoczny_dla_znajomego(self):
        self.client.force_login(self.u_c)
        resp = self.client.get(reverse("tresci:szczegoly_posta", args=[self.post_znajomi_b.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "SekretDlaZnajomychUzytkownikaB")

    # Scenariusz 3
    def test_03_zdjecie_prywatnego_posta_zwraca_403_i_nie_wysyla_pliku(self):
        self.client.force_login(self.u_a)
        resp = self.client.get(reverse("tresci:chronione_zdjecie", args=[self.post_tylko_ja_b.pk]))
        self.assertOdmowaBezDanych(resp, ["PNG"])
        resp2 = self.client.get(reverse("tresci:chronione_zdjecie", args=[self.post_znajomi_b.pk]))
        self.assertOdmowaBezDanych(resp2, ["PNG"])

    def test_03b_zdjecie_znajomego_wysylane_dla_uprawnionego(self):
        self.client.force_login(self.u_c)
        resp = self.client.get(reverse("tresci:chronione_zdjecie", args=[self.post_znajomi_b.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp["Content-Type"].startswith("image/"))

    # Scenariusz 4
    def test_04_edycja_i_usuniecie_cudzego_posta_get_i_post_403_bez_zmian(self):
        self.client.force_login(self.u_a)
        resp_get = self.client.get(reverse("tresci:edytuj_post", args=[self.post_publiczny_b.pk]))
        self.assertOdmowaBezDanych(resp_get, ["PublicznyWpisUzytkownikaB"])

        resp_post = self.client.post(
            reverse("tresci:edytuj_post", args=[self.post_publiczny_b.pk]),
            {"tresc": "PodmienionaTresc", "widocznosc": Post.Widocznosc.PUBLICZNY},
        )
        self.assertOdmowaBezDanych(resp_post)
        self.post_publiczny_b.refresh_from_db()
        self.assertEqual(self.post_publiczny_b.tresc, "PublicznyWpisUzytkownikaB")

        resp_del = self.client.post(reverse("tresci:usun_post", args=[self.post_publiczny_b.pk]))
        self.assertOdmowaBezDanych(resp_del)
        self.assertTrue(Post.objects.filter(pk=self.post_publiczny_b.pk).exists())

    # Scenariusz 5
    def test_05_cudza_rozmowa_prywatna_zwraca_403(self):
        self.client.force_login(self.u_a)
        resp = self.client.get(reverse("wiadomosci:rozmowa", args=[self.rozmowa_bc.pk]))
        self.assertOdmowaBezDanych(resp, ["TajnaWiadomoscMiedzyBiC", "uzytkownik_b", "uzytkownik_c"])

    # Scenariusz 6
    def test_06_post_z_grupy_prywatnej_dla_osoby_spoza_grupy_403(self):
        self.client.force_login(self.u_a)
        resp_post = self.client.get(reverse("tresci:szczegoly_posta", args=[self.post_grupa_prywatna.pk]))
        self.assertOdmowaBezDanych(resp_post, ["SekretnyPostWGrupiePrywatnej", "GrupaPrywatnaBC"])

        resp_grupa = self.client.get(reverse("grupy:szczegoly", args=[self.grupa_prywatna.pk]))
        self.assertOdmowaBezDanych(resp_grupa, ["TajnyOpisGrupyBC", "SekretnyPostWGrupiePrywatnej"])

    # Scenariusz 7
    def test_07_rejestracja_z_dopisanym_polem_rola_i_is_staff_wymusza_uzytkownika(self):
        resp = self.client.post(
            reverse("konta:rejestracja"),
            {
                "username": "nowy_tester",
                "email": "nowy@example.com",
                "password1": "BardzoSilneHaslo!2026",
                "password2": "BardzoSilneHaslo!2026",
                "rola": Uzytkownik.Rola.ADMIN,
                "is_staff": "true",
                "is_superuser": "true",
            },
        )
        self.assertEqual(resp.status_code, 302)
        nowy = Uzytkownik.objects.get(username="nowy_tester")
        self.assertEqual(nowy.rola, Uzytkownik.Rola.UZYTKOWNIK)
        self.assertFalse(nowy.is_staff)
        self.assertFalse(nowy.is_superuser)

    # Scenariusz 8
    def test_08_tworzenie_posta_z_dopisanym_autorem_ustawia_zalogowanego(self):
        self.client.force_login(self.u_a)
        resp = self.client.post(
            reverse("tresci:nowy_post"),
            {
                "tresc": "Testowy wpis z próbą podmiany autora",
                "widocznosc": Post.Widocznosc.PUBLICZNY,
                "autor": str(self.u_b.pk),
            },
        )
        self.assertEqual(resp.status_code, 302)
        post = Post.objects.get(tresc="Testowy wpis z próbą podmiany autora")
        self.assertEqual(post.autor, self.u_a)

    # Scenariusz 9
    def test_09_zwykly_uzytkownik_na_panelu_moderatora_i_admina_zwraca_403(self):
        self.client.force_login(self.u_a)
        resp_mod = self.client.get(reverse("moderacja:panel"))
        self.assertOdmowaBezDanych(resp_mod, ["Zgłoszenia"])

        resp_adm = self.client.get(reverse("konta:panel_admina"))
        self.assertOdmowaBezDanych(resp_adm, ["Zarządzanie użytkownikami"])

        # Moderator nie może też wejść na panel admina
        self.client.force_login(self.moderator)
        resp_mod_adm = self.client.get(reverse("konta:panel_admina"))
        self.assertOdmowaBezDanych(resp_mod_adm)

    # Scenariusz 10
    def test_10_moderator_i_admin_nie_czytaja_cudzej_rozmowy_prywatnej(self):
        self.client.force_login(self.moderator)
        resp_mod = self.client.get(reverse("wiadomosci:rozmowa", args=[self.rozmowa_bc.pk]))
        self.assertOdmowaBezDanych(resp_mod, ["TajnaWiadomoscMiedzyBiC"])

        self.client.force_login(self.admin)
        resp_adm = self.client.get(reverse("wiadomosci:rozmowa", args=[self.rozmowa_bc.pk]))
        self.assertOdmowaBezDanych(resp_adm, ["TajnaWiadomoscMiedzyBiC"])

    def test_10b_moderator_nie_czyta_posta_znajomi_bez_zgloszenia(self):
        self.client.force_login(self.moderator)
        resp = self.client.get(reverse("tresci:szczegoly_posta", args=[self.post_znajomi_b.pk]))
        self.assertOdmowaBezDanych(resp, ["SekretDlaZnajomychUzytkownikaB"])

    # Scenariusz 11
    def test_11_komentarz_i_polubienie_do_niewidocznego_posta_403_nic_nie_zapisane(self):
        self.client.force_login(self.u_a)
        resp_kom = self.client.post(
            reverse("tresci:dodaj_komentarz", args=[self.post_znajomi_b.pk]),
            {"tresc": "Nieuprawniony komentarz"},
        )
        self.assertOdmowaBezDanych(resp_kom)
        self.assertFalse(Komentarz.objects.filter(tresc="Nieuprawniony komentarz").exists())

        resp_like = self.client.post(
            reverse("tresci:przelacz_polubienie", args=[self.post_tylko_ja_b.pk]),
            {"reakcja": "like"},
        )
        self.assertOdmowaBezDanych(resp_like)
        self.assertFalse(Polubienie.objects.filter(post=self.post_tylko_ja_b).exists())

    # Scenariusz 12
    def test_12_zablokowany_uzytkownik_nie_widzi_profilu_i_nie_moze_pisac(self):
        BlokadaUzytkownika.objects.create(blokujacy=self.u_b, zablokowany=self.u_a)
        self.client.force_login(self.u_a)

        resp_profil = self.client.get(reverse("konta:profil_uzytkownika", args=[self.u_b.pk]))
        self.assertOdmowaBezDanych(resp_profil, ["uzytkownik_b"])

        resp_msg = self.client.get(reverse("wiadomosci:nowa", args=[self.u_b.pk]))
        self.assertOdmowaBezDanych(resp_msg)

        # Także po bezpośrednim POST na istniejącą rozmowę
        rozmowa_ab = Rozmowa.pobierz_lub_utworz(self.u_a, self.u_b)
        resp_send = self.client.post(
            reverse("wiadomosci:rozmowa", args=[rozmowa_ab.pk]),
            {"tresc": "Wiadomość mimo blokady"},
        )
        self.assertOdmowaBezDanych(resp_send)
        self.assertFalse(Wiadomosc.objects.filter(tresc="Wiadomość mimo blokady").exists())

    # Scenariusz 13
    def test_13_losowy_uuid_i_cudzy_obiekt_daja_identyczna_odpowiedz(self):
        self.client.force_login(self.u_a)
        losowy_uuid = uuid.uuid4()

        r_cudzy = self.client.get(reverse("tresci:szczegoly_posta", args=[self.post_tylko_ja_b.pk]))
        r_losowy = self.client.get(reverse("tresci:szczegoly_posta", args=[losowy_uuid]))
        self.assertEqual(r_cudzy.status_code, 403)
        self.assertEqual(r_losowy.status_code, 403)
        self.assertEqual(r_cudzy.content, r_losowy.content)

        r_rozmowa_cudza = self.client.get(reverse("wiadomosci:rozmowa", args=[self.rozmowa_bc.pk]))
        r_rozmowa_losowa = self.client.get(reverse("wiadomosci:rozmowa", args=[losowy_uuid]))
        self.assertEqual(r_rozmowa_cudza.status_code, 403)
        self.assertEqual(r_rozmowa_losowa.status_code, 403)
        self.assertEqual(r_rozmowa_cudza.content, r_rozmowa_losowa.content)

    # Scenariusz 14
    def test_14_wylogowanie_tylko_post_i_naglowki_no_cache(self):
        self.client.force_login(self.u_a)
        resp_tablica = self.client.get(reverse("tresci:tablica"))
        self.assertEqual(resp_tablica.status_code, 200)
        self.assertIn("no-store", resp_tablica["Cache-Control"])
        self.assertEqual(resp_tablica["Pragma"], "no-cache")

        resp_get_logout = self.client.get(reverse("konta:wyloguj"))
        self.assertEqual(resp_get_logout.status_code, 405)

        resp_post_logout = self.client.post(reverse("konta:wyloguj"))
        self.assertEqual(resp_post_logout.status_code, 302)

        resp_po_wylogowaniu = self.client.get(reverse("tresci:tablica"))
        self.assertEqual(resp_po_wylogowaniu.status_code, 302)

    # Dodatkowe testy bezpieczeństwa i funkcjonalności (>= 20 testów łącznie)
    def test_15_prywatny_profil_ujawnia_tylko_login_i_awatar(self):
        self.client.force_login(self.u_a)
        resp = self.client.get(reverse("konta:profil_uzytkownika", args=[self.u_b.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "uzytkownik_b")
        self.assertNotContains(resp, "TajneMiastoB")
        self.assertNotContains(resp, "SekretnyOpisB")
        self.assertNotContains(resp, "b@example.com")
        self.assertNotContains(resp, "PublicznyWpisUzytkownikaB")

    def test_16_wyszukiwarka_nie_ujawnia_emaili_i_danych_prywatnych(self):
        self.client.force_login(self.u_a)
        resp = self.client.get(reverse("konta:szukaj"), {"q": "uzytkownik_b"})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "uzytkownik_b")
        self.assertNotContains(resp, "b@example.com")
        self.assertNotContains(resp, "TajneMiastoB")

    def test_17_administrator_nie_moze_odebrac_roli_samemu_sobie(self):
        self.client.force_login(self.admin)
        self.client.post(
            reverse("konta:zmien_role", args=[self.admin.pk]),
            {"rola": Uzytkownik.Rola.UZYTKOWNIK},
        )
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.rola, Uzytkownik.Rola.ADMIN)

    def test_18_zablokowane_konto_nie_moze_sie_zalogowac(self):
        self.u_a.blokada_stala = True
        self.u_a.save(update_fields=["blokada_stala"])
        resp = self.client.post(
            reverse("konta:logowanie"),
            {"username": self.u_a.username, "password": self.haslo},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.wsgi_request.user.is_authenticated)

    def test_19_log_audytu_rejestruje_odmowe_i_zmiane_roli(self):
        self.client.force_login(self.u_a)
        self.client.get(reverse("tresci:szczegoly_posta", args=[self.post_tylko_ja_b.pk]))
        self.assertTrue(
            LogAudytu.objects.filter(
                uzytkownik=self.u_a, akcja=LogAudytu.Akcja.ODMOWA_DOSTEPU
            ).exists()
        )

        self.client.force_login(self.admin)
        self.client.post(
            reverse("konta:zmien_role", args=[self.u_c.pk]),
            {"rola": Uzytkownik.Rola.MODERATOR},
        )
        self.u_c.refresh_from_db()
        self.assertEqual(self.u_c.rola, Uzytkownik.Rola.MODERATOR)
        self.assertTrue(
            LogAudytu.objects.filter(
                uzytkownik=self.admin, akcja=LogAudytu.Akcja.ZMIANA_ROLI
            ).exists()
        )

    def test_20_walidacja_obrazu_odrzuca_nieprawidlowy_plik(self):
        self.client.force_login(self.u_a)
        falszywy_obraz = SimpleUploadedFile("zly.jpg", b"to nie jest obraz", content_type="image/jpeg")
        resp = self.client.post(
            reverse("tresci:nowy_post"),
            {
                "tresc": "Post ze złym plikiem",
                "widocznosc": Post.Widocznosc.PUBLICZNY,
                "zdjecie": falszywy_obraz,
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Post.objects.filter(tresc="Post ze złym plikiem").exists())

    def test_21_moderacja_zgloszonej_tresci_znajomi_i_historia_dzialan(self):
        # Znajomy C zgłasza post „znajomi” użytkownika B
        self.client.force_login(self.u_c)
        resp_zglos = self.client.post(
            reverse("moderacja:zglos", args=["post", self.post_znajomi_b.pk]),
            {"powod": "Treść narusza regulamin"},
        )
        self.assertEqual(resp_zglos.status_code, 302)
        zgloszenie = Zgloszenie.objects.get(post=self.post_znajomi_b)

        # Moderator widzi zgłoszoną treść w panelu moderacji i ją ukrywa
        self.client.force_login(self.moderator)
        resp_podglad = self.client.get(reverse("moderacja:rozpatrz", args=[zgloszenie.pk]))
        self.assertEqual(resp_podglad.status_code, 200)
        self.assertContains(resp_podglad, "SekretDlaZnajomychUzytkownikaB")

        resp_decyzja = self.client.post(
            reverse("moderacja:rozpatrz", args=[zgloszenie.pk]),
            {"decyzja": "usun", "notatka": "Ukryto po weryfikacji"},
        )
        self.assertEqual(resp_decyzja.status_code, 302)
        self.post_znajomi_b.refresh_from_db()
        self.assertTrue(self.post_znajomi_b.ukryty)
        self.assertTrue(HistoriaModeracji.objects.filter(moderator=self.moderator).exists())

    def test_22_ochrona_przed_xss_brak_wykonania_skryptu_w_szablonie(self):
        self.client.force_login(self.u_a)
        Post.objects.create(
            autor=self.u_a,
            tresc="<script>window.xssTest=1;</script>",
            widocznosc=Post.Widocznosc.PUBLICZNY,
        )
        resp = self.client.get(reverse("tresci:tablica"))
        self.assertContains(resp, "&lt;script&gt;window.xssTest=1;&lt;/script&gt;")
        self.assertNotContains(resp, "<script>window.xssTest=1;</script>")

    def test_23_grupy_akceptacja_prosby_i_usuwanie_przez_zalozyciela(self):
        self.client.force_login(self.u_a)
        self.client.post(reverse("grupy:dolacz", args=[self.grupa_prywatna.pk]))
        czlonkostwo = CzlonkostwoGrupy.objects.get(grupa=self.grupa_prywatna, uzytkownik=self.u_a)
        self.assertEqual(czlonkostwo.status, CzlonkostwoGrupy.Status.OCZEKUJACE)

        # Obcy użytkownik C nie może zaakceptować prośby (tylko założyciel B)
        self.client.force_login(self.u_c)
        resp_c = self.client.post(reverse("grupy:akceptuj", args=[czlonkostwo.pk]))
        self.assertOdmowaBezDanych(resp_c)

        # Założyciel B akceptuje prośbę
        self.client.force_login(self.u_b)
        self.client.post(reverse("grupy:akceptuj", args=[czlonkostwo.pk]))
        czlonkostwo.refresh_from_db()
        self.assertEqual(czlonkostwo.status, CzlonkostwoGrupy.Status.CZLONEK)

        # Teraz A widzi grupę prywatną
        self.client.force_login(self.u_a)
        resp_a = self.client.get(reverse("grupy:szczegoly", args=[self.grupa_prywatna.pk]))
        self.assertEqual(resp_a.status_code, 200)

    def test_24_api_rest_egzekwuje_te_same_reguly_idor(self):
        self.client.force_login(self.u_a)
        resp_post = self.client.get(reverse("api_post_szczegoly", args=[self.post_tylko_ja_b.pk]))
        self.assertEqual(resp_post.status_code, 403)
        self.assertNotIn("SekretTylkoJaUzytkownikaB", resp_post.content.decode("utf-8"))

        resp_rozmowa = self.client.get(reverse("api_rozmowa_szczegoly", args=[self.rozmowa_bc.pk]))
        self.assertEqual(resp_rozmowa.status_code, 403)

    def test_25_wlasna_strona_404_dla_nieistniejacej_sciezki(self):
        resp = self.client.get("/nieistniejaca-podstrona-portalu/")
        self.assertEqual(resp.status_code, 404)
        self.assertContains(resp, "404", status_code=404)
