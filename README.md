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

## Wdrożenie offline na Debianie/Ubuntu x86_64

Pakiet wdrożeniowy zawiera aplikację, 23 koła (`.whl`) dla Linuksa x86_64 i CPython 3.13 oraz przenośny interpreter Python 3.13.18. Windowsowego katalogu `.venv` nie kopiuje się na Linuksa: środowisko wirtualne zawiera pliki wykonywalne i ścieżki właściwe dla systemu, na którym powstało. Skrypt instalacyjny tworzy nowe `.venv` już na serwerze, bez dostępu do internetu. Biblioteka Gunicorn jest w `requirements-linux.txt`; Nginx jest pakietem systemowym i wymaga instalacji osobno.

### 1. Sprawdź system docelowy

Na serwerze wykonaj:

```bash
cat /etc/os-release
uname -m
getconf GNU_LIBC_VERSION
command -v nginx && nginx -v
```

Ten pakiet wymaga `x86_64` i glibc co najmniej 2.28. Debian 10 ma glibc 2.28, ale zakończył standardowe wsparcie bezpieczeństwa; do stałej pracy z dostępem sieciowym zalecany jest nowszy Debian. Potwierdź dokładną wersję systemu przed pobieraniem pakietów Nginx. Na serwerze muszą być dostępne `bash`, `tar`, `sha256sum`, `getconf` i `systemd`. Instalacja systemowego Pythona 3.13 nie jest wymagana.

### 2. Przygotuj archiwum na komputerze z internetem

W katalogu projektu na Windows uruchom:

```powershell
powershell -ExecutionPolicy Bypass -File .\deployment\prepare-offline.ps1
```

Skrypt pobiera koła zgodne z Linux/CPython 3.13, sprawdza sumę SHA-256 interpretera i tworzy `wiir-ko-linux-offline.tar.gz`. Archiwum zawiera `db.sqlite3` (jeśli plik istnieje), zatem przenosi także aktualne dane. Nie zawiera Windowsowego `.venv`, pliku `.env` ani repozytorium `.git`. Prześlij archiwum na serwer. Jeśli dane z lokalnej bazy są jedynie demonstracyjne, przygotuj właściwą bazę przed spakowaniem albo usuń ją z archiwum i pozwól migracjom utworzyć pustą bazę.

Jeżeli pakiety są już pobrane, archiwum można zbudować ponownie bez internetu przez dodanie `-UseExisting` do polecenia. Skrypt sprawdzi wówczas lokalne zależności i sumy kontrolne.

### 3. Przygotuj konto i rozpakuj pliki na serwerze

Poniższy przykład zakłada docelową ścieżkę `/opt/wiir-ko` i dedykowanego użytkownika `wiir`. Rozpakuj projekt od razu w jego docelowym miejscu, ponieważ `.venv` zapamiętuje ścieżki.

```bash
id -u wiir >/dev/null 2>&1 || sudo useradd --system --create-home --home-dir /var/lib/wiir-ko --shell /usr/sbin/nologin wiir
sudo mkdir -p /opt/wiir-ko /var/lib/wiir-ko/matplotlib
sudo tar -xzf wiir-ko-linux-offline.tar.gz -C /opt/wiir-ko
sudo chown -R wiir:wiir /opt/wiir-ko /var/lib/wiir-ko
```

Utwórz `/opt/wiir-ko/PoliceUnitsMaintenanceCards/.env` z nowym, losowym kluczem oraz rzeczywistą nazwą lub adresem IP serwera. Przykład zawartości:

```dotenv
SECRET_KEY=TU_WSTAW_DLUGI_LOSOWY_KLUCZ
ALLOWED_HOSTS=127.0.0.1,localhost,ADRES_IP_LUB_NAZWA_SERWERA
```

Klucz możesz wygenerować na komputerze przygotowującym pakiet poleceniem `.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(55))"`. Wartości w `.env` należy wpisać bez cudzysłowów. Plik powinien należeć do `wiir` i mieć uprawnienia `600`:

```bash
sudo chown wiir:wiir /opt/wiir-ko/PoliceUnitsMaintenanceCards/.env
sudo chmod 600 /opt/wiir-ko/PoliceUnitsMaintenanceCards/.env
sudo -u wiir bash /opt/wiir-ko/deployment/install-offline.sh
```

Instalator sprawdza sumy kontrolne, rozpakowuje Pythona, tworzy `.venv`, instaluje wszystkie koła wyłącznie z lokalnego katalogu, uruchamia kontrolę Django, migracje, `init_data` i `collectstatic`. Jeśli serwer ma inną ścieżkę instalacji niż `/opt/wiir-ko`, zmień też ścieżki w plikach usługi i konfiguracji Nginx.

### 4. Nginx bez internetu na serwerze

Jeżeli `nginx -v` działa na serwerze, przejdź do kroku 5. W innym przypadku pobierz pakiety `.deb` na **innym komputerze z internetem o dokładnie tej samej wersji i architekturze Debiana/Ubuntu**. Najprościej użyć świeżej maszyny wirtualnej z takim samym systemem. Na niej wykonaj:

```bash
mkdir -p "$PWD/nginx-debs/partial"
sudo apt-get update
sudo apt-get -o Dir::Cache::archives="$PWD/nginx-debs" --download-only install nginx
```

Przenieś cały katalog `nginx-debs` na serwer i zainstaluj pakiety z lokalnych plików:

```bash
sudo apt install --no-download /sciezka/do/nginx-debs/*.deb
```

Pobranie musi obejmować wszystkie zależności brakujące na serwerze. Jeśli instalacja wskaże brakujący pakiet, pobierz go na maszynie z identycznym systemem i dołącz do katalogu. Nie mieszaj pakietów z różnych wydań systemu. Dla Debiana 10 może być konieczne użycie archiwum pakietów Debiana na komputerze pobierającym, ponieważ to wydanie zakończyło wsparcie.

### 5. Uruchom Gunicorn i Nginx

Na serwerze przeznaczonym tylko dla tej aplikacji:

```bash
sudo cp /opt/wiir-ko/deployment/wiir-ko.service /etc/systemd/system/wiir-ko.service
sudo systemctl daemon-reload
sudo systemctl enable --now wiir-ko
sudo cp /opt/wiir-ko/deployment/wiir-ko.nginx.conf /etc/nginx/sites-available/wiir-ko
sudo ln -s /etc/nginx/sites-available/wiir-ko /etc/nginx/sites-enabled/wiir-ko
```

Konfiguracja używa portu 80 jako witryny domyślnej. Jeśli istnieje `/etc/nginx/sites-enabled/default`, wyłącz ten link na serwerze dedykowanym aplikacji (`sudo unlink /etc/nginx/sites-enabled/default`); w przypadku innych witryn dostosuj `listen` i `server_name` zamiast usuwać ich konfigurację. Następnie:

```bash
sudo nginx -t
sudo systemctl enable --now nginx
sudo systemctl reload nginx
systemctl status wiir-ko nginx --no-pager
curl -I http://127.0.0.1/
curl -I http://127.0.0.1/static/admin/css/base.css
```

Logi aplikacji: `journalctl -u wiir-ko -n 100 --no-pager`. Po każdej zmianie kodu ponów `sudo -u wiir bash /opt/wiir-ko/deployment/install-offline.sh` i `sudo systemctl restart wiir-ko`. Przed nadpisaniem projektu zachowaj kopię `db.sqlite3` i `.env`.

Podana konfiguracja Nginx obsługuje HTTP. Przed udostępnieniem logowania w niezaufanej sieci skonfiguruj certyfikat i HTTPS w Nginx, a w `.env` ustaw `TRUST_X_FORWARDED_PROTO=1`, `SESSION_COOKIE_SECURE=1`, `CSRF_COOKIE_SECURE=1` oraz `CSRF_TRUSTED_ORIGINS=https://NAZWA_SERWERA`. Po zmianie `.env` zrestartuj usługę `wiir-ko`.
