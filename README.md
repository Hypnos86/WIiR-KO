# WIiR-KO

Karty Utrzymania Jednostek Policji dla Komendy Wojewódzkiej Policji w Poznaniu.

## Instalacja lokalna w PowerShell

Projekt korzysta z Django 5.2 LTS i SQLite. Zależności w `requirements.txt` są dobrane tak, aby można je było zainstalować również na Pythonie 3.10 z serwera. Na komputerze z Pythonem 3.13 wykonaj:

```powershell
py -3.13 -m venv .venv-local
.\.venv-local\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path PoliceUnitsMaintenanceCards\.env)) {
    .\.venv-local\Scripts\python.exe -c "import secrets; print('SECRET_KEY='+secrets.token_urlsafe(55))" | Set-Content -Encoding ascii PoliceUnitsMaintenanceCards\.env
}
.\.venv-local\Scripts\python.exe manage.py migrate
.\.venv-local\Scripts\python.exe manage.py init_data
.\.venv-local\Scripts\python.exe manage.py collectstatic --noinput
```

Plik `PoliceUnitsMaintenanceCards/.env` zawiera lokalny klucz. Można także ustawić zmienną środowiskową `SECRET_KEY`. Po zmianach CSS lub JS uruchom ponownie `collectstatic`; WhiteNoise korzysta z katalogu `.collected-static`.

## Uruchomienie lokalne

```powershell
.\.venv-local\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Otwórz http://127.0.0.1:8000/. Pierwsze konto administratora utworzysz poleceniem `.\.venv-local\Scripts\python.exe manage.py createsuperuser`.

## Dane i uprawnienia

Polecenie `init_data` wypełnia puste słowniki i tworzy grupy dostępu. W panelu administracyjnym przypisz jednostki SWOP do właściwych rozdziałów. Brak przypisania jest oznaczony w zestawieniach kreską.

Grupy można przypisać kontu w panelu administracyjnym. Uprawnienia z kilku grup sumują się. Grupy „Jednostki - podgląd” i „Jednostki - edycja” sterują rejestrem jednostek. Grupy „Faktury - podgląd”, „Faktury - edycja” i „Faktury - usuwanie” sterują rejestrem faktur. Grupy „Statystyki” i „Trezor” dają dostęp do tych modułów i eksportów. Administrator ma wszystkie uprawnienia niezależnie od grup. `init_data` nie zmienia uprawnień istniejących grup o tych nazwach.

Opcjonalne `manage.py init_data --demo` dodaje fikcyjne jednostki i faktury. **Nie uruchamiaj `--demo` na bazie produkcyjnej.**

## Kontrola

```powershell
.\.venv-local\Scripts\python.exe -m pip check
.\.venv-local\Scripts\python.exe manage.py check
.\.venv-local\Scripts\python.exe manage.py test
.\.venv-local\Scripts\python.exe manage.py check --deploy
```

Serwer `runserver` służy wyłącznie do pracy lokalnej. Przed udostępnieniem aplikacji skonfiguruj dozwolone hosty, HTTPS i bezpieczne ciasteczka.

## Wdrożenie offline: Ubuntu 22.04.4 LTS x86_64, Python 3.10

Zrzut systemu docelowego pokazuje Ubuntu 22.04.4 LTS x86_64. Dostarczony serwerowy `.venv/pyvenv.cfg` wskazuje Python 3.10.12 (`home = /usr/bin`). Skopiowane `.venv` zawiera starsze biblioteki (m.in. Django 4.2.7 i NumPy 1.26.2), a skrypty w `.venv/bin` mają nieaktualną ścieżkę `/home/charon/WIiR-KO/venv`. Dlatego pakiet wdrożeniowy **nie kopiuje tego środowiska**. Na serwerze tworzy świeże `.venv-runtime` za pomocą istniejącego `python3.10`; nie instaluje ani nie podnosi systemowego Pythona. Zależności aplikacji pochodzą z 24 dołączonych kół Linux/CPython 3.10. Gunicorn jest w `requirements-linux.txt`.

Python 3.10 [zakończył wsparcie 1 października 2026 r.](https://www.python.org/downloads/release/python-31022/). Pakiet pozwala uruchomić aplikację na obecnym serwerze, ale aktualizacja samego Pythona będzie potrzebna, gdy stanie się możliwa.

### 1. Sprawdź interpreter i narzędzia na serwerze

```bash
cat /etc/os-release
uname -m
python3.10 --version
python3.10 -c 'import venv, ensurepip; print("venv dostępny")'
command -v nginx && nginx -v
```

Instalator wymaga Ubuntu 22.04 x86_64, `python3.10` z modułem `venv`, `bash`, `tar`, `sha256sum` i `systemd`. Jeżeli brakuje pakietu `python3.10-venv` albo Nginx, pobierz odpowiednie pakiety `.deb` wraz z zależnościami na komputerze z **takim samym wydaniem Ubuntu i architekturą** (krok 4). Jest to instalacja modułu dla obecnego Pythona 3.10, bez zmiany jego wersji.

### 2. Utwórz pakiet na komputerze z internetem

W katalogu projektu na Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\deployment\prepare-offline.ps1
```

Skrypt pobiera koła `cp310` dla Linuksa, sprawdza ich kompletność i tworzy `wiir-ko-ubuntu2204-py310-offline.tar.gz` oraz plik sumy `.sha256`. Jeśli koła są już pobrane, użyj `-UseExisting`, aby zbudować archiwum bez internetu. Archiwum zawiera bieżącą `produkcja_db.sqlite3` wskazaną w ustawieniach i kod aplikacji. Nie zawiera starszych `db.sqlite3` i `testowa.sqlite3`, środowisk `.venv`, `.venv-local`, `.venv-runtime`, pliku `.env` ani `.git`. Chroń archiwum podczas przenoszenia, ponieważ zawiera bazę danych.

### 3. Rozpakuj i zainstaluj na serwerze

Przykład zakłada `/opt/wiir-ko` i dedykowanego użytkownika `wiir`. Rozpakuj pliki od razu w docelowej ścieżce; nowe `.venv-runtime` zapisuje ją w skryptach.

```bash
sha256sum -c wiir-ko-ubuntu2204-py310-offline.tar.gz.sha256
id -u wiir >/dev/null 2>&1 || sudo useradd --system --create-home --home-dir /var/lib/wiir-ko --shell /usr/sbin/nologin wiir
sudo mkdir -p /opt/wiir-ko /var/lib/wiir-ko/matplotlib
if sudo test -e /opt/wiir-ko/produkcja_db.sqlite3; then
  sudo tar -xzf wiir-ko-ubuntu2204-py310-offline.tar.gz --exclude='./produkcja_db.sqlite3' -C /opt/wiir-ko
else
  sudo tar -xzf wiir-ko-ubuntu2204-py310-offline.tar.gz -C /opt/wiir-ko
fi
sudo chown -R wiir:wiir /opt/wiir-ko /var/lib/wiir-ko
```

Utwórz `/opt/wiir-ko/PoliceUnitsMaintenanceCards/.env` z nowym losowym kluczem i właściwym adresem serwera:

```dotenv
SECRET_KEY=TU_WSTAW_DLUGI_LOSOWY_KLUCZ
ALLOWED_HOSTS=127.0.0.1,localhost,ADRES_IP_LUB_NAZWA_SERWERA
```

Klucz możesz wygenerować na komputerze przygotowującym pakiet: `py -3.13 -c "import secrets; print(secrets.token_urlsafe(55))"`. Zabezpiecz plik i uruchom instalator:

```bash
sudo chown wiir:wiir /opt/wiir-ko/PoliceUnitsMaintenanceCards/.env
sudo chmod 600 /opt/wiir-ko/PoliceUnitsMaintenanceCards/.env
sudo -u wiir bash /opt/wiir-ko/deployment/install-offline.sh
```

Instalator sprawdza sumy SHA-256, za każdym uruchomieniem tworzy `.venv-runtime` od zera (`python3.10 -m venv --clear`), instaluje biblioteki wyłącznie z lokalnego katalogu, wykonuje `pip check` i `manage.py check`. Przed migracjami tworzy kopię aktywnej bazy SQLite w `deployment/backups/`, po czym uruchamia `migrate`, `init_data` (bez `--demo`) i `collectstatic`. Przy aktualizacji zatrzymaj wcześniej usługę `wiir-ko` i zachowaj pliki `.env` oraz `produkcja_db.sqlite3` z serwera; nie nadpisuj nowszej bazy starszą kopią z archiwum.

### 4. Przygotuj Nginx bez internetu na serwerze

Nginx jest pakietem systemowym, nie biblioteką Pythona. Jeśli `nginx -v` działa, przejdź do kroku 5. W innym przypadku użyj maszyny z internetem i identycznym Ubuntu 22.04 x86_64. Zależności zależą od pakietów już zainstalowanych na serwerze, więc pobierz pełny zestaw potrzebnych `.deb`:

```bash
mkdir -p "$PWD/wiir-debs/partial"
sudo apt-get update
sudo apt-get -o Dir::Cache::archives="$PWD/wiir-debs" --download-only install nginx python3.10-venv
```

`python3.10-venv` jest potrzebny tylko wtedy, gdy moduł `venv` nie działa na serwerze. Przenieś `wiir-debs` na serwer i zainstaluj lokalnie:

```bash
sudo apt install --no-download /sciezka/do/wiir-debs/*.deb
```

Jeśli APT zgłosi brak zależności, pobierz ją na maszynie z identycznym systemem. Nie mieszaj pakietów z innych wydań Ubuntu. Uruchom ponownie krok 3 po doinstalowaniu `python3.10-venv`.

### 5. Uruchom usługę i serwer WWW

Na serwerze przeznaczonym tylko dla tej aplikacji:

```bash
sudo cp /opt/wiir-ko/deployment/wiir-ko.service /etc/systemd/system/wiir-ko.service
sudo systemctl daemon-reload
sudo systemctl enable --now wiir-ko
sudo cp /opt/wiir-ko/deployment/wiir-ko.nginx.conf /etc/nginx/sites-available/wiir-ko
sudo ln -s /etc/nginx/sites-available/wiir-ko /etc/nginx/sites-enabled/wiir-ko
```

Konfiguracja używa portu 80 jako witryny domyślnej. Na serwerze dedykowanym aplikacji wyłącz istniejący link `/etc/nginx/sites-enabled/default`, jeśli występuje: `sudo unlink /etc/nginx/sites-enabled/default`. Jeśli są inne witryny, dostosuj `listen` i `server_name` bez usuwania ich konfiguracji.

```bash
sudo nginx -t
sudo systemctl enable --now nginx
sudo systemctl reload nginx
systemctl status wiir-ko nginx --no-pager
curl -I http://127.0.0.1/
curl -I http://127.0.0.1/static/admin/css/base.css
```

Logi aplikacji: `journalctl -u wiir-ko -n 100 --no-pager`. Pliki usługi i Nginx zakładają ścieżkę `/opt/wiir-ko`; przy innej ścieżce zmień oba pliki. Przed udostępnieniem logowania w niezaufanej sieci skonfiguruj HTTPS w Nginx, a w `.env` ustaw `TRUST_X_FORWARDED_PROTO=1`, `SESSION_COOKIE_SECURE=1`, `CSRF_COOKIE_SECURE=1` i `CSRF_TRUSTED_ORIGINS=https://NAZWA_SERWERA`. Po zmianie `.env` zrestartuj `wiir-ko`.

### Ponowne utworzenie środowiska i usunięcie starego `.venv`

Na Ubuntu zatrzymaj aplikację, uruchom instalator i włącz ją ponownie:

```bash
sudo systemctl stop wiir-ko
sudo -u wiir bash /opt/wiir-ko/deployment/install-offline.sh
sudo systemctl start wiir-ko
sudo systemctl is-active wiir-ko
curl -I http://127.0.0.1:8001/
```

Po potwierdzeniu, że usługa działa z `/opt/wiir-ko/.venv-runtime/bin/python`, możesz usunąć skopiowane stare środowisko `/opt/wiir-ko/.venv`:

```bash
if sudo test -x /opt/wiir-ko/.venv-runtime/bin/python &&
   sudo systemctl is-active --quiet wiir-ko &&
   sudo systemctl cat wiir-ko | grep -Fq '/opt/wiir-ko/.venv-runtime/bin/python'; then
  sudo rm -rf -- /opt/wiir-ko/.venv
else
  echo 'Najpierw sprawdź nową usługę i ścieżkę środowiska.'
fi
```

Nie usuwaj `.env` ani `produkcja_db.sqlite3`. Na Windows kopia linuksowego `.venv` nie służy do uruchamiania projektu; lokalne polecenia z początku README używają osobnego `.venv-local`.

#### Autor: Kamil Kubiak
#### E-mail: kubiak.kamil23@gmail.com
