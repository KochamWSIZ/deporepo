"""
Widoki aplikacji moderacja:
- zgłaszanie widocznych treści i użytkowników,
- panel moderatora (dostępny wyłącznie dla Moderatora i Administratora),
- podgląd wyłącznie zgłoszonej treści i historia działań moderacyjnych.
"""

from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views import View

from konta.models import BlokadaUzytkownika, LogAudytu, Uzytkownik
from konta.uprawnienia import (
    WymaganaRolaMixin,
    odmow_dostepu,
    pobierz_obiekt_lub_403,
    zapisz_zdarzenie_audytu,
)
from tresci.models import Komentarz, Post

from .forms import DecyzjaModeracjiForm, ZgloszenieForm
from .models import HistoriaModeracji, Zgloszenie


@login_required
def zglos_tresc_view(request, typ, pk):
    """
    Pozwala zgłosić wyłącznie taki post/komentarz, który użytkownik ma prawo widzieć,
    lub aktywnego użytkownika.
    """
    if request.user.czy_zablokowany():
        return redirect("konta:logowanie")

    post = None
    komentarz = None
    zgloszony_uzytkownik = None
    opis_celu = ""

    if typ == Zgloszenie.TypObiektu.POST:
        post, blad = pobierz_obiekt_lub_403(
            Post.objects.widoczne_dla(request.user), pk, request, obiekt_typ="Post"
        )
        if blad:
            return blad
        opis_celu = f"Post użytkownika {post.autor.username}"
    elif typ == Zgloszenie.TypObiektu.KOMENTARZ:
        komentarz, blad = pobierz_obiekt_lub_403(
            Komentarz.objects.widoczne_dla(request.user), pk, request, obiekt_typ="Komentarz"
        )
        if blad:
            return blad
        opis_celu = f"Komentarz użytkownika {komentarz.autor.username}"
    elif typ == Zgloszenie.TypObiektu.UZYTKOWNIK:
        zgloszony_uzytkownik, blad = pobierz_obiekt_lub_403(
            Uzytkownik.objects.filter(is_active=True), pk, request, obiekt_typ="Uzytkownik"
        )
        if blad:
            return blad
        if zgloszony_uzytkownik.pk == request.user.pk or BlokadaUzytkownika.czy_istnieje_blokada_miedzy(
            request.user, zgloszony_uzytkownik
        ):
            return odmow_dostepu(
                request, obiekt_typ="Zgloszenie", obiekt_id=pk, powod="Niedozwolone zgłoszenie"
            )
        opis_celu = f"Profil użytkownika {zgloszony_uzytkownik.username}"
    else:
        return odmow_dostepu(request, obiekt_typ="Zgloszenie", powod="Nieznany typ zgłoszenia")

    if request.method == "POST":
        form = ZgloszenieForm(request.POST)
        if form.is_valid():
            zgloszenie = form.save(commit=False)
            zgloszenie.zglaszajacy = request.user
            zgloszenie.typ_obiektu = typ
            zgloszenie.post = post
            zgloszenie.komentarz = komentarz
            zgloszenie.zgloszony_uzytkownik = zgloszony_uzytkownik
            zgloszenie.save()
            messages.success(request, "Zgłoszenie zostało przekazane do moderatorów.")
            return redirect("tresci:tablica")
    else:
        form = ZgloszenieForm()

    return render(
        request,
        "moderacja/zglos.html",
        {"form": form, "opis_celu": opis_celu, "typ": typ},
    )


class PanelModeracjiView(WymaganaRolaMixin, View):
    """Lista zgłoszeń oraz historia działań moderatorów."""

    dozwolone_role = (Uzytkownik.Rola.MODERATOR, Uzytkownik.Rola.ADMIN)

    def get(self, request):
        status_filtr = request.GET.get("status", "nowe")
        zgloszenia = Zgloszenie.objects.select_related(
            "zglaszajacy", "post__autor", "komentarz__autor", "zgloszony_uzytkownik", "rozpatrzyl"
        )
        if status_filtr in {s for s, _ in Zgloszenie.Status.choices}:
            zgloszenia = zgloszenia.filter(status=status_filtr)

        historia = HistoriaModeracji.objects.select_related(
            "moderator", "uzytkownik_dotyczacy"
        )[:40]

        return render(
            request,
            "moderacja/panel.html",
            {
                "zgloszenia": zgloszenia[:50],
                "historia": historia,
                "status_filtr": status_filtr,
            },
        )


class RozpatrzZgloszenieView(WymaganaRolaMixin, View):
    """
    Szczegóły konkretnego zgłoszenia.
    Moderator widzi tutaj wyłącznie zgłoszoną treść (nawet jeśli była „tylko dla znajomych”),
    bez dostępu do pozostałych prywatnych postów ani prywatnych wiadomości użytkownika.
    """

    dozwolone_role = (Uzytkownik.Rola.MODERATOR, Uzytkownik.Rola.ADMIN)

    def get(self, request, pk):
        zgloszenie, blad = pobierz_obiekt_lub_403(
            Zgloszenie.objects.select_related(
                "zglaszajacy", "post__autor", "komentarz__autor", "zgloszony_uzytkownik"
            ),
            pk,
            request,
            obiekt_typ="Zgloszenie",
        )
        if blad:
            return blad

        return render(
            request,
            "moderacja/szczegoly_zgloszenia.html",
            {"zgloszenie": zgloszenie, "form": DecyzjaModeracjiForm()},
        )

    def post(self, request, pk):
        zgloszenie, blad = pobierz_obiekt_lub_403(
            Zgloszenie.objects.select_related(
                "zglaszajacy", "post__autor", "komentarz__autor", "zgloszony_uzytkownik"
            ),
            pk,
            request,
            obiekt_typ="Zgloszenie",
        )
        if blad:
            return blad

        form = DecyzjaModeracjiForm(request.POST)
        if not form.is_valid():
            return render(
                request,
                "moderacja/szczegoly_zgloszenia.html",
                {"zgloszenie": zgloszenie, "form": form},
            )

        decyzja = form.cleaned_data["decyzja"]
        notatka = form.cleaned_data["notatka"]
        dni = form.cleaned_data.get("czas_blokady_dni") or 7
        cel_uzytkownik = zgloszenie.autor_zgloszonej_tresci()

        if decyzja == "usun":
            if zgloszenie.post:
                zgloszenie.post.ukryty = True
                zgloszenie.post.save(update_fields=["ukryty"])
                akcja_opis = "Ukryto zgłoszony post"
            elif zgloszenie.komentarz:
                zgloszenie.komentarz.ukryty = True
                zgloszenie.komentarz.save(update_fields=["ukryty"])
                akcja_opis = "Ukryto zgłoszony komentarz"
            else:
                akcja_opis = "Oznaczono zgłoszenie jako rozwiązane (usunięcie)"
            zgloszenie.status = Zgloszenie.Status.USUNIETO_TRESC

        elif decyzja == "zablokuj":
            if not cel_uzytkownik:
                messages.error(request, "Brak powiązanego użytkownika do zablokowania.")
                return redirect("moderacja:rozpatrz", pk=zgloszenie.pk)
            if cel_uzytkownik.pk == request.user.pk or (
                cel_uzytkownik.czy_admin() and not request.user.czy_admin()
            ):
                messages.error(request, "Nie masz uprawnień do zablokowania tego konta.")
                return redirect("moderacja:rozpatrz", pk=zgloszenie.pk)

            cel_uzytkownik.zablokowany_do = timezone.now() + timedelta(days=dni)
            cel_uzytkownik.blokada_powod = notatka or "Naruszenie regulaminu portalu"
            cel_uzytkownik.save(update_fields=["zablokowany_do", "blokada_powod"])

            if zgloszenie.post:
                zgloszenie.post.ukryty = True
                zgloszenie.post.save(update_fields=["ukryty"])
            if zgloszenie.komentarz:
                zgloszenie.komentarz.ukryty = True
                zgloszenie.komentarz.save(update_fields=["ukryty"])

            zgloszenie.status = Zgloszenie.Status.ZABLOKOWANO_AUTORA
            akcja_opis = f"Blokada konta na {dni} dni"
            zapisz_zdarzenie_audytu(
                request,
                akcja=LogAudytu.Akcja.BLOKADA_KONTA,
                obiekt_typ="Uzytkownik",
                obiekt_id=cel_uzytkownik.pk,
                szczegoly=f"Blokada moderatorska ({dni} dni): {cel_uzytkownik.username}",
            )
        else:
            zgloszenie.status = Zgloszenie.Status.ODRZUCONO
            akcja_opis = "Odrzucono zgłoszenie"

        zgloszenie.rozpatrzyl = request.user
        zgloszenie.notatka_moderatora = notatka
        zgloszenie.rozpatrzono = timezone.now()
        zgloszenie.save(
            update_fields=["status", "rozpatrzyl", "notatka_moderatora", "rozpatrzono"]
        )

        HistoriaModeracji.objects.create(
            moderator=request.user,
            akcja=akcja_opis,
            cel_opis=f"{zgloszenie.get_typ_obiektu_display()} ({cel_uzytkownik.username if cel_uzytkownik else '-'})",
            zgloszenie=zgloszenie,
            uzytkownik_dotyczacy=cel_uzytkownik,
        )

        messages.success(request, f"Zapisano decyzję: {akcja_opis}.")
        return redirect("moderacja:panel")
