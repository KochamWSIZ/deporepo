"""
Widoki aplikacji grupy: lista, tworzenie, szczegóły (z blokadą IDOR dla grup prywatnych),
dołączanie, akceptacja próśb przez założyciela oraz usuwanie członków.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseNotAllowed
from django.shortcuts import redirect, render

from konta.uprawnienia import odmow_dostepu, pobierz_obiekt_lub_403
from powiadomienia.models import Powiadomienie
from tresci.forms import PostGrupowyForm
from tresci.models import Post

from .forms import GrupaForm
from .models import CzlonkostwoGrupy, Grupa


@login_required
def lista_grup_view(request):
    wszystkie = Grupa.objects.do_dolaczenia_przez(request.user).select_related("zalozyciel")
    moje_czlonkostwa = {
        c.grupa_id: c.status
        for c in CzlonkostwoGrupy.objects.filter(uzytkownik=request.user)
    }

    grupy_z_statusem = []
    for g in wszystkie:
        status = moje_czlonkostwa.get(g.id)
        if g.zalozyciel_id == request.user.id:
            status = CzlonkostwoGrupy.Status.CZLONEK
        grupy_z_statusem.append({"grupa": g, "status_czlonkostwa": status})

    return render(
        request,
        "grupy/lista.html",
        {"grupy_z_statusem": grupy_z_statusem},
    )


@login_required
def nowa_grupa_view(request):
    if request.user.czy_zablokowany():
        return redirect("konta:logowanie")

    if request.method == "POST":
        form = GrupaForm(request.POST)
        if form.is_valid():
            grupa = form.save(commit=False)
            grupa.zalozyciel = request.user
            grupa.save()
            CzlonkostwoGrupy.objects.create(
                grupa=grupa,
                uzytkownik=request.user,
                status=CzlonkostwoGrupy.Status.CZLONEK,
            )
            messages.success(request, f"Utworzono grupę „{grupa.nazwa}”.")
            return redirect("grupy:szczegoly", pk=grupa.pk)
    else:
        form = GrupaForm()

    return render(request, "grupy/nowa.html", {"form": form})


@login_required
def szczegoly_grupy_view(request, pk):
    """
    Szczegóły grupy pobierane wyłącznie z Grupa.objects.widoczne_dla(request.user).
    Osoba spoza grupy prywatnej otrzymuje neutralne 403.
    """
    grupa, blad = pobierz_obiekt_lub_403(
        Grupa.objects.widoczne_dla(request.user),
        pk,
        request,
        obiekt_typ="Grupa",
    )
    if blad:
        return blad

    czy_zalozyciel = grupa.zalozyciel_id == request.user.id
    czy_czlonek = grupa.czy_czlonek(request.user)

    posty = (
        Post.objects.widoczne_dla(request.user)
        .filter(grupa=grupa)
        .select_related("autor", "grupa")
        .prefetch_related("polubienia", "komentarze")
        .order_by("-utworzono")
    )

    czlonkowie = grupa.czlonkostwa.filter(
        status=CzlonkostwoGrupy.Status.CZLONEK
    ).select_related("uzytkownik")

    oczekujace = []
    if czy_zalozyciel or request.user.czy_admin():
        oczekujace = grupa.czlonkostwa.filter(
            status=CzlonkostwoGrupy.Status.OCZEKUJACE
        ).select_related("uzytkownik")

    form_posta = PostGrupowyForm() if czy_czlonek else None

    return render(
        request,
        "grupy/szczegoly.html",
        {
            "grupa": grupa,
            "czy_zalozyciel": czy_zalozyciel,
            "czy_czlonek": czy_czlonek,
            "posty": posty,
            "czlonkowie": czlonkowie,
            "oczekujace": oczekujace,
            "form_posta": form_posta,
        },
    )


@login_required
def dolacz_do_grupy_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    grupa, blad = pobierz_obiekt_lub_403(
        Grupa.objects.do_dolaczenia_przez(request.user),
        pk,
        request,
        obiekt_typ="Grupa",
    )
    if blad:
        return blad

    istniejace = CzlonkostwoGrupy.objects.filter(grupa=grupa, uzytkownik=request.user).first()
    if istniejace:
        messages.info(request, "Twoje zgłoszenie lub członkostwo w tej grupie już istnieje.")
        return redirect("grupy:lista")

    if grupa.typ == Grupa.Typ.PUBLICZNA:
        CzlonkostwoGrupy.objects.create(
            grupa=grupa, uzytkownik=request.user, status=CzlonkostwoGrupy.Status.CZLONEK
        )
        messages.success(request, f"Dołączyłeś do grupy „{grupa.nazwa}”.")
        return redirect("grupy:szczegoly", pk=grupa.pk)

    CzlonkostwoGrupy.objects.create(
        grupa=grupa, uzytkownik=request.user, status=CzlonkostwoGrupy.Status.OCZEKUJACE
    )
    Powiadomienie.utworz(
        odbiorca=grupa.zalozyciel,
        nadawca=request.user,
        typ=Powiadomienie.Typ.GRUPA,
        tresc=f"{request.user.username} prosi o dołączenie do grupy prywatnej „{grupa.nazwa}”.",
        link=f"/grupy/{grupa.pk}/",
    )
    messages.info(request, "Wysłano prośbę o dołączenie do grupy prywatnej.")
    return redirect("grupy:lista")


@login_required
def opusc_grupe_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    grupa, blad = pobierz_obiekt_lub_403(
        Grupa.objects.widoczne_dla(request.user),
        pk,
        request,
        obiekt_typ="Grupa",
    )
    if blad:
        return blad

    if grupa.zalozyciel_id == request.user.id:
        messages.error(request, "Założyciel nie może opuścić własnej grupy.")
        return redirect("grupy:szczegoly", pk=grupa.pk)

    CzlonkostwoGrupy.objects.filter(grupa=grupa, uzytkownik=request.user).delete()
    messages.info(request, f"Opuszczono grupę „{grupa.nazwa}”.")
    return redirect("grupy:lista")


@login_required
def dodaj_post_w_grupie_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    grupa, blad = pobierz_obiekt_lub_403(
        Grupa.objects.widoczne_dla(request.user),
        pk,
        request,
        obiekt_typ="Grupa",
    )
    if blad:
        return blad

    if not grupa.czy_czlonek(request.user):
        return odmow_dostepu(
            request,
            obiekt_typ="Grupa",
            obiekt_id=grupa.pk,
            powod="Próba publikacji posta w grupie przez osobę niebędącą członkiem",
        )

    form = PostGrupowyForm(request.POST, request.FILES)
    if form.is_valid():
        post = form.save(commit=False)
        post.autor = request.user
        post.grupa = grupa
        post.widocznosc = (
            Post.Widocznosc.ZNAJOMI
            if grupa.typ == Grupa.Typ.PRYWATNA
            else Post.Widocznosc.PUBLICZNY
        )
        post.save()
        messages.success(request, "Post został opublikowany w grupie.")
    else:
        messages.error(request, "Nie udało się dodać posta. Sprawdź treść i załącznik.")

    return redirect("grupy:szczegoly", pk=grupa.pk)


@login_required
def akceptuj_czlonkostwo_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    czlonkostwo, blad = pobierz_obiekt_lub_403(
        CzlonkostwoGrupy.objects.zarzadzane_przez(request.user).filter(
            status=CzlonkostwoGrupy.Status.OCZEKUJACE
        ),
        pk,
        request,
        obiekt_typ="CzlonkostwoGrupy",
    )
    if blad:
        return blad

    czlonkostwo.status = CzlonkostwoGrupy.Status.CZLONEK
    czlonkostwo.save(update_fields=["status"])
    Powiadomienie.utworz(
        odbiorca=czlonkostwo.uzytkownik,
        nadawca=request.user,
        typ=Powiadomienie.Typ.GRUPA,
        tresc=f"Twoja prośba o dołączenie do grupy „{czlonkostwo.grupa.nazwa}” została zaakceptowana.",
        link=f"/grupy/{czlonkostwo.grupa.pk}/",
    )
    messages.success(request, f"Zaakceptowano użytkownika {czlonkostwo.uzytkownik.username}.")
    return redirect("grupy:szczegoly", pk=czlonkostwo.grupa.pk)


@login_required
def odrzuc_czlonkostwo_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    czlonkostwo, blad = pobierz_obiekt_lub_403(
        CzlonkostwoGrupy.objects.zarzadzane_przez(request.user).filter(
            status=CzlonkostwoGrupy.Status.OCZEKUJACE
        ),
        pk,
        request,
        obiekt_typ="CzlonkostwoGrupy",
    )
    if blad:
        return blad

    grupa_pk = czlonkostwo.grupa.pk
    czlonkostwo.delete()
    messages.info(request, "Prośba o dołączenie została odrzucona.")
    return redirect("grupy:szczegoly", pk=grupa_pk)


@login_required
def usun_czlonka_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    czlonkostwo, blad = pobierz_obiekt_lub_403(
        CzlonkostwoGrupy.objects.zarzadzane_przez(request.user),
        pk,
        request,
        obiekt_typ="CzlonkostwoGrupy",
    )
    if blad:
        return blad

    grupa = czlonkostwo.grupa
    if czlonkostwo.uzytkownik_id == grupa.zalozyciel_id:
        messages.error(request, "Nie można usunąć założyciela grupy.")
        return redirect("grupy:szczegoly", pk=grupa.pk)

    nazwa = czlonkostwo.uzytkownik.username
    czlonkostwo.delete()
    messages.warning(request, f"Usunięto {nazwa} z grupy.")
    return redirect("grupy:szczegoly", pk=grupa.pk)
