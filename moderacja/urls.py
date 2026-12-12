"""Adresy URL aplikacji moderacja."""

from django.urls import path

from . import views

app_name = "moderacja"

urlpatterns = [
    path("moderacja/", views.PanelModeracjiView.as_view(), name="panel"),
    path(
        "moderacja/zgloszenie/<uuid:pk>/",
        views.RozpatrzZgloszenieView.as_view(),
        name="rozpatrz",
    ),
    path(
        "moderacja/zglos/<str:typ>/<uuid:pk>/",
        views.zglos_tresc_view,
        name="zglos",
    ),
]
