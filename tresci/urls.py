"""Adresy URL aplikacji tresci."""

from django.urls import path

from . import views

app_name = "tresci"

urlpatterns = [
    path("", views.tablica_view, name="tablica"),
    path("post/nowy/", views.nowy_post_view, name="nowy_post"),
    path("post/<uuid:pk>/", views.szczegoly_posta_view, name="szczegoly_posta"),
    path("post/<uuid:pk>/edytuj/", views.EdycjaPostaView.as_view(), name="edytuj_post"),
    path("post/<uuid:pk>/usun/", views.UsunPostView.as_view(), name="usun_post"),
    path("post/<uuid:pk>/komentarz/", views.dodaj_komentarz_view, name="dodaj_komentarz"),
    path("post/<uuid:pk>/polub/", views.przelacz_polubienie_view, name="przelacz_polubienie"),
    path("komentarz/<uuid:pk>/usun/", views.usun_komentarz_view, name="usun_komentarz"),
    path("media/post/<uuid:pk>/", views.chronione_zdjecie_posta_view, name="chronione_zdjecie"),
]
