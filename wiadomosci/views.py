"""
Widoki aplikacji wiadomosci: lista rozmów, inicjowanie rozmowy i czat 1 na 1.
Każdy dostęp weryfikowany jest przez Rozmowa.objects.widoczne_dla(request.user).
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from konta.models import BlokadaUzytkownika, Uzytkownik, Znajomosc
from konta.uprawnienia import odmow_dostepu, pobierz_obiekt_lub_403
from powiadomienia.models import Powiadomienie

from .forms import WiadomoscForm
from .models import Rozmowa


@login_required
def lista_rozmow_view(request):
    rozmowy = (
        Rozmowa.objects.widoczne_dla(request.user)
        .select_related("uczestnik1", "uczestnik2")
        .prefetch_related("wiadomosci")
    )

    elementy = []
    for r in rozmowy:
        rozmowca = r.drugi_uczestnik(request.user)
        ostatnia = r.wiadomosci.last()
        nieprzeczytane = r.wiadomosci.filter(przeczytana=False).exclude(nadawca=request.user).count()
        elementy.append(
            {
                "rozmowa": r,
                "rozmowca": rozmowca,
                "ostatnia": ostatnia,
                "nieprzeczytane": nieprzeczytane,
            }
        )

    wykluczeni = BlokadaUzytkownika.pobierz_id_wykluczonych(request.user)
    znajomi_ids = Znajomosc.pobierz_id_znajomych(request.user)
    znajomi = Uzytkownik.objects.filter(id__in=znajomi_ids).exclude(id__in=wykluczeni)

    return render(
        request,
        "wiadomosci/lista.html",
        {"elementy": elementy, "znajomi": znajomi},
    )


@login_required
def rozpocznij_rozmowe_view(request, uzytkownik_pk):
    cel, blad = pobierz_obiekt_lub_403(
        Uzytkownik.objects.filter(is_active=True),
        uzytkownik_pk,
        request,
        obiekt_typ="Uzytkownik",
    )
    if blad:
        return blad

    if cel.pk == request.user.pk or BlokadaUzytkownika.czy_istnieje_blokada_miedzy(
        request.user, cel
    ):
        return odmow_dostepu(
            request,
            obiekt_typ="Rozmowa",
            obiekt_id=cel.pk,
            powod="Próba otwarcia rozmowy mimo blokady użytkownika",
        )

    rozmowa = Rozmowa.pobierz_lub_utworz(request.user, cel)
    return redirect("wiadomosci:rozmowa", pk=rozmowa.pk)


@login_required
def szczegoly_rozmowy_view(request, pk):
    """
    Odczyt i wysyłanie wiadomości w rozmowie 1 na 1.
    Pobiera rozmowę wyłącznie z Rozmowa.objects.widoczne_dla(request.user) —
    osoby trzecie, moderator oraz administrator dostają neutralne 403.
    """
    rozmowa, blad = pobierz_obiekt_lub_403(
        Rozmowa.objects.widoczne_dla(request.user).select_related("uczestnik1", "uczestnik2"),
        pk,
        request,
        obiekt_typ="Rozmowa",
    )
    if blad:
        return blad

    rozmowca = rozmowa.drugi_uczestnik(request.user)
    czy_zablokowana = BlokadaUzytkownika.czy_istnieje_blokada_miedzy(request.user, rozmowca)

    if request.method == "POST":
        if czy_zablokowana or rozmowca.czy_zablokowany():
            return odmow_dostepu(
                request,
                obiekt_typ="Wiadomosc",
                obiekt_id=rozmowa.pk,
                powod="Próba wysłania wiadomości do zablokowanego/blokującego użytkownika",
            )
        form = WiadomoscForm(request.POST)
        if form.is_valid():
            wiadomosc = form.save(commit=False)
            wiadomosc.rozmowa = rozmowa
            wiadomosc.nadawca = request.user
            wiadomosc.save()
            Rozmowa.objects.filter(pk=rozmowa.pk).update(zaktualizowano=timezone.now())
            Powiadomienie.utworz(
                odbiorca=rozmowca,
                nadawca=request.user,
                typ=Powiadomienie.Typ.WIADOMOSC,
                tresc=f"Nowa wiadomość od {request.user.username}.",
                link=f"/wiadomosci/{rozmowa.pk}/",
            )
            return redirect("wiadomosci:rozmowa", pk=rozmowa.pk)
    else:
        form = WiadomoscForm()

    # Oznaczenie wiadomości przychodzących jako przeczytane
    rozmowa.wiadomosci.filter(przeczytana=False).exclude(nadawca=request.user).update(
        przeczytana=True
    )

    wiadomosci_lista = rozmowa.wiadomosci.select_related("nadawca").order_by("utworzono")
    return render(
        request,
        "wiadomosci/rozmowa.html",
        {
            "rozmowa": rozmowa,
            "rozmowca": rozmowca,
            "wiadomosci_lista": wiadomosci_lista,
            "form": form,
            "czy_zablokowana": czy_zablokowana,
        },
    )
