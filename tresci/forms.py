"""Formularze aplikacji tresci z jawną listą pól (bez pola autor i ukryty)."""

from django import forms

from .models import Komentarz, Post


class PostForm(forms.ModelForm):
    """Formularz tworzenia i edycji posta. Autor ustawiany wyłącznie w widoku."""

    class Meta:
        model = Post
        fields = ("tresc", "zdjecie", "widocznosc")
        widgets = {
            "tresc": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Co słychać? Możesz dodać #hashtag...",
                }
            ),
            "zdjecie": forms.ClearableFileInput(
                attrs={"class": "form-control", "accept": "image/jpeg,image/png,image/webp"}
            ),
            "widocznosc": forms.Select(attrs={"class": "form-select"}),
        }


class PostGrupowyForm(forms.ModelForm):
    """Formularz posta w grupie — widoczność wynika z typu grupy."""

    class Meta:
        model = Post
        fields = ("tresc", "zdjecie")
        widgets = {
            "tresc": forms.Textarea(
                attrs={"class": "form-control", "rows": 3, "placeholder": "Napisz coś w grupie..."}
            ),
            "zdjecie": forms.ClearableFileInput(
                attrs={"class": "form-control", "accept": "image/jpeg,image/png,image/webp"}
            ),
        }


class KomentarzForm(forms.ModelForm):
    """Formularz komentarza — autor i post ustawiane w widoku."""

    class Meta:
        model = Komentarz
        fields = ("tresc",)
        widgets = {
            "tresc": forms.Textarea(
                attrs={"class": "form-control", "rows": 2, "placeholder": "Napisz komentarz..."}
            ),
        }
