# Pengy MicroPython: prenos koda na ESP32, korak po korak

Ovo uputstvo objašnjava kako se MicroPython verzija Pengy-ja (folder `c3_mini`) prebacuje
na ESP32 ploču, kako se pravi bekap, kako se menja config i kako se gleda šta ploča radi.
Ne pretpostavlja nikakvo predznanje: svaki stručni izraz je objašnjen u
[rečniku](#1-rečnik-pojmova), a svaki korak ima primer i opis onoga što treba da vidiš.

Za C++ verziju (folder `pengy_c`) postupak je drugačiji (tamo postoji build) i opisan je u
[`../../pengy_c/docs/UPUTSTVO_BUILD_I_UPIS.md`](../../pengy_c/docs/UPUTSTVO_BUILD_I_UPIS.md).

Uputstvo i skripte `tools/mp_*.ps1` napisao je Claude (2026-12-09). Postojeći fajlovi u
`c3_mini` (kod, `tools/upload.ps1`, ostala dokumentacija) nisu menjani.

> **Važno:** Rico i Kowalski su terenski uređaji, daleko. Sve iz ovog uputstva prvo
> probaj na **lab ploči** (S3 na COM12). Na terenskim uređajima ništa ne radi bez bekapa
> i bez jasnog plana kako se vraća staro stanje.

## Sadržaj

0. [Najvažnija razlika u odnosu na C++: nema build-a](#0-najvažnija-razlika-u-odnosu-na-c-nema-build-a)
1. [Rečnik pojmova](#1-rečnik-pojmova)
2. [Šta ti treba](#2-šta-ti-treba)
3. [Kako se otvara terminal i pokreću skripte](#3-kako-se-otvara-terminal-i-pokreću-skripte)
4. [Skripte u `tools/`](#4-skripte-u-tools)
5. [Pronađi COM port](#5-pronađi-com-port)
6. [Bekap (uvek prvo)](#6-bekap-uvek-prvo)
7. [Scenario A: nov kod na ploču koja već radi Pengy](#7-scenario-a-nov-kod-na-ploču-koja-već-radi-pengy)
8. [Scenario B: promena config-a](#8-scenario-b-promena-config-a)
9. [Scenario C: potpuno nova ili obrisana ploča](#9-scenario-c-potpuno-nova-ili-obrisana-ploča)
10. [Gledanje loga i REPL](#10-gledanje-loga-i-repl)
11. [Jedan fajl i druge korisne mpremote komande](#11-jedan-fajl-i-druge-korisne-mpremote-komande)
12. [Testovi bez ploče](#12-testovi-bez-ploče)
13. [Daljinsko ažuriranje (OTA), ukratko](#13-daljinsko-ažuriranje-ota-ukratko)
14. [Rešavanje problema](#14-rešavanje-problema)
15. [Šta nikad ne raditi](#15-šta-nikad-ne-raditi)
16. [Podsetnik na jednoj strani](#16-podsetnik-na-jednoj-strani)

---

## 0. Najvažnija razlika u odnosu na C++: nema build-a

Python se **ne kompajlira**. Na ploči radi **MicroPython**, program koji čita `.py`
fajlove i izvršava ih red po red. Zato se na ploču kopiraju sami `.py` fajlovi, isto kao
na USB stik. Flash memorija ploče ima dva sloja:

```
  ┌──────────────────────── flash memorija ESP32 ─────────────────────────┐
  │                                                                        │
  │  1) MicroPython (interpreter)       ← upisuje se esptool-om, .bin fajl │  RETKO
  │     „operativni sistem" za Python      (mp_flash_firmware.ps1)         │  (nova ploča)
  │                                                                        │
  │  2) fajl sistem (kao USB stik)      ← kopira se mpremote-om            │  ČESTO
  │     boot.py  main.py  sensors/  net/ ...   (mp_upload.ps1)             │  (svaka izmena)
  │     config.json   ota_state.json   ...                                 │
  └────────────────────────────────────────────────────────────────────────┘
```

| Sloj | Šta je | Kada se menja | Alat | Skripta |
| --- | --- | --- | --- | --- |
| 1. MicroPython | jedan `.bin` fajl sa sajta micropython.org | nova ploča, prelazak sa C++ nazad, nova verzija MicroPython-a | `esptool` | `mp_flash_firmware.ps1` |
| 2. Pengy kod | `.py` fajlovi iz ovog foldera | svaka izmena koda | `mpremote` | `mp_upload.ps1` |
| 2. config | `config.json`, posebno za svaki uređaj | promena Wi-Fi-ja, brokera, senzora... | `mpremote` | `mp_upload.ps1 -Config ... -ConfigOnly` |

---

## 1. Rečnik pojmova

### Hardver

| Pojam | Objašnjenje |
| --- | --- |
| **Mikrokontroler** | Mali računar u jednom čipu: procesor, malo memorije i nožice (pinovi) za senzore. Nema Windows ni ekran. |
| **ESP32** | Porodica mikrokontrolera firme Espressif, sa Wi-Fi-jem. Pengy koristi **ESP32-S3** (glavna ploča, Rico i Kowalski), **klasični ESP32** (devkit) i ranije **ESP32-C3** (Lolin C3 Mini). Različiti čipovi traže različit MicroPython `.bin`. |
| **Ploča (board, devkit)** | Pločica sa ESP32 čipom, USB priključkom i dugmadima. |
| **N16R8** | Oznaka S3 ploče: 16 MB flash memorije, 8 MB PSRAM-a (octal, „OCT"). |
| **Flash memorija** | Trajna memorija čipa (kao mali disk). U njoj su MicroPython i fajlovi; ne briše se kad nestane struje. |
| **PSRAM** | Dodatna radna memorija na S3 ploči. MicroPython je koristi samo ako je upisana prava varijanta (`SPIRAM_OCT` za N16R8). |
| **USB-UART čip** | Čip na ploči koji „prevodi" USB u serijsku vezu (CH340/CH343, CP2102). |
| **Native USB** | Ugrađeni USB u ESP32-S3 i C3. S3 ploče često imaju **dva USB-C priključka**: `COM`/`UART` (preko CH343) i `USB` (ugrađeni). |
| **Dugme BOOT** | Ako je pritisnuto pri paljenju, čip čeka da mu se upiše novi firmware (download mod). |
| **Dugme RESET (EN, RST)** | Restart ploče. |
| **USB kabl za podatke** | Neki kablovi služe samo za punjenje. Sa njima računar ne vidi ploču. |

### Softver i fajlovi

| Pojam | Objašnjenje |
| --- | --- |
| **Python** | Programski jezik. Na računaru služi za alate (`esptool`, `mpremote`) i testove. |
| **MicroPython** | Mala verzija Python-a koja radi na mikrokontroleru. Upisuje se jednom kao `.bin` fajl, a posle izvršava `.py` fajlove sa ploče. |
| **Interpreter** | Program koji čita kod i izvršava ga odmah, bez prevođenja unapred. MicroPython je interpreter. |
| **Firmware** | Program upisan u flash. Ovde postoje dva nivoa: MicroPython firmware (`.bin`) i Pengy kod (`.py`). Pengy svoju verziju zove `FIRMWARE_VERSION` (u `main.py`, npr. `2026-11-13_01`). |
| **`.bin` fajl** | Binarni fajl za upis u flash. MicroPython `.bin` se preuzima sa micropython.org. |
| **Varijanta firmware-a** | Ista verzija MicroPython-a postoji u više varijanti za različite ploče. Za S3 N16R8 treba **`SPIRAM_OCT`** („Support for Octal-SPIRAM"). |
| **Fajl sistem** | Deo flash-a na kome su fajlovi i folderi, kao na USB stiku. |
| **`boot.py`** | Prvi fajl koji MicroPython pokrene posle svakog restarta. Kod Pengy-ja radi OTA proveru (`ota_recovery.boot_check()`). |
| **`main.py`** | Pokreće se posle `boot.py`; to je glavni Pengy program (merenje, MQTT, Sensor.Community...). |
| **`config.json`** | Podešavanja **jednog** uređaja: Wi-Fi, MQTT nalog, ime, senzori, lozinke. Svaki uređaj ima svoj. |
| **`ota_state.json`, `ota_manifest.json`** | Stanje daljinskog ažuriranja na ploči. Ploča ih sama piše; **ne kopiraju se sa računara**. |
| **REPL** | Read-Eval-Print Loop: „Python konzola" na ploči. Vidi se prompt `>>>`, kucaš Python i odmah dobiješ rezultat. Kroz istu vezu vidiš i sve što Pengy ispisuje (`print`). |
| **Raw REPL** | Poseban režim REPL-a koji koriste alati (mpremote) za slanje fajlova i komandi. Ne moraš ga koristiti ručno. |
| **`mpremote`** | Zvanični MicroPython alat za rad sa pločom preko USB-a: kopiranje fajlova, REPL, restart. Pokreće se kao `python -m mpremote ...`. |
| **`esptool`** | Espressif-ov alat za upis `.bin` fajlova direktno u flash i za brisanje flash-a. |
| **`pip`** | Python-ov alat za instaliranje paketa (`python -m pip install mpremote`). |
| **Soft reset** | „Mekani" restart samo MicroPython-a (Ctrl+D u REPL-u). Ponovo pokrene `boot.py` i `main.py`, ali čip se ne restartuje. |
| **Hard reset** | Pravi restart čipa, isto kao dugme RESET. |
| **Watchdog (WDT)** | „Čuvar": tajmer koji restartuje ploču ako je program ne „nahrani" na vreme (kod Pengy-ja 120 s). Štiti od zaglavljivanja. Bitno: kad zaustaviš Pengy (Ctrl+C), čuvar i dalje broji i posle ~2 minuta restartuje ploču. Naše skripte ga hrane dok kopiraju. |
| **Offset (adresa)** | Mesto u flash-u gde se upisuje `.bin`. Klasični ESP32: `0x1000`; S3 i C3: `0x0`. Skripta bira sama. |
| **Erase** | Brisanje **celog** flash-a: nestaje MicroPython, kod, config, sve. |
| **OTA** | Over-The-Air: daljinsko ažuriranje preko interneta. Kod MicroPython Pengy-ja menja pojedinačne `.py` fajlove. |
| **Thonny** | Popularan editor za MicroPython. Kad je otvoren i povezan, drži COM port i ostali alati ne mogu do ploče. |

### Računar

| Pojam | Objašnjenje |
| --- | --- |
| **Serijski port / COM port** | Windows naziv za vezu sa pločom, npr. `COM12`. **Samo jedan program u isto vreme** može da ga koristi. |
| **Drajver** | Program koji Windows-u omogućava da priča sa USB-UART čipom. |
| **Terminal** | Prozor u koji se kucaju komande. |
| **PowerShell** | Windows terminal; `.ps1` fajlovi su PowerShell skripte. Sve komande ovde su za PowerShell. |
| **cmd** | Stariji Windows terminal; `.cmd` fajlovi rade u njemu. |
| **ExecutionPolicy** | Windows zaštita koja ponekad zabranjuje `.ps1` skripte. Rešenje u [poglavlju 3](#3-kako-se-otvara-terminal-i-pokreću-skripte). |

---

## 2. Šta ti treba

### 2.1 Hardver

ESP32 ploča, USB kabl za podatke, Windows računar.

### 2.2 Python i alati

1. **Python 3**: proveri u PowerShell-u:
   ```powershell
   python --version
   ```
   Treba da ispiše npr. `Python 3.14.2`. Ako piše da komanda ne postoji ili otvori
   Microsoft Store, instaliraj Python sa <https://www.python.org/downloads/> i pri
   instalaciji **štikliraj „Add python.exe to PATH"**.
2. **esptool i mpremote** (jednom):
   ```powershell
   python -m pip install --upgrade esptool mpremote
   ```
3. Provera:
   ```powershell
   python -m esptool version
   python -m mpremote version
   ```
   Na ovom računaru (2026-12-09): Python 3.14.2, esptool 5.1.0, mpremote 1.27.0.

ESP-IDF (iz C++ uputstva) **nije potreban** za MicroPython.

### 2.3 Drajver za USB

Ako se ploča ne pojavljuje kao COM port ([poglavlje 5](#5-pronađi-com-port)):

| Čip na ploči | Drajver |
| --- | --- |
| CH340, CH343 | „CH343SER" / „CH341SER" sa sajta proizvođača WCH |
| CP2102, CP2104 | „CP210x VCP driver" sa sajta Silicon Labs |
| ugrađeni USB (S3/C3, priključak `USB`) | ne treba, Windows 10/11 ga prepoznaje sam |

---

## 3. Kako se otvara terminal i pokreću skripte

**VS Code** (preporuka): otvori folder `D:\Daniel\mikrokontroleri\pengy`, meni
**Terminal → New Terminal**, proveri da je terminal **powershell** (ne bash), pa:

```powershell
cd D:\Daniel\mikrokontroleri\pengy\c3_mini
```

**Ili Windows:** Start → `PowerShell` → Enter, pa ista `cd` komanda.

Sve komande dalje kucaju se **u folderu `c3_mini`** (na početku reda u terminalu piše
`PS D:\Daniel\mikrokontroleri\pengy\c3_mini>`).

**Ako PowerShell odbije skriptu** (`running scripts is disabled on this system`):

1. jednom: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, pa `Y` (preporuka), ili
2. koristi `.cmd` verziju: `tools\mp_upload.cmd` umesto `.\tools\mp_upload.ps1` (isti parametri).

**Kako se čita komanda:**

```powershell
.\tools\mp_upload.ps1 -Port COM12 -Config deploy\lab\config.json
```

`.\tools\mp_upload.ps1` = pokreni skriptu iz foldera `tools`; `-Port COM12` = parametar sa
vrednošću (**zameni svojim portom**); prekidači kao `-NoReset` nemaju vrednost.
Ako izostaviš obavezan parametar (npr. `-Port`), skripta ga pita.

---

## 4. Skripte u `tools/`

| Skripta | Šta radi | Menja ploču? |
| --- | --- | --- |
| `mp_ports.ps1` | spisak COM portova; označi one koji liče na ESP32 | ne |
| `mp_backup.ps1` | kopira **sve** fajlove sa ploče u folder na računaru | ne (na kraju restart) |
| `mp_upload.ps1` | kopira Pengy kod; config **samo** ako ga navedeš | da, fajlove |
| `mp_flash_firmware.ps1` | **briše ceo flash** i upisuje MicroPython `.bin` | da, sve |
| `mp_repl.ps1` | otvara konzolu: vidiš log Pengy-ja i `>>>` prompt | ne |

Svaka ima i `.cmd` verziju istog imena. Svaka na početku ima komentar sa primerima
(otvori je u editoru).

### Kako `mp_upload.ps1` bira fajlove

| Kopira se | Ne kopira se |
| --- | --- |
| svi `.py` i `.html` iz korena `c3_mini` | `config.json` iz repozitorijuma (nikad) |
| `.py` iz `boards`, `net`, `ota`, `sensors`, `umqtt`, `uploader` | `ota_state.json`, `ota_manifest.json` (stanje ploče) |
| `config.json` **samo** sa `-Config <fajl>` (fajl koji ti navedeš, na ploči se zove `config.json`) | `tests`, `tools`, `docs`, `deploy`, `.ota` fajlovi |

`boot.py` i `main.py` idu poslednji: ako se kopiranje prekine, ploča i dalje ima stari
glavni program.

### Razlika u odnosu na stariju `tools/upload.ps1` (Codex)

Starija skripta `upload.ps1` (i VS Code zadaci „MP: Upload project" / „MP: Upload + Reset")
kopira **sve** `.json` fajlove iz korena repozitorijuma, dakle **prepisuje** `config.json`,
`ota_state.json` i `ota_manifest.json` na ploči onima iz repozitorijuma. Na pogrešnoj
ploči to znači tuđi config (drugi `uid`, druga lokacija) i pogrešno OTA stanje. Zato ovo
uputstvo koristi `mp_upload.ps1`.

### Zašto skripte koriste `resume` i „hrane" watchdog

- mpremote po defaultu pre rada uradi **soft reset**, a soft reset ponovo pokreće `boot.py`
  (OTA proveru). Skripte zato pozivaju `mpremote ... resume ...`: Pengy se samo zaustavi
  (Ctrl+C), bez restarta.
- Dok mpremote drži ploču, Pengy ne hrani watchdog, pa bi ga on restartovao posle
  120 s. Skripte između koraka pokrenu na ploči `machine.WDT(timeout=120000).feed()`.
  Isti postupak koriste i Codex-ovi lab alati.
- Posledica: ako na ploči watchdog nije bio uključen (npr. čist MicroPython), skripta ga
  uključi. Zato skripte na kraju restartuju ploču; sa `-NoReset` ploča se sama restartuje
  ~2 minuta kasnije.

---

## 5. Pronađi COM port

```powershell
.\tools\mp_ports.ps1
```

```
Port  Name                                       Hint
----  ----                                       ----
COM4  Standard Serial over Bluetooth link (COM4) Bluetooth, not a board
COM12 USB-Enhanced-SERIAL CH343 (COM12)          ESP32 board? WCH CH340 / CH343 USB-UART
```

Red sa `ESP32 board?` je ploča. Ako nisi siguran: isključi ploču, pokreni skriptu, uključi,
pokreni ponovo; novi red je ploča. Ručno: desni klik na Start → **Device Manager** →
**Ports (COM & LPT)**. Isto daje i `python -m mpremote devs`.

Broj porta zavisi od USB priključka na računaru. Lab S3 je do sada bila na **COM12**,
Rico pri instalaciji na COM8.

---

## 6. Bekap (uvek prvo)

Pre **svake** promene na ploči (posebno pre `mp_flash_firmware.ps1` ili prelaska na C++):

```powershell
.\tools\mp_backup.ps1 -Port COM12
```

Šta se dešava:

1. Pengy se zaustavi (bez restarta), skripta pročita spisak svih fajlova na ploči:
   `Files on the board: 40`.
2. Svi fajlovi se kopiraju u `deploy\backup_COM12_<datum>_<vreme>\`, sa istim folderima
   kao na ploči.
3. Skripta proveri da je stiglo onoliko fajlova koliko ih ima na ploči:
   `Backup OK: 40 files in ...`.
4. Ploča se restartuje i Pengy nastavlja da radi.

Druga lokacija: `-Destination D:\bekap\lab`. Bez restarta na kraju: `-NoReset`.

**Bekap sadrži `config.json` sa Wi-Fi i MQTT lozinkama.** Folder `deploy\` je u
`.gitignore`, pa ne ide u Git; ne šalji ga nikome. Ako se skripta prekine, samo je
pokreni ponovo (pravi nov folder).

Na ploči se ništa ne briše niti menja. Samo se Pengy kratko zaustavi, pa jedno merenje
može da izostane.

---

## 7. Scenario A: nov kod na ploču koja već radi Pengy

Najčešći slučaj: promenio si `.py` fajlove i hoćeš ih na ploču. Config na ploči ostaje.

```powershell
.\tools\mp_backup.ps1 -Port COM12     # bekap (preporuka)
.\tools\mp_upload.ps1 -Port COM12     # kod
.\tools\mp_repl.ps1   -Port COM12     # gledaj da li se pokrenulo (izlaz Ctrl+])
```

Šta `mp_upload.ps1` ispisuje:

```
Copying 42 code files to the board on COM12 ...
config.json on the board is NOT changed.
cp boards/__init__.py :boards/
...
Upload finished.
The board is restarting. Watch the log with: .\tools\mp_repl.ps1 -Port COM12
```

mpremote preskače fajlove koji su na ploči već isti, pa ponovno kopiranje ide brže.
Ako se kopiranje prekine, **samo pokreni istu komandu ponovo**.

Ne zaboravi: kada menjaš kod, povećaj `FIRMWARE_VERSION` u `main.py`, da se u boot `diag`
poruci vidi koja verzija radi.

---

## 8. Scenario B: promena config-a

Config svakog uređaja čuvaj **u posebnom folderu pod `deploy\`** (ignorisan od Git-a), npr.
`deploy\lab\config.json`, `deploy\rico\config.json`. Najlakše ga dobiješ iz bekapa:

```powershell
New-Item -ItemType Directory -Force deploy\lab
Copy-Item deploy\backup_COM12_2026-12-09_101500\config.json deploy\lab\config.json
notepad deploy\lab\config.json
```

(Ime bekap foldera zameni onim koje je skripta ispisala.)

`config.json` u korenu `c3_mini` je radna kopija u repozitorijumu i nije jasno za koji je
uređaj; **ne koristi ga** za upis.

Upis samo configa:

```powershell
.\tools\mp_upload.ps1 -Port COM12 -Config deploy\lab\config.json -ConfigOnly
```

Ili config i kod zajedno: izostavi `-ConfigOnly`.

Pre upisa skripta proveri da je fajl ispravan JSON i ispiše `device.uid` i `wifi.ssid`:

```
Config      : D:\Daniel\mikrokontroleri\pengy\c3_mini\deploy\lab\config.json
  device.uid: pengy-wifi-...
  wifi.ssid : MojaMreza
```

**Pogledaj `device.uid` pre nego što skripta nastavi:** to mora biti uređaj koji je na
kablu. Pogrešan config na pogrešnoj ploči = dva uređaja sa istim imenom na brokeru.
Ako JSON nije ispravan, skripta prestaje pre bilo kakve izmene na ploči i kaže u kom redu
je greška (najčešće zarez viška ili zarez koji fali).

---

## 9. Scenario C: potpuno nova ili obrisana ploča

Kada ploča nema MicroPython: nova ploča, ploča posle C++ firmware-a, ili kad MicroPython
ne radi kako treba. Ovo **briše sve** na ploči.

### 9.1 Preuzmi MicroPython

Pengy uređaji rade na **MicroPython 1.27.0** (izdanje 2025-12-09); koristi istu verziju.

| Ploča | Stranica | Fajl (v1.27.0) | `-Chip` |
| --- | --- | --- | --- |
| ESP32-S3 N16R8 (Rico, Kowalski, lab) | <https://micropython.org/download/ESP32_GENERIC_S3/> | `ESP32_GENERIC_S3-SPIRAM_OCT-20251209-v1.27.0.bin` (red „Support for Octal-SPIRAM") | `esp32s3` |
| klasični ESP32 devkit (bez PSRAM-a) | <https://micropython.org/download/ESP32_GENERIC/> | `ESP32_GENERIC-20251209-v1.27.0.bin` | `esp32` |
| ESP32-C3 (Lolin C3 Mini) | <https://micropython.org/download/ESP32_C3/> | `ESP32_C3-20251209-v1.27.0.bin` | `esp32c3` |

Na stranici izaberi **`.bin`** fajl (ne `.app-bin`, `.elf` ni `.uf2`).

Fajl za S3 već postoji lokalno:
`c3_mini\deploy\rico-2026-11-06\ESP32_GENERIC_S3-SPIRAM_OCT-20251209-v1.27.0.bin`.

Ako nisi siguran koji je čip na ploči:

```powershell
python -m esptool --port COM12 flash-id
```

U ispisu traži `Chip type: ESP32-S3` (ili `Chip is ...`), `Embedded PSRAM 8MB` i
`Detected flash size: 16MB`. (Ova komanda restartuje ploču.)

### 9.2 Bekap

Ako ploča nešto ima (npr. stari Pengy): [poglavlje 6](#6-bekap-uvek-prvo). Bez bekapa
config sa lozinkama nestaje zauvek.

### 9.3 Upis MicroPython-a

```powershell
.\tools\mp_flash_firmware.ps1 -Port COM12 -Chip esp32s3 -Firmware deploy\rico-2026-11-06\ESP32_GENERIC_S3-SPIRAM_OCT-20251209-v1.27.0.bin
```

Skripta:

1. proveri da fajl postoji i da ime odgovara čipu (upozori ako za S3 nije `SPIRAM_OCT`),
2. ispiše šta će uraditi i čeka da ukucaš **`YES`** (velikim slovima) i Enter; bilo šta
   drugo prekida bez ikakve izmene,
3. **briše ceo flash** (`erase-flash`, 10 do 60 s),
4. upisuje `.bin` na pravu adresu (`0x0` za S3/C3, `0x1000` za klasični ESP32).

Treba da vidiš:

```
Connecting....
Chip type:          ESP32-S3 (QFN56) (revision v0.2)
...
Flash memory erased successfully ...
...
Wrote 1736704 bytes (... compressed) at 0x00000000 in ... seconds ...
Hash of data verified.
...
MicroPython is on the board.
```

`Hash of data verified.` je potvrda da je upis tačan. (Stariji esptool 4 piše
`Chip is ...` umesto `Chip type: ...`; to je isto.)

Ako upis stane na pola, ploča **nije pokvarena**: deo koji prima upis je u ROM-u čipa i ne
briše se. Ponovi komandu. Ako `Connecting....` ne uspe:

1. drži BOOT,
2. kratko pritisni RESET (EN/RST),
3. pusti BOOT,
4. odmah ponovo pokreni skriptu.

Ako upis puca usred prenosa (loš kabl), dodaj `-Baud 115200`.

### 9.4 Provera da MicroPython radi

Pritisni RESET (ili izvuci i vrati kabl), pa:

```powershell
.\tools\mp_repl.ps1 -Port COM12
```

Pritisni **Enter** (ili Ctrl+B). Treba da vidiš nešto kao:

```
MicroPython v1.27.0 on 2025-12-09; Generic ESP32S3 module with Octal-SPIRAM with ESP32S3
Type "help()" for more information.
>>>
```

Probaj: ukucaj `1+1` i Enter; odgovor je `2`. Provera PSRAM-a na S3:

```python
import gc; gc.mem_free()
```

Broj treba da bude nekoliko miliona (npr. `8250000`). Ako je oko 200 000, upisana je
pogrešna varijanta (bez `SPIRAM_OCT`). Izlaz iz konzole: **Ctrl+]** (ili Ctrl+X).

### 9.5 Upis Pengy koda sa configom

```powershell
.\tools\mp_upload.ps1 -Port COM12 -Config deploy\lab\config.json
```

Na čistoj ploči config je obavezan; bez njega Pengy ne zna Wi-Fi i pokreće svoju
pristupnu tačku za podešavanje (vidi [problemi](#14-rešavanje-problema)).

### 9.6 Provera da Pengy radi

```powershell
.\tools\mp_repl.ps1 -Port COM12
```

Poglavlje 10 opisuje šta treba da vidiš.

---

## 10. Gledanje loga i REPL

```powershell
.\tools\mp_repl.ps1 -Port COM12
```

Otvara konzolu ploče. Pengy **nastavlja da radi**; vidiš sve što ispisuje. Ništa se ne
restartuje samim otvaranjem.

| Tasteri | Šta rade |
| --- | --- |
| **Ctrl+]** ili **Ctrl+X** | izlaz iz konzole; Pengy radi dalje |
| **Ctrl+C** | zaustavi Pengy i daj `>>>` prompt. **Pažnja:** watchdog će restartovati ploču za ~2 min |
| **Ctrl+D** | soft reset: ponovo pokrene `boot.py` i `main.py` |

Na srpskom rasporedu tastature `]` je na tasteru `Đ`. Ako Ctrl+] ne radi, koristi Ctrl+X
ili prebaci tastaturu na engleski (Win+Space).

Primeri onoga što Pengy ispisuje pri startu i radu (tačan tekst zavisi od verzije):

| Ispis | Značenje |
| --- | --- |
| `[WDT] enabled, timeout_ms = 120000` | watchdog je uključen; config je pročitan |
| `[WiFi] ...` | stanje Wi-Fi veze |
| `[MQTT] ...` | stanje veze sa brokerom |
| `[SC] sent`, `SC METEO OK` | podaci poslati na Sensor.Community |
| `FATAL ERROR: ...` | Pengy je pao; poruka kaže zašto |

Na brokeru treba da se pojave boot `diag`, pa `minute` poruke.

**Šta da radiš u `>>>` promptu** (posle Ctrl+C), primeri:

```python
import os; os.listdir()                 # fajlovi na ploči
print(open('config.json').read())       # sadržaj configa (pazi: lozinke na ekranu)
import machine; machine.reset()         # pravi restart
```

---

## 11. Jedan fajl i druge korisne mpremote komande

Sve komande počinju sa `python -m mpremote connect COM12 resume`. Reč **`resume`** je
bitna: bez nje mpremote prvo uradi soft reset, koji pokreće `boot.py` (OTA proveru).

```powershell
# kopiraj jedan fajl na ploču (isto ime, isti folder)
python -m mpremote connect COM12 resume cp sensors\sps30.py :sensors/sps30.py

# spisak fajlova; ceo spisak sa podfolderima
python -m mpremote connect COM12 resume ls
python -m mpremote connect COM12 resume tree

# prikaži fajl sa ploče
python -m mpremote connect COM12 resume cat ota_state.json

# slobodan prostor na ploči
python -m mpremote connect COM12 resume df

# obriši fajl sa ploče (pažljivo)
python -m mpremote connect COM12 resume rm :stari_fajl.py

# restart ploče (posle ručnih izmena obavezno)
python -m mpremote connect COM12 resume reset
```

Dvotačka `:` označava putanju **na ploči**; bez nje je putanja na računaru.

Posle ručnih komandi Pengy stoji (zaustavljen je), pa uradi `reset` ili pritisni RESET.
Ako to ne uradiš, watchdog će restartovati ploču za ~2 minuta.

VS Code zadaci „MP: Upload current file" i „MP: Upload current file + reset" iz
`.vscode/tasks.json` kopiraju samo otvoreni fajl u **koren** ploče; za fajl iz podfoldera
(npr. `sensors/sps30.py`) to je pogrešno mesto, pa za takve fajlove koristi komandu
iznad ili `mp_upload.ps1`.

---

## 12. Testovi bez ploče

Testovi logike rade na računaru, bez ploče:

```powershell
python -B -m unittest discover -s tests -v
```

Uspeh: na kraju piše `OK`. Pokreni ih pre svakog upisa na ploču.

---

## 13. Daljinsko ažuriranje (OTA), ukratko

Kod MicroPython Pengy-ja OTA menja pojedinačne `.py` fajlove: priprema se paket i manifest,
objavi se, pa se uređaju pošalje MQTT komanda. Postupak, provere i rollback su opisani u
[`TEHNICKA_DOKUMENTACIJA.md`](TEHNICKA_DOKUMENTACIJA.md) (deo o OTA) i u Codex-ovim
dokumentima `OTA_REVIEW.md` i `*_OTA_*.md`. Ovo uputstvo pokriva samo USB.

---

## 14. Rešavanje problema

| Simptom (šta vidiš) | Uzrok | Rešenje |
| --- | --- | --- |
| `running scripts is disabled on this system` | Windows zabranjuje `.ps1` | [poglavlje 3](#3-kako-se-otvara-terminal-i-pokreću-skripte) ili `.cmd` verzija |
| `No module named mpremote` / `No module named esptool` | alati nisu instalirani | `python -m pip install --upgrade esptool mpremote` |
| `python` otvara Microsoft Store | Python nije instaliran ili nije u PATH-u | instaliraj sa python.org, štikliraj „Add python.exe to PATH" |
| `failed to access COM12 (it may be in use by another program)` | drugi program drži port | zatvori Thonny, drugu konzolu (`mp_repl`), Arduino IDE, `idf.py monitor` |
| `mpremote could not talk to the board on COM12` | pogrešan port, port zauzet, ili na ploči nije MicroPython (npr. C++ firmware) | `.\tools\mp_ports.ps1`; ako je na ploči C++, videti poglavlje 9 |
| `could not enter raw repl` | Pengy u tom trenutku nije pustio prekid | pokreni ponovo; ako ne pomaže, pritisni RESET pa odmah pokreni skriptu |
| ploča se restartuje usred kopiranja | watchdog ili slabo napajanje | pokreni skriptu ponovo; drugi kabl/USB port |
| `OSError: 28` ili `No space left` | flash je pun | `mpremote ... resume df`; obriši stare `.ota`/`update_*` fajlove ili bekape sa ploče |
| `Config file is not valid JSON` | greška u configu | ispravi red iz poruke (zarezi, navodnici) |
| posle upisa MicroPython-a konzola ne prikazuje ništa | ploča čeka restart ili je pogrešan priključak | pritisni RESET, pa Enter u konzoli; na S3 probaj drugi USB-C priključak |
| ploča se restartuje u krug, `invalid header: 0xffffffff` | pogrešan `.bin` (drugi čip) ili pogrešna adresa | `mp_flash_firmware.ps1` sa pravim `-Chip` i pravim fajlom |
| `gc.mem_free()` mali (~200 000) na S3 | upisan MicroPython bez `SPIRAM_OCT` | ponovo upiši `SPIRAM_OCT` varijantu |
| Pengy pravi svoju Wi-Fi mrežu za podešavanje | config ne postoji ili je neispravan | `mp_upload.ps1 -Config ... -ConfigOnly` |
| `Failed to connect to ESP32-S3: No serial data received` (esptool) | čip nije ušao u download mod | BOOT + RESET postupak iz [9.3](#93-upis-micropython-a) |
| `This chip is ESP32 not ESP32-S3` | pogrešan `-Chip` | `-Chip esp32` za devkit, `-Chip esp32s3` za S3 |
| `Brownout detector was triggered` | slabo napajanje | drugi USB port/kabl, bez pasivnog huba |

---

## 15. Šta nikad ne raditi

- **Ne radi `mp_flash_firmware.ps1` bez bekapa.** Briše config sa lozinkama.
- **Ne koristi `tools/upload.ps1`** (ni VS Code zadatke „MP: Upload project" i
  „MP: Upload + Reset") ako ne želiš da config i OTA stanje sa ploče zameniš onima iz
  repozitorijuma. Videti [poglavlje 4](#razlika-u-odnosu-na-stariju-toolsuploadps1-codex).
- **Ne upisuj config jednog uređaja na drugi.** Proveri `device.uid` koji skripta ispiše.
- **Ne dodaj `config.json` ni bekape u Git.** Repozitorijum je javan.
- **Ne eksperimentiši na Rico/Kowalski.** Prvo lab ploča.

---

## 16. Podsetnik na jednoj strani

```powershell
cd D:\Daniel\mikrokontroleri\pengy\c3_mini

.\tools\mp_ports.ps1                                                    # koji je port?
.\tools\mp_backup.ps1 -Port COM12                                       # bekap SVEGA sa ploče
.\tools\mp_upload.ps1 -Port COM12                                       # nov kod, config ostaje
.\tools\mp_upload.ps1 -Port COM12 -Config deploy\lab\config.json -ConfigOnly   # samo config
.\tools\mp_upload.ps1 -Port COM12 -Config deploy\lab\config.json        # kod + config
.\tools\mp_repl.ps1   -Port COM12                                       # log / >>> (izlaz Ctrl+])

# nova ili obrisana ploča (BRIŠE SVE):
.\tools\mp_flash_firmware.ps1 -Port COM12 -Chip esp32s3 -Firmware <putanja do .bin>
.\tools\mp_upload.ps1 -Port COM12 -Config deploy\lab\config.json

python -B -m unittest discover -s tests -v                              # testovi bez ploče
```

Iz `cmd`-a ili ako PowerShell odbija skripte: `tools\mp_upload.cmd` umesto
`.\tools\mp_upload.ps1`, isti parametri.
