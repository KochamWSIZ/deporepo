"""
Formularze aplikacji konta z jawną listą pól (ochrona przed mass assignment).
"""

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError

from .models import Uzytkownik


class RejestracjaForm(UserCreationForm):
    """
    Formularz rejestracji nowego konta.
    Celowo definiuje wyłącznie pola username, email i hasła — rola oraz flagi
    administracyjne są zawsze nadawane po stronie serwera.
    """

    email = forms.EmailField(
        label="Adres e-mail",
        required=True,
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "jan@example.com"}),
    )

    class Meta:
        model = Uzytkownik
        fields = ("username", "email")
        widgets = {
            "username": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Nazwa użytkownika"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].widget.attrs.update(
            {"class": "form-control", "placeholder": "Minimum 10 znaków"}
        )
        self.fields["password2"].widget.attrs.update(
            {"class": "form-control", "placeholder": "Powtórz hasło"}
        )

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if Uzytkownik.objects.filter(email__iexact=email).exists():
            raise ValidationError("Konto o takim adresie e-mail już istnieje.")
        return email

    def clean_username(self):
        username = self.cleaned_data.get("username", "").strip()
        if Uzytkownik.objects.filter(username__iexact=username).exists():
            raise ValidationError("Taka nazwa użytkownika jest już zajęta.")
        return username

    def save(self, commit=True):
        uzytkownik = super().save(commit=False)
        # Wymuszenie domyślnej roli po stronie serwera (ochrona przed podmianą pól POST)
        uzytkownik.email = self.cleaned_data["email"]
        uzytkownik.rola = Uzytkownik.Rola.UZYTKOWNIK
        uzytkownik.is_staff = False
        uzytkownik.is_superuser = False
        if commit:
            uzytkownik.save()
        return uzytkownik


class LogowanieForm(AuthenticationForm):
    """Formularz logowania blokujący dostęp zablokowanym użytkownikom."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update(
            {"class": "form-control", "placeholder": "Nazwa użytkownika"}
        )
        self.fields["password"].widget.attrs.update(
            {"class": "form-control", "placeholder": "Hasło"}
        )

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.czy_zablokowany():
            raise ValidationError(
                "To konto jest zablokowane i nie może się zalogować.",
                code="account_blocked",
            )


class EdycjaProfiluForm(forms.ModelForm):
    """Formularz edycji własnego profilu (bez ID w URL i bez możliwości zmiany roli)."""

    class Meta:
        model = Uzytkownik
        fields = ("avatar", "opis", "miasto", "data_urodzenia", "profil_publiczny")
        widgets = {
            "avatar": forms.ClearableFileInput(attrs={"class": "form-control", "accept": "image/jpeg,image/png,image/webp"}),
            "opis": forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Napisz coś o sobie..."}),
            "miasto": forms.TextInput(attrs={"class": "form-control", "placeholder": "Np. Warszawa"}),
            "data_urodzenia": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "profil_publiczny": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class ZmianaRoliForm(forms.ModelForm):
    """Formularz zmiany roli dostępny wyłącznie dla administratora."""

    class Meta:
        model = Uzytkownik
        fields = ("rola",)
        widgets = {
            "rola": forms.Select(attrs={"class": "form-select form-select-sm"}),
        }
