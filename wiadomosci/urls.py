"""Adresy URL aplikacji wiadomosci."""

from django.urls import path

from . import views

app_name = "wiadomosci"

urlpatterns = [
    path("wiadomosci/", views.lista_rozmow_view, name="lista"),
    path("wiadomosci/nowa/<uuid:uzytkownik_pk>/", views.rozpocznij_rozmowe_view, name="nowa"),
    path("wiadomosci/<uuid:pk>/", views.szczegoly_rozmowy_view, name="rozmowa"),
]
