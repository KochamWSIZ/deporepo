"""
Widoki aplikacji konta: rejestracja, logowanie, wylogowanie POST, profil i jego prywatność,
zarządzanie znajomymi, blokowanie, obserwacje, wyszukiwarka oraz panel administratora.
"""

import mimetypes
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.db.models import Q
from django.http import FileResponse, HttpResponseNotAllowed
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView

from grupy.models import Grupa
from powiadomienia.models import Powiadomienie
from tresci.models import Post

from .forms import EdycjaProfiluForm, LogowanieForm, RejestracjaForm, ZmianaRoliForm
from .models import (
    BlokadaUzytkownika,
    LogAudytu,
    Obserwacja,
    Uzytkownik,
    ZaproszenieDoZnajomych,
    Znajomosc,
)
from .uprawnienia import (
    WymaganaRolaMixin,
    odmow_dostepu,
    pobierz_obiekt_lub_403,
    wymagaj_roli,
    zapisz_zdarzenie_audytu,
)


class RejestracjaView(CreateView):
    """Rejestracja nowego użytkownika (zawsze z rolą Użytkownik)."""

    form_class = RejestracjaForm
    template_name = "konta/rejestracja.html"
    success_url = reverse_lazy("tresci:tablica")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("tresci:tablica")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        uzytkownik = form.save()
        login(self.request, uzytkownik)
        messages.success(self.request, "Konto zostało utworzone. Witamy w portalu!")
        return redirect(self.success_url)


class LogowanieView(LoginView):
    """Logowanie użytkownika z weryfikacją blokady konta."""

    form_class = LogowanieForm
    template_name = "konta/logowanie.html"
    redirect_authenticated_user = True


class WylogowanieView(LogoutView):
    """Wylogowanie wyłącznie metodą POST (ochrona przed CSRF/wylogowaniem przez GET)."""

    http_method_names = ["post"]


@login_required
def moj_profil_view(request):
    """Przekierowuje na widok własnego profilu użytkownika."""
    return redirect("konta:profil_uzytkownika", pk=request.user.pk)


@login_required
def edycja_profilu_view(request):
    """
    Edycja własnego profilu pod adresem bez ID (/profil/edycja/).
    Edytuje wyłącznie request.user, co uniemożliwia podmianę ID innego użytkownika.
    """
    if request.user.czy_zablokowany():
        return redirect("konta:logowanie")

    if request.method == "POST":
        form = EdycjaProfiluForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Twój profil został zaktualizowany.")
            return redirect("konta:profil_uzytkownika", pk=request.user.pk)
    else:
        form = EdycjaProfiluForm(instance=request.user)

    return render(request, "konta/edycja_profilu.html", {"form": form})


@login_required
def profil_uzytkownika_view(request, pk):
    """
    Wyświetla profil użytkownika z poszanowaniem blokad i prywatności:
    - zablokowany lub nieistniejący użytkownik -> neutralne 403,
    - profil prywatny oglądany przez obcą osobę -> wyłącznie login i awatar.
    """
    cel, blad = pobierz_obiekt_lub_403(
        Uzytkownik.objects.all(), pk, request, obiekt_typ="Uzytkownik"
    )
    if blad:
        return blad

    czy_wlasny = cel.pk == request.user.pk
    if not czy_wlasny and BlokadaUzytkownika.czy_istnieje_blokada_miedzy(request.user, cel):
        return odmow_dostepu(
            request,
            obiekt_typ="Uzytkownik",
            obiekt_id=cel.pk,
            powod="Próba wyświetlenia profilu przy aktywnej blokadzie użytkowników",
        )

    czy_znajomy = request.user.czy_znajomy(cel)
    czy_pelny_widok = czy_wlasny or cel.profil_publiczny or czy_znajomy or request.user.czy_admin()

    posty = []
    if czy_pelny_widok:
        posty = (
            Post.objects.widoczne_dla(request.user)
            .filter(autor=cel, grupa__isnull=True)
            .select_related("autor")
            .prefetch_related("polubienia", "komentarze")
            .order_by("-utworzono")
        )

    oczekujace_odebrane = None
    oczekujace_wyslane = None
    if not czy_wlasny:
        oczekujace_odebrane = ZaproszenieDoZnajomych.objects.filter(
            od_uzytkownika=cel,
            do_uzytkownika=request.user,
            status=ZaproszenieDoZnajomych.Status.OCZEKUJACE,
        ).first()
        oczekujace_wyslane = ZaproszenieDoZnajomych.objects.filter(
            od_uzytkownika=request.user,
            do_uzytkownika=cel,
            status=ZaproszenieDoZnajomych.Status.OCZEKUJACE,
        ).first()

    czy_obserwowany = (
        False
        if czy_wlasny
        else Obserwacja.objects.filter(obserwujacy=request.user, obserwowany=cel).exists()
    )

    kontekst = {
        "cel": cel,
        "czy_wlasny": czy_wlasny,
        "czy_znajomy": czy_znajomy,
        "czy_pelny_widok": czy_pelny_widok,
        "pokaz_status_online": czy_wlasny or czy_znajomy,
        "posty": posty,
        "oczekujace_odebrane": oczekujace_odebrane,
        "oczekujace_wyslane": oczekujace_wyslane,
        "czy_obserwowany": czy_obserwowany,
    }
    return render(request, "konta/profil.html", kontekst)


@login_required
def chroniony_avatar_view(request, pk):
    """
    Serwuje plik awatara wyłącznie po weryfikacji dostępu (brak blokady między użytkownikami).
    """
    cel, blad = pobierz_obiekt_lub_403(
        Uzytkownik.objects.all(), pk, request, obiekt_typ="Avatar"
    )
    if blad:
        return blad

    if cel.pk != request.user.pk and BlokadaUzytkownika.czy_istnieje_blokada_miedzy(
        request.user, cel
    ):
        return odmow_dostepu(
            request,
            obiekt_typ="Avatar",
            obiekt_id=cel.pk,
            powod="Próba pobrania awatara przy aktywnej blokadzie",
        )

    if not cel.avatar:
        return odmow_dostepu(
            request, obiekt_typ="Avatar", obiekt_id=cel.pk, powod="Brak pliku awatara"
        )

    try:
        plik = cel.avatar.open("rb")
    except FileNotFoundError:
        return odmow_dostepu(
            request, obiekt_typ="Avatar", obiekt_id=cel.pk, powod="Plik awatara niedostępny"
        )

    typ_mime, _ = mimetypes.guess_type(cel.avatar.name)
    odpowiedz = FileResponse(plik, content_type=typ_mime or "application/octet-stream")
    odpowiedz["X-Content-Type-Options"] = "nosniff"
    return odpowiedz


@login_required
def znajomi_lista_view(request):
    """Lista znajomych, zaproszeń oraz zablokowanych użytkowników."""
    znajomi_ids = Znajomosc.pobierz_id_znajomych(request.user)
    znajomi = Uzytkownik.objects.filter(id__in=znajomi_ids).order_by("username")

    odebrane = ZaproszenieDoZnajomych.objects.filter(
        do_uzytkownika=request.user, status=ZaproszenieDoZnajomych.Status.OCZEKUJACE
    ).select_related("od_uzytkownika")

    wyslane = ZaproszenieDoZnajomych.objects.filter(
        od_uzytkownika=request.user, status=ZaproszenieDoZnajomych.Status.OCZEKUJACE
    ).select_related("do_uzytkownika")

    zablokowani = BlokadaUzytkownika.objects.filter(blokujacy=request.user).select_related(
        "zablokowany"
    )

    wykluczeni = BlokadaUzytkownika.pobierz_id_wykluczonych(request.user) | znajomi_ids | {
        request.user.id
    }
    propozycje = (
        Uzytkownik.objects.filter(is_active=True, blokada_stala=False)
        .exclude(id__in=wykluczeni)
        .order_by("username")[:12]
    )

    return render(
        request,
        "konta/znajomi.html",
        {
            "znajomi": znajomi,
            "odebrane": odebrane,
            "wyslane": wyslane,
            "zablokowani": zablokowani,
            "propozycje": propozycje,
        },
    )


@login_required
def wyslij_zaproszenie_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    cel, blad = pobierz_obiekt_lub_403(
        Uzytkownik.objects.filter(is_active=True), pk, request, obiekt_typ="Uzytkownik"
    )
    if blad:
        return blad

    if cel.pk == request.user.pk or BlokadaUzytkownika.czy_istnieje_blokada_miedzy(
        request.user, cel
    ):
        return odmow_dostepu(
            request, obiekt_typ="Zaproszenie", obiekt_id=cel.pk, powod="Blokada relacji"
        )

    if Znajomosc.czy_sa_znajomymi(request.user, cel):
        messages.info(request, "Jesteście już znajomymi.")
        return redirect("konta:profil_uzytkownika", pk=cel.pk)

    istniejace = ZaproszenieDoZnajomych.objects.filter(
        od_uzytkownika=request.user,
        do_uzytkownika=cel,
        status=ZaproszenieDoZnajomych.Status.OCZEKUJACE,
    ).exists()
    if not istniejace:
        ZaproszenieDoZnajomych.objects.create(od_uzytkownika=request.user, do_uzytkownika=cel)
        Powiadomienie.utworz(
            odbiorca=cel,
            nadawca=request.user,
            typ=Powiadomienie.Typ.ZAPROSZENIE,
            tresc=f"{request.user.username} wysłał(a) Ci zaproszenie do znajomych.",
            link="/znajomi/",
        )
        messages.success(request, f"Wysłano zaproszenie do {cel.username}.")

    return redirect("konta:profil_uzytkownika", pk=cel.pk)


@login_required
def akceptuj_zaproszenie_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    zaproszenie, blad = pobierz_obiekt_lub_403(
        ZaproszenieDoZnajomych.objects.do_akceptacji_przez(request.user),
        pk,
        request,
        obiekt_typ="ZaproszenieDoZnajomych",
    )
    if blad:
        return blad

    if BlokadaUzytkownika.czy_istnieje_blokada_miedzy(
        request.user, zaproszenie.od_uzytkownika
    ):
        return odmow_dostepu(
            request, obiekt_typ="ZaproszenieDoZnajomych", obiekt_id=pk, powod="Blokada relacji"
        )

    zaproszenie.status = ZaproszenieDoZnajomych.Status.ZAAKCEPTOWANE
    zaproszenie.save(update_fields=["status", "zaktualizowano"])
    Znajomosc.utworz_znajomosc(zaproszenie.od_uzytkownika, request.user)

    Powiadomienie.utworz(
        odbiorca=zaproszenie.od_uzytkownika,
        nadawca=request.user,
        typ=Powiadomienie.Typ.AKCEPTACJA,
        tresc=f"{request.user.username} zaakceptował(a) Twoje zaproszenie do znajomych.",
        link=f"/uzytkownik/{request.user.pk}/",
    )
    messages.success(request, f"{zaproszenie.od_uzytkownika.username} jest teraz Twoim znajomym.")
    return redirect("konta:znajomi")


@login_required
def odrzuc_zaproszenie_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    zaproszenie, blad = pobierz_obiekt_lub_403(
        ZaproszenieDoZnajomych.objects.do_akceptacji_przez(request.user),
        pk,
        request,
        obiekt_typ="ZaproszenieDoZnajomych",
    )
    if blad:
        return blad

    zaproszenie.status = ZaproszenieDoZnajomych.Status.ODRZUCONE
    zaproszenie.save(update_fields=["status", "zaktualizowano"])
    messages.info(request, "Zaproszenie zostało odrzucone.")
    return redirect("konta:znajomi")


@login_required
def usun_znajomego_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    cel, blad = pobierz_obiekt_lub_403(
        Uzytkownik.objects.all(), pk, request, obiekt_typ="Uzytkownik"
    )
    if blad:
        return blad

    Znajomosc.usun_znajomosc(request.user, cel)
    messages.info(request, f"Usunięto {cel.username} ze znajomych.")
    return redirect("konta:znajomi")


@login_required
def zablokuj_uzytkownika_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    cel, blad = pobierz_obiekt_lub_403(
        Uzytkownik.objects.all(), pk, request, obiekt_typ="Uzytkownik"
    )
    if blad:
        return blad

    if cel.pk == request.user.pk:
        return odmow_dostepu(request, obiekt_typ="BlokadaUzytkownika", powod="Samoblokada")

    BlokadaUzytkownika.objects.get_or_create(blokujacy=request.user, zablokowany=cel)
    Znajomosc.usun_znajomosc(request.user, cel)
    Obserwacja.objects.filter(
        Q(obserwujacy=request.user, obserwowany=cel)
        | Q(obserwujacy=cel, obserwowany=request.user)
    ).delete()
    ZaproszenieDoZnajomych.objects.filter(
        Q(od_uzytkownika=request.user, do_uzytkownika=cel)
        | Q(od_uzytkownika=cel, do_uzytkownika=request.user)
    ).filter(status=ZaproszenieDoZnajomych.Status.OCZEKUJACE).update(
        status=ZaproszenieDoZnajomych.Status.ODRZUCONE
    )

    zapisz_zdarzenie_audytu(
        request,
        akcja=LogAudytu.Akcja.BLOKADA_RELACJI,
        obiekt_typ="Uzytkownik",
        obiekt_id=cel.pk,
        szczegoly=f"Zablokowano relację z {cel.username}",
    )
    messages.warning(request, f"Zablokowano użytkownika {cel.username}.")
    return redirect("konta:znajomi")


@login_required
def odblokuj_uzytkownika_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    cel, blad = pobierz_obiekt_lub_403(
        Uzytkownik.objects.all(), pk, request, obiekt_typ="Uzytkownik"
    )
    if blad:
        return blad

    BlokadaUzytkownika.objects.filter(blokujacy=request.user, zablokowany=cel).delete()
    messages.success(request, f"Odblokowano użytkownika {cel.username}.")
    return redirect("konta:znajomi")


@login_required
def przelacz_obserwacje_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    cel, blad = pobierz_obiekt_lub_403(
        Uzytkownik.objects.filter(is_active=True), pk, request, obiekt_typ="Uzytkownik"
    )
    if blad:
        return blad

    if cel.pk == request.user.pk or BlokadaUzytkownika.czy_istnieje_blokada_miedzy(
        request.user, cel
    ):
        return odmow_dostepu(
            request, obiekt_typ="Obserwacja", obiekt_id=cel.pk, powod="Blokada relacji"
        )

    istniejaca = Obserwacja.objects.filter(obserwujacy=request.user, obserwowany=cel)
    if istniejaca.exists():
        istniejaca.delete()
        messages.info(request, f"Przestałeś obserwować {cel.username}.")
    else:
        Obserwacja.objects.create(obserwujacy=request.user, obserwowany=cel)
        messages.success(request, f"Obserwujesz teraz {cel.username}.")
    return redirect("konta:profil_uzytkownika", pk=cel.pk)


@login_required
def szukaj_view(request):
    """
    Wyszukiwarka użytkowników i grup.
    Minimalizacja danych: wyniki nigdy nie ujawniają e-maili ani danych z profili prywatnych.
    """
    fraza = request.GET.get("q", "").strip()
    uzytkownicy = []
    grupy = []

    if fraza:
        wykluczeni = BlokadaUzytkownika.pobierz_id_wykluczonych(request.user)
        uzytkownicy = (
            Uzytkownik.objects.filter(username__icontains=fraza, is_active=True)
            .exclude(id__in=wykluczeni)
            .only("id", "username", "avatar", "profil_publiczny", "miasto")
            .order_by("username")[:25]
        )
        grupy = (
            Grupa.objects.do_dolaczenia_przez(request.user)
            .filter(nazwa__icontains=fraza)
            .order_by("nazwa")[:25]
        )

    return render(
        request,
        "konta/szukaj.html",
        {"fraza": fraza, "uzytkownicy": uzytkownicy, "grupy": grupy},
    )


class PanelAdminaView(WymaganaRolaMixin, View):
    """Panel administratora: zarządzanie rolami, blokadami użytkowników oraz przegląd audytu."""

    dozwolone_role = (Uzytkownik.Rola.ADMIN,)

    def get(self, request):
        uzytkownicy = Uzytkownik.objects.all().order_by("username")
        grupy = Grupa.objects.select_related("zalozyciel").order_by("-utworzono")[:20]
        logi = LogAudytu.objects.select_related("uzytkownik").order_by("-utworzono")[:40]
        return render(
            request,
            "konta/panel_admina.html",
            {
                "uzytkownicy": uzytkownicy,
                "grupy": grupy,
                "logi": logi,
                "role_choices": Uzytkownik.Rola.choices,
            },
        )


@wymagaj_roli(Uzytkownik.Rola.ADMIN)
def zmien_role_uzytkownika_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    cel, blad = pobierz_obiekt_lub_403(
        Uzytkownik.objects.all(), pk, request, obiekt_typ="Uzytkownik"
    )
    if blad:
        return blad

    if cel.pk == request.user.pk:
        messages.error(request, "Administrator nie może zmienić ani odebrać roli samemu sobie.")
        return redirect("konta:panel_admina")

    form = ZmianaRoliForm(request.POST, instance=cel)
    if form.is_valid():
        stara_rola = Uzytkownik.objects.get(pk=cel.pk).rola
        zapisany = form.save()
        zapisz_zdarzenie_audytu(
            request,
            akcja=LogAudytu.Akcja.ZMIANA_ROLI,
            obiekt_typ="Uzytkownik",
            obiekt_id=cel.pk,
            szczegoly=f"{cel.username}: {stara_rola} -> {zapisany.rola}",
        )
        messages.success(request, f"Zmieniono rolę użytkownika {cel.username}.")
    else:
        messages.error(request, "Nieprawidłowa wartość roli.")

    return redirect("konta:panel_admina")


@wymagaj_roli(Uzytkownik.Rola.ADMIN)
def przelacz_blokade_konta_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    cel, blad = pobierz_obiekt_lub_403(
        Uzytkownik.objects.all(), pk, request, obiekt_typ="Uzytkownik"
    )
    if blad:
        return blad

    if cel.pk == request.user.pk:
        messages.error(request, "Nie możesz zablokować własnego konta.")
        return redirect("konta:panel_admina")

    if cel.czy_zablokowany():
        cel.blokada_stala = False
        cel.zablokowany_do = None
        cel.blokada_powod = ""
        cel.is_active = True
        cel.save(update_fields=["blokada_stala", "zablokowany_do", "blokada_powod", "is_active"])
        opis = f"Odblokowano konto {cel.username}"
        messages.success(request, opis)
    else:
        cel.zablokowany_do = timezone.now() + timedelta(days=30)
        cel.blokada_powod = "Blokada administracyjna"
        cel.save(update_fields=["zablokowany_do", "blokada_powod"])
        opis = f"Zablokowano konto {cel.username} na 30 dni"
        messages.warning(request, opis)

    zapisz_zdarzenie_audytu(
        request,
        akcja=LogAudytu.Akcja.BLOKADA_KONTA,
        obiekt_typ="Uzytkownik",
        obiekt_id=cel.pk,
        szczegoly=opis,
    )
    return redirect("konta:panel_admina")
