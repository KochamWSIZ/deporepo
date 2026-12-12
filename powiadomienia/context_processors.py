"""Context processor dostarczający liczniki nieprzeczytanych powiadomień i wiadomości."""

from django.db.models import Q

from wiadomosci.models import Wiadomosc

from .models import Powiadomienie


def liczniki_nawigacji(request):
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return {"nieprzeczytane_powiadomienia": 0, "nieprzeczytane_wiadomosci": 0}

    powiadomienia = Powiadomienie.objects.widoczne_dla(request.user).filter(
        przeczytane=False
    ).count()
    wiadomosci = (
        Wiadomosc.objects.filter(
            Q(rozmowa__uczestnik1=request.user) | Q(rozmowa__uczestnik2=request.user),
            przeczytana=False,
        )
        .exclude(nadawca=request.user)
        .count()
    )
    return {
        "nieprzeczytane_powiadomienia": powiadomienia,
        "nieprzeczytane_wiadomosci": wiadomosci,
    }
