"""Obsługa własnych stron błędów 403, 404 oraz 500 bez ujawniania danych technicznych."""

from django.shortcuts import render

from konta.uprawnienia import KOMUNIKAT_ODMOWY


def blad_403(request, exception=None):
    return render(request, "403.html", {"komunikat": KOMUNIKAT_ODMOWY}, status=403)


def blad_404(request, exception=None):
    return render(request, "404.html", status=404)


def blad_500(request):
    return render(request, "500.html", status=500)
