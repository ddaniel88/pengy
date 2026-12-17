# Uputstvo: daljinsko ažuriranje (OTA) C++ firmware-a

Ovo uputstvo opisuje, korak po korak, kako se nova verzija C++ firmware-a (`pengy_c`)
pošalje uređaju preko interneta, bez USB kabla, i kako se proveri da je stigla. Pisano je
za nekoga ko to radi prvi put.

- Prvi upis preko USB-a (kad na ploči još nije C++): [UPUTSTVO_BUILD_I_UPIS.md](UPUTSTVO_BUILD_I_UPIS.md).
- Sve MQTT komande i svi odgovori, za obe verzije: [OTA_KOMANDE.md](OTA_KOMANDE.md).
- Kako OTA radi iznutra: [TEHNICKA_DOKUMENTACIJA.md](TEHNICKA_DOKUMENTACIJA.md#10-ota-nadogradnja),
  dijagrami 4–6 u [DIJAGRAMI.md](DIJAGRAMI.md).
- MicroPython uređaji imaju drugačiji OTA (pojedinačni `.py` fajlovi, bez `ota_status`):
  [OTA_KOMANDE.md, odeljak 3.1](OTA_KOMANDE.md#31-micropython). Ovo uputstvo je samo za C++.

Sve što ovde piše provereno je 2026-12-14 na Ricu (`pengy-wifi-rico-3e42`, ESP32-S3 N16R8):
normalan OTA, OTA kad je verzija ista, OTA sa nedostupnim manifestom, povratak posle 600 s
bez potvrde i povratak posle pada pri startu. Rezultati su u
[README, Dnevnik provera](../README.md#dnevnik-provera).

## Sadržaj

0. [Ukratko (kontrolna lista)](#0-ukratko-kontrolna-lista)
1. [Pojmovi](#1-pojmovi)
2. [Kako OTA radi](#2-kako-ota-radi)
3. [Šta treba pripremiti jednom](#3-šta-treba-pripremiti-jednom)
4. [Korak po korak](#4-korak-po-korak)
5. [Odgovori uređaja i šta znače](#5-odgovori-uređaja-i-šta-znače)
6. [Kad nešto pođe po zlu](#6-kad-nešto-pođe-po-zlu)
7. [Kako se vratiti na staru verziju](#7-kako-se-vratiti-na-staru-verziju)
8. [Test povratka (rollback)](#8-test-povratka-rollback)
9. [Bezbednost](#9-bezbednost)
10. [Bez alata: ručno slanje](#10-bez-alata-ručno-slanje)

---

## 0. Ukratko (kontrolna lista)

Sve komande se kucaju u PowerShell-u, u folderu `pengy_c`.

```powershell
# 1. nova verzija u CMakeLists.txt: set(PROJECT_VER "2026-12-20_01")
# 2. build
.\tools\build.ps1 -Target esp32s3
# 3. OTA paket (manifest + .bin u releases\esp32s3\)
python tools\make_release.py build-esp32s3 --base-url https://raw.githubusercontent.com/ddaniel88/pengy/refs/heads/develop/pengy_c/releases
# 4. sačuvaj .elf van Git-a (za dekodiranje padova)
Copy-Item build-esp32s3\pengy_c.elf ..\c3_mini\deploy\elf\pengy_c-esp32s3-2026-12-20_01.elf
# 5. commit i push (samo manifest i .bin; .bin uz -f)
git add releases\esp32s3\manifest.json
git add -f releases\esp32s3\pengy_c-esp32s3-2026-12-20_01.bin
git commit -m "Release C++ firmware 2026-12-20_01 (esp32s3)"
git push origin develop
# 6. provera bez slanja (javni manifest i .bin moraju da se poklope sa lokalnim)
python tools\ota_send.py
# 7. slanje i praćenje do kraja
python tools\ota_send.py --send
```

Uspeh izgleda ovako (stvarni ispis sa Rica, skraćen):

```
sent OTA, request_id ota-2026-12-14_05-221454
ota_status accepted, fw 2026-12-14_03
ota_status downloading (2026-12-14_05), fw 2026-12-14_03
ota_status rebooting (2026-12-14_05), fw 2026-12-14_03
status offline
status online
boot diag: fw 2026-12-14_05, ota_0, ota_state pending_verify, reset_reason software
ota_status confirmed (2026-12-14_05), fw 2026-12-14_05
RESULT confirmed: OK: new version confirmed.
```

Od slanja do `confirmed` prođe oko 50 s.

---

## 1. Pojmovi

| Pojam | Značenje |
| --- | --- |
| **OTA** | Over-The-Air: uređaj sam preuzme novu verziju firmware-a preko interneta i pokrene je. |
| **Slika (`.bin`)** | Ceo firmware u jednom fajlu, onakav kakav ide u flash. Pravi ga build (`build-esp32s3\pengy_c.bin`). **Ne sadrži config** (Wi-Fi, lozinke, token): config je u posebnom delu flash-a i OTA ga ne menja. |
| **Manifest** | Mali JSON fajl koji uređaju kaže koja je najnovija verzija, gde je `.bin`, kolika je veličina i koji je SHA-256. Uređaj ga čita sa adrese iz `ota.manifest_url`. |
| **Verzija** | `PROJECT_VER` u `CMakeLists.txt`, oblik `YYYY-MM-DD_NN` (npr. `2026-12-20_01`). Upisuje se u samu sliku. Uređaj prihvata samo verziju koja je **veća** od trenutne (poređenje teksta). |
| **A/B slotovi** | Flash ima dva mesta za firmware: `ota_0` i `ota_1`. Nova verzija ide u slot koji trenutno ne radi, pa stara ostaje netaknuta dok se nova ne potvrdi. |
| **Probni boot** | Nova verzija se prvi put pokreće „na probu“ (`ota_state: pending_verify`). Ako ne potvrdi da radi, bootloader vraća staru. |
| **Potvrda** | Nova verzija se potvrđuje kad broker primi njenu boot `diag` poruku (PUBACK) i prođe najmanje 30 s rada. Tada stiže `ota_status: confirmed`. |
| **Povratak (rollback)** | Ako se nova verzija ne potvrdi za 600 s, ili padne, ili se restartuje pre potvrde, pokreće se stara. Stara (od `2026-12-14_05`) to javi kao `ota_status: rolled_back`. |
| **`request_id`** | Oznaka koju ti izabereš (do 40 znakova `A-Z a-z 0-9 . _ : -`). Vraća se u svakom `ota_status` odgovoru, i posle restarta. Alat je pravi sam. |
| **Token** | `security.ota_token` iz config-a uređaja. Bez tačnog tokena uređaj komandu ćutke ignoriše. |
| **raw.githubusercontent.com** | GitHub-ova adresa za čitanje sirovih fajlova iz repozitorijuma. Tu stoje manifest i `.bin`. Radi samo za **javni** repozitorijum. |

---

## 2. Kako OTA radi

```
ti (ota_send.py) ──cmd/ota──► HiveMQ ──► uređaj
                                          │ 1. accepted
                                          │ 2. GET manifest.json  (HTTPS, provera sertifikata)
                                          │ 3. verzija veća? ne → up_to_date (kraj)
                                          │ 4. downloading: GET .bin u drugi slot
                                          │ 5. provera: verzija u slici, veličina, SHA-256
                                          │    greška → failed + razlog (kraj, stara radi dalje)
                                          │ 6. rebooting → restart (3 s posle poruke)
                                          ▼
                                   nova verzija, probni boot
                         ┌────────────────┴─────────────────┐
              boot diag potvrđen + 30 s              pad / zaglavljivanje / 600 s
                         │                                  │
                  ota_status confirmed            bootloader pokreće staru
                                                  → boot diag (stari fw, ota_last_invalid)
                                                  → ota_status rolled_back
```

Dok OTA traje, merenje i slanje minuta rade normalno (OTA ima svoj task). Restart traje
oko 25 s: oko 4 s do pokretanja, 20 s pauze pre MQTT-a (`power.boot_quiet_s`) i
povezivanje. Zato u tom periodu može da izostane jedan minut.

---

## 3. Šta treba pripremiti jednom

### 3.1 Na računaru

- ESP-IDF 5.5.6 (`C:\esp\v5.5.6`); `tools\build.ps1` ga sam aktivira.
- Python 3 (alati koriste samo standardnu biblioteku).
- Git sa pravom push-a na `ddaniel88/pengy`.
- **Config uređaja** kome šalješ OTA, kao lokalni fajl. Alat iz njega čita broker, korisnika,
  lozinku, `base_topic`, `uid`, token i `ota.manifest_url`. Podrazumevano je to
  `config\device\config.json` (onaj koji je upisan na ploču); za drugi uređaj
  `--config putanja\do\config.json`. Ovi fajlovi se **nikad** ne stavljaju u Git.

### 3.2 Repozitorijum mora biti javan

Uređaj preuzima manifest i `.bin` **bez prijave**. Dok je repozitorijum privatan,
`raw.githubusercontent.com` vraća 404, a uređaj javlja `failed` sa razlogom
`manifest_http_404` (provereno 2026-12-14). To važi i za MicroPython uređaje.

### 3.3 Na uređaju (config)

| Ključ | Mora biti |
| --- | --- |
| `ota.manifest_url` | `https://raw.githubusercontent.com/ddaniel88/pengy/refs/heads/develop/pengy_c/releases/{chip}/manifest.json`; `{chip}` uređaj sam zameni sa `esp32s3` ili `esp32`. Bez ovoga: `rejected`, `no_manifest_url`. |
| `security.ota_enabled` | `true` (ili izostavljeno) |
| `security.ota_token` | dugačak nasumičan tekst, isti kao u tvom lokalnom config-u |
| `mqtt_primary` | ispravan broker; komande stižu samo preko njega |

Config se menja **samo preko USB-a** ([UPUTSTVO_BUILD_I_UPIS.md](UPUTSTVO_BUILD_I_UPIS.md)).
OTA ga nikad ne menja.

### 3.4 Na uređaju (firmware)

- Uređaj već mora da radi na C++ verziji (prvi put se upisuje preko USB-a).
- `rolled_back` i `ota_last_invalid` postoje od `2026-12-14_05`. Uređaj na starijoj
  verziji se i dalje uredno vraća, ali to ne prijavljuje porukom; vidi se samo po boot
  `diag`-u sa starom verzijom.

---

## 4. Korak po korak

### 4.1 Proveri šta je sada na uređaju

```powershell
python tools\ota_send.py --watch 120
```

Prati sve poruke uređaja 2 min. Periodični `diag` (na 10 min) i boot `diag` pokazuju `fw`.
Brže: komanda `ping` ([OTA_KOMANDE.md, odeljak 5](OTA_KOMANDE.md#5-komanda-ping)).
Zapiši trenutnu verziju: nova mora biti veća.

### 4.2 Izmeni kod i podigni verziju

U `CMakeLists.txt`:

```cmake
set(PROJECT_VER "2026-12-20_01")
```

Pravila:
- tačno oblik `YYYY-MM-DD_NN`, inače `make_release.py` odbija;
- **veća od verzije na uređaju**, inače uređaj javi `up_to_date` i ništa ne radi;
- **nikad ponovo isti broj za drugačiji kod.** Iskorišćeni brojevi ostaju iskorišćeni,
  i kad je izdanje povučeno. Npr. `2026-12-14_04`, `_06` i `_07` bile su test slike za
  povratak; uređaj koji ih je odbacio pamti ih kao neispravne (`ota_last_invalid`).

Commit-uj izmenu koda kao i obično (sa novom verzijom u istom ili posebnom commit-u).

### 4.3 Build

```powershell
.\tools\build.ps1 -Target esp32s3
```

Na kraju mora da piše `Project build complete`, bez `warning:` i `error:`. Za ESP32
devkit `-Target esp32` (OTA za devkit još nije proveren na ploči).

Preporučeno, ako je menjana logika: testovi u emulatoru, `.\tools\run_tests_qemu.ps1`.

**Ako je menjan `sdkconfig.defaults`:** build folder već ima svoj `sdkconfig`, u kome je
svaka opcija upisana, i ona isključena (`# CONFIG_... is not set`). Takav red ima prednost
nad `sdkconfig.defaults`, pa nova opcija bude **tiho zanemarena**: build prođe, a slika je
bez nje. Pre build-a zato sačuvaj i obriši `sdkconfig` iz build foldera, pa uporedi novi sa
starim. Razlika treba da bude samo ono što si menjao:

```powershell
Copy-Item build-esp32s3\sdkconfig $env:TEMP\sdkconfig.old
Remove-Item build-esp32s3\sdkconfig
.\tools\build.ps1 -Target esp32s3
Compare-Object (Get-Content $env:TEMP\sdkconfig.old) (Get-Content build-esp32s3\sdkconfig)
```

(Provereno 2026-12-17 sa `CONFIG_MQTT_REPORT_DELETED_MESSAGES` za `2026-12-17_09`.)

### 4.4 Napravi OTA paket

```powershell
python tools\make_release.py build-esp32s3 --base-url https://raw.githubusercontent.com/ddaniel88/pengy/refs/heads/develop/pengy_c/releases
```

Skripta:
- pročita čip i verziju **iz same slike** (ne iz imena fajla);
- napravi `releases\esp32s3\pengy_c-esp32s3-<verzija>.bin` i `releases\esp32s3\manifest.json`;
- ispiše manifest. Proveri `version` i da `url` počinje sa `--base-url`.

`--base-url` mora da se poklapa sa `ota.manifest_url` na uređaju (isti repozitorijum,
grana i putanja, bez `/{chip}/manifest.json`).

### 4.5 Sačuvaj `.elf`

```powershell
New-Item -ItemType Directory -Force ..\c3_mini\deploy\elf | Out-Null
Copy-Item build-esp32s3\pengy_c.elf ..\c3_mini\deploy\elf\pengy_c-esp32s3-2026-12-20_01.elf
```

Ako nova verzija padne, boot `diag` donosi adrese iz programa (`crash.backtrace`). One se
prevode u funkcije i linije samo `.elf` fajlom **te iste verzije**; sa drugom verzijom
pokazuju pogrešna mesta (videti 6.3). `.elf` je velik i ne ide u Git; `c3_mini\deploy\`
je u `.gitignore`.

### 4.6 Objavi (commit i push)

```powershell
git add releases\esp32s3\manifest.json
git add -f releases\esp32s3\pengy_c-esp32s3-2026-12-20_01.bin
git status
git commit -m "Release C++ firmware 2026-12-20_01 (esp32s3)"
git push origin develop
```

- `-f` je potreban jer `.gitignore` ignoriše `*.bin`.
- U `git status` treba da budu samo ta dva fajla (i eventualno tvoja izmena koda). Nikad
  `config\device\config.json`.
- `.bin` ne sadrži lozinke ni token (config nije u slici). Ako hoćeš da se uveriš, potraži
  u `.bin` lozinku iz config-a; ne sme se naći.

### 4.7 Proveri da je javno dostupno

```powershell
python tools\ota_send.py
```

Bez `--send` alat ništa ne šalje. Proverava:
- da javni manifest postoji (inače 404: repozitorijum privatan, pogrešna adresa ili push nije prošao);
- da se javni i lokalni manifest poklapaju (`version`, `size`, `sha256`, `url`);
- da javni `.bin` ima tačnu veličinu i SHA-256.

`raw.githubusercontent.com` kešira fajlove do 5 minuta. Ako javni manifest pokazuje staru
verziju, sačekaj par minuta i ponovi. **Ne šalji OTA dok provera ne prođe.**

### 4.8 Prvo jedan uređaj

Prvo pošalji jednom uređaju (najbolje onom koji je pri ruci, sa USB-om). Tek kad tamo stigne
`confirmed` i uređaj radi bar 10–30 min, šalji ostalima, jednom po jednom.

### 4.9 Pošalji i prati

```powershell
python tools\ota_send.py --send
```

- Komanda ide na `<base_topic>/<uid>/cmd`, QoS 1, **bez retain-a**.
- Alat prati `ota_status`, boot `diag` i `status` dok ne stigne konačan odgovor ili ne
  istekne `--timeout` (podrazumevano 900 s, što pokriva i 600 s probnog boot-a).
- Sa `--log ota.jsonl` sve primljene poruke idu i u fajl (komande nikad).
- Izlazni kod: 0 za `confirmed` ili `up_to_date`, 1 za sve ostalo.

Očekivani tok i vremena (izmereno na Ricu):

| Vreme od slanja | Poruka | Značenje |
| --- | --- | --- |
| ~1 s | `accepted` | OTA task je pokrenut |
| ~1 s | `downloading` + nova verzija | manifest je ispravan i verzija je veća |
| 3–15 s | `rebooting` | slika je preuzeta, proverena i postavljena; restart za 3 s |
| +4 s | (serijski log) `trial boot of <verzija>` | nova verzija radi na probu |
| +25 s | `status offline`, `status online` | broker je zatvorio staru vezu i prihvatio novu |
| +25 s | boot `diag`: nova `fw`, drugi slot, `ota_state: pending_verify` | |
| +35 s | `confirmed` | gotovo |

### 4.10 Posle uspeha

- Prati uređaj još bar 10 min: minuti stižu, periodični `diag` (na 10 min) nema novih
  prekida ni grešaka senzora.
- Sledeći boot `diag` (posle bilo kog restarta) treba da ima `ota_state: valid`.
- Upiši izdanje u [README, Dnevnik provera](../README.md#dnevnik-provera).

---

## 5. Odgovori uređaja i šta znače

Svi stižu na `<base_topic>/<uid>/ota_status`, nisu retained. Polja: `status`,
`request_id`, `detail` (kad postoji), `fw` (verzija koja **trenutno radi**), `chip`, `ts`.

| `status` | Kada | `detail` | Šta uraditi |
| --- | --- | --- | --- |
| `accepted` | odmah | — | čekaj |
| `up_to_date` | verzija u manifestu nije veća od trenutne | verzija iz manifesta | ništa; ili podigni `PROJECT_VER` i ponovi izdanje |
| `downloading` | počinje preuzimanje | nova verzija | čekaj |
| `rebooting` | slika proverena, restart za 3 s | nova verzija | čekaj ~35 s na `confirmed` |
| `confirmed` | posle restarta, nova verzija potvrđena | nova verzija | gotovo (4.10) |
| `rolled_back` | posle restarta radi stara verzija | odbijena verzija | 6.3 |
| `failed` | greška pre restarta; stara verzija radi dalje | razlog | 6.2 |
| `rejected` | odbijeno odmah | `no_manifest_url`, `trial_pending`, `busy`, `no_memory` | 6.1 |

**Nikakav odgovor** znači da uređaj komandu nije prihvatio: pogrešan token,
`ota_enabled: false`, retained poruka, uređaj offline, ili komanda nije stigla na pravi
topic. Uređaj to namerno ne prijavljuje (videti 6.4).

---

## 6. Kad nešto pođe po zlu

### 6.1 `rejected`

| `detail` | Uzrok | Rešenje |
| --- | --- | --- |
| `no_manifest_url` | config nema `ota.manifest_url` | dodaj ga preko USB-a (3.3) |
| `trial_pending` | uređaj je upravo u probnom boot-u prethodne verzije | sačekaj `confirmed` ili `rolled_back` (najviše 10 min), pa ponovi |
| `busy` | OTA već radi | sačekaj kraj |
| `no_memory` | task nije mogao da se napravi | pošalji `reboot` ([OTA_KOMANDE.md, 4](OTA_KOMANDE.md#4-komanda-reboot)), pa ponovi |

### 6.2 `failed`

Uređaj ostaje na staroj verziji, bez restarta, i radi dalje.

| `detail` | Uzrok | Rešenje |
| --- | --- | --- |
| `manifest_http_404` | manifest ne postoji javno | repozitorijum privatan, push nije prošao, pogrešan `manifest_url` ili `--base-url`; proveri `python tools\ota_send.py` |
| `manifest_http_<drugi kod>`, `manifest_connect` | GitHub nedostupan, DNS, internet uređaja | ponovi kasnije |
| `manifest_json`, `manifest_too_large`, `manifest_read` | manifest oštećen ili nije JSON | napravi ga ponovo sa `make_release.py` |
| `manifest_device_type`, `manifest_chip` | manifest nije za `pengy-c` ili za ovaj čip | `make_release.py` sa pravim build folderom (`build-esp32s3` za S3) |
| `manifest_version`, `manifest_url`, `manifest_size`, `manifest_sha256` | neispravno polje u manifestu (npr. `http://` umesto `https://`) | ne menjaj manifest ručno; napravi ga ponovo |
| `download_begin`, `download_incomplete` | prekid veze tokom preuzimanja | ponovi; ako se ponavlja, proveri Wi-Fi signal (`rssi` u `diag`) |
| `image_version_mismatch` | verzija u slici nije ista kao u manifestu | manifest i `.bin` iz različitih build-ova; ponovi 4.3–4.6 |
| `size_mismatch`, `sha256_mismatch` | preuzeti fajl nije onaj iz manifesta | najčešće keš: manifest nov, `.bin` star (ili obrnuto); sačekaj 5 min, proveri 4.7, ponovi |
| `image_too_large` | slika veća od slota | ne bi trebalo da se desi (S3: 4 MB, ESP32: 1,8 MB) |
| `image_invalid`, `no_ota_partition` | slika nije ispravna za ovaj čip ili particije | proveri da je build za pravi čip |

Ako OTA traje duže od 15 min, uređaj se sam restartuje i ostaje na staroj verziji.

### 6.3 `rolled_back`

Nova verzija se pokrenula, ali se nije potvrdila, pa radi stara. `detail` je odbijena
verzija, a boot `diag` ima `ota_last_invalid` sa istom verzijom. Mogući uzroci:

| Šta se vidi u boot `diag`-u stare verzije | Uzrok |
| --- | --- |
| `crash` (task, pc, backtrace) | nova verzija je pala |
| bez `crash`, povratak ~10 min posle `rebooting` | nova verzija je radila, ali nije uspela da pošalje boot `diag` (MQTT, TLS, config, glavna petlja) |
| bez `crash`, povratak brzo | restart ili nestanak struje tokom probe |

**Dekodiranje pada:** adrese iz `crash.backtrace` pripadaju **odbijenoj** verziji
(`ota_last_invalid`), a ne verziji `fw` koja poruku šalje:

```powershell
. C:\Espressif\tools\Microsoft.v5.5.6.PowerShell_profile.ps1
xtensa-esp32s3-elf-addr2line -pfiaC -e ..\c3_mini\deploy\elf\pengy_c-esp32s3-<odbijena verzija>.elf <adrese iz backtrace>
```

Provereno 2026-12-14: pad test verzije `_07` sa njenim `.elf` pokazuje tačno
`app_main` (`main.cpp`), a sa `.elf` verzije `_05` besmisleno mesto (`uart_module_disable`).
Za ESP32 devkit: `xtensa-esp32-elf-addr2line`.

Posle `rolled_back`:
1. ne šalji istu verziju ponovo; ispravi kod;
2. nova ispravka dobija **novi, veći broj** (4.2);
3. ako je problem u konfiguraciji uređaja, a ne u kodu, isprobaj verziju na ploči preko USB-a.

`ota_last_invalid` ostaje u svakom boot `diag`-u dok sledeći OTA ne prepiše taj slot. To
je samo informacija, ne greška.

### 6.4 Nema nikakvog odgovora

Redom proveri:
1. Uređaj je online: retained `status` je `online`, sveže poruke stižu
   (`python tools\ota_send.py --watch 120`).
2. Config koji koristiš je **tog** uređaja (isti `uid`, `base_topic`, token).
3. Komanda nije retained (alat nikad ne šalje retained).
4. `security.ota_enabled` nije `false`.
5. Probaj `ping` ([OTA_KOMANDE.md, 5](OTA_KOMANDE.md#5-komanda-ping)): ako ni on ne
   odgovara, problem je veza ili token, ne OTA.

### 6.5 Uređaj se ne javlja posle `rebooting`

Sačekaj 10–12 min: ako nova verzija ne može da se poveže, posle 600 s se vraća stara i
javlja `rolled_back`. Ako se ni posle toga ne javi, problem nije u novoj verziji (napajanje,
Wi-Fi, broker); proveri na licu mesta ili preko USB-a (`.\tools\build.ps1 -Target esp32s3
-Port COMx -Monitor`).

---

## 7. Kako se vratiti na staru verziju

Uređaj prihvata samo **veću** verziju, pa se „nazad“ ne ide starim brojem. Postupak:

1. vrati kod (`git revert` problematičnog commit-a, ili checkout starog koda);
2. podigni `PROJECT_VER` na **novi, veći** broj;
3. uradi ceo postupak iz odeljka 4.

Stara slika iz `releases\` se ne može ponovo poslati, jer je njena verzija manja od
trenutne.

Ako je manifest greškom objavljen za lošu verziju, a još nijedan uređaj nije dobio OTA:
vrati prethodni `manifest.json` iz Git-a (`git checkout <prethodni commit> --
releases\esp32s3\manifest.json`), obriši loš `.bin` (`git rm`), commit i push. Uređaji
koji su već na toj verziji ostaju na njoj dok ne dobiju veću.

---

## 8. Test povratka (rollback)

Pre važne promene (npr. nova ESP-IDF verzija, promena particija ili MQTT-a) dobro je
proveriti da povratak radi. Radi se na uređaju pri ruci, sa USB-om.

Uređaj mora prvo da bude na **ispravnoj** verziji koja podržava `rolled_back` (npr. tek
izdatoj). Zatim se pravi test slika sa većim brojem i namernom greškom:

| Scenario | Izmena (samo lokalno, **nikad commit**) | Očekivano |
| --- | --- | --- |
| nema potvrde | u `main/main.cpp`, u glavnoj petlji, zakomentarisati `send_boot_diag(now);` | slika radi normalno (minuti stižu), posle 600 s povratak, `rolled_back` |
| pad pri startu | u `main/main.cpp`, kao prvi red `app_main`: `abort();` | pad za ~1 s, odmah povratak (jedan restart, bez petlje), boot `diag` sa `crash`, `rolled_back` |

Postupak:
1. izmeni kod, podigni `PROJECT_VER` (npr. `2026-12-20_02`);
2. build u **zaseban** folder, da ne pomeša pravi build:
   ```powershell
   . C:\Espressif\tools\Microsoft.v5.5.6.PowerShell_profile.ps1
   idf.py -B build-rollback-test -DIDF_TARGET=esp32s3 -DSDKCONFIG=build-rollback-test/sdkconfig build
   ```
3. **odmah vrati kod**: `git checkout -- main/main.cpp CMakeLists.txt`;
4. `python tools\make_release.py build-rollback-test --base-url ...`, commit (u poruci
   napiši da je test slika i koja je izmena), push, `python tools\ota_send.py --send`;
5. **čim uređaj preuzme sliku** (`rebooting`), povuci je: vrati prethodni manifest i
   obriši test `.bin` (odeljak 7, drugi deo), commit, push. Nijedan drugi uređaj ne sme da
   je dobije;
6. sačekaj `rolled_back` (alat prati do 900 s).

Napomena za scenario „pad pri startu“: test slika je mnogo manja od prave (kompajler izbaci
sav kod posle `abort()`), pa boot `diag` stare verzije pokaže `reset_reason: software`
umesto `panic`. Kod prave verzije koja padne piše `panic`. Pad se vidi po `crash` i po
`rolled_back`.

---

## 9. Bezbednost

- **Token** daje pravo na OTA, `reboot` i `sps30_diag`. Nikad ga ne kucaj u komandnu liniju
  (ostaje u istoriji), ne lepi u dokumente i ne šalji porukama. Alat ga čita iz config-a i
  ne ispisuje ga.
- **Nikad retained komanda.** C++ ignoriše retained komande, ali MicroPython uređaji ih
  izvršavaju pri svakom povezivanju.
- **Javni repozitorijum:** sve što se push-uje vidi ceo svet. Config sa lozinkama nikad ne
  ide u Git; `.bin` ih ne sadrži.
- **Stare tajne u istoriji:** u istoriji repozitorijuma (`c3_mini/config.json`) postoje
  Wi-Fi lozinka, MQTT lozinka i OTA token. Dok se ne promene, svako ko čita istoriju može
  da šalje komande uređajima. Videti [LISTA_ZADATAKA.md, D1](LISTA_ZADATAKA.md#d1-tajne-i-configjson-).
- **Backend** trenutno upisuje i `cmd` poruke, sa tokenom, u tabelu `RawMqttMessages`
  ([LISTA_ZADATAKA.md, C4](LISTA_ZADATAKA.md#c4-backend-čuva-komande-sa-tokenom-)).
- Manifest i `.bin` se preuzimaju preko HTTPS-a sa proverom sertifikata, a uređaj proverava
  veličinu, SHA-256 i verziju u samoj slici. Slika nije potpisana: ko može da push-uje u
  repozitorijum i zna token, može da pošalje bilo koji firmware.

---

## 10. Bez alata: ručno slanje

Ako `tools\ota_send.py` ne može da se koristi, komanda se može poslati bilo kojim MQTT
klijentom (npr. `mosquitto_pub`, MQTT Explorer):

- topic: `<base_topic>/<uid>/cmd` (npr. `pengy/rs/dimitrovgrad/pengy-wifi-rico-3e42/cmd`);
- poruka: `{"op":"ota","token":"<security.ota_token>","request_id":"ota-2026-12-20-01"}`;
- QoS 1, **bez retain-a**;
- pre slanja se pretplati na `<base_topic>/<uid>/#` da vidiš odgovore.

Primeri za `mosquitto_pub`/`mosquitto_sub`: [OTA_KOMANDE.md, odeljak 8.1](OTA_KOMANDE.md#81-mosquitto_pub-hivemq-tls).

`c3_mini/tools/rico_mqtt.py --action ota --send` takođe šalje ispravnu OTA komandu, ali
njegov `--action watch` puca na prvoj poruci koja nije JSON (`status` = `online`), pa za
praćenje C++ uređaja koristi `python tools\ota_send.py --watch <sekundi>`.
