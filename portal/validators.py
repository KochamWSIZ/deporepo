"""
Walidatory plików multimedialnych przesyłanych przez użytkowników.
"""

import os
from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError

MAKS_ROZMIAR_OBRAZU = 5 * 1024 * 1024  # 5 MB
DOZWOLONE_ROZSZERZENIA = {".jpg", ".jpeg", ".png", ".webp"}
DOZWOLONE_FORMATY_PIL = {"JPEG", "PNG", "WEBP"}


def waliduj_obraz_uzytkownika(plik):
    """
    Sprawdza rozmiar (maks. 5 MB), rozszerzenie oraz rzeczywistą zawartość obrazu
    za pomocą biblioteki Pillow (akceptuje wyłącznie JPG, PNG, WebP).
    """
    if plik is None:
        return

    if getattr(plik, "size", 0) > MAKS_ROZMIAR_OBRAZU:
        raise ValidationError("Maksymalny rozmiar pliku graficznego to 5 MB.")

    _, ext = os.path.splitext(plik.name.lower())
    if ext not in DOZWOLONE_ROZSZERZENIA:
        raise ValidationError("Dozwolone są wyłącznie obrazy w formacie JPG, PNG lub WebP.")

    try:
        pozycja = plik.tell()
    except Exception:
        pozycja = None

    try:
        plik.seek(0)
        with Image.open(plik) as img:
            format_obrazu = (img.format or "").upper()
            img.verify()
        if format_obrazu not in DOZWOLONE_FORMATY_PIL:
            raise ValidationError("Nieprawidłowy format obrazu. Dozwolone: JPG, PNG, WebP.")
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, Exception):
        raise ValidationError("Przesłany plik nie jest poprawnym obrazem JPG, PNG ani WebP.")
    finally:
        if pozycja is not None:
            try:
                plik.seek(pozycja)
            except Exception:
                pass
