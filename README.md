# WIiR-KO

Karty Utrzymania Jednostek Policji dla Komendy Wojewódzkiej Policji w Poznaniu.

## Instalacja lokalna w PowerShell

Sprawdzono na Pythonie 3.13, Django 5.2 LTS i SQLite. W katalogu projektu wykonaj poniższe polecenia przy pierwszej instalacji.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path PoliceUnitsMaintenanceCards\.env)) {
    .\.venv\Scripts\python.exe -c "import secrets; print('SECRET_KEY='+secrets.token_urlsafe(55))" | Set-Content -Encoding ascii PoliceUnitsMaintenanceCards\.env
}
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py init_data
.\.venv\Scripts\python.exe manage.py collectstatic --noinput
```

Plik `PoliceUnitsMaintenanceCards/.env` zawiera lokalny klucz. Można też ustawić zmienną środowiskową `SECRET_KEY`. Po zmianach CSS lub JS ponów `collectstatic`. WhiteNoise korzysta z katalogu `.collected-static`.

## Uruchomienie

```powershell
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Otwórz http://127.0.0.1:8000/. Pierwsze konto administratora utworzysz interaktywnie poleceniem `.\.venv\Scripts\python.exe manage.py createsuperuser`.

## Dane

Polecenie `init_data` wypełnia puste słowniki i tworzy grupy dostępu. W panelu administracyjnym przypisz jednostki SWOP do właściwych rozdziałów. Brak przypisania jest oznaczony w zestawieniach kreską.

Grupy dostępu można przypisać kontu w panelu administracyjnym, w sekcji Użytkownicy. Uprawnienia z kilku grup sumują się. Grupy „Jednostki - podgląd” i „Jednostki - edycja” sterują rejestrem jednostek. Grupy „Faktury - podgląd”, „Faktury - edycja” i „Faktury - usuwanie” sterują rejestrem faktur i odpowiednimi działaniami. Grupy „Statystyki” i „Trezor” dają dostęp do tych modułów i ich eksportów. Administrator aplikacji ma wszystkie uprawnienia niezależnie od grup. `init_data` nie zmienia uprawnień istniejących grup o tych nazwach.

Opcjonalne polecenie `.\.venv\Scripts\python.exe manage.py init_data --demo` dodaje do aktywnej bazy `db.sqlite3` fikcyjne obiekty i faktury DEMO za dwa lata. Obejmuje Chodzież, Czarnków, Gniezno, Gostyń i Jarocin. Dla tych powiatów uzupełnia brakujące powiązania z rozdziałem 75405. Konto autora `wiir_demo` jest nieaktywne. Dane wchodzą do zestawień kosztów, więc korzystaj z tej opcji wyłącznie w bazie demonstracyjnej.

## Kontrola

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test
.\.venv\Scripts\python.exe manage.py check --deploy
```

Przed wdrożeniem skonfiguruj dozwolone hosty, HTTPS, przekierowanie na HTTPS, HSTS oraz bezpieczne ciasteczka sesji i CSRF. Sprawdź też zakres publicznego dostępu do kart, kosztów i eksportów. Serwer `runserver` służy do pracy lokalnej.

#### Autor: Kamil Kubiak
#### E-mail: kubiak.kamil23@gmail.com
