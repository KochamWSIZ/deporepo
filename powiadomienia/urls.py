"""Adresy URL aplikacji powiadomienia."""

from django.urls import path

from . import views

app_name = "powiadomienia"

urlpatterns = [
    path("powiadomienia/", views.lista_powiadomien_view, name="lista"),
    path(
        "powiadomienia/<uuid:pk>/przeczytane/",
        views.oznacz_przeczytane_view,
        name="oznacz_przeczytane",
    ),
    path(
        "powiadomienia/wszystkie/",
        views.oznacz_wszystkie_view,
        name="oznacz_wszystkie",
    ),
]
