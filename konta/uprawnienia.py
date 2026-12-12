"""
Warstwa kontroli dostępu portalu (wzorzec z Bezpiecznego Portalu):
- WymaganaRolaMixin: sprawdzenie logowania, braku blokady i wymaganej roli
- ObiektDlaUzytkownikaMixin: zawężanie QuerySetu przed pobraniem obiektu po UUID
- odmow_dostepu(): neutralna odpowiedź 403 bez ujawniania danych + wpis w logu bezpieczeństwa
- pobierz_obiekt_lub_403(): spójne traktowanie nieistniejących i cudzych obiektów jako 403
"""

import logging
from functools import wraps

from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.http import Http404
from django.shortcuts import redirect, render

from .models import LogAudytu

logger_bezpieczenstwo = logging.getLogger("bezpieczenstwo")

KOMUNIKAT_ODMOWY = "Ta treść nie jest przeznaczona dla Ciebie."


def pobierz_ip(request):
    """Odczytuje adres IP klienta z uwzględnieniem nagłówka proxy."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def zapisz_zdarzenie_audytu(request, akcja, obiekt_typ="", obiekt_id=None, szczegoly=""):
    """Zapisuje zdarzenie w bazie audytu oraz w loggerze bezpieczeństwa."""
    uzytkownik = request.user if getattr(request, "user", None) and request.user.is_authenticated else None
    adres_ip = pobierz_ip(request)
    obiekt_id_str = str(obiekt_id) if obiekt_id else ""

    LogAudytu.objects.create(
        uzytkownik=uzytkownik,
        akcja=akcja,
        obiekt_typ=obiekt_typ[:60],
        obiekt_id=obiekt_id_str[:64],
        adres_ip=adres_ip,
        szczegoly=szczegoly[:255],
    )
    logger_bezpieczenstwo.warning(
        "akcja=%s user=%s ip=%s obiekt=%s:%s sciezka=%s szczegoly=%s",
        akcja,
        uzytkownik.username if uzytkownik else "anonim",
        adres_ip or "-",
        obiekt_typ or "-",
        obiekt_id_str or "-",
        request.path,
        szczegoly,
    )


def odmow_dostepu(request, obiekt_typ="", obiekt_id=None, powod=""):
    """
    Zwraca neutralną stronę błędu 403 bez żadnych szczegółów obiektu i rejestruje incydent.
    Nieistniejący obiekt i cudzy obiekt generują identyczną odpowiedź HTTP 403.
    """
    zapisz_zdarzenie_audytu(
        request,
        akcja=LogAudytu.Akcja.ODMOWA_DOSTEPU,
        obiekt_typ=obiekt_typ,
        obiekt_id=obiekt_id,
        szczegoly=powod,
    )
    return render(
        request,
        "403.html",
        {"komunikat": KOMUNIKAT_ODMOWY},
        status=403,
    )


def pobierz_obiekt_lub_403(queryset, pk, request, obiekt_typ=""):
    """
    Pobiera obiekt wyłącznie z przekazanego (już zawężonego dla użytkownika) QuerySetu.
    Zarówno brak rekordu (losowy UUID), jak i brak uprawnień kończą się identycznym 403.
    """
    try:
        obiekt = queryset.get(pk=pk)
        return obiekt, None
    except (ObjectDoesNotExist, ValueError, ValidationError, Http404):
        return None, odmow_dostepu(
            request,
            obiekt_typ=obiekt_typ or queryset.model.__name__,
            obiekt_id=pk,
            powod="Brak obiektu w dozwolonym zbiorze użytkownika",
        )


class WymaganaRolaMixin(LoginRequiredMixin):
    """
    Mixin dla widoków klasowych wymagający zalogowania, aktywnego/niezablokowanego konta
    oraz przynależności do jednej z dozwolonych ról.
    """

    dozwolone_role = None  # np. ("moderator", "admin"); None oznacza dowolną zalogowaną rolę

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if request.user.czy_zablokowany():
            return redirect("konta:logowanie")
        if self.dozwolone_role is not None:
            if not (request.user.is_superuser or request.user.rola in self.dozwolone_role):
                return odmow_dostepu(
                    request,
                    obiekt_typ="WidokChronionyRola",
                    powod=f"Wymagana rola: {self.dozwolone_role}",
                )
        return super().dispatch(request, *args, **kwargs)


class ObiektDlaUzytkownikaMixin(WymaganaRolaMixin):
    """
    Mixin dla widoków pojedynczego obiektu: zawęża QuerySet metodą widoczności/edycji
    i w razie braku obiektu w dozwolonym zbiorze zwraca neutralne 403 zamiast 404.
    """

    metoda_querysetu = "widoczne_dla"
    obiekt_typ_audytu = ""

    def get_queryset(self):
        qs = super().get_queryset()
        metoda = getattr(qs, self.metoda_querysetu, None)
        if callable(metoda):
            return metoda(self.request.user)
        return qs

    def get_object(self, queryset=None):
        if queryset is None:
            queryset = self.get_queryset()
        pk = self.kwargs.get(self.pk_url_kwarg)
        try:
            return queryset.get(pk=pk)
        except (ObjectDoesNotExist, ValueError, ValidationError):
            raise Http404("Brak dostępu")

    def dispatch(self, request, *args, **kwargs):
        try:
            return super().dispatch(request, *args, **kwargs)
        except Http404:
            pk = kwargs.get(getattr(self, "pk_url_kwarg", "pk"))
            return odmow_dostepu(
                request,
                obiekt_typ=self.obiekt_typ_audytu or getattr(self.model, "__name__", "Obiekt"),
                obiekt_id=pk,
                powod="Odmowa dostępu do obiektu (IDOR/brak obiektu)",
            )


def wymagaj_roli(*role):
    """Dekorator dla widoków funkcyjnych sprawdzający zalogowanie, brak blokady i rolę."""

    def dekorator(widok):
        @wraps(widok)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect("konta:logowanie")
            if request.user.czy_zablokowany():
                return redirect("konta:logowanie")
            if role and not (request.user.is_superuser or request.user.rola in role):
                return odmow_dostepu(
                    request,
                    obiekt_typ="WidokFunkcyjny",
                    powod=f"Wymagana rola: {role}",
                )
            return widok(request, *args, **kwargs)

        return wrapper

    return dekorator
