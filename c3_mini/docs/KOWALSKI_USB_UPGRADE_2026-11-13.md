# Kowalski — spremna USB nadogradnja na 2026-11-13_01

Priprema za sledeće povezivanje Kowalskog. Ne zahteva novi build, novu
konfiguraciju, GitHub objavljivanje ili novu OTA komandu. Koristi tačne bajtove
već pregledanog i objavljenog `.01` paketa. Izvršni firmware u ovoj pripremi
nije menjan; nema razloga za novu oznaku verzije.

Odvojena provera [PM2.5/PM10 drajvera](SPS30_PM25_PM10_REVIEW_2026-11-13.md)
nije našla mešanje kanala. Različite vrednosti prolaze parser, minutni prosek,
agregaciju i SC mapiranje. Raw capture u planiranom paketu već daje potrebne
kanale i nezavisni PC decoder; ne uvodi se korekcija ili novi PM filter.

## Kada se Kowalski poveže

Korisnik treba samo da javi stvarni COM port. COM12 je rezervna ploča i nije
produkcioni Kowalski. Zatvoriti druge monitore tog porta. Ako je moguće,
ostaviti SPS30 na postojećem napajanju tokom USB priključivanja; ako dođe do
prekida napajanja, zabeležiti to kao promenu uslova.

Lokalni plan bez pristupa portu, uređaju ili mreži:

```powershell
python tools/upgrade_kowalski_usb.py
```

Prenos iz korena projekta, sa stvarnim portom (COM3 je samo primer):

```powershell
python -u tools/upgrade_kowalski_usb.py --port COM3 --apply
```

Namenski alat radi sledeće u jednom postupku:

1. Proverava pinovani SHA-256 manifesta i svih 15 lokalnih artefakata, plus
   Python sintaksu. Ne uzima neproverene radne `.py` fajlove.
2. Otvara port bez početnog MicroPython soft-reset-a i proverava fizički UID
   `9c139eaba9a4`, config UID `pengy-wifi-kowalski-a9a4`, S3 profil i epoch 2000.
   Drugi uređaj odbija pre firmware upisa. Ulazak u raw REPL zaustavlja
   aplikacionu petlju; kontrolne linije za native USB i UART biraju se odvojeno.
3. Proverava da nema otvorene recovery transakcije ni aktivnog `update_*.py`
   fajla iz boot mape. Proverava `.03`/već poznati `.01` izvor i stvarni PM
   filter prema poznatom hash-u. Neslaganje se istražuje pre prenosa.
4. Pravi **svež bekap svih fajlova sa uređaja**, configa i OTA dokaza, uključujući
   postojeće `.ota`/`.bak` fajlove. Poredi hash svakog fajla i ponavlja inventar.
   Ovo čuva i mogući trag zašto udaljeni OTA nije potvrđen. Bekap je privatan i
   nalazi se u `deploy/kowalski-sps30-2026-11-13_01/usb-installs/<UTC-vreme>/before/`.
5. Prenosi samo 15 manifestom navedenih Python fajlova kao `.ota`, proverava
   njihov hash ponovnim čitanjem i kompajlira ih na samom MicroPython-u.
6. Koristi isti pregledani `ota_recovery.activate` iz staged fajla za
   transakcionu aktivaciju. Journal je pravi `trial`; ne upisuje lažnu novu
   verziju u `ota_state.json` i ne potvrđuje boot umesto aplikacije.
7. Proverava sve aktivirane hash-eve i identičnost `config.json`, pa traži jedan
   stvarni ESP32 restart. Normalna aplikacija potvrđuje trial tek posle komandne
   pretplate, uspešnog diag publish-a i 30 s rada. Postojeći bad-boot rollback
   ostaje aktivan; PM nije uslov za potvrdu.

Ne briše flash i ne menja MicroPython `.bin`, NVS, config, LED raspored,
sampling podešavanja ili runtime dnevnike kao firmware sadržaj. Tokom prenosa
hrani WDT; u redovnom firmware-u WDT/tajming nisu menjani. Nema SPS30 STOP,
RESET ili CLEAN komandi. Posle ESP32 restarta postojeća inicijalizacija šalje
START u float formatu i nastavlja normalno merenje.

Ako bilo koja provera ne prođe, ne ponavljati naslepo. Alat ostavlja bekap i
`install.json` sa poslednjom potvrđenom fazom. Pri prekidu tokom prve instalacije
boot/recovery koristi se USB i sačuvani fajlovi za proveru; nije garantovana
atomarnost prvog bootstrap-a pri svakom mogućem trenutku gubitka napajanja.

## Potvrda posle prenosa

Prikupljanje se može uključiti pre prenosa već pripremljenim host configom:

```powershell
python -u tools/kowalski_capture.py watch --seconds 1200 --send
```

Ako je aktivni config promenjen od 10.11, za MQTT alat koristiti svežu kopiju
iz upravo napravljenog `before/config.json`, kroz `--config`. Config se nikada
ne vraća iz starih arhiva na uređaj. `tools/upload.ps1` se ne koristi jer
njegov opšti prenos uključuje lokalne JSON/config fajlove.

Potvrditi nov non-retained boot sa `.01`, `/minute`, prvi novi `/agg` (uobičajeno
posle 10 minuta) i `/sps30_raw`. Ako PM nije valjan, meteo poruke i dalje rade;
nedostajući PM se ne zamenjuje nulom. Ne pokretati observe/reset/clean pre prvog
raw snimka. Zatim nezavisno dekodirati iste odgovore:

```powershell
python -B tools/decode_sps30_capture.py deploy/kowalski-sps30-2026-11-13_01/kowalski-live.jsonl --output deploy/kowalski-sps30-2026-11-13_01/decoded.json
```

`install.json` potvrđuje prenos/hash/config, dok MQTT/boot/trial potvrđuju stvarni
rad aplikacije. Provera bez priključenog SPS30 nije dokaz njegovog hardvera.

## Pripremljeni fajlovi

- `tools/upgrade_kowalski_usb.py`: namenski plan/prenos, sa fiksnim identitetom.
- `deploy/kowalski-sps30-2026-11-13_01/package/`: originalni `.01` artefakti.
- `tools/kowalski_capture.py`, `tools/rico_mqtt.py`: MQTT prikupljanje bez logovanja tokena.
- `tools/decode_sps30_capture.py`: nezavisno dekodiranje.
- `tests/test_kowalski_usb_upgrade.py`: stvarni privremeni fajlovi, config
  očuvanje, pogrešan UID, nepotpun staging, pending recovery i stvarni rollback.
- `tests/test_sps30_channel_mapping.py`: odvojeni kanali do oba izlaza.

Python, `mpremote 1.27.0` i `pyserial 3.5` su dostupni na ovom računaru.
Portable USB ZIP se priprema bez configa, pristupnih podataka i privatnih logova.

## Završene provere

- **109/109 host testova prolazi**, uključujući postojeće OTA provere i nove
  testove razdvojenih PM kanala, USB upisa, configa, stvarne transakcije i
  rollback-a pri lošem boot-u. Driver je dodatno pokrenut i iz stvarne `.03`
  instalacione arhive i iz neizmenjenog `.01` artefakta sa istim fixture-om.
- Prava rezervna S3 COM12, fizički UID `1cdbd45c00f8`, prošla je ceo novi USB
  postupak sa `--lab`: svež provereni bekap 46 fajlova, svih 15 staged i aktivnih
  hash-eva, MicroPython kompilacija i byte-identičan config. Na rezervnoj je
  ovo bila ponovna instalacija `.01 → .01`; `.03 → .01` USB putanja testirana
  je na hostu sa pravim fajlovima/recovery-em. Ranija stvarna `.03 → .01` OTA
  bootstrap proba takođe ostaje važeća.
- Posle USB restarta primljeni su nov `.01` boot, periodični diag i zaseban
  `/sps30_raw`; pri završnoj USB proveri state je idle, verzija `.01`,
  **nema `ota_transaction.json`**. Trial je potvrdila sama aplikacija.
  Bez senzora raw report je prazan ciklus, nije SPS30 hardverski dokaz.
- U početnoj lab probi otkriveni su i ispravljeni host problemi: native USB
  traži standardni mpremote transport umesto isključenih DTR/RTS linija, veliki
  inventar se sada prenosi malim zapisima, a aktivacija je trajala 10.229 s,
  duže od podrazumevanog host timeout-a 10 s. Sada je timeout 60 s. Prva već
  aktivirana, ali prekidana trial sesija vraćena je postojećim recovery-em;
  završna kompletna proba sa ispravljenim alatom prošla je bez tog problema.
- Portable kit pokrenut je u plan režimu iz sopstvenog direktorijuma. Svi
  firmware bajtovi i manifest ostaju identični objavljenom `.01` paketu.
- Kowalski nije kontaktiran niti menjan tokom ove pripreme. Rezervna ploča
  vraćena je u normalan rad; lab posmatrači su završeni.

Dokazi: `usb-preparation-tests.log`, `driver-channel-review.json`,
`usb-lab-verification.json`, `usb-lab-live.jsonl` i odgovarajući
`usb-installs/<UTC-vreme>/install.json` u release direktorijumu.
Spreman prenosni paket je `kowalski-sps30-2026-11-13_01-usb-kit.zip`.
