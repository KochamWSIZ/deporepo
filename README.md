# Krąg — Bezpieczny Portal Społecznościowy w Django

Webowy portal społecznościowy w Django 5.x zaprojektowany według zasady **zero-trust wobec identyfikatorów w URL**: każdy obiekt posiada klucz główny **UUID**, a każdy widok i endpoint API pobiera rekordy wyłącznie z zawężonego QuerySetu (`widoczne_dla(user)`, `edytowalne_przez(user)`, `usuwalne_przez(user)`). Brak uprawnień oraz nieistniejący UUID zwracają identyczną, neutralną stronę `403`.

## Adres wdrożenia

- Wersja produkcyjna (Render.com): `https://<twoja-aplikacja>.onrender.com` *(uzupełnij po wdrożeniu)*
- **Uwaga dotycząca darmowego planu Render.com:** pliki multimedialne wgrane przez użytkowników (awatary i zdjęcia w postach w katalogu `media/`) są przechowywane w systemie plików kontenera i znikają po ponownym wdrożeniu lub restarcie instancji.

## Instrukcja uruchomienia lokalnego

1. Utwórz i aktywuj wirtualne środowisko Pythona:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Skopiuj plik `.env.example` jako `.env` (do lokalnej pracy ustaw `DJANGO_DEBUG=True` oraz własny `DJANGO_SECRET_KEY`).
3. Wykonaj migracje i wygeneruj dane testowe:
   ```powershell
   python manage.py migrate
   python manage.py dane_demo
   ```
4. Uruchom serwer developerski:
   ```powershell
   $env:DJANGO_DEBUG="True"
   python manage.py runserver
   ```
5. Uruchom testy bezpieczeństwa i funkcjonalności:
   ```powershell
   python manage.py test -v 2
   ```
6. Weryfikacja konfiguracji produkcyjnej:
   ```powershell
   $env:DJANGO_DEBUG="False"
   $env:DJANGO_SECRET_KEY="bardzo-dlugi-losowy-klucz-produkcyjny-co-najmniej-50-znakow"
   python manage.py check --deploy --fail-level WARNING
   ```

## Konta testowe (`python manage.py dane_demo`)

| Login | Hasło | Rola | Profil |
| --- | --- | --- | --- |
| `admin_demo` | `BezpieczneHasloAdmin!2026` | Administrator | publiczny |
| `moderator_demo` | `BezpieczneHasloMod!2026` | Moderator | publiczny |
| `anna` | `BezpieczneHasloAnna!2026` | Użytkownik | publiczny |
| `bartek` | `BezpieczneHasloBartek!2026` | Użytkownik | prywatny |
| `celina` | `BezpieczneHasloCelina!2026` | Użytkownik | publiczny |

*(Relacje demo: `anna` i `bartek` są znajomymi oraz prowadzą prywatną rozmowę; `celina` nie jest znajomą `anny` ani `bartka` i nie należy do grupy prywatnej `Tajny Projekt Zespołowy`.)*

## Tabela ról i uprawnień

| Rola | Uprawnienia | Ograniczenia |
| --- | --- | --- |
| **Administrator** (`admin`) | Pełne zarządzanie użytkownikami, nadawanie i zmiana ról, blokowanie kont, wgląd w grupy i dziennik audytu | Nie może odebrać roli ani zablokować samego siebie; **nie czyta** cudzych prywatnych rozmów 1 na 1 ani postów „Tylko ja” |
| **Moderator** (`moderator`) | Przeglądanie zgłoszeń w panelu moderacji, podgląd wyłącznie zgłoszonej treści (nawet ze znajomych), ukrywanie/usuwanie zgłoszonych treści, czasowe blokowanie użytkowników, historia działań | **Nie czyta** cudzych wiadomości prywatnych ani niezgłoszonych postów „Tylko dla znajomych” / „Tylko ja”; nie ma dostępu do panelu administratora |
| **Użytkownik** (`uzytkownik`) | Publikowanie, edycja i usuwanie własnych postów, komentowanie i reagowanie na widoczne posty, znajomi, blokowanie użytkowników, grupy publiczne i prywatne, wiadomości 1 na 1, zgłaszanie naruszeń | Brak dostępu do panelu moderatora i administratora; widzi wyłącznie treści wynikające z widoczności, znajomości i członkostwa w grupach |

## Lista adresów URL i kontrola dostępu

| Adres URL | Opis | Kto ma dostęp |
| --- | --- | --- |
| `/konta/rejestracja/` | Rejestracja nowego konta (zawsze rola `Użytkownik`) | Niezalogowani |
| `/konta/logowanie/` | Logowanie (blokuje zawieszone konta) | Niezalogowani |
| `/konta/wyloguj/` | Wylogowanie (wyłącznie metodą `POST`) | Zalogowani |
| `/profil/` | Przekierowanie na własny profil | Zalogowani |
| `/profil/edycja/` | Edycja własnego profilu (bez ID w URL) | Zalogowany właściciel |
| `/uzytkownik/<uuid:pk>/` | Profil użytkownika (prywatny pokazuje tylko login i awatar obcym) | Zalogowani bez aktywnej blokady relacji |
| `/uzytkownik/<uuid:pk>/zablokuj/`, `odblokuj/`, `obserwuj/` | Blokowanie, odblokowanie i obserwacja użytkownika (`POST`) | Zalogowani |
| `/media/avatar/<uuid:pk>/` | Chronione serwowanie awatara | Zalogowani bez blokady relacji |
| `/znajomi/` | Lista znajomych, zaproszeń i zablokowanych | Zalogowani |
| `/znajomi/zapros/<uuid:pk>/`, `akceptuj/<uuid:pk>/`, `odrzuc/<uuid:pk>/`, `usun/<uuid:pk>/` | Zarządzanie zaproszeniami i znajomymi (`POST`) | Adresat / uczestnik relacji |
| `/szukaj/` | Wyszukiwarka osób i grup bez ujawniania e-maili i danych prywatnych | Zalogowani |
| `/panel-admina/`, `/panel-admina/rola/<uuid:pk>/`, `/panel-admina/blokada/<uuid:pk>/` | Panel administratora, zmiana ról, blokady, audyt | Wyłącznie **Administrator** |
| `/` | Tablica (feed) z postami publicznymi, znajomych i z grup użytkownika | Zalogowani |
| `/post/nowy/` | Tworzenie posta | Zalogowani |
| `/post/<uuid:pk>/` | Szczegóły posta | Użytkownicy z `Post.objects.widoczne_dla(user)` |
| `/post/<uuid:pk>/edytuj/` | Edycja posta (`GET` i `POST`) | Wyłącznie autor posta (`edytowalne_przez`) |
| `/post/<uuid:pk>/usun/` | Usunięcie posta (`GET` i `POST`) | Autor, założyciel grupy posta lub moderator treści publicznych (`usuwalne_przez`) |
| `/post/<uuid:pk>/komentarz/`, `/post/<uuid:pk>/polub/` | Dodanie komentarza / reakcji (`POST`) | Użytkownicy z `Post.objects.widoczne_dla(user)` |
| `/komentarz/<uuid:pk>/usun/` | Usunięcie komentarza (`POST`) | Autor komentarza, autor posta, założyciel grupy (`usuwalne_przez`) |
| `/media/post/<uuid:pk>/` | Chronione serwowanie zdjęcia posta | Wyłącznie użytkownicy widzący dany post (`widoczne_dla`) |
| `/grupy/`, `/grupy/nowa/` | Katalog grup i tworzenie grupy | Zalogowani |
| `/grupy/<uuid:pk>/` | Szczegóły grupy i posty grupowe | Grupy publiczne: zalogowani; grupy prywatne: wyłącznie członkowie/założyciel/admin |
| `/grupy/<uuid:pk>/dolacz/`, `opusc/`, `post/` | Dołączanie/prośba o dołączenie, opuszczenie, nowy post w grupie | Zalogowani / członkowie grupy |
| `/grupy/czlonkostwo/<uuid:pk>/akceptuj/`, `odrzuc/`, `usun/` | Zarządzanie członkami grupy prywatnej | Wyłącznie założyciel grupy (lub admin) |
| `/wiadomosci/`, `/wiadomosci/nowa/<uuid:uzytkownik_pk>/`, `/wiadomosci/<uuid:pk>/` | Rozmowy prywatne 1 na 1 | Wyłącznie dwaj uczestnicy rozmowy bez blokady (bez admina i moderatora) |
| `/moderacja/`, `/moderacja/zgloszenie/<uuid:pk>/` | Panel moderacji i rozpatrywanie zgłoszeń | Wyłącznie **Moderator** i **Administrator** |
| `/moderacja/zglos/<str:typ>/<uuid:pk>/` | Zgłoszenie widocznego posta, komentarza lub użytkownika | Zalogowani (tylko dla treści, które widzą) |
| `/powiadomienia/`, `/powiadomienia/<uuid:pk>/przeczytane/` | Lista i oznaczanie powiadomień | Wyłącznie odbiorca powiadomienia |
| `/api/posty/`, `/api/posty/<uuid:pk>/`, `/api/grupy/`, `/api/uzytkownicy/`, `/api/rozmowy/`, `/api/rozmowy/<uuid:pk>/` | API REST (DRF) z tymi samymi regułami IDOR | Zalogowani zgodnie z regułami widoków HTML |

## Opis zabezpieczeń (przed czym chroni aplikacja i gdzie jest to w kodzie)

1. **Ochrona przed IDOR (podmianą UUID w adresie):**
   - Każdy widok obiektu używa `pobierz_obiekt_lub_403(...)` lub `ObiektDlaUzytkownikaMixin` w [konta/uprawnienia.py](konta/uprawnienia.py), pobierając rekord wyłącznie z zawężonego QuerySetu (`PostQuerySet`, `KomentarzQuerySet`, `GrupaQuerySet`, `RozmowaQuerySet`, `PowiadomienieQuerySet`, `ZaproszenieDoZnajomychQuerySet`).
   - Brak rekordu (losowy UUID) oraz cudzy obiekt zwracają identyczną, neutralną odpowiedź `403` (`templates/403.html` z komunikatem *„Ta treść nie jest przeznaczona dla Ciebie.”*).
2. **Kontrola dostępu do stron i ról:**
   - `WymaganaRolaMixin` oraz `@wymagaj_roli(...)` w [konta/uprawnienia.py](konta/uprawnienia.py) weryfikują logowanie, brak blokady konta i wymaganą rolę dla każdego żądania (`GET` i `POST`).
   - Zablokowany użytkownik jest natychmiast wylogowywany przez `WeryfikacjaBlokadyMiddleware` w [portal/middleware.py](portal/middleware.py) i nie może się zalogować (`LogowanieForm.confirm_login_allowed` w [konta/forms.py](konta/forms.py)).
3. **Ochrona przed Mass Assignment (dopisywaniem pól w żądaniu POST):**
   - Każdy formularz ([konta/forms.py](konta/forms.py), [tresci/forms.py](tresci/forms.py), [grupy/forms.py](grupy/forms.py), [wiadomosci/forms.py](wiadomosci/forms.py), [moderacja/forms.py](moderacja/forms.py)) ma jawną listę pól `fields = (...)` (nigdy `"__all__"`).
   - Pola `rola`, `is_staff`, `is_superuser`, `autor`, `nadawca`, `zalozyciel`, `zglaszajacy` ustawiane są wyłącznie w widokach z `request.user`.
4. **Chronione pliki multimedialne:**
   - Pliki w `MEDIA_ROOT` nie są udostępniane bezpośrednio przez serwer WWW. Widoki `chronione_zdjecie_posta_view` ([tresci/views.py](tresci/views.py)) i `chroniony_avatar_view` ([konta/views.py](konta/views.py)) weryfikują uprawnienia przed wysłaniem pliku i ustawiają nagłówek `X-Content-Type-Options: nosniff`.
   - Przesyłane obrazy są sprawdzane przez `waliduj_obraz_uzytkownika` ([portal/validators.py](portal/validators.py)): limit 5 MB, format JPG/PNG/WebP weryfikowany przez `Pillow`.
5. **Ochrona przed XSS, CSRF i wyciekiem z pamięci podręcznej:**
   - Wszystkie dane użytkowników w szablonach renderowane są z automatycznym escapowaniem Django (nigdy nie użyto filtra `|safe`).
   - Wylogowanie działa wyłącznie metodą `POST`, a `BrakPamieciPodrecznejMiddleware` ([portal/middleware.py](portal/middleware.py)) wymusza `Cache-Control: no-store, no-cache, must-revalidate` dla stron zalogowanych użytkowników (ochrona przed przyciskiem „Wstecz” po wylogowaniu).
6. **Rejestr audytu bezpieczeństwa:**
   - Każda odmowa dostępu (`403`), zmiana roli, blokada konta i blokada relacji zapisywana jest w modelu `LogAudytu` oraz loggerze `bezpieczenstwo` przez `zapisz_zdarzenie_audytu` w [konta/uprawnienia.py](konta/uprawnienia.py).
7. **Minimalizacja danych i konfiguracja produkcyjna:**
   - Wyszukiwarka, profile prywatne oraz API REST ([portal/api.py](portal/api.py)) ukrywają e-maile i prywatne dane profili.
   - Produkcja działa z `DEBUG = False`, `SECRET_KEY` ze zmiennej środowiskowej, HSTS, bezpiecznymi ciasteczkami oraz własnymi stronami błędów `403.html`, `404.html`, `500.html` ([portal/error_views.py](portal/error_views.py)).
