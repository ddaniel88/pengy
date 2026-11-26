# Kowalski — sirovi SPS30 odgovor, 2026-11-13

**Naknadno stanje:** paket je objavljen, ali tri OTA zahteva i jedna posebno
odobrena MQTT obnova nisu dali potvrdu nove verzije. Poslednja potvrđena verzija
je `.03`; PM se vratio tokom rada. Zajednički latest vraćen na prethodni
sadržaj, USB trenutno nije dostupan. [Stvarna isporuka i dokazi](KOWALSKI_OTA_ATTEMPT_2026-11-13.md).
Donji opisi neobjavljenog paketa odnose se na fazu pripreme.

## Zadatak i granica dokaza

Korisnik prijavljuje `pengy-wifi-kowalski-a9a4`, firmware `2026-11-06_03`:
13.11.2026. od 09:17 Europe/Belgrade (08:17 UTC), PM2.5 oko 3 → skoro
909 µg/m³, zatim PM nestaje, meteo/MQTT nastavljaju. Ranije i >10000 sa
spontanim povratkom. Ovo je prijava, ne očitan sirovi odgovor iz tog događaja.
Kowalski nema pretpostavljenu Ricovu novu dijagnostiku.

Pripremljena verzija `2026-11-13_01` polazi od proverenog Ricovog `.07`
OTA/recovery i komandnog observe servisa. Nije poslata na Kowalskog.
Nema promene masene PM formule, trimovanja, broja uzoraka ili intervala.
`sensors/pm_validation.py` je bajt-po-bajt isti kao produkcioni `.03`.
Config nije OTA sadržaj. Nevalidni PM nikada nije regularno merenje.

## Snimanje

`sensors/sps30_capture.py` se automatski vezuje samo za Kowalski UID i izolovani
lab UID `pengy-lab-sps30-00f8`; ne traži izmenu konfiguracije. Rico UID nije
uključen. Singleton opstaje pri postojećoj reinicijalizaciji senzora posle tri
PM neuspeha; ESP32 restart ga briše. Totals su od početka tog boota, `starts`
broji uspešne START komande. Čuvanje je RAM-only, nema flash dnevnika sirovina.

Za svaki postojeći produkcioni read dodaje se jedno čitanje DATA READY
(`0202`, 3 bajta). Beleže se sirovi READY bajtovi, njegov CRC, bool ili greška.
READY=false ili READY greška **ne menjaju** staru produkcionu politiku: drajver
i dalje čita poslednje vrednosti, kao `.03`. Ovo omogućuje razlikovanje
nedostatka novih podataka bez menjanja izbora uzoraka. READY i merenje su dva
uzastopna I²C odgovora; senzor može da ažurira podatke između njih.

Odmah po `readfrom(0x69, 60)` pravi se `bytes()` kopija, pre parsera. Dokaz se
zatim pretvara u hex sa svim CRC bajtovima pre filtriranja/usrednjavanja.
Originalni odgovor nije deljeni mutable buffer. Nema dodatnog čitanja merenja
za dijagnostiku. Isti zapis nosi:

- redni read i cycle, monotoni `ticks_ms`, `sensor_unix` (MicroPython epoch 2000);
- raw hex, stvarnu dužinu, dvadeset pojedinačnih CRC rezultata i ukupni CRC;
- svih deset vrednosti koje je dekodirao stvarni drajver; CRC-loše polje je
  `null`, NaN/Inf su stringovi da JSON ostane ispravan;
- `accepted`, razlog `accepted`, `pm_crc`, `pm_invalid_or_range`, `short_frame`
  ili `read_error`. Pri prihvaćenoj PM grupi loš CRC brojčane koncentracije ne
  menja PM prihvatanje; ostaje vidljiv u `crc_words`/`crc_ok`;
- PM trace ciklusa sa razlogom i accepted zastavicom, konačni rezultat, minute
  timestamp i stvarno normalizovana PM polja pre slanja. Pri prekoračenju jednog
  uzorka drugi valjani uzorci tog ciklusa ostaju u trace-u, ali ceo PM rezultat
  je `null` i `minute_pm` je prazan.

Redosled `fields` / `units`:

| Indeks | Polje | Jedinica |
| --- | --- | --- |
| 0..3 | PM1, PM2.5, PM4, PM10 masene koncentracije | µg/m³ (`ug/m3`) |
| 4..8 | PM0.5, PM1, PM2.5, PM4, PM10 brojčane koncentracije | #/cm³ |
| 9 | tipična veličina čestica | µm (`um`) |

`valid` broji PM-prihvaćene uzorke; `range` uključuje vanopsežne i nekonačne PM;
`crc` broji odgovore sa makar jednim lošim CRC među svih 20 reči; `read_errors`
obuhvata nepotpune odgovore i read izuzetke. Posebno su `no_new_data` i
`ready_errors`, brojač ciklusa/START-ova i publish/suppressed brojači. Kategorije
se mogu preklapati (npr. validan PM uz loš ancillary CRC).

Najviše tri puna primera i 16 PM trace redova po ciklusu. Odbačeni imaju
prednost nad dobrim; zadržava se raniji važniji čekajući ciklus dok se može
poslati. Najviše jedan pokušaj report-a u 60 s, normalni primer najviše jednom
u 600 s. Aktivni i jedan čekajući ciklus imaju ograničene liste; kratka veza ka
upravo završenom ciklusu služi pridruživanju minute izlaza pre reinit-a. Nema
neograničenog reda. Veći konfigurisan broj uzoraka označava `trace_truncated`.

Izlaz je isključivo `<base_topic>/pengy-wifi-kowalski-a9a4/sps30_raw`, na
komandnom brokeru, retain=false. Nema offline buffera/replay-a tih poruka;
postojeći MQTT timeout/retry i cooldown ostaju. `from_flush=True` ovde samo
sprečava upis dijagnostike u offline buffer. Greška slanja se broji, nova
prilika dolazi iz sledećeg ciklusa. PC posmatrač mora raditi unapred.
`/minute`, `/agg`, SC i postojeći `/diag` zadržavaju svoje uloge.

## Provera zvaničnog protokola

Primarni izvor: [Sensirion SPS30 datasheet v2.0, June 2023](https://sensirion.com/file/datasheet_sps30),
§4.3, §6.2, §6.3.1–4 i tabela 8. START `0010 0300 AC` bira big-endian IEEE754
float, ne integer `0500`. Float odgovor je 60 bajtova: svaka dva data bajta
prati CRC-8 (poly 0x31, init 0xFF, bez refleksije/XOR-a). Posle izbacivanja
svakog trećeg bajta ostaje 40 bajtova, deset float32 u gornjem redosledu.
Integer format bi imao 30 bajtova i tipičnu veličinu u nm; nije izabran.
Nema deljenja masenih koncentracija ili korekcionog faktora.

Sadašnji parser pravilno spaja `[0:2]+[3:5]` po polju, proverava oba CRC-a i
koristi `>f`. Dužina različita od 60 baca grešku pre indeksiranja; ne dopunjava
se nulama niti lepi sa sledećim odgovorom. CRC greška masenog polja izostavlja
taj uzorak. DATA READY resetuje čitanje merenja; po specifikaciji se sme ignorisati
pri nesinhronizovanom čitanju. Dodata dijagnostika to staro ponašanje čuva.

## Inicijalizacija, akumulatori i tajming

Boot/factory ne šalju SPS30 RESET `D304`, STOP `0104`, CLEAN `5607` niti promenu
intervala automatskog čišćenja. Prvo produkciono merenje šalje START float
formata i postojeće čekanje 1 s. Posle postojeće reinit politike ponavlja se
START; to nije softverski RESET senzora. Izvor ne upravlja SPS30 napajanjem;
bez fizičkog opažanja ne može se potvrditi da napajanje ostaje stabilno pri
ESP32 restartu. Interni već podešeni automatski cleaning senzor može sam
izvršiti; paket ga ne pokreće, ne isključuje i ne menja interval.

Nema novih sleep-ova, taskova ili tajmera. READY dodaje kratak I²C write/read
po uzorku; pakovanje dokaza malo povećava CPU/RAM. Dodatni rate-limited MQTT
publish koristi postojeće blokirajuće mrežne granice; WDT se hrani pre/posle.
Postojeća sampling čekanja i watchdog timeout ostaju. RAM buffere briše ESP32
restart kao i ranije. OTA/recovery fajlovi prenose se neizmenjeni iz `.07`.

SPS30 `samples` i `rejected_pm` nastaju iznova pri svakom pozivu; nema prenosa
uzoraka iz prethodnog ciklusa. MQTT agregat proseči dostupne vrednosti po polju
i prazni listu posle prozora. Ako je jedan raniji validni PM bio 909, a zatim
PM nedostaje, tekući agregat može legitimno sadržati 909 na osnovu tog jednog
minuta; ne dodaje nule i ne ponavlja prethodni PM kao nove uzorke. Sledeći
prozor bez PM-a nema PM. SC ima odvojene sume i brojače po polju, oba se prazne
pri zamrzavanju prozora, a pending retry čuva ranije zamrznuti prosek. Meteo
nastavlja samostalno. Ova pravila nisu menjana.

## Paket i prikupljanje

Lokalni release: `deploy/kowalski-sps30-2026-11-13_01/package/`.
Manifest je config-free **bootstrap** za stari `.03` updater: uključuje boot i
root recovery. Prva stara višefajlna aktivacija još nema garanciju oporavka pri
prekidu usred nje; buduće transakcije koriste provereni novi recovery. Kasniji
obični paketi ne menjaju boot/recovery/config/runtime dnevnike. Manifest nosi
stvarne verzije, veličine i SHA-256. Za ovaj bootstrap potrebno je 15 fajlova.

**Paket nije objavljen. Ne slati OTA komandu pre objavljivanja i ponovne javne
provere svih hash-eva.** Artefakti su pripremljeni za release granu
`kowalski-sps30-2026-11-13_01` na postojećem GitHub repozitorijumu. Kowalskijev
sačuvani config koristi `latest` na grani `C3mini-SEN55`, putanja
`ota/latest/manifest.json`. Stari `main.py` ne koristi manifest URL iz MQTT
payload-a. Zato pregledani manifest mora biti postavljen na tu konfigurisanu
putanju pre komande; to je zajednička latest putanja, nije promena configa.

Lokalni `kowalski.local.json` je kopija stvarno instalirane konfiguracije od
10.11, isključivo za autentifikaciju alata. Nikada nije deo paketa/ZIP-a.
Ako je korisnik od tada menjao pristupne podatke, koristiti njegov aktuelni
config. Posmatrač u posebnom PowerShell prozoru, iz korena projekta:

```powershell
python -u tools/kowalski_capture.py watch --seconds 3600 --send
```

Posle objavljivanja, tačna OTA komanda (bez `--send` je samo plan):

```powershell
python -u tools/kowalski_capture.py ota --send
```

Namenski host alat pre OTA slanja proverava da javni manifest na putanji iz
configa ima **tačno pregledani SHA-256**, pa proverava veličinu/hash svih 15
javnih artefakata. Pri neslaganju ne šalje MQTT komandu. Bez `--send` nema
mreže ni izmene uređaja. To sprečava da komanda slučajno pokupi Ricov trenutno
objavljen paket sa zajedničke `latest` putanje. Sam alat ne objavljuje paket.

Nije potrebna `observe` komanda za raw capture. Ostaviti proizvodno merenje da
uhvati anomaliju. Pre početnog report-a ne slati restart/reset/clean. Potvrditi
nov non-retained `.01` boot, minute/meteo, komandnu vezu i `/sps30_raw`.
Ako se anomalija izgubi posle OTA, ograničeno snimanje ostaje aktivno do sledeće
pojave. Za duži PC prijem ponoviti watch sa dužim `--seconds`; log se dopisuje.
Tokeni/komandni topic-i se ne zapisuju u watch log.

Nezavisno dekodiranje istih uhvaćenih paketa i provera ciklusnog obračuna:

```powershell
python -B tools/decode_sps30_capture.py deploy/kowalski-sps30-2026-11-13_01/kowalski-live.jsonl --output deploy/kowalski-sps30-2026-11-13_01/decoded.json
```

PC dekoder nema import drajvera: CRC računa polinomskim deljenjem, globalno
izbacuje CRC bajtove i IEEE754 računa iz znaka/eksponenta/mantise bez
`struct.unpack`. Poredi svih deset vrednosti, READY CRC/value i iz kompletnog
trace-a ponovo računa trim/prosek i poredi sa stvarnim minute PM izlazom.
Tolerancija 2e-7 služi ograničenom broju JSON cifara na MicroPython-u.
Prikazuje `trace_complete=false` kada dokazi nisu dovoljni za ceo obračun.

## Zaključak koji se može izvesti

- Veliki PM u punom 60-bajtnom CRC-ispravnom odgovoru, potvrđen nezavisnim PC
  dekoderom: broj je već u digitalnom SPS30 odgovoru. To ne potvrđuje fizičku
  tačnost koncentracije niti razdvaja optiku, napajanje i internu obradu senzora.
- Isti raw, ali neslaganje uređaja i PC-a: problem parsiranja/formata/prenosa
  dokaza zahteva dalje poređenje; proveriti CRC i format pre zaključka.
- Sirovi i dekodirani uzorci ispravni, a rezultat/normalizovani minute izlaz
  odstupa od ponovljenog obračuna: problem u obradi uzoraka/izlazu.
- Bez uhvaćene anomalije, uz CRC/read greške ili nepotpun trace ne proglašavati
  uzrok. Početni događaj od 09:17 se ne može retroaktivno rekonstruisati sa `.03`.

## Završene provere i preostalo

- **98/98 host testova**, i u radnom izvoru i na tačnim OTA artefaktima položenim
  preko stvarno instalirane Kowalski `.03` osnove. Postojeći OTA transaction,
  hash/download failure, rollback, bad-boot i trial-health testovi ostaju.
- Stvarna rezervna COM12 S3, fizički UID `1cdbd45c00f8`, lab config UID potvrđen
  pre pisanja. Vraćeni isti `.03` aplikacioni fajlovi uz lab config bez izmene;
  zatim **stvarni stari-updater bootstrap OTA → `2026-11-13_01`**.
- Prvi pokušaj nije mogao do sandbox HTTP servera: manifest download failed,
  bez početka aktivacije. Posle dostupnog test servera drugi zahtev preuzeo je
  svih 15 fajlova, restartovao i prijavio novi non-retained boot i periodični
  MQTT; komandna pretplata potvrđena je serijski.
- Svih 15 fajlova posle OTA očitano i SHA-256/sintaksno provereno na ploči;
  `ota_state` je idle, current version `.01`; lab config **bajt-po-bajt isti**.
  Novi `/sps30_raw` topic potvrđen je i stvarnim MQTT prijemom bez senzora
  (prazan ciklus pri neuspehu START-a, nije dokaz o SPS30 hardveru).
- Na istom MicroPython-u simulirani odgovori 3/909, 4/12000, nula,
  nepotpun odgovor i read greška. Nema fizičkog I²C-a u toj simulaciji.
  Dobijena četiri izveštaja nezavisno dekodirana na PC-u: **0 neslaganja**
  svih polja/CRC/READY/PM odluka/proseka/normalizovanog minute izlaza.
- Bajt-po-bajt provereni neizmenjeni Ricovi boot/recovery/OTA-state/manager,
  probe/service i maintenance fajlovi; PM filter isti kao `.03`.
- Host OTA komanda proverena u dry-run-u. Njena javna provera lokalno testirana
  sa tačnim byte-ovima i pogrešnim manifestom (odbijen). Nije slata Kowalskom.

Paket: **15 fajlova, 133872 bajta**, manifest SHA-256:
`a92120a91fb63c65de44a7edf8547c71c8237a8a7c21b645fe0029da72e72246`.
ZIP sadrži samo package direktorijum bez configa/host logova.

Dokazi u release folderu: `artifact-host-tests.log`, `final-host-tests.log`,
`integrity.json`, `lab-legacy.json`, `lab-ota-serial.log`, `lab-live.jsonl`,
`lab-verification.json`, `lab-simulated.jsonl`, `lab-independent-decoded.json`.
Privremeni HTTP server i posmatrači su zaustavljeni, prethodni lab manifest
vraćen; rezervna ploča nastavlja novi normalni firmware. Kowalski nije menjan.

**Još nedostaje:** objavljivanje pregledanog paketa, stvarni Kowalski OTA i
CRC-ispravan sirovi SPS30 odgovor baš tokom anomalije. Tek tada se može
odgovoriti gde nastaju veliki brojevi. Simulacija potvrđuje instrumentaciju,
ne uzrok terenskog kvara ili dugoročnu stabilnost.
