"""Formularze aplikacji moderacja z jawną listą pól."""

from django import forms

from .models import Zgloszenie


class ZgloszenieForm(forms.ModelForm):
    class Meta:
        model = Zgloszenie
        fields = ("powod",)
        widgets = {
            "powod": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Opisz dokładnie powód zgłoszenia...",
                }
            ),
        }


class DecyzjaModeracjiForm(forms.Form):
    DECYZJE = (
        ("usun", "Ukryj / usuń zgłoszoną treść"),
        ("zablokuj", "Zablokuj czasowo autora / użytkownika"),
        ("odrzuc", "Odrzuć zgłoszenie"),
    )
    decyzja = forms.ChoiceField(
        label="Decyzja",
        choices=DECYZJE,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    czas_blokady_dni = forms.IntegerField(
        label="Liczba dni blokady (gdy wybrano blokadę)",
        required=False,
        min_value=1,
        max_value=365,
        initial=7,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )
    notatka = forms.CharField(
        label="Notatka moderatora",
        required=False,
        max_length=255,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "Krótkie uzasadnienie decyzji"}
        ),
    )
