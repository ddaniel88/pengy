# OTA i servisne MQTT komande – Pengy

Ovaj dokument opisuje sve komande koje Pengy uređaj prima preko MQTT-a (OTA, restart,
ping, SPS30 dijagnostika): kako se šalju, šta svaka radi, koja polja traži, šta uređaj
odgovara i kako se prepoznaje uspeh ili greška. Pokriva obe verzije firmvera:

- **MicroPython** (`c3_mini`, razvojna verzija `.01`): radi na ostalim uređajima na terenu.
  Rico i Kowalski su prešli na C++.
- **C++ / ESP-IDF** (`pengy_c`): od 2026-12-14 radi na Ricu (test ploča), od 2026-12-15 na
  Kowalskom (terasa; OTA `_05` → `_08` potvrđen); OTA, povratak i sve komande provereni. Postupak OTA-a korak po korak: [UPUTSTVO_OTA.md](UPUTSTVO_OTA.md).

Sve je izvučeno iz koda (stanje 2026-12-09). Izvori su navedeni na kraju dokumenta.

> **Dopuna 2026-12-14.**
> - C++ `2026-12-14_02` ima komandu `sps30_diag` (daljinska SPS30 dijagnostika i čišćenje),
>   sa istom porukom i istim izveštajem kao MicroPython. Odeljak 6 sada važi za obe verzije;
>   razlike su u [6.8](#68-razlike-c-i-micropython).
> - MicroPython `develop` je 2026-12-14 spojen sa `codex/ota-stability` i sada je
>   `2026-11-13_04` (verzija na Kowalskom). OTA opis MicroPython-a u odeljcima 2–5 i 9 je
>   pisan za `.01`. Verzija `.04` dodaje: `request_id` i odgovore na
>   `<base>/<uid>/ota_status`, odbijanje retained/zauzete/tuđe OTA komande, opcioni
>   `device` + `manifest_url` + `manifest_sha256` (pin za jedan uređaj) i OTA stanje u `diag`.
>   Detalji: [`c3_mini/docs/OTA_STABILITY_2026-11-13.md`](../../c3_mini/docs/OTA_STABILITY_2026-11-13.md).

---

## 0. Pregled

| Komanda (`op`) | Čemu služi | MicroPython | C++ | Token |
|---|---|---|---|---|
| `ota` | Preuzima i instalira novi firmver sa adrese manifesta iz `config.json` | ✅ | ✅ | MP: samo ako je `ota_token` podešen · C++: uvek |
| `reboot` | Restartuje uređaj | ✅ | ✅ | MP: **ne** · C++: da |
| `ping` | Provera da li uređaj prima komande | ✅ (samo log, **nema odgovora**) | ✅ (odgovara `diag` porukom `kind:"ping"`) | ne |
| `sps30_diag` | Dijagnostika i servisne akcije SPS30 senzora (observe / restart / reset / clean / cancel) | ✅ | ✅ od `2026-12-14_02` | da |

Odgovori na komande stižu na:

| Verzija | Gde stiže odgovor |
|---|---|
| MicroPython | Nema posebnog topica za odgovore. Rezultat se vidi indirektno: restart, nova `fw` vrednost u `diag`/boot porukama, LED. Izuzetak je `sps30_diag`: izveštaj stiže na `<base>/<uid>/diag`. |
| C++ | `ota` → `<base>/<uid>/ota_status` (niz statusa) · `ping` → `<base>/<uid>/diag` (`kind:"ping"`) · `sps30_diag` → `<base>/<uid>/diag` (`kind:"sps30_diag"`) · `reboot` → nema poruke, vidi se novi boot `diag` i `status` = `offline`/`online`. |

---

## 1. Kanal za komande

### 1.1 Topic

```
<base_topic>/<uid>/cmd/#
```

- `base_topic` je iz `mqtt_primary.base_topic` (u trenutnom `c3_mini/config.json`:
  `pengy/rs/dimitrovgrad`), `uid` je `device.uid` (npr. `pengy-wifi-kowalski-a9a4`).
- Uređaj je pretplaćen na `cmd/#`, pa radi i `.../cmd` i bilo koji podtopic
  (`.../cmd/ota`, `.../cmd/reboot`...). **Šta komanda radi određuje isključivo polje `op`
  u JSON-u, ne podtopic.** Alat `rico_mqtt.py` šalje na `.../cmd`, README za C++
  predlaže `.../cmd/ota`; oba rade.

### 1.2 Format poruke

JSON objekat, UTF-8:

```json
{"op": "<komanda>", "token": "<security.ota_token>", "request_id": "<opciono>", ...}
```

| Pravilo | MicroPython | C++ |
|---|---|---|
| `op` | pretvara se u mala slova (`"OTA"` = `"ota"`) | **tačno** malim slovima; `"OTA"` je nepoznata komanda |
| Višak polja | ignoriše se | ignoriše se |
| Maks. veličina | nema eksplicitne granice (ograničava je RAM) | **511 bajtova**; veće se odbacuje (`command too large`) |
| Poruka u delovima (fragmentisana) | n/a | odbacuje se |
| Red čekanja | jedna poruka po prolazu glavne petlje | najviše **4** komande u redu; višak se odbacuje (`command queue full`) |

### 1.3 Retain i QoS – **obavezno bez retain-a**

- Komande se uvek šalju **bez retain** zastavice.
  - **C++** odbacuje svaku retained komandu (`ignoring retained command`).
  - **MicroPython** proverava retain **samo za `sps30_diag`**. Retained `ota` ili `reboot`
    bi se izvršili pri **svakom** ponovnom povezivanju. Retained `reboot` = beskonačna
    petlja restarta (više u odeljku 9).
  - Ako je retained komanda greškom poslata, obriši je praznom retained porukom na isti
    topic (npr. `mosquitto_pub -r -n -t <topic>`).
- QoS: MicroPython se pretplaćuje sa QoS 0, C++ sa QoS 1. Pošiljalac može da koristi
  QoS 1 (broker ga spušta na QoS pretplate).
- **Oba firmvera koriste clean session.** Ako uređaj nije povezan u trenutku slanja,
  komanda je **izgubljena** (broker je ne čuva). Pre slanja proveri da je uređaj online:
  sveža `minute`/`diag` poruka, a za C++ `status` = `online`.

### 1.4 Koji broker prima komande

**MicroPython:** komande stižu samo preko **jednog** brokera, prve sekcije
(`mqtt_primary`, pa `mqtt_secondary`) koja ima:
- `enabled: true`
- `allow_ota_commands: true`
- i `tls: true`, ako je `security.require_secure_ota: true`

U trenutnoj konfiguraciji to je `mqtt_primary` (HiveMQ, TLS, port 8883). Komanda
poslata na `mqtt_secondary` (bez TLS-a, 1883) **neće stići**, iako i ona ima
`allow_ota_commands: true`: koristi se samo prva sekcija koja odgovara.

Ako veza za komande padne, uređaj pokušava ponovo na svakih 30 s (`OTA_PROBE_S`),
nezavisno od slanja merenja.

**C++:** postoji samo jedna MQTT veza (`mqtt_primary`), i komande uvek stižu preko nje.

### 1.5 Kada uređaj obradi komandu (kašnjenje)

- **MicroPython:** `check_msg()` se zove jednom po prolazu glavne petlje i obrađuje
  **jednu** poruku. Minutno merenje blokira petlju (`samples_per_min` × 2 s, sa trenutnom
  konfiguracijom oko 20 s), pa komanda može da sačeka toliko. Više komandi poslatih
  odjednom obrađuje se jedna po prolazu.
- **C++:** MQTT radi u svom tasku i komandu odmah stavlja u red. Glavna petlja red
  prazni najkasnije na ~200 ms.

---

## 2. Bezbednost (token)

Token je `security.ota_token` iz `config.json` uređaja. Poredi se tačno, kao string.

| Situacija | MicroPython | C++ |
|---|---|---|
| `ota`, token podešen, ispravan | izvršava se | izvršava se |
| `ota`, token podešen, pogrešan ili ga nema | odbijeno (`[OTA] Token mismatch or missing`) | odbijeno (`ota: bad token`) |
| `ota`, `ota_token` **prazan** u konfiguraciji | **izvršava se BEZ tokena** ⚠️ | uvek odbijeno |
| `ota`, `security.ota_enabled: false` | odbijeno | odbijeno (`ota disabled`) |
| `reboot` | **nikad ne traži token** ⚠️ | traži ispravan token; bez podešenog tokena uvek odbijen |
| `ping` | bez tokena | bez tokena |
| `sps30_diag` | traži podešen i ispravan token **i** `ota_enabled: true` | isto (`sps30_diag: bad token` / `sps30_diag: ota disabled`) |

Odbijene komande **ne dobijaju nikakav MQTT odgovor**, ni u jednoj verziji. Razlog se
vidi samo u serijskom logu.

---

## 3. Komanda `ota`

### 3.1 MicroPython

**Poruka:**

```json
{"op": "ota", "token": "<security.ota_token>"}
```

- Ostala polja (`request_id`, URL, kanal...) se **ignorišu**: payload komande se ne
  koristi. Adresa manifesta se **ne može** zadati komandom; uvek se uzima iz
  konfiguracije (3.1.2).

#### 3.1.1 Tok

1. Komanda prođe proveru (`ota_enabled`, token) i postavi se zastavica „OTA tražen“.
2. U istom prolazu glavne petlje (`handle_ota_cycle`) LED prelazi u `OTA_IN_PROGRESS`
   (treptanje), pa počinje `ota_manager.start_update()`. **Petlja je blokirana** dok OTA
   traje. Watchdog se hrani tokom preuzimanja.
3. Preuzima se manifest (HTTP(S), timeout 15 s, najviše 32 KB) i snima se lokalno u
   `ota_manifest.json`.
4. Validacija manifesta (3.1.3).
5. Ako prethodna OTA transakcija još nije potvrđena (`ota_transaction.json` postoji) →
   prekid (`previous transaction not confirmed`).
6. Ako `firmware_version` nije **veća** (poređenje stringova) od `current_version` iz
   `ota_state.json` → prekid (`no newer firmware`). Izuzetak: kad je `current_version`
   `"unknown"`, prihvata se svaka verzija.
7. Mora biti slobodno > 2 × `total_size` bajtova na fajl sistemu, inače `no_space`.
8. `ota_state` → `download`. Svaki fajl se preuzima u `<path>.ota`, uz proveru
   veličine i SHA-256.
9. `ota_state` → `activate`. `ota_recovery.activate()` upisuje žurnal
   `ota_transaction.json` (`phase: activate`), stare fajlove preimenuje u `.bak`, a
   `.ota` fajlove u prave nazive. Na kraju žurnal prelazi u `phase: trial`. Ako bilo
   šta pukne, vraćaju se `.bak` fajlovi.
10. `ota_state` → `try_update`, `attempt += 1`, pa `machine.reset()`.

#### 3.1.2 Adresa manifesta (prioritet)

1. `ota.manifest_url`, ako nije prazan
2. `ota.channel == "beta"` i `ota.beta_manifest_url` postoji → beta URL
3. `ota.latest_manifest_url`
4. ugrađeni `DEFAULT_MANIFEST_URL`
   (`https://raw.githubusercontent.com/ddaniel88/pengy/refs/heads/C3mini-SEN55/ota/latest/manifest.json`)

#### 3.1.3 Format manifesta (MicroPython)

```json
{
  "device_type": "pengy-wifi",
  "firmware_version": "2026-11-13_04",
  "base_url": "https://raw.githubusercontent.com/.../ota/releases/<release>/",
  "total_size": 123456,
  "files": [
    {"path": "main.py", "url": "main.py", "size": 54321, "sha256": "<64 hex, mala slova>"},
    {"path": "sensors/sps30.py", "url": "sensors/sps30.py", "size": 9876, "sha256": "..."}
  ]
}
```

| Pravilo | Greška |
|---|---|
| `device_type` mora biti `"pengy-wifi"` | `Wrong OTA device type` |
| `firmware_version`: 13 znakova `YYYY-MM-DD_NN` | `Invalid OTA version` |
| `files`: lista sa 1–64 stavke | `Invalid OTA file list` |
| svaki `path`: bezbedan (bez `..`, `\`, `:`, praznih delova, ≤ 100 znakova), završava se na `.py`, nije duplikat, nije zaštićen | `Invalid or protected OTA file` |
| svaki `size`: ceo broj, 1–250 000 | isto |
| svaki `sha256`: tačno 64 hex znaka, **mala slova** | isto |
| konačni URL (apsolutni `url` ili `base_url` + `url`) počinje sa `http://` ili `https://` | isto |
| `main.py` mora biti među fajlovima, a `total_size` mora biti tačan zbir svih `size` | `OTA requires versioned main.py and exact total_size` |

Zaštićeni fajlovi (OTA ih nikad ne menja): `boot.py`, `ota_recovery.py`, `config.json`,
`ota_state.json`, `ota_manifest.json`, `ota_transaction.json`, `sps30_command.json`,
`offline_buffer.jsonl`.

#### 3.1.4 Očekivani „odgovori“ (MicroPython nema status topic)

| Ishod | Šta se vidi spolja | Šta ostaje na uređaju |
|---|---|---|
| **Uspeh** | Uređaj nestaje sa MQTT-a na kratko. Posle ~20 s (`power.boot_quiet_s`) stiže boot `diag` (`kind: "boot"`) sa **novim `fw`** i `reset_cause: 5` (softverski reset). Posle potvrde probnog boota sve teče normalno. | `ota_state.json`: `state: idle`, `current_version` = nova verzija; `ota_transaction.json` obrisan |
| **Nema novije verzije** | Ništa se ne restartuje; `fw` u sledećem `diag` je isti. LED prelazi u `OTA_ERROR` (crveno treptanje, 700 ms) | `ota_state.json` se ne menja |
| **Manifest nedostupan ili neispravan** | Isto: bez restarta, LED `OTA_ERROR` | `last_error: "no_manifest"` (neuspelo preuzimanje); odbijen manifest se samo loguje |
| **Nema mesta** | Isto | `state: error`, `last_error: "no_space"` |
| **Preuzimanje fajla nije uspelo** (HTTP, veličina, SHA-256) | Isto | `last_error: "download_failed"`; `.ota` fajlovi ostaju na disku |
| **Aktivacija nije uspela** | Isto (fajlovi su vraćeni iz `.bak`) | `last_error: "activate_failed"` |
| **Nepotvrđena prethodna transakcija** | Isto | žurnal i dalje postoji |

Napomena: `ota_state.json` se ne vidi preko MQTT-a. Čita se samo preko USB-a
(mpremote). Spolja je jedini pouzdan signal polje `fw` u `diag`/boot porukama.

#### 3.1.5 Probni boot i automatski povratak (rollback)

- Pri svakom bootu `boot.py` poziva `ota_recovery.boot_check()`:
  - žurnal u fazi `trial` i `boots < 2` → `boots += 1`, uključuje se WDT od 120 s i
    pokreće se nova verzija;
  - žurnal u fazi `trial` i `boots >= 2`, ili u bilo kojoj drugoj fazi osim
    `confirmed` → **rollback** (vraćaju se `.bak` fajlovi) i reset.
- U glavnoj petlji (`check_ota_trial`) nova verzija se **potvrđuje** kada su ispunjena
  sva tri uslova:
  1. pretplata na `cmd/#` je aktivna,
  2. bar jedna `diag` poruka je uspešno poslata preko brokera za komande,
  3. prošlo je ≥ 30 s od starta.
  Potvrda: `ota_state` → `idle` + `current_version`, a žurnal se briše.
- Ako potvrda ne dođe za **180 s**, uređaj se resetuje i pokušava ponovo.
- Praktično: nova verzija dobija **2 probna boota** (po najviše ~3 min). Ako se ni u
  jednom ne potvrdi, u trećem bootu se vraća prethodna verzija. Spolja se to vidi kao
  boot `diag` sa **starim** `fw`.
- Dok je probni boot u toku (žurnal postoji), nova `ota` komanda se odbija.

### 3.2 C++

**Poruka:**

```json
{"op": "ota", "token": "<security.ota_token>", "request_id": "ota-2026-12-09-01"}
```

| Polje | Obavezno | Opis |
|---|---|---|
| `op` | da | `"ota"` |
| `token` | da | mora biti string jednak `security.ota_token` |
| `request_id` | ne (preporučeno) | Vraća se u svakom `ota_status` odgovoru. Zadržavaju se samo znakovi `[A-Za-z0-9._:-]` (ostali se brišu), najviše 40 znakova. Pamti se u NVS (neposredno pre restarta u novu sliku), pa se vraća i u `confirmed` ili `rolled_back` poruci posle restarta. |

#### 3.2.1 Tok

1. `command_parse`: `ota_enabled` → token → `CommandOp::Ota`.
2. `ota_request`: odbija odmah (status `rejected`) ako nema `ota.manifest_url`, ako je
   uređaj u probnom bootu ili ako OTA već radi. U URL-u se `{chip}` zamenjuje sa
   `esp32s3` ili `esp32`.
3. OTA radi u **zasebnom tasku**. Merenja, MQTT i LED (`LedMode::Ota`) rade normalno.
4. Šalje se `accepted`, pa se preuzima manifest (HTTPS sa proverom sertifikata,
   timeout 15 s, najviše 4096 bajtova).
5. Validacija manifesta (3.2.3). Ako verzija nije novija → `up_to_date`.
6. `downloading`, pa slika ide u **drugu OTA particiju** (A/B). Proverava se da je
   verzija **unutar same slike** jednaka verziji iz manifesta, da je veličina tačna i
   da se SHA-256 sadržaja particije poklapa.
7. Particija se postavlja za boot, `request_id` i nova verzija se upisuju u NVS (tek sada,
   da reset tokom preuzimanja ne bi izgledao kao povratak) → `rebooting` → pauza 3 s
   (da status stigne do brokera) → `esp_restart()`.
8. Ako OTA traje duže od **15 min**, glavna petlja restartuje uređaj (zaštita od
   zaglavljivanja).

#### 3.2.2 Odgovori na `<base>/<uid>/ota_status`

Svaka poruka (nije retained, QoS 1):

```json
{"status": "downloading", "request_id": "ota-2026-12-09-01", "detail": "2026-12-09_01",
 "fw": "2026-11-26_01", "chip": "esp32s3", "ts": 1765280000}
```

- `fw` je verzija koja **trenutno radi**; `chip` je `esp32s3` ili `esp32`.
- `ts` postoji samo ako je sat sinhronizovan (NTP).
- `request_id` i `detail` postoje samo kada imaju vrednost.

| `status` | Kada | `detail` |
|---|---|---|
| `rejected` | odmah, OTA nije ni počeo | `no_manifest_url` · `trial_pending` (probni boot još nije potvrđen) · `busy` (OTA već radi) · `no_memory` (task nije napravljen) |
| `accepted` | OTA task je pokrenut | — |
| `up_to_date` | verzija u manifestu nije novija od trenutne | verzija iz manifesta |
| `downloading` | počinje preuzimanje slike | nova verzija |
| `rebooting` | slika je upisana i proverena; restart za 3 s | nova verzija |
| `failed` | greška, uređaj ostaje na staroj verziji | kod greške (tabela ispod) |
| `confirmed` | **posle restarta**: nova verzija je prošla probni boot | verzija koja je potvrđena (`fw` je tada već nova) |
| `rolled_back` | **posle restarta**: nova verzija se nije potvrdila, radi prethodna (od `2026-12-14_05`) | odbijena verzija (`fw` je stara verzija koja sada radi) |

**Očekivane sekvence:**

```
Uspeh:          accepted → downloading → rebooting → (restart, boot diag) → confirmed
Već ažurno:     accepted → up_to_date
Greška:         accepted → [downloading →] failed
Odbijeno:       rejected
Rollback:       accepted → downloading → rebooting → (restart u novu, ≤ 600 s probe,
                restart u staru) → boot diag sa STARIM fw → rolled_back (videti 3.2.4)
                (stara verzija starija od 2026-12-14_05 ne šalje rolled_back)
Loš token, ota_enabled=false, retained: nikakav odgovor
```

**Kodovi grešaka (`failed` → `detail`):**

| Kod | Značenje |
|---|---|
| `http_init` | HTTP klijent nije napravljen (memorija) |
| `manifest_connect` | povezivanje na URL manifesta nije uspelo (DNS, TLS, mreža) |
| `manifest_http_<kod>` | server je vratio HTTP status različit od 200, npr. `manifest_http_404` |
| `manifest_too_large` | manifest je veći od 4096 bajtova |
| `manifest_read` | greška pri čitanju tela odgovora |
| `manifest_json` | manifest nije ispravan JSON |
| `manifest_device_type` | `device_type` nije `"pengy-c"` |
| `manifest_chip` | `chip` ne odgovara čipu uređaja |
| `manifest_version` | `version` nije u formatu `YYYY-MM-DD_NN` |
| `manifest_url` | `url` nedostaje ili ne počinje sa `https://` |
| `manifest_size` | `size` nedostaje ili je ≤ 0 |
| `manifest_sha256` | `sha256` nije 64 hex znaka malim slovima |
| `no_ota_partition` | nema slobodne OTA particije |
| `image_too_large` | slika je veća od OTA particije |
| `download_begin` | početak preuzimanja slike nije uspeo |
| `image_version_mismatch` | verzija upisana u `.bin` ≠ `version` iz manifesta |
| `download_incomplete` | preuzimanje prekinuto ili nepotpuno |
| `size_mismatch` | broj preuzetih bajtova ≠ `size` |
| `sha256_mismatch` | SHA-256 ne odgovara |
| `image_invalid` | ESP-IDF je odbio sliku pri završnoj proveri |

#### 3.2.3 Format manifesta (C++)

Pravi ga `tools/make_release.py` iz `build-<target>/pengy_c.bin`:

```json
{"device_type": "pengy-c", "chip": "esp32s3", "version": "2026-12-09_01",
 "url": "https://raw.githubusercontent.com/.../pengy_c/releases/esp32s3/pengy_c-esp32s3-2026-12-09_01.bin",
 "size": 1234567, "sha256": "<64 hex>"}
```

Na uređaju: `"ota": {"manifest_url": "https://.../pengy_c/releases/{chip}/manifest.json"}`.

#### 3.2.4 Probni boot i rollback (C++)

- Nova slika se pokreće u stanju `pending_verify` (bootloader ima
  `CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE`).
- **Potvrda:** broker je potvrdio (PUBACK) boot `diag` poruku **i** uptime ≥ 30 s →
  `esp_ota_mark_app_valid_cancel_rollback()` → `ota_status: confirmed` sa
  `request_id` iz NVS-a.
- **Bez potvrde za 600 s (10 min):** slika se označava kao nevažeća, uređaj se
  restartuje i bootloader vraća prethodnu verziju.
- **Pad ili zaglavljivanje pre potvrde:** posle reseta bootloader takođe vraća
  prethodnu verziju (provereno 2026-12-14: slika sa `abort()` na početku `app_main`
  pala je za ~1 s, bootloader je odmah pokrenuo staru, bez petlje restarta; stara je
  poslala boot `diag` sa `crash` i `ota_last_invalid`, pa `rolled_back`). Adrese iz
  `crash` tada pripadaju **odbijenoj** verziji; dekodirati ih `.elf`-om te verzije.
- **Prijava povratka (od `2026-12-14_05`):** `request_id` i nova verzija se u NVS upisuju
  neposredno pre restarta u novu sliku, a brišu se kad se ona potvrdi. Ako boot koji
  **nije** probni i dalje nađe taj zapis, nova slika se nikad nije potvrdila (istekao rok
  od 600 s, ili ju je bootloader odbacio posle pada, reseta ili nestanka struje u probi).
  Tada stara verzija, posle isporučenog boot `diag`-a, šalje
  `{"status": "rolled_back", "request_id": "…", "detail": "<odbijena verzija>", "fw": "<stara>"}`.
  Ponavlja na 30 s dok broker ne potvrdi (PUBACK), pa tek onda briše zapis; ako se
  restartuje pre toga, šalje ponovo posle sledećeg boot-a.
- Prijavu šalje verzija **na koju se uređaj vratio**. Ako je ona starija od
  `2026-12-14_05`, `rolled_back` ne stiže; tada se povratak vidi samo po boot `diag`-u
  (`fw` = stara verzija, `partition`).
- Boot `diag` od `2026-12-14_05` ima i `"ota_last_invalid"`: verziju slike koju je
  bootloader poslednju odbacio (particija u stanju `invalid`/`aborted`). Polje ostaje u
  svakom boot `diag`-u dok sledeći OTA ne prepiše tu particiju.
- Boot `diag` sadrži `"ota_state"`: `valid` · `pending_verify` · `new` · `invalid` ·
  `aborted` · `undefined`, kao i `"partition"` (`ota_0`/`ota_1`).

---

## 4. Komanda `reboot`

| | MicroPython | C++ |
|---|---|---|
| Poruka | `{"op": "reboot"}` (token se ignoriše) | `{"op": "reboot", "token": "<ota_token>"}` |
| Ponašanje | `machine.reset()` posle 0,5 s, **odmah u MQTT callback-u**, bez gašenja veza i snimanja | restart (`esp_restart()`) ~2 s posle prijema, iz glavne petlje |
| Odgovor | nema | nema |
| Kako se potvrđuje | nov boot `diag` (`kind: "boot"`, `reset_cause: 5`, mali `uptime_ms`) | `status` → `offline` (LWT, retained), pa `online`; nov boot `diag` sa `reset_reason: "software"`, `reset_cause: 5` |
| Šta se gubi | tekući minut merenja (nedovršen); RAM bafer neposlatih minuta | tekući minut i poruke u MQTT outbox-u koje broker još nije potvrdio |

Upozorenje (MicroPython): pošto `reboot` ne traži token, svako ko može da objavi poruku
na `.../cmd` može da restartuje uređaj.

---

## 5. Komanda `ping`

| | MicroPython | C++ |
|---|---|---|
| Poruka | `{"op": "ping"}` | `{"op": "ping"}` |
| Ponašanje | samo log `[Maintenance] Ping received.` | odmah šalje `diag` poruku sa `kind: "ping"` |
| Odgovor preko MQTT-a | **nema** | da, na `<base>/<uid>/diag` |

Primer C++ odgovora (sadržaj je isti kao kod periodične `diag` poruke):

```json
{
  "device": "<uid>", "ts": 1765280000, "fw": "2026-11-26_01", "kind": "ping",
  "uptime_ms": 3601234, "heap_free": 7654321, "heap_min_free": 7600000,
  "heap_internal_free": 180000, "heap_internal_largest": 110000, "rssi": -61,
  "reset_cause_last": 1, "reset_reason_last": "power_on",
  "wifi_disconnects": 0, "wifi_failed": 0, "wifi_iface_restarts": 0, "wifi_last_reason": 0,
  "mqtt_disconnects": 0, "mqtt_dropped": 0,
  "mqtt_enqueued": 74, "mqtt_acked": 74, "mqtt_expired": 0,
  "sc_ok": 58, "sc_fail": 0,
  "sensors": {"sps30": {"started": true, "ok": 600, "no_data": 0, "errors": 0, "restarts": 0}}
}
```

Kako proveriti MicroPython uređaj bez pinga: pratiti `minute` i periodične `diag`
poruke (`recovery.periodic_diag_s`, podrazumevano 600 s). Ako komanda za kratko vreme
treba da proizvede vidljiv odgovor, koristi se `sps30_diag` sa akcijom koja će biti
odbijena (izveštaj `outcome: "refused"`, videti 6.4).

---

## 6. Komanda `sps30_diag`

Služi za daljinsku dijagnostiku SPS30 senzora i servisne akcije (restart merenja, reset
senzora, čišćenje ventilatora). Rezultat svake faze stiže kao izveštaj na
`<base>/<uid>/diag`. Postoji u MicroPython-u i, od `2026-12-14_02`, u C++ verziji, sa
istom porukom, istim pravilima i istim izveštajem (razlike: [6.8](#68-razlike-c-i-micropython)).

### 6.1 Poruka

```json
{"op": "sps30_diag", "token": "<ota_token>", "action": "observe",
 "test_id": "rico-20261112", "seq": 1765280000}
```

| Polje | Pravilo |
|---|---|
| `token` | obavezan; `security.ota_token` mora biti podešen i jednak tokenu iz poruke |
| `action` | `observe` · `restart` · `reset` · `clean` · `cancel` |
| `test_id` | string, 1–40 znakova; povezuje akcije iste test-sesije |
| `seq` | ceo broj (JSON integer, ne `1.0`), 0 < seq < 2147483647, i **strogo veći** od poslednjeg prihvaćenog. Poslednji `seq` se trajno čuva u `sps30_command.json`, pa važi i posle restarta. Praktično: koristi Unix vreme u sekundama. |

Komanda se **tiho ignoriše** (bez izveštaja) ako:
- je retained,
- je `security.ota_enabled: false`,
- token nije podešen ili je pogrešan,
- bilo koje polje ne prolazi pravila iz tabele (uključujući `seq` ≤ poslednji),
- prethodni zahtev još nije preuzet iz handlera (dve komande u istom prolazu petlje),
- `sps30_command.json` ne može da se upiše (log `[SPS30] Command journal unavailable`).

Ako komanda prođe ove provere, **uvek** stiže odgovor: izveštaj faze ili `refused`
(osim kada je slot za izveštaj zauzet, videti 6.4).

### 6.2 Akcije i redosled

| Akcija | Šta radi | Uslov da bude prihvaćena |
|---|---|---|
| `observe` | Započinje **novu test-sesiju** sa datim `test_id`: čita verziju firmvera senzora, product, serijski broj, interval automatskog čišćenja i status registar, uzima do 10 merenja i šalje izveštaj. Ne menja stanje senzora. | nijedna faza nije aktivna, čišćenje ne čeka i nema neposlatog izveštaja |
| `restart` | Stop merenja → start merenja (30 s smirivanja) → merenja → izveštaj | ista sesija (`test_id`), nijedna faza nije aktivna, **`observe` izveštaj je isporučen sa `outcome: complete`**, `restart` nije već korišćen u ovoj sesiji |
| `reset` | Softverski reset senzora (`reset_sensor`) → start → merenja → izveštaj | kao `restart`, plus **`restart` izveštaj mora biti isporučen sa `complete`** |
| `clean` | Ručno čišćenje ventilatora (`start_fan_cleaning`), pa 40 s čekanja (`CLEANING_SETTLE_MS`) → merenja → izveštaj | kao `restart`; senzor mora biti u režimu merenja (inače `command_failed`) |
| `cancel` | Odmah završava tekuću fazu sa `outcome: "cancelled"` | isti `test_id` kao tekuća sesija |

Svaka od akcija `restart`, `reset` i `clean` može da se izvrši **samo jednom po sesiji**.
Za ponavljanje treba pokrenuti novu sesiju (`observe`, poželjno sa novim `test_id`).

Tipičan redosled:

```
observe (seq=N)   → izveštaj phase=observe, outcome=complete
restart (seq=N+1) → izveštaj phase=restart, outcome=complete
reset   (seq=N+2) → izveštaj phase=reset,   outcome=complete      (opciono)
clean   (seq=N+3) → izveštaj phase=clean,   outcome=complete      (opciono)
```

### 6.3 Tok jedne faze

Jedna I2C operacija po prolazu petlje:

```
version → product → serial → cleaning_interval → status_before
→ intervene (stop / reset / clean; kod observe se ništa ne radi)
→ start (ako merenje nije pokrenuto: start + 30 s smirivanja)
→ ready (provera data-ready na 2 s, najviše 20 pokušaja)
→ sample (do 10 okvira) → status_after → kraj (complete)
```

- Rok faze: **120 s** (`clean`: **180 s**); kad istekne, `outcome: "timeout"`.
- **Dok je faza aktivna, normalna minutna merenja sa SPS30 se preskaču**
  (`measure_one_minute` vraća `None`), a posle `clean` još 40 s. Ostali senzori
  (npr. BME280) rade normalno.
- Status registar (`status_before` / `status_after`) čita se samo kod firmvera senzora
  ≥ 2.2; za starije piše `{"unsupported": true}`.

### 6.4 Izveštaj (odgovor)

Topic: `<base>/<uid>/diag`, nije retained:

```json
{
  "device": "<uid>", "ts": 1765280123, "fw": "2026-11-13_04",
  "sensor_diagnostics": {
    "Sps30Sensor": {
      "test_id": "rico-20261112",
      "phase": "observe",
      "outcome": "complete",
      "info": {
        "initial_started": true, "boot_reset": false, "status_cleared": false,
        "firmware": [2, 3], "product": "...", "serial": "...",
        "auto_cleaning_interval_s": 604800,
        "status_before": {...}, "status_after": {...},
        "start_sent": true
      },
      "ready": {"yes": 10, "no": 3, "errors": 0},
      "ready_crc_errors": 0,
      "crc_bad_all_fields": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
      "samples": {"requested": 10, "trim": true, "accepted": 10, "raw_pm": [...],
                  "result": {...}, "pm_min": [...], "pm_max": [...], ...},
      "raw_columns": ["pm1", "pm2_5", "pm4", "pm10", "nc0_5", "nc1", "nc2_5", "nc4", "nc10", "size_um"],
      "raw_all": [[3.1, 4.2, 4.8, 5.0, 20.1, 23.9, 24.1, 24.2, 24.2, 0.52], ...]
    }
  }
}
```

| `outcome` | Značenje |
|---|---|
| `complete` | faza je prošla do kraja |
| `timeout` | istekao je rok faze (120 s / 180 s) |
| `cancelled` | prekinuto komandom `cancel` |
| `command_failed` | izuzetak u koraku `intervene` ili `start` (npr. `clean` dok merenje ne radi) |
| `refused` | akcija nije dozvoljena u ovom trenutku (videti 6.2). Kratak oblik: `{"test_id", "phase": "<akcija>", "outcome": "refused", "seq"}` |

Dodatna polja u `info`, zavisno od faze: `stop_sent` (restart), `reset_sent` (reset),
`cleaning_command_sent` + `cleaning_and_settling_ms` (clean), `start_sent`, kao i
`<korak>_error` sa imenom izuzetka (npr. `"serial_error": "OSError"`).

**Isporuka izveštaja:**
- Postoji samo **jedan slot** za izveštaj. Dok se izveštaj ne isporuči, novi `refused`
  odgovori se **ne generišu** (komanda je potrošila `seq`, a odgovora nema).
- Slanje se ponavlja na svakih 30 s, najviše 3 puta. Posle 3 neuspeha izveštaj se
  odbacuje.
- Sledeća akcija u nizu se prihvata tek kad je prethodni izveštaj **isporučen**
  (`baseline_sent`, `restart_sent`).

### 6.5 Slanje alatom

`c3_mini/tools/rico_mqtt.py` (podrazumevano radi dry-run; za slanje treba `--send`):

```powershell
# pregled poruke bez slanja
python c3_mini/tools/rico_mqtt.py --config <lokalni_config.json> --device <uid> --action observe --test-id rico-20261209 --seq 1765280000
# slanje
python c3_mini/tools/rico_mqtt.py --config <lokalni_config.json> --device <uid> --action observe --test-id rico-20261209 --seq 1765280000 --send
# praćenje svih poruka uređaja 180 s (opciono --log fajl.jsonl)
python c3_mini/tools/rico_mqtt.py --config <lokalni_config.json> --device <uid> --action watch --seconds 180 --send
# OTA
python c3_mini/tools/rico_mqtt.py --config <lokalni_config.json> --device <uid> --action ota --send
```

`--device` mora da se poklapa sa `device.uid` u konfiguraciji. Alat šalje na `.../cmd`,
sa QoS 1 i bez retain-a. Slanje komandi radi i sa C++ uređajem, ali **`--action watch`
puca na C++ uređaju** (`JSONDecodeError`) kad stigne retained `status` (`online` nije JSON).
Za praćenje C++ uređaja i za OTA koristi `pengy_c/tools/ota_send.py`:

```powershell
# praćenje svih poruka uređaja 180 s (opciono --log fajl.jsonl)
python tools\ota_send.py --watch 180
# OTA: provera javnog izdanja, pa slanje i praćenje do kraja
python tools\ota_send.py
python tools\ota_send.py --send
```

Detalji: [UPUTSTVO_OTA.md](UPUTSTVO_OTA.md).

### 6.6 C++: gde se šta radi

- `main/commands.cpp` proverava token, `ota_enabled`, akciju, `test_id` i `seq`.
- `main/main.cpp` proverava da uređaj ima SPS30 i da je red slobodan, pa **trajno upiše
  `seq` u NVS** (namespace `pengy_sps30`, ključ `seq`) **pre** nego što prosledi akciju.
  Ako NVS nije dostupan, komanda se odbija. Posle restarta se komanda nikad ne ponavlja.
- Proba (`main/sps30_probe.cpp`) radi u tasku `sampler`, jedinom koji koristi I2C. Glavna
  petlja nikad ne komunicira direktno sa senzorom.
- Gotov izveštaj šalje glavna petlja na `<base>/<uid>/diag` (QoS 1). Izveštaj je
  **isporučen** tek kad broker potvrdi prijem (PUBACK). Ako to ne stigne, slanje se ponavlja
  na 30 s, najviše 3 puta, posle čega se izveštaj odbacuje.
- I2C komande: verzija `0xD100`, product `0xD002`, serijski broj `0xD033`, interval
  automatskog čišćenja `0x8004` (samo čitanje), status registar `0xD206` (samo čitanje, ne
  briše se), data-ready `0x0202`, merenje `0x0300`, stop `0x0104`, reset `0xD304`, start
  `0x0010`, čišćenje ventilatora `0x5607` (šalje se jednom, bez ponavljanja).
- Posle `restart`/`reset` proba sama ponovo pokreće merenje. Ako start ne uspe, sampler
  posle najviše 30 s pokuša ponovo, kao posle niza grešaka.

### 6.7 Primer: daljinsko čišćenje SPS30

Čišćenje je dozvoljeno samo u sesiji u kojoj je `observe` izveštaj već **isporučen**, da
bi se stanje pre čišćenja uvek sačuvalo:

```powershell
# 1. observe: stanje pre čišćenja (izveštaj phase=observe, outcome=complete)
python c3_mini/tools/rico_mqtt.py --config <lokalni_config.json> --device <uid> --action observe --test-id kow-20261214 --seq 1765700000 --send
# 2. tek kad stigne observe izveštaj: clean, ista sesija (isti test_id), veći seq
python c3_mini/tools/rico_mqtt.py --config <lokalni_config.json> --device <uid> --action clean --test-id kow-20261214 --seq 1765700100 --send
```

Izveštaj `clean` stiže posle oko 70–100 s (40 s čišćenja i smirivanja, pa do 10 okvira).
U njemu su `info.cleaning_command_sent`, status registar pre i posle i novi uzorci.
Čišćenje se ne ponavlja automatski, a interval automatskog čišćenja se ne menja.

### 6.8 Razlike C++ i MicroPython

| Tema | MicroPython | C++ |
|---|---|---|
| Gde se pamti poslednji `seq` | `sps30_command.json` | NVS (`pengy_sps30` / `seq`) |
| `seq` kao `1.0` | odbija (mora JSON integer) | prihvata ceo broj zapisan kao `1.0` (cJSON ne razlikuje) |
| Dužina `test_id` | 1–40 znakova | 1–40 bajtova |
| Odbijena komanda (token, polja, `seq`) | tiho, bez loga | bez MQTT odgovora, razlog u serijskom logu (`sps30_diag: ...`) |
| Ritam koraka | jedna I2C operacija po prolazu petlje; data-ready na 2 s | čitanja `version` … `status_before` u jednom koraku; data-ready na svakih 3 s (ritam `sampler`-a) |
| Isporučen izveštaj | uspešno poslat na socket | potvrđen od brokera (PUBACK, QoS 1) |
| Omot izveštaja | `{"device","ts","fw","sensor_diagnostics"}` | isto + `"kind":"sps30_diag"` |
| `cancel` kad nijedna faza ne radi | pravi izveštaj `cancelled` za poslednju fazu | `refused` |
| PM pravilo u izveštaju (`accepted`, `range_rejected`) | 0..1000 | 0..1000 i PM1/PM2.5/PM10 sva tri < 1 (isto kao minutno pravilo C++ verzije) |
| Ne-konačne vrednosti u `raw_pm`/`raw_all` | string (`"nan"`, `"inf"`) | isto |
| SPS30 brojači u periodičnom `diag` (`sensor_diagnostics.totals`), `/sps30_raw` capture | da | ne |

---

## 7. Šta se dešava sa nevažećim porukama

| Poruka | MicroPython | C++ |
|---|---|---|
| nije JSON | log `Invalid JSON in command`, ignoriše se | log `command rejected: invalid json` |
| JSON koji nije objekat | ignoriše se | `missing op` |
| nema `op` | log `Command without 'op' field` | `missing op` |
| nepoznat `op` (npr. `"OTA"` na C++) | log `Unknown op: ...` | `unknown op ...` |
| retained `ota`/`reboot`/`ping` | **izvršava se** ⚠️ | `ignoring retained command` |
| retained `sps30_diag` | ignoriše se | `ignoring retained command` |
| pogrešan token | log, ignoriše se | `<op>: bad token` |

Ni u jednom od ovih slučajeva uređaj **ne šalje odgovor** preko MQTT-a.

---

## 8. Slanje komandi u praksi

### 8.1 mosquitto_pub (HiveMQ, TLS)

```bash
# ping (C++ odgovara na .../diag)
mosquitto_pub -h <hivemq-host> -p 8883 --capath /etc/ssl/certs \
  -u <korisnik> -P <lozinka> -q 1 \
  -t 'pengy/rs/dimitrovgrad/<uid>/cmd' \
  -m '{"op":"ping"}'

# OTA (BEZ -r!)
mosquitto_pub -h <hivemq-host> -p 8883 --capath /etc/ssl/certs \
  -u <korisnik> -P <lozinka> -q 1 \
  -t 'pengy/rs/dimitrovgrad/<uid>/cmd/ota' \
  -m '{"op":"ota","token":"<ota_token>","request_id":"ota-2026-12-09-01"}'

# praćenje odgovora (u drugom terminalu, pokrenuti PRE slanja)
mosquitto_sub -h <hivemq-host> -p 8883 --capath /etc/ssl/certs \
  -u <korisnik> -P <lozinka> -v -t 'pengy/rs/dimitrovgrad/<uid>/#'
```

Na Windows-u se umesto `--capath` koristi `--cafile` sa CA sertifikatom. Ako se koristi
PowerShell, JSON treba staviti u jednostruke navodnike.

### 8.2 Kontrolna lista za OTA na terenu

1. Novo izdanje je objavljeno (push), a URL manifesta iz konfiguracije uređaja vraća
   novi manifest (proveriti u pregledaču; raw.githubusercontent može da kešira par
   minuta). Za C++ to proverava `python tools\ota_send.py` (bez `--send`), zajedno sa
   veličinom i SHA-256 javnog `.bin`-a.
2. Verzija u manifestu je **veća** od trenutne (`fw` iz poslednjeg `diag`).
3. Uređaj je online (sveža poruka u poslednjih par minuta).
4. Pretplata `.../<uid>/#` je pokrenuta da bi se videli odgovori.
5. Komanda se šalje **bez retain-a**, sa ispravnim tokenom.
6. Očekivani rezultat:
   - **C++:** `accepted` → `downloading` → `rebooting` → boot `diag` (novi `fw`,
     `ota_state: pending_verify`) → `confirmed` posle ≥ 30 s (~50 s od slanja). Ako umesto
     toga stigne boot `diag` sa starim `fw`, `ota_last_invalid` i `rolled_back`, nova verzija
     nije radila: ~10 min posle `rebooting` ako nije uspela da se javi, odmah ako je pala
     (tada boot `diag` ima i `crash`). `python tools\ota_send.py --send` sve ovo prati i
     ispiše rezultat. Šta dalje: [UPUTSTVO_OTA.md, odeljak 6](UPUTSTVO_OTA.md#6-kad-nešto-pođe-po-zlu).
   - **MicroPython:** nema potvrde prijema. Za ~1–3 min uređaj se restartuje, a boot
     `diag` stiže sa novim `fw`. Ako se ništa ne desi i `fw` ostane isti, OTA nije
     uspeo ili nema novije verzije (uzrok se vidi samo preko USB-a u
     `ota_state.json`).
7. Posle uspeha pratiti bar 10 min (MicroPython: bez restarta posle potvrde;
   C++: `ota_state: valid` u sledećem boot `diag`).

---

## 9. Razlike i zamke

### 9.1 Razlike MicroPython ↔ C++

| Tema | MicroPython | C++ |
|---|---|---|
| Šta OTA menja | pojedinačne `.py` fajlove (do 64) | celu sliku firmvera (A/B particije) |
| `device_type` u manifestu | `pengy-wifi` | `pengy-c` (+ `chip`) |
| Polje verzije u manifestu | `firmware_version` | `version` |
| Izvor manifesta | `manifest_url` → kanal beta/latest → ugrađeni URL | samo `ota.manifest_url` (sa `{chip}`); kanali se ignorišu |
| HTTP manifesta | `http://` i `https://` | samo `https://` sa proverom sertifikata |
| Status OTA preko MQTT-a | nema | `ota_status` sa `request_id`, uključujući `confirmed` i `rolled_back` posle restarta |
| OTA blokira merenja | da (petlja stoji) | ne (zaseban task) |
| Probni boot | 2 boota × 180 s, potvrda posle 30 s + diag | 600 s, potvrda posle 30 s + PUBACK boot diag |
| `reboot` token | ne | da |
| `ping` odgovor | nema | `diag` sa `kind: "ping"` |
| `sps30_diag` | da | da, od `2026-12-14_02` (razlike u 6.8) |
| Retained komande | izvršavaju se (osim `sps30_diag`) | uvek se ignorišu |
| Prazan `ota_token` | OTA bez tokena | OTA i reboot zaključani |
| `op` velika slova | prihvata | ne prihvata |

### 9.2 Uočene zamke i rizici (iz koda)

1. **Retained `reboot` ili `ota` na MicroPython-u** se izvršava pri svakom ponovnom
   povezivanju. Retained `reboot` pravi petlju restarta koja se iz daljine prekida samo
   brisanjem retained poruke na brokeru. Nikad ne slati sa `-r`.
2. **MicroPython `reboot` bez tokena:** svako sa pravom pisanja na topic može da
   restartuje uređaj.
3. **MicroPython sa praznim `ota_token`** prihvata OTA od bilo koga. Mora ostati
   podešen.
4. **HTTP status server na MicroPython-u** (`GET /config` na lokalnoj mreži) vraća ceo
   `config.json`, uključujući `ota_token` i MQTT lozinke, bez autentifikacije. Ovo nije
   MQTT komanda, ali otkriva token za komande.
5. **Clean session:** komanda poslata dok je uređaj offline se gubi, bez greške kod
   pošiljaoca.
6. **MicroPython nema potvrdu prijema OTA komande.** Odsustvo restarta može da znači:
   komanda nije stigla, token je pogrešan, nema novije verzije ili je preuzimanje
   palo. Ovi slučajevi se spolja ne mogu razlikovati.
7. **Payload `ota` komande se na MicroPython-u ignoriše**, pa ne postoji „OTA sa ovog
   URL-a“. Za drugi manifest treba promeniti konfiguraciju (USB) ili objaviti na URL koji
   uređaj već koristi.
8. **`sps30_diag` (obe verzije) troši `seq` i kad akcija bude odbijena**, a `refused` izveštaj može
   da izostane ako je slot zauzet. Sledeći pokušaj mora da ima veći `seq`.
9. **Dok `sps30_diag` faza radi, SPS30 ne daje minutne vrednosti** (do 2–3 min, plus
   40 s posle `clean`), u obe verzije. U bazi se to vidi kao rupa u PM podacima; meteo
   vrednosti se šalju normalno, a PM se ne menja nulom ni starom vrednošću.

---

## 10. Izvori u kodu

MicroPython (`c3_mini`):
- [maintenance_handler.py](../../c3_mini/maintenance_handler.py): parsiranje komandi, `ota`, `reboot`, `ping`, `sps30_diag`
- [main.py](../../c3_mini/main.py): izbor brokera za komande (`init_mqtt_clients`), pretplata (`_ensure_ota_subscribed`), `handle_ota_cycle`, `check_ota_trial`, slanje SPS30 izveštaja
- [net/mqtt_client.py](../../c3_mini/net/mqtt_client.py): `setup_downlink` (pretplata, retain zastavica u callback-u)
- [ota/ota_manager.py](../../c3_mini/ota/ota_manager.py): manifest, validacija, preuzimanje, aktivacija
- [ota/ota_state.py](../../c3_mini/ota/ota_state.py): `ota_state.json` stanja i `last_error`
- [ota_recovery.py](../../c3_mini/ota_recovery.py): žurnal transakcije, probni boot, rollback
- [sensors/sps30_service.py](../../c3_mini/sensors/sps30_service.py), [sensors/sps30_probe.py](../../c3_mini/sensors/sps30_probe.py): SPS30 test-sesija i izveštaj
- [tools/rico_mqtt.py](../../c3_mini/tools/rico_mqtt.py): CLI za slanje komandi i praćenje

C++ (`pengy_c`):
- [main/commands.cpp](../main/commands.cpp): parsiranje, token, `request_id`
- [main/mqtt_link.cpp](../main/mqtt_link.cpp): pretplata na `cmd/#`, filtriranje retained/velikih poruka, `status`/LWT
- [main/main.cpp](../main/main.cpp): `handle_commands`, `check_health` (zaštita od 15 min)
- [main/ota_update.cpp](../main/ota_update.cpp): OTA tok, `ota_status`, kodovi grešaka, probni boot
- [main/sps30_probe.cpp](../main/sps30_probe.cpp): `sps30_diag` sesija, faze, izveštaj
- [main/sampler.cpp](../main/sampler.cpp): red zahteva/izveštaja, pauza SPS30 PM-a tokom faze
- [main/sensors/sps30.cpp](../main/sensors/sps30.cpp): SPS30 I2C komande
- [main/diag.cpp](../main/diag.cpp): sadržaj `diag` poruka (`boot`, `periodic`, `ping`)
- [tools/make_release.py](../tools/make_release.py): pravljenje `.bin` izdanja i manifesta
