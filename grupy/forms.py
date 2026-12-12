"""Formularze aplikacji grupy z jawną listą pól."""

from django import forms

from .models import Grupa


class GrupaForm(forms.ModelForm):
    """Formularz tworzenia grupy — założyciel przypisywany jest zawsze w widoku."""

    class Meta:
        model = Grupa
        fields = ("nazwa", "opis", "typ")
        widgets = {
            "nazwa": forms.TextInput(attrs={"class": "form-control", "placeholder": "Nazwa grupy"}),
            "opis": forms.Textarea(
                attrs={"class": "form-control", "rows": 3, "placeholder": "Czego dotyczy grupa?"}
            ),
            "typ": forms.Select(attrs={"class": "form-select"}),
        }
