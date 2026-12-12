"""Widoki aplikacji powiadomienia z ochroną przed IDOR."""

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseNotAllowed
from django.shortcuts import redirect, render

from konta.uprawnienia import pobierz_obiekt_lub_403

from .models import Powiadomienie


@login_required
def lista_powiadomien_view(request):
    powiadomienia = Powiadomienie.objects.widoczne_dla(request.user).select_related("nadawca")[:50]
    return render(request, "powiadomienia/lista.html", {"powiadomienia": powiadomienia})


@login_required
def oznacz_przeczytane_view(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    powiadomienie, blad = pobierz_obiekt_lub_403(
        Powiadomienie.objects.widoczne_dla(request.user),
        pk,
        request,
        obiekt_typ="Powiadomienie",
    )
    if blad:
        return blad

    powiadomienie.przeczytane = True
    powiadomienie.save(update_fields=["przeczytane"])
    if powiadomienie.link and powiadomienie.link.startswith("/"):
        return redirect(powiadomienie.link)
    return redirect("powiadomienia:lista")


@login_required
def oznacz_wszystkie_view(request):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    Powiadomienie.objects.widoczne_dla(request.user).filter(przeczytane=False).update(
        przeczytane=True
    )
    return redirect("powiadomienia:lista")
