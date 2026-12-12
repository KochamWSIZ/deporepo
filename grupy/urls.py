"""Adresy URL aplikacji grupy."""

from django.urls import path

from . import views

app_name = "grupy"

urlpatterns = [
    path("grupy/", views.lista_grup_view, name="lista"),
    path("grupy/nowa/", views.nowa_grupa_view, name="nowa"),
    path("grupy/<uuid:pk>/", views.szczegoly_grupy_view, name="szczegoly"),
    path("grupy/<uuid:pk>/dolacz/", views.dolacz_do_grupy_view, name="dolacz"),
    path("grupy/<uuid:pk>/opusc/", views.opusc_grupe_view, name="opusc"),
    path("grupy/<uuid:pk>/post/", views.dodaj_post_w_grupie_view, name="dodaj_post"),
    path("grupy/czlonkostwo/<uuid:pk>/akceptuj/", views.akceptuj_czlonkostwo_view, name="akceptuj"),
    path("grupy/czlonkostwo/<uuid:pk>/odrzuc/", views.odrzuc_czlonkostwo_view, name="odrzuc"),
    path("grupy/czlonkostwo/<uuid:pk>/usun/", views.usun_czlonka_view, name="usun_czlonka"),
]
