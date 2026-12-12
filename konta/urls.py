"""Adresy URL aplikacji konta."""

from django.urls import path

from . import views

app_name = "konta"

urlpatterns = [
    path("konta/rejestracja/", views.RejestracjaView.as_view(), name="rejestracja"),
    path("konta/logowanie/", views.LogowanieView.as_view(), name="logowanie"),
    path("konta/wyloguj/", views.WylogowanieView.as_view(), name="wyloguj"),
    path("profil/", views.moj_profil_view, name="moj_profil"),
    path("profil/edycja/", views.edycja_profilu_view, name="edycja_profilu"),
    path("uzytkownik/<uuid:pk>/", views.profil_uzytkownika_view, name="profil_uzytkownika"),
    path("uzytkownik/<uuid:pk>/zablokuj/", views.zablokuj_uzytkownika_view, name="zablokuj"),
    path("uzytkownik/<uuid:pk>/odblokuj/", views.odblokuj_uzytkownika_view, name="odblokuj"),
    path("uzytkownik/<uuid:pk>/obserwuj/", views.przelacz_obserwacje_view, name="obserwuj"),
    path("media/avatar/<uuid:pk>/", views.chroniony_avatar_view, name="chroniony_avatar"),
    path("znajomi/", views.znajomi_lista_view, name="znajomi"),
    path("znajomi/zapros/<uuid:pk>/", views.wyslij_zaproszenie_view, name="wyslij_zaproszenie"),
    path("znajomi/akceptuj/<uuid:pk>/", views.akceptuj_zaproszenie_view, name="akceptuj_zaproszenie"),
    path("znajomi/odrzuc/<uuid:pk>/", views.odrzuc_zaproszenie_view, name="odrzuc_zaproszenie"),
    path("znajomi/usun/<uuid:pk>/", views.usun_znajomego_view, name="usun_znajomego"),
    path("szukaj/", views.szukaj_view, name="szukaj"),
    path("panel-admina/", views.PanelAdminaView.as_view(), name="panel_admina"),
    path("panel-admina/rola/<uuid:pk>/", views.zmien_role_uzytkownika_view, name="zmien_role"),
    path("panel-admina/blokada/<uuid:pk>/", views.przelacz_blokade_konta_view, name="przelacz_blokade"),
]
