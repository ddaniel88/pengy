# Pengy C++: build i upis na ESP32, korak po korak

Ovo uputstvo objašnjava kako se C++ verzija Pengy firmware-a (folder `pengy_c`)
**pretvara u program za ploču (build)**, kako se taj program **upisuje na ESP32 (flash)**
i kako se posle **gleda šta ploča radi (monitor)**. Ne pretpostavlja nikakvo predznanje:
svaki stručni izraz je objašnjen u [rečniku](#1-rečnik-pojmova), a svaki korak ima
primer i opis onoga što treba da vidiš na ekranu.

Za MicroPython verziju (folder `c3_mini`) postupak je potpuno drugačiji i opisan je u
[`../../c3_mini/docs/UPUTSTVO_PRENOS_MICROPYTHON.md`](../../c3_mini/docs/UPUTSTVO_PRENOS_MICROPYTHON.md).

> **Važno pre svega:** C++ verzija radi na pravim pločama od 2026-12-14 (Rico, ESP32-S3,
> na stolu) i od 2026-12-15 na Kowalskom (terasa, prvi uređaj u produkciji); videti
> [README](../README.md#dnevnik-provera). Na ostale terenske uređaje ide po dogovoru. Upis C++ firmware-a
> **briše MicroPython i sve fajlove** sa ploče. Kad ploča već radi C++, nove verzije se šalju
> bez kabla: [UPUTSTVO_OTA.md](UPUTSTVO_OTA.md).

## Sadržaj

1. [Rečnik pojmova](#1-rečnik-pojmova)
2. [Kako sve to radi zajedno (slika)](#2-kako-sve-to-radi-zajedno)
3. [Šta ti treba](#3-šta-ti-treba)
4. [Kako se otvara terminal i pokreću skripte](#4-kako-se-otvara-terminal-i-pokreću-skripte)
5. [Skripte u `tools/`](#5-skripte-u-tools)
6. [Korak 1: build](#6-korak-1-build)
7. [Korak 2: konfiguracija uređaja (`config.json`)](#7-korak-2-konfiguracija-uređaja-configjson)
8. [Korak 3: pronađi COM port](#8-korak-3-pronađi-com-port)
9. [Korak 4: prvi upis na ploču](#9-korak-4-prvi-upis-na-ploču)
10. [Korak 5: monitor (gledanje loga)](#10-korak-5-monitor-gledanje-loga)
11. [Svakodnevni rad: promenio sam nešto, kako da upišem?](#11-svakodnevni-rad-promenio-sam-nešto-kako-da-upišem)
12. [Isto to ručno, bez skripte](#12-isto-to-ručno-bez-skripte)
13. [Testovi bez ploče (QEMU)](#13-testovi-bez-ploče-qemu)
14. [Daljinsko ažuriranje (OTA), ukratko](#14-daljinsko-ažuriranje-ota-ukratko)
15. [Rešavanje problema](#15-rešavanje-problema)
16. [Šta nikad ne raditi](#16-šta-nikad-ne-raditi)
17. [Podsetnik na jednoj strani](#17-podsetnik-na-jednoj-strani)

---

## 1. Rečnik pojmova

### Hardver

| Pojam | Objašnjenje |
| --- | --- |
| **Mikrokontroler** | Mali računar u jednom čipu: procesor, malo memorije i nožice (pinovi) za senzore. Nema Windows ni ekran; izvršava samo jedan program, onaj koji mu upišeš. |
| **ESP32** | Porodica mikrokontrolera firme Espressif, sa Wi-Fi-jem. Pengy koristi dva modela: **ESP32-S3** (noviji, glavna ploča) i **klasični ESP32** (stariji „devkit"). To su različiti čipovi i program napravljen za jedan **ne radi** na drugom. |
| **Ploča (board, devkit)** | Pločica na kojoj je ESP32 čip zajedno sa USB priključkom, dugmadima i regulatorom napona. To je ono što držiš u ruci. |
| **N16R8** | Oznaka S3 ploče: **N16** = 16 MB flash memorije, **R8** = 8 MB PSRAM memorije. |
| **Flash memorija** | Trajna memorija čipa (kao mali disk ili USB stik). Program i podešavanja u njoj ostaju i kad se ploča isključi. Na S3 N16R8 ima 16 MB, na devkit-u 4 MB. |
| **RAM / PSRAM** | Radna memorija; briše se kad nestane struje. PSRAM je dodatni, sporiji RAM na S3 ploči. |
| **USB-UART čip** | Mali čip na ploči koji „prevodi" USB sa računara u serijsku vezu koju ESP32 razume. Najčešći: **CH340/CH343** (firma WCH) i **CP2102** (Silicon Labs). |
| **Native USB** | ESP32-S3 ima i **ugrađeni** USB, bez posebnog čipa. Mnoge S3 ploče zato imaju **dva USB-C priključka**: jedan obeležen `COM`/`UART` (preko CH343) i jedan obeležen `USB` (ugrađeni). Sa ovim firmware-om radi i upis i log preko oba. |
| **Dugme BOOT** | Kada je pritisnuto u trenutku paljenja, ESP32 ne pokreće program nego čeka da mu se upiše novi (download mod). Obično nije potrebno jer alat to radi sam. |
| **Dugme RESET (EN, RST)** | Restartuje ploču, isto kao isključivanje i uključivanje. |
| **USB kabl za podatke** | Neki USB kablovi služe **samo za punjenje** i nemaju žice za podatke. Sa takvim kablom računar ne vidi ploču. Ako ploča svetli, a port se ne pojavljuje, prvo probaj drugi kabl. |

### Softver i fajlovi

| Pojam | Objašnjenje |
| --- | --- |
| **Firmware** | Program koji radi na mikrokontroleru. Ovde: Pengy C++ program. |
| **Izvorni kod (source)** | Tekstualni fajlovi koje čovek piše i čita (`main/*.cpp`, `*.h`). Čip ne razume ovaj tekst direktno. |
| **Kompajler** | Program koji prevodi izvorni kod u mašinski kod (brojeve koje procesor izvršava). Za ESP32 je to `xtensa-esp32s3-elf-g++` i slični. |
| **Build** | Ceo postupak pravljenja firmware-a: kompajliranje svih fajlova, spajanje u jedan program i pravljenje fajlova spremnih za upis. Rezultat je `.bin` fajl. Build **ne dira ploču**; sve se dešava na računaru. |
| **Toolchain** | Skup alata za build: kompajler, linker i pomoćni programi. Dolazi uz ESP-IDF. |
| **ESP-IDF** | Espressif IoT Development Framework: zvanični Espressif-ov paket za pisanje programa za ESP32 u C/C++. Sadrži biblioteke (Wi-Fi, MQTT, TLS, OTA...), toolchain i alate. Pengy koristi verziju **5.5.6**, instaliranu u `C:\esp\v5.5.6`. |
| **Aktivacija ESP-IDF-a** | ESP-IDF alati nisu „vidljivi" u svakom terminalu. Pre rada treba pokrenuti skriptu koja ih uključi (`C:\Espressif\tools\Microsoft.v5.5.6.PowerShell_profile.ps1`). Naše skripte to rade same. |
| **`idf.py`** | Glavna ESP-IDF komanda: `idf.py build` (build), `idf.py flash` (upis), `idf.py monitor` (log)... Naše skripte je pozivaju umesto tebe. |
| **CMake, Ninja** | Alati koje `idf.py` koristi ispod haube: CMake odluči šta treba kompajlirati, Ninja to izvrši. Videćeš ih u ispisu (`[123/456] Building CXX object ...`). |
| **Target** | Za koji čip se pravi firmware: `esp32s3` ili `esp32`. Pogrešan target = program koji ne radi na tvojoj ploči. |
| **`sdkconfig`** | Fajl sa stotinama podešavanja firmware-a (veličina flash-a, PSRAM, watchdog...). Pravi se automatski iz `sdkconfig.defaults*`. Ne menjaj ga ručno. |
| **Build folder** | Folder u koji idu rezultati build-a: `build-esp32s3` za S3, `build-esp32` za devkit. Može da se obriše; sledeći build ga pravi ponovo (samo traje duže). |
| **`.bin`** | Binarni fajl spreman za upis na čip. Glavni je `build-esp32s3\pengy_c.bin`. |
| **`.elf`, `.map`** | Isti program sa dodatnim informacijama za traženje grešaka. Ne upisuju se na ploču. |

### Raspored flash memorije

| Pojam | Objašnjenje |
| --- | --- |
| **Bootloader** | Mali program koji se prvi pokreće posle paljenja; odluči koji firmware da pokrene. Upisuje se na početak flash-a. |
| **Particija** | Deo flash memorije sa jednom namenom (kao particije na disku). |
| **Tabela particija** | Spisak particija: ime, mesto i veličina. Pengy koristi `partitions_16mb.csv` (S3) ili `partitions_4mb.csv` (devkit). |
| **`ota_0`, `ota_1`** | Dva mesta za firmware (A i B). Jedno radi, u drugo se upisuje nova verzija pri daljinskom ažuriranju. |
| **`otadata`** | Mala particija u kojoj piše **koje** od ta dva mesta treba pokrenuti. |
| **`storage`** | Particija sa fajl sistemom (SPIFFS) u kojoj je `config.json`. Daljinsko ažuriranje je ne dira. |
| **`nvs`** | Mala baza „ključ = vrednost" koju koriste Wi-Fi i sistem. |
| **`coredump`** | Mesto gde firmware zapiše šta se desilo pri padu, da se pročita posle restarta. |
| **Adresa (offset)** | Mesto u flash memoriji, pisano heksadecimalno: `0x20000` = 131 072. bajt. |

### Upis i veza sa pločom

| Pojam | Objašnjenje |
| --- | --- |
| **Flash / flešovanje / upis** | Prebacivanje `.bin` fajlova sa računara u flash memoriju ploče preko USB-a. |
| **Erase (brisanje)** | Brisanje **cele** flash memorije: nestaje sve, i program i podešavanja. Radi se pri prvom upisu. |
| **`esptool`** | Program koji stvarno razgovara sa čipom i upisuje bajtove. `idf.py flash` ga poziva. |
| **Serijski port / COM port** | Windows naziv za serijsku vezu sa uređajem, npr. `COM12`. Kad uključiš ploču, Windows joj dodeli broj. Isti broj se koristi za upis i za log. **Samo jedan program u isto vreme** može da koristi jedan COM port. |
| **Drajver** | Program koji Windows-u kaže kako da priča sa USB-UART čipom. Bez njega nema COM porta. Windows 10/11 ga obično instalira sam. |
| **Baud** | Brzina serijske veze (bita u sekundi). Upis ide na 460 800, log na 115 200. Ne moraš to da podešavaš. |
| **Monitor (serijski log)** | Prozor u kome se vide poruke koje firmware ispisuje (`I (1234) wifi: connected ...`). Glavni način da vidiš šta ploča radi. |
| **OTA** | Over-The-Air: daljinsko ažuriranje firmware-a preko interneta, bez USB kabla. |
| **Rollback** | Automatski povratak na prethodnu verziju ako nova ne radi. |

### Računar

| Pojam | Objašnjenje |
| --- | --- |
| **Terminal** | Prozor u koji se kucaju komande. |
| **PowerShell** | Windows terminal i jezik skripti. Fajlovi `.ps1` su PowerShell skripte. **Sve komande u ovom uputstvu su za PowerShell.** |
| **cmd** | Stariji Windows terminal (Command Prompt). Fajlovi `.cmd` rade u njemu i dvoklikom. |
| **Skripta** | Fajl sa nizom komandi, da ne moraš da ih kucaš jednu po jednu. |
| **ExecutionPolicy** | Windows zaštita koja ponekad zabranjuje pokretanje `.ps1` skripti. Rešenje je u [poglavlju 4](#4-kako-se-otvara-terminal-i-pokreću-skripte). |
| **Git Bash** | Drugi terminal (Linux stil) koji dolazi uz Git. **Ne koristi ga za ESP-IDF**: `idf.py` tamo samo ispiše `MSys/Mingw is no longer supported` i ništa ne uradi. |
| **QEMU** | Emulator: program koji glumi ESP32 na računaru, da se testovi pokrenu bez ploče. |

---

## 2. Kako sve to radi zajedno

```
  RAČUNAR                                                    PLOČA (ESP32)
  ┌──────────────────────────────┐                          ┌──────────────────────────┐
  │ main/*.cpp  (izvorni kod)    │                          │ flash memorija           │
  │        │                     │                          │  0x0 / 0x1000 bootloader │
  │        ▼  build (ESP-IDF)    │                          │  0x8000   tabela particija│
  │ build-esp32s3\               │    USB kabl, COM port    │  0xf000   otadata         │
  │   bootloader.bin             │ ───────────────────────► │  0x20000  ota_0 (Pengy)   │
  │   partition-table.bin        │   flash (esptool)        │  ...      ota_1 (OTA)     │
  │   pengy_c.bin                │                          │  ...      storage:        │
  │   storage.bin (config.json)  │                          │           config.json     │
  │                              │ ◄─────────────────────── │                          │
  │ monitor (log)                │   poruke firmware-a      │                          │
  └──────────────────────────────┘                          └──────────────────────────┘
```

Tri koraka, uvek istim redom:

1. **Build**: na računaru, od izvornog koda nastaju `.bin` fajlovi. Ploča ne treba da bude priključena.
2. **Flash**: `.bin` fajlovi idu preko USB-a u flash memoriju ploče.
3. **Monitor**: gledaš poruke koje ploča šalje nazad preko istog USB-a.

Skripta `tools\build.ps1` radi sva tri koraka; šta tačno radi biraš dodatnim rečima
(parametrima) kao `-Flash` ili `-Monitor`.

---

## 3. Šta ti treba

### 3.1 Hardver

- ESP32-S3 N16R8 ploča (ili klasični ESP32 devkit),
- USB kabl **za podatke** (USB-C za S3, često micro-USB za devkit),
- računar sa Windows-om.

### 3.2 ESP-IDF 5.5.6

Na ovom računaru je već instaliran. Provera (u PowerShell-u):

```powershell
Test-Path C:\Espressif\tools\Microsoft.v5.5.6.PowerShell_profile.ps1
```

Ako piše `True`, sve je u redu i možeš na [poglavlje 4](#4-kako-se-otvara-terminal-i-pokreću-skripte).
Za potpunu proveru:

```powershell
. C:\Espressif\tools\Microsoft.v5.5.6.PowerShell_profile.ps1
idf.py --version
```

Treba da ispiše nešto kao `ESP-IDF v5.5.6`. (Tačka i razmak na početku prve komande
su namerni: tako se skripta „učita" u trenutni terminal.)

**Na novom računaru** ESP-IDF se instalira Espressif-ovim instalerom
(**ESP-IDF Installation Manager**, kratko EIM). Uputstvo je na
<https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/get-started/index.html>
(deo „Installation" za Windows). Izaberi verziju **v5.5.6**, da build bude isti kao ovde.
Ako instaler stavi aktivacionu skriptu na drugo mesto, skripti `build.ps1` daj tu putanju:
`-IdfActivate "C:\...\Microsoft.v5.5.6.PowerShell_profile.ps1"`.

Alternativa je ekstenzija **ESP-IDF za VS Code**, koja instalira isto to iz VS Code-a.
Ovo uputstvo koristi komandnu liniju jer je ponovljiva i ista za sve.

### 3.3 Drajver za USB

Uključi ploču i proveri port ([poglavlje 8](#8-korak-3-pronađi-com-port)). Ako se port ne pojavi:

| Čip na ploči (piše na njemu sitnim slovima) | Drajver |
| --- | --- |
| CH340, CH343 | „CH343SER" / „CH341SER" sa sajta proizvođača WCH |
| CP2102, CP2104 | „CP210x VCP driver" sa sajta Silicon Labs |
| ESP32-S3 na priključku `USB` (ugrađeni USB) | Ne treba; Windows 10/11 ga prepoznaje sam |

---

## 4. Kako se otvara terminal i pokreću skripte

### 4.1 Otvaranje PowerShell-a u folderu projekta

**Varijanta A, VS Code** (preporuka): otvori folder `C:\Daniel\Projects\pengy`, pa
meni **Terminal → New Terminal**. Gore desno u terminalu proveri da piše **powershell**
(ne „bash"); ako ne, klikni strelicu pored `+` i izaberi PowerShell. Zatim:

```powershell
cd C:\Daniel\Projects\pengy\pengy_c
```

**Varijanta B, Windows:** Start → ukucaj `PowerShell` → Enter, pa ista `cd` komanda.

Sve komande dalje u uputstvu kucaju se **u folderu `pengy_c`**. Ako na početku reda
u terminalu ne piše `PS C:\Daniel\Projects\pengy\pengy_c>`, ponovi `cd`.

### 4.2 Ako PowerShell odbije da pokrene skriptu

Poruka izgleda ovako:

```
.\tools\build.ps1 : File ...\build.ps1 cannot be loaded because running scripts is disabled on this system.
```

Rešenja (dovoljno je jedno):

1. Jednom, za tvog Windows korisnika (preporuka):
   ```powershell
   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
   ```
   Odgovori `Y`. Ovo važi trajno i samo za tvog korisnika.
2. Koristi `.cmd` verziju iste skripte (npr. `tools\build.cmd` umesto `tools\build.ps1`).
   `.cmd` sama pokrene PowerShell sa dozvolom samo za tu skriptu. Parametri su isti.
3. Jednokratno: `powershell -ExecutionPolicy Bypass -File .\tools\build.ps1 -Target esp32s3`.

### 4.3 Kako se čita komanda

```powershell
.\tools\build.ps1 -Target esp32s3 -Port COM12 -Flash -Monitor
```

- `.\tools\build.ps1`: pokreni skriptu `build.ps1` iz foldera `tools` (`.\` znači „odavde").
- `-Target esp32s3`: parametar sa vrednošću (za koji čip).
- `-Port COM12`: parametar sa vrednošću (koji port). **Zameni COM12 svojim portom.**
- `-Flash`, `-Monitor`: prekidači (uključuju korak). Redosled parametara nije bitan.

---

## 5. Skripte u `tools/`

| Skripta | Šta radi | Dira ploču? |
| --- | --- | --- |
| `build.ps1` / `build.cmd` | build, upis, monitor (sve u jednom) | samo sa `-Flash`, `-AppOnly`, `-Erase`, `-Monitor` |
| `ports.ps1` / `ports.cmd` | spisak COM portova; označi one koji liče na ESP32 | ne |
| `run_tests_qemu.ps1` / `run_tests_qemu.cmd` | testovi logike u emulatoru | ne |
| `make_release.py` | pravi OTA paket (manifest) od build-a | ne |
| `ota_send.py` | proveri javno OTA izdanje; sa `--send` pošalje OTA komandu preko MQTT-a ([UPUTSTVO_OTA.md](UPUTSTVO_OTA.md)) | ne preko USB-a; sa `--send` uređaj preko interneta preuzima novu verziju |

Parametri skripte `build.ps1`:

| Parametar | Značenje | Podrazumevano |
| --- | --- | --- |
| `-Target esp32s3` ili `-Target esp32` | za koji čip | `esp32s3` |
| `-Port COMx` | port ploče; obavezan za sve što dira ploču | — |
| `-Flash` | upiši **sve**: bootloader, tabelu particija, otadata, program i config (ako postoji `config/device/config.json`) | isključeno |
| `-Erase` | pre upisa obriši **ceo** flash; samo zajedno sa `-Flash`; pita za potvrdu (`YES`) | isključeno |
| `-AppOnly` | upiši **samo program**; config i ostalo ostaju | isključeno |
| `-Monitor` | posle svega otvori log | isključeno |
| `-Baud 115200` | sporiji upis, za dugačke ili loše kablove | 460 800 |
| `-Reconfigure` | ponovo podesi build (retko; skripta to sama radi kad treba) | isključeno |
| `-Force` | ne pitaj za potvrdu kod `-Erase` (za iskusne) | isključeno |
| `-IdfActivate <putanja>` | gde je aktivaciona skripta ESP-IDF-a | `C:\Espressif\tools\Microsoft.v5.5.6.PowerShell_profile.ps1` |

Skripta uvek **prvo radi build**. Ako je kod već izbildovan i ništa se nije promenilo,
build traje par sekundi.

---

## 6. Korak 1: build

Ploča **ne mora** da bude priključena.

```powershell
.\tools\build.ps1 -Target esp32s3      # za S3 N16R8
.\tools\build.ps1 -Target esp32        # za klasični ESP32 devkit
```

### Šta se dešava

1. Skripta uključi ESP-IDF (aktivacija).
2. Ako je potrebno, CMake podesi projekat (prvi put: `-- Configuring done`, `-- Generating done`).
3. Ninja kompajlira fajlove; vidiš redove kao
   `[57/1123] Building CXX object esp-idf/main/CMakeFiles/__idf_main.dir/sampler.cpp.obj`.
   **Prvi build traje nekoliko minuta** (kompajlira se i ceo ESP-IDF, preko 1000 fajlova).
   Sledeći put se kompajlira samo ono što je promenjeno.
4. Na kraju:

   ```
   pengy_c.bin binary size 0x106750 bytes. Smallest app partition is 0x400000 bytes. 0x2f98b0 bytes (74%) free.
   ...
   Project build complete. To flash, run:
    idf.py flash
   ```

   `Project build complete` znači **uspeh**. Ispis „To flash, run: idf.py flash" je
   samo Espressif-ov savet; ne moraš ga slušati, za upis koristi skriptu (korak 4).

### Šta je nastalo

U folderu `build-esp32s3` (ili `build-esp32`):

| Fajl | Šta je | Ide na adresu (S3 / devkit) |
| --- | --- | --- |
| `bootloader\bootloader.bin` | bootloader | `0x0` / `0x1000` |
| `partition_table\partition-table.bin` | tabela particija | `0x8000` |
| `ota_data_initial.bin` | prazan `otadata` (znači „pokreni ota_0") | `0xf000` |
| `pengy_c.bin` | Pengy program | `0x20000` (ota_0) |
| `storage.bin` | `config.json` upakovan u SPIFFS (**samo ako postoji** `config/device/config.json`) | `0x830000` / `0x3D0000` |
| `pengy_c.elf`, `pengy_c.map` | za traženje grešaka | ne upisuje se |

Klasični ESP32 drži bootloader na `0x1000`, a S3 na `0x0`; to je razlika između
čipova i skripta to rešava sama.

### Ako build ne uspe

Pogledaj **prvu** poruku sa `error:` (ne poslednju; posle prve greške dolaze posledice).
Česti uzroci su u [poglavlju 15](#15-rešavanje-problema). Ako ništa ne pomaže, obriši build
folder (`Remove-Item -Recurse -Force build-esp32s3`) i probaj ponovo.

---

## 7. Korak 2: konfiguracija uređaja (`config.json`)

Firmware bez konfiguracije ne zna ime Wi-Fi mreže, adresu MQTT brokera ni ko je uređaj.
Konfiguracija je fajl:

```
pengy_c\config\device\config.json
```

- Taj fajl **nije u Git-u** (`.gitignore` ignoriše sve `config.json`), jer sadrži lozinke.
  Repozitorijum je javan: **nikad ga ne dodaj u commit**.
- Ako fajl postoji, build napravi `storage.bin` i `-Flash` ga upiše u particiju `storage`.
- Ako ne postoji, upisuje se firmware bez konfiguracije: ploča se upali, LED brzo trepće
  crveno, u logu piše `CONFIG ERROR`, i ništa se ne šalje.
- Daljinsko ažuriranje (OTA) **ne menja** config; menja se samo preko USB-a.

### Kako napraviti config

**Varijanta A, prelazak sa MicroPython-a (preporuka):** format je isti kao kod MicroPython
verzije. Prvo napravi bekap ploče skriptom iz `c3_mini` (videti
[MicroPython uputstvo](../../c3_mini/docs/UPUTSTVO_PRENOS_MICROPYTHON.md#6-bekap-uvek-prvo)):

```powershell
..\c3_mini\tools\mp_backup.ps1 -Port COM12
```

Bekap ode u `..\c3_mini\deploy\backup_COM12_<datum>_<vreme>\`. Iz njega kopiraj config:

```powershell
New-Item -ItemType Directory -Force config\device
Copy-Item ..\c3_mini\deploy\backup_COM12_2026-12-09_101500\config.json config\device\config.json
```

(Ime foldera zameni onim koje je skripta ispisala.)

**Varijanta B, nov uređaj:** kopiraj primer i popuni ga:

```powershell
New-Item -ItemType Directory -Force config\device
Copy-Item config\config.example.json config\device\config.json
notepad config\device\config.json
```

### Šta obavezno proveriti u configu

| Ključ | Šta upisati |
| --- | --- |
| `wifi.ssid`, `wifi.password` | Wi-Fi mreža na koju se ploča kači (ESP32 radi samo na 2,4 GHz) |
| `device.board` | `esp32s3_n16r8` za S3, `esp32d` za klasični devkit |
| `device.uid` | jedinstveno ime uređaja; od njega zavise MQTT topic-i |
| `device.sensors` | npr. `["sps30", "bme280"]` |
| `mqtt_primary.*` | broker, port 8883, korisnik i lozinka |
| `ota.manifest_url` | adresa OTA manifesta; bez nje daljinsko ažuriranje se odbija |
| `security.ota_token` | dugačak nasumičan tekst; traži se u OTA i reboot komandama |

Sve ostale ključeve objašnjava [README](../README.md#konfiguracija).

### Provera da je JSON ispravan

Jedan zarez viška i firmware ne može da pročita config. Proveri pre upisa:

```powershell
Get-Content config\device\config.json -Raw | ConvertFrom-Json | Out-Null; "JSON OK"
```

Ako piše `JSON OK`, fajl je ispravan. Ako je crvena greška, u njoj piše broj reda
(`line 12`) gde je problem; najčešće zarez viška ili zarez koji fali.

---

## 8. Korak 3: pronađi COM port

1. Priključi ploču USB kablom.
2. Pokreni:

   ```powershell
   .\tools\ports.ps1
   ```

   Primer ispisa:

   ```
   Port  Name                                       Hint
   ----  ----                                       ----
   COM4  Standard Serial over Bluetooth link (COM4) Bluetooth, not a board
   COM12 USB-Enhanced-SERIAL CH343 (COM12)          ESP32 board? WCH CH340 / CH343 USB-UART
   ```

   Red sa `ESP32 board?` je tvoja ploča. Bluetooth portovi nisu ploča.
3. Ako nisi siguran: isključi ploču, pokreni skriptu, uključi ploču, pokreni ponovo.
   Port koji se pojavio je ploča.

Ručno: desni klik na Start → **Device Manager** → **Ports (COM & LPT)**.

Napomene:

- Broj porta zavisi od USB priključka na računaru; ista ploča u drugom priključku može dobiti drugi broj.
- Na S3 ploči sa dva USB-C priključka, svaki ima svoj COM port. Za ovaj firmware oba rade
  i za upis i za log. Ako jedan ne radi, probaj drugi.
- Lab S3 ploča je do sada bila na **COM12**.

---

## 9. Korak 4: prvi upis na ploču

Prvi upis radi se **jednom** po ploči: kad se prelazi sa MicroPython-a na C++, ili na
potpuno novoj ploči. Briše sve.

### 9.1 Pre upisa

1. **Bekap** postojećeg MicroPython stanja (bar `config.json`), videti
   [poglavlje 7](#kako-napraviti-config). Posle brisanja ga više nema.
2. `config\device\config.json` postoji i prošao je JSON proveru.
3. Znaš port (poglavlje 8) i target (`esp32s3` ili `esp32`).
4. Zatvori sve što koristi taj port: drugi terminal sa monitorom, Thonny, Arduino IDE,
   mpremote. Inače upis javlja „port is busy / Access is denied".

### 9.2 Upis

```powershell
.\tools\build.ps1 -Target esp32s3 -Port COM12 -Erase -Flash -Monitor
```

Šta skripta radi, redom:

1. **build** (ako treba),
2. **`-Erase`**: ispiše upozorenje i čeka da ukucaš `YES` (velikim slovima) i Enter.
   Bilo šta drugo prekida bez ikakve izmene na ploči. Zatim briše ceo flash (10 do 60 s),
3. **`-Flash`**: upisuje bootloader, tabelu particija, otadata, `pengy_c.bin` i `storage.bin`,
4. **`-Monitor`**: otvara log (poglavlje 10).

### 9.3 Šta treba da vidiš tokom upisa

```
Connecting....
Detecting chip type... ESP32-S3
Chip is ESP32-S3 (QFN56) (revision v0.2)
Features: WiFi, BLE, Embedded PSRAM 8MB ...
...
Writing at 0x00020000... (3 %)
...
Wrote 1075024 bytes (... compressed) at 0x00020000 in ... seconds ...
Hash of data verified.
...
Hard resetting via RTS pin...
```

- `Connecting....`: alat budi čip u download mod. Tačkice mogu da traju par sekundi.
- `Chip is ESP32-S3`: proveri da se poklapa sa `-Target`.
- `Hash of data verified.`: upisano je tačno ono što je poslato. Ovo je potvrda uspeha.
- `Hard resetting`: ploča se restartuje i pokreće novi firmware.

Ako upis stane na pola (izvučen kabl, nestanak struje): **ništa nije pokvareno**.
Deo koji prima upis (ROM bootloader) je u čipu i ne može da se obriše. Samo ponovi komandu.

### 9.4 Ako `Connecting....` ne uspe

Ručno uvedi ploču u download mod:

1. pritisni i **drži** BOOT,
2. kratko pritisni i pusti RESET (EN/RST),
3. pusti BOOT,
4. odmah ponovo pokreni istu komandu.

Posle upisa u ovom režimu, ploča ponekad ne krene sama: pritisni RESET.

---

## 10. Korak 5: monitor (gledanje loga)

Samo log, bez build-a i upisa (build se svejedno proveri, traje par sekundi):

```powershell
.\tools\build.ps1 -Target esp32s3 -Port COM12 -Monitor
```

- Pri otvaranju monitora ploča se **restartuje**; to je normalno i vidiš log od samog početka.
- **Izlaz iz monitora: `Ctrl+]`** (Ctrl i taster za zatvorenu uglastu zagradu; na srpskom
  rasporedu tastature to je taster `Đ`). Ako ne radi, prebaci tastaturu na engleski
  (Win+Space) ili zatvori terminal.
- `Ctrl+T`, pa `Ctrl+R`: restart ploče bez izlaska iz monitora. `Ctrl+T`, pa `Ctrl+H`: pomoć.

### Kako se čita red loga

```
I (1532) wifi: connected, ip 192.168.1.57
│  │      │     └─ poruka
│  │      └─ deo programa (tag): wifi, mqtt, main, diag, sampler, ota, sc, config...
│  └─ milisekunde od paljenja
└─ nivo: I = informacija (zeleno), W = upozorenje (žuto), E = greška (crveno)
```

### Šta treba da vidiš posle prvog upisa

| Red u logu | Značenje |
| --- | --- |
| `diag: reset reason: power_on, core dump: no` | zašto je ploča krenula; posle upisa obično `power_on` (može i `unknown` preko ugrađenog USB-a). `brownout`, `panic`, `task_wdt` su loši znaci |
| `config: uid=pengy-... board=esp32s3_n16r8 sensors=2 broker=...:8883 tls=1 sc=1` | config je pročitan |
| `wifi: connected, ip 192.168.x.y` | Wi-Fi radi |
| `mqtt: started: mqtts://... client_id=...`, pa `mqtt: connected` | veza sa brokerom |
| posle oko 1 do 2 min: `main: minute ts=... samples=... pm2_5=...` | prvo minutno merenje poslato |

Na brokeru (HiveMQ) treba da se pojave `<base_topic>/<uid>/status` = `online`, boot `diag`, pa `minute`.

Loši znakovi:

| Red u logu | Značenje |
| --- | --- |
| `main: CONFIG ERROR: ...` | config ne postoji ili je neispravan; LED brzo trepće crveno |
| `config: SPIFFS mount failed` | particija `storage` je prazna ili oštećena; uradi `-Flash` sa configom |
| `wifi: disconnected, reason 201` (ponavlja se) | ne nalazi mrežu: pogrešan SSID ili 5 GHz mreža |
| `wifi: disconnected, reason 15` (ili 2, 204) | najčešće pogrešna Wi-Fi lozinka |
| `mqtt: error type=... tls=0x...` | broker odbija: host, port, korisnik/lozinka ili sertifikat |
| `Brownout detector was triggered` | pad napona; slab USB port ili kabl, probaj drugi |

---

## 11. Svakodnevni rad: promenio sam nešto, kako da upišem?

Ploča već ima C++ firmware (prvi upis je urađen).

| Šta sam promenio | Komanda | Napomena |
| --- | --- | --- |
| kod u `main/` | `.\tools\build.ps1 -Target esp32s3 -Port COM12 -AppOnly -Monitor` | najbrže; config ostaje |
| `config\device\config.json` | `.\tools\build.ps1 -Target esp32s3 -Port COM12 -Flash -Monitor` | `-Flash` upisuje i config |
| `sdkconfig.defaults*` | obriši build folder, pa `-Flash` | stara podešavanja ostaju u build folderu dok se ne obriše |
| `partitions_*.csv` | obriši build folder, pa `-Erase -Flash` | promena rasporeda traži čist flash |
| verzija u `CMakeLists.txt` (`PROJECT_VER`) | `-AppOnly` | |
| ništa, hoću samo log | `-Monitor` | |

**Zašto `-AppOnly` prvo briše `otadata`:** `app-flash` uvek upisuje program u `ota_0`.
Ako je ploča ranije dobila daljinsko ažuriranje, možda radi iz `ota_1`; tada bi se nov
program upisao, a bootloader bi i dalje pokretao stari iz `ota_1`. Skripta zato prvo
obriše `otadata` (`idf.py erase-otadata`), pa ploča sigurno pokrene ono što je upisano.

**Zašto `-Flash` bez configa ne briše stari config:** kada `config\device\config.json`
ne postoji, `storage.bin` se ne pravi i particija `storage` se ne dira; na ploči ostaje
stari config. Skripta tada upozori. Config se briše samo sa `-Erase`.

**Promena se ne vidi:** proveri u logu verziju (boot `diag` šalje `fw`) i da li je
`-Target` pravi. Videti [poglavlje 15](#15-rešavanje-problema).

---

## 12. Isto to ručno, bez skripte

Za razumevanje ili kad skripta ne radi. Sve u PowerShell-u, u folderu `pengy_c`:

```powershell
# 1) uključi ESP-IDF u ovom terminalu (jednom po terminalu)
. C:\Espressif\tools\Microsoft.v5.5.6.PowerShell_profile.ps1

# 2) build za S3 (za devkit zameni esp32s3 sa esp32 na sva tri mesta)
idf.py -B build-esp32s3 -DIDF_TARGET=esp32s3 -DSDKCONFIG=build-esp32s3/sdkconfig build

# 3) prvi upis: brisanje, pa sve
idf.py -B build-esp32s3 -p COM12 erase-flash
idf.py -B build-esp32s3 -p COM12 flash

# 4) kasnije samo program (prvo otadata, videti poglavlje 11)
idf.py -B build-esp32s3 -p COM12 erase-otadata
idf.py -B build-esp32s3 -p COM12 app-flash

# 5) log (izlaz Ctrl+])
idf.py -B build-esp32s3 -p COM12 monitor
```

Šta znače delovi: `-B build-esp32s3` = koji build folder, `-DIDF_TARGET=esp32s3` = za
koji čip, `-DSDKCONFIG=...` = gde je `sdkconfig` za taj čip (da S3 i devkit ne mešaju
podešavanja), `-p COM12` = port.

Kada se `config\device\config.json` doda ili obriše, ručno treba
`idf.py -B build-esp32s3 reconfigure` (skripta to radi sama).

Upis direktno esptool-om (isto što radi `idf.py flash`, iz build foldera):

```powershell
cd build-esp32s3
python -m esptool --chip esp32s3 -p COM12 -b 460800 --before default_reset --after hard_reset write_flash "@flash_args"
```

Fajl `flash_args` sadrži spisak „adresa → fajl" iz [poglavlja 6](#šta-je-nastalo).

---

## 13. Testovi bez ploče (QEMU)

Proverava logiku (PM pravilo, proseci, verzije, config, JSON poruke) u emulatoru:

```powershell
.\tools\run_tests_qemu.ps1
```

Uspeh: poslednji red je `ALL TESTS PASS`. QEMU se instalira jednom:
`python $env:IDF_PATH\tools\idf_tools.py install qemu-xtensa` (posle aktivacije ESP-IDF-a).
Na ovom računaru je već instaliran.

---

## 14. Daljinsko ažuriranje (OTA), ukratko

Kad ploča već radi C++ firmware i povezana je na broker, nova verzija može da se pošalje
bez kabla: poveća se `PROJECT_VER` u `CMakeLists.txt`, uradi build, `tools\make_release.py`
napravi manifest, objavi se na GitHub, a `tools\ota_send.py --send` pošalje MQTT komandu i
prati odgovore. Ako nova verzija padne ili ne javi da radi, ploča se sama vrati na staru
(rollback) i to prijavi (`rolled_back`). Ceo postupak, korak po korak:
**[UPUTSTVO_OTA.md](UPUTSTVO_OTA.md)**.

Test povratka je urađen na Ricu 2026-12-14; ponoviti ga pre važnih promena
([UPUTSTVO_OTA.md, odeljak 8](UPUTSTVO_OTA.md#8-test-povratka-rollback)).

---

## 15. Rešavanje problema

| Simptom (šta vidiš) | Uzrok | Rešenje |
| --- | --- | --- |
| `running scripts is disabled on this system` | Windows zabranjuje `.ps1` | [poglavlje 4.2](#42-ako-powershell-odbije-da-pokrene-skriptu) |
| `ESP-IDF activation script not found` | ESP-IDF nije instaliran ili je na drugom mestu | [poglavlje 3.2](#32-esp-idf-556); `-IdfActivate <putanja>` |
| `idf.py : The term 'idf.py' is not recognized` | ručne komande bez aktivacije | prvo `. C:\Espressif\tools\Microsoft.v5.5.6.PowerShell_profile.ps1` |
| `MSys/Mingw is no longer supported` i ništa se ne desi | pokrenuto iz Git Bash-a | otvori PowerShell |
| `Specify -Port COMx` | dirao bi ploču, a port nije naveden | dodaj `-Port COM12` |
| `could not open port 'COM12': FileNotFoundError` | pogrešan broj porta ili ploča nije priključena | `.\tools\ports.ps1` |
| `could not open port 'COM12': PermissionError(13, 'Access is denied.')` | drugi program drži port | zatvori monitor u drugom terminalu, Thonny, Arduino IDE, mpremote |
| `Failed to connect to ESP32-S3: No serial data received` | čip nije ušao u download mod | [BOOT + RESET postupak](#94-ako-connecting-ne-uspe); drugi kabl; drugi USB-C priključak |
| `This chip is ESP32 not ESP32-S3. Wrong --chip argument?` | pogrešan `-Target` | `-Target esp32` za devkit, `-Target esp32s3` za S3 |
| upis puca na pola: `Packet content transfer stopped`, `serial exception` | loš kabl, USB hub, slab port | drugi kabl, direktno u računar, `-Baud 115200` |
| u monitoru ništa | pogrešan port (na S3 sa dva priključka) ili ploča stoji | pritisni RESET; probaj drugi priključak |
| u monitoru „čudni znakovi" na početku | normalno: ROM ispis pre programa | ignoriši ako posle krene čitljiv tekst |
| ploča se restartuje u krug, `invalid header` ili `flash read err` | firmware za pogrešan čip ili prekinut upis | `-Erase -Flash` sa pravim `-Target` |
| LED brzo trepće crveno, `CONFIG ERROR` | nema configa ili je neispravan | poglavlje 7, pa `-Flash` |
| `Brownout detector was triggered` | slabo napajanje | drugi USB port ili kabl; ne preko pasivnog huba |
| posle `-AppOnly` radi stara verzija | `-Target` ne odgovara ploči, ili ručni `app-flash` bez `erase-otadata` | proveri target; koristi skriptu |
| build: `error: ...` posle izmene `sdkconfig.defaults` | staro stanje u build folderu | obriši `build-esp32s3` i ponovi |
| build traje jako dugo | prvi build ili obrisan build folder | normalno (nekoliko minuta) |

---

## 16. Šta nikad ne raditi

- **Ne upisuj C++ firmware na terenske uređaje** dok nije duže proveren na test ploči
  (sada Rico). USB je tada jedini način popravke, a uređaji su daleko.
- **Ne radi `-Erase` bez bekapa.** Briše config sa lozinkama i MicroPython.
- **Ne dodaj `config\device\config.json` u Git.** Repozitorijum je javan.
- **Ne koristi Git Bash** za ESP-IDF komande.
- **Ne izvlači kabl usred upisa** ako ne moraš. Nije opasno za čip, ali moraš ponoviti upis.

---

## 17. Podsetnik na jednoj strani

```powershell
cd C:\Daniel\Projects\pengy\pengy_c

.\tools\ports.ps1                                                     # koji je port?
.\tools\build.ps1 -Target esp32s3                                     # samo build
.\tools\build.ps1 -Target esp32s3 -Port COM12 -Erase -Flash -Monitor  # PRVI upis (briše sve)
.\tools\build.ps1 -Target esp32s3 -Port COM12 -AppOnly -Monitor       # novi kod, config ostaje
.\tools\build.ps1 -Target esp32s3 -Port COM12 -Flash -Monitor         # novi config (i kod)
.\tools\build.ps1 -Target esp32s3 -Port COM12 -Monitor                # samo log (izlaz Ctrl+])
.\tools\run_tests_qemu.ps1                                            # testovi bez ploče
```

Za klasični ESP32 devkit svuda `-Target esp32`. Iz `cmd`-a ili ako PowerShell
odbija skripte: isto, samo `tools\build.cmd` umesto `.\tools\build.ps1`.
