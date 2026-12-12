"""
Widoki aplikacji tresci: tablica (feed), CRUD postów z ochroną przed IDOR,
komentarze, polubienia/reakcje oraz bezpieczne serwowanie zdjęć chronionych.
"""

import mimetypes

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, HttpResponseNotAllowed
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.generic import DeleteView, UpdateView

from grupy.models import CzlonkostwoGrupy
from konta.models import Obserwacja
from konta.uprawnienia import (
    ObiektDlaUzytkownikaMixin,
    WymaganaRolaMixin,
    odmow_dostepu,
    pobierz_obiekt_lub_403,
)
from powiadomienia.models import Powiadomienie

from .forms import KomentarzForm, PostForm
from .models import Komentarz, Polubienie, Post


@login_required
def tablica_view(request):
    """
    Główna tablica użytkownika: posty publiczne, posty znajomych, własne oraz
    z grup, do których użytkownik należy, posortowane od najnowszych ze stronicowaniem.
    """
    if request.user.czy_zablokowany():
        return redirect("konta:logowanie")

    if request.method == "POST":
        form = PostForm(request.POST, request.FILES)
        if form.is_valid():
            post = form.save(commit=False)
            # Ochrona przed mass assignment: autor zawsze z request.user
            post.autor = request.user
            post.save()
            messages.success(request, "Post został opublikowany.")
            return redirect("tresci:tablica")
    else:
        form = PostForm()

    moje_grupy_ids = CzlonkostwoGrupy.objects.filter(
        uzytkownik=request.user, status=CzlonkostwoGrupy.Status.CZLONEK
    ).values_list("grupa_id", flat=True)

    posty_qs = (
        Post.objects.widoczne_dla(request.user)
        .filter(Q(grupa__isnull=True) | Q(grupa_id__in=moje_grupy_ids))
        .select_related("autor", "grupa")
        .prefetch_related("polubienia", "komentarze__autor")
        .order_by("-utworzono")
    )

    tag = request.GET.get("tag", "").strip().lstrip("#")
    if tag:
        posty_qs = posty_qs.filter(tresc__icontains=f"#{tag}")

    filtr = request.GET.get("filtr", "")
    if filtr == "obserwowani":
        obserwowani_ids = Obserwacja.objects.filter(obserwujacy=request.user).values_list(
            "obserwowany_id", flat=True
        )
        posty_qs = posty_qs.filter(Q(autor_id__in=obserwowani_ids) | Q(autor=request.user))

    paginator = Paginator(posty_qs, 10)
    strona = paginator.get_page(request.GET.get("page"))

    polubione_map = {
        p.post_id: p.reakcja
        for p in Polubienie.objects.filter(uzytkownik=request.user, post__in=strona.object_list)
    }

    return render(
        request,
        "tresci/tablica.html",
        {
            "form": form,
            "strona": strona,
            "tag": tag,
            "filtr": filtr,
            "polubione_map": polubione_map,
            "reakcje_choices": Polubienie.Reakcja.choices,
        },
    )


@login_required
def nowy_post_view(request):
    if request.user.czy_zablokowany():
        return redirect("konta:logowanie")

    if request.method == "POST":
        form = PostForm(request.POST, request.FILES)
        if form.is_valid():
            post = form.save(commit=False)
            post.autor = request.user
            post.save()
            messages.success(request, "Post został dodany.")
            return redirect("tresci:szczegoly_posta", pk=post.pk)
    else:
        form = PostForm()

    return render(request, "tresci/nowy_post.html", {"form": form})


@login_required
def szczegoly_posta_view(request, pk):
    """
    Wyświetla pojedynczy post wyłącznie wtedy, gdy znajduje się w Post.objects.widoczne_dla(request.user).
    Nieistniejący UUID i cudzy prywatny post dają identyczne 403.
    """
    post, blad = pobierz_obiekt_lub_403(
        Post.objects.widoczne_dla(request.user).select_related("autor", "grupa"),
        pk,
        request,
        obiekt_typ="Post",
    )
    if blad:
        return blad

    komentarze = (
        Komentarz.objects.widoczne_dla(request.user)
        .filter(post=post)
        .select_related("autor")
        .order_by("utworzono")
    )
    moja_reakcja = post.reakcja_uzytkownika(request.user)
    czy_moze_edytowac = Post.objects.edytowalne_przez(request.user).filter(pk=post.pk).exists()
    czy_moze_usunac = Post.objects.usuwalne_przez(request.user).filter(pk=post.pk).exists()

    return render(
        request,
        "tresci/szczegoly_posta.html",
        {
            "post": post,
            "komentarze": komentarze,
            "form_komentarz": KomentarzForm(),
            "moja_reakcja": moja_reakcja,
            "czy_moze_edytowac": czy_moze_edytowac,
            "czy_moze_usunac": czy_moze_usunac,
            "reakcje_choices": Polubienie.Reakcja.choices,
        },
    )


class EdycjaPostaView(ObiektDlaUzytkownikaMixin, UpdateView):
    """
    Edycja posta ograniczona przez Post.objects.edytowalne_przez(request.user).
    Zarówno GET (formularz), jak i POST (zapis) są chronione przed IDOR.
    """

    model = Post
    form_class = PostForm
    template_name = "tresci/edytuj_post.html"
    metoda_querysetu = "edytowalne_przez"
    obiekt_typ_audytu = "Post"

    def get_success_url(self):
        messages.success(self.request, "Zmiany w poście zostały zapisane.")
        return reverse_lazy("tresci:szczegoly_posta", kwargs={"pk": self.object.pk})


class UsunPostView(ObiektDlaUzytkownikaMixin, DeleteView):
    """
    Usunięcie posta ograniczone przez Post.objects.usuwalne_przez(request.user).
    Chroni zarówno GET (potwierdzenie), jak i POST (usunięcie).
    """

    model = Post
    template_name = "tresci/usun_post.html"
    success_url = reverse_lazy("tresci:tablica")
    metoda_querysetu = "usuwalne_przez"
    obiekt_typ_audytu = "Post"

    def form_valid(self, form):
        messages.info(self.request, "Post został usunięty.")
        return super().form_valid(form)


@login_required
def dodaj_komentarz_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    # Weryfikacja czy użytkownik ma prawo widzieć komentowany post
    post, blad = pobierz_obiekt_lub_403(
        Post.objects.widoczne_dla(request.user),
        pk,
        request,
        obiekt_typ="Post",
    )
    if blad:
        return blad

    form = KomentarzForm(request.POST)
    if form.is_valid():
        komentarz = form.save(commit=False)
        komentarz.post = post
        komentarz.autor = request.user
        komentarz.save()

        if post.autor_id != request.user.id:
            Powiadomienie.utworz(
                odbiorca=post.autor,
                nadawca=request.user,
                typ=Powiadomienie.Typ.KOMENTARZ,
                tresc=f"{request.user.username} skomentował(a) Twój post.",
                link=f"/post/{post.pk}/",
            )
        messages.success(request, "Dodano komentarz.")
    else:
        messages.error(request, "Komentarz nie może być pusty.")

    return redirect("tresci:szczegoly_posta", pk=post.pk)


@login_required
def usun_komentarz_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    komentarz, blad = pobierz_obiekt_lub_403(
        Komentarz.objects.usuwalne_przez(request.user),
        pk,
        request,
        obiekt_typ="Komentarz",
    )
    if blad:
        return blad

    post_pk = komentarz.post_id
    komentarz.delete()
    messages.info(request, "Komentarz został usunięty.")
    return redirect("tresci:szczegoly_posta", pk=post_pk)


@login_required
def przelacz_polubienie_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    # Weryfikacja dostępu do posta przed zapisaniem polubienia (ochrona przed IDOR)
    post, blad = pobierz_obiekt_lub_403(
        Post.objects.widoczne_dla(request.user),
        pk,
        request,
        obiekt_typ="Post",
    )
    if blad:
        return blad

    reakcja = request.POST.get("reakcja", Polubienie.Reakcja.LUBIE)
    dozwolone = {klucz for klucz, _ in Polubienie.Reakcja.choices}
    if reakcja not in dozwolone:
        reakcja = Polubienie.Reakcja.LUBIE

    istniejace = Polubienie.objects.filter(post=post, uzytkownik=request.user).first()
    if istniejace:
        if istniejace.reakcja == reakcja or "reakcja" not in request.POST:
            istniejace.delete()
        else:
            istniejace.reakcja = reakcja
            istniejace.save(update_fields=["reakcja"])
    else:
        Polubienie.objects.create(post=post, uzytkownik=request.user, reakcja=reakcja)
        if post.autor_id != request.user.id:
            Powiadomienie.utworz(
                odbiorca=post.autor,
                nadawca=request.user,
                typ=Powiadomienie.Typ.POLUBIENIE,
                tresc=f"{request.user.username} zareagował(a) na Twój post.",
                link=f"/post/{post.pk}/",
            )

    nastepny = request.POST.get("next") or request.META.get("HTTP_REFERER")
    if nastepny and nastepny.startswith("/"):
        return redirect(nastepny)
    return redirect("tresci:szczegoly_posta", pk=post.pk)


@login_required
def chronione_zdjecie_posta_view(request, pk):
    """
    Serwuje zdjęcie załączone do posta wyłącznie po sprawdzeniu widoczności posta.
    Osoba nieuprawniona do posta „tylko ja” / „znajomi” / z grupy prywatnej otrzymuje 403,
    a plik binarny nie jest wysyłany.
    """
    post, blad = pobierz_obiekt_lub_403(
        Post.objects.widoczne_dla(request.user),
        pk,
        request,
        obiekt_typ="ZdjeciePosta",
    )
    if blad:
        return blad

    if not post.zdjecie:
        return odmow_dostepu(
            request, obiekt_typ="ZdjeciePosta", obiekt_id=pk, powod="Post nie ma zdjęcia"
        )

    try:
        plik = post.zdjecie.open("rb")
    except FileNotFoundError:
        return odmow_dostepu(
            request, obiekt_typ="ZdjeciePosta", obiekt_id=pk, powod="Plik zdjęcia niedostępny"
        )

    typ_mime, _ = mimetypes.guess_type(post.zdjecie.name)
    odpowiedz = FileResponse(plik, content_type=typ_mime or "application/octet-stream")
    odpowiedz["X-Content-Type-Options"] = "nosniff"
    return odpowiedz
