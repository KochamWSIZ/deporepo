"""Główna konfiguracja adresów URL portalu."""

from django.contrib import admin
from django.urls import include, path

from portal import api

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("", include("konta.urls")),
    path("", include("tresci.urls")),
    path("", include("grupy.urls")),
    path("", include("wiadomosci.urls")),
    path("", include("moderacja.urls")),
    path("", include("powiadomienia.urls")),
    # REST API z identycznymi regułami widoczności co widoki HTML
    path("api/posty/", api.ApiPostyListaView.as_view(), name="api_posty"),
    path("api/posty/<uuid:pk>/", api.ApiPostSzczegolyView.as_view(), name="api_post_szczegoly"),
    path("api/grupy/", api.ApiGrupyListaView.as_view(), name="api_grupy"),
    path("api/uzytkownicy/", api.ApiUzytkownicyListaView.as_view(), name="api_uzytkownicy"),
    path("api/rozmowy/", api.ApiRozmowyListaView.as_view(), name="api_rozmowy"),
    path("api/rozmowy/<uuid:pk>/", api.ApiRozmowaSzczegolyView.as_view(), name="api_rozmowa_szczegoly"),
]

handler403 = "portal.error_views.blad_403"
handler404 = "portal.error_views.blad_404"
handler500 = "portal.error_views.blad_500"
