"""
Middleware odpowiedzialne za ochronę przed cache'owaniem danych po wylogowaniu,
egzekwowanie blokad konta oraz śledzenie aktywności użytkowników.
"""

from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect
from django.utils import timezone


class BrakPamieciPodrecznejMiddleware:
    """
    Ustawia nagłówki blokujące zapisywanie stron z danymi użytkowników w pamięci podręcznej
    przeglądarki (ochrona przed podejrzeniem prywatnych treści przyciskiem 'Wstecz' po wylogowaniu).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.user.is_authenticated or request.path.startswith(
            ("/konta/", "/profil/", "/wiadomosci/", "/moderacja/", "/panel-admina/")
        ):
            response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0, private"
            response["Pragma"] = "no-cache"
            response["Expires"] = "0"
        return response


class WeryfikacjaBlokadyMiddleware:
    """
    Natychmiast wylogowuje użytkownika, jeśli jego konto zostało zablokowane podczas aktywnej sesji.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated and getattr(request.user, "czy_zablokowany", lambda: False)():
            logout(request)
            messages.error(request, "Twoje konto zostało zablokowane.")
            return redirect("konta:logowanie")
        return self.get_response(request)


class AktualizacjaAktywnosciMiddleware:
    """
    Aktualizuje znacznik ostatniej aktywności zalogowanego użytkownika (status online/offline dla znajomych)
    nie częściej niż raz na 60 sekund, aby nie obciążać bazy danych.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            teraz = timezone.now()
            ostatnia = getattr(request.user, "ostatnia_aktywnosc", None)
            if ostatnia is None or (teraz - ostatnia).total_seconds() >= 60:
                request.user.__class__.objects.filter(pk=request.user.pk).update(
                    ostatnia_aktywnosc=teraz
                )
                request.user.ostatnia_aktywnosc = teraz
        return self.get_response(request)
