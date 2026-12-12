"""Formularze aplikacji wiadomosci z jawną listą pól."""

from django import forms

from .models import Wiadomosc


class WiadomoscForm(forms.ModelForm):
    """Formularz wysyłania wiadomości — nadawca i rozmowa ustawiane w widoku."""

    class Meta:
        model = Wiadomosc
        fields = ("tresc",)
        widgets = {
            "tresc": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 2,
                    "placeholder": "Napisz prywatną wiadomość...",
                }
            ),
        }
