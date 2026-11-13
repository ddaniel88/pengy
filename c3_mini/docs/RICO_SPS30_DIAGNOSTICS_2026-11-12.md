# Rico SPS30 — dijagnostička priprema 2026-11-12

**Naknadna isporuka istog dana:** korisnik je odobrio objavu i Rico OTA.
`2026-11-12_06` je objavljen i potvrđen na Ricu, sa prvim stvarnim SPS30
izveštajem. [Isporuka i rezultati](RICO_OTA_DEPLOYMENT_2026-11-12.md).
Donji navodi „nije objavljeno / nije ažuriran“ opisuju stanje pripreme pre
tog odobrenja; aktuelno stanje daje navedeni zapis.

## Nalaz

Rico nije ažuriran ovim radom. Niske PM vrednosti uz dim su prijavljen simptom;
uzrok i fizička tačnost još nisu utvrđeni. Nema korekcionog faktora niti
proglašavanja senzora pokvarenim.

Pregledani su SPS30 drajver, sampling, PM validacija, MQTT, maintenance, OTA,
boot i stvarni lokalni Rico `.03` paket. Lokalni Rico config i
`../kowalski_20261110/package/config.json` imaju isti S3 profil, SPS30/BME280 i
sampling: 10 uzoraka, razmak 2 s u kodu, trim=true, agg_window=10. Ovo nije
novo očitavanje konfiguracija udaljenih uređaja. Korisnik potvrđuje PM porast
na Kowalskom, što ne predstavlja referentno merenje Rica u isto vreme/mesto.

Drajver ne resetuje SPS30 pri inicijalizaciji: šalje START pri prvom merenju
nove instance. Reinicijalizacija posle grešaka može ponovo poslati START.
Čita deset float vrednosti i proverava CRC svakog polja; za redovna merenja
koristi prve četiri. CRC-neispravno PM polje odbacuje uzorak. Jedno PM polje
van 0..1000/NaN/Inf odbacuje ceo PM ciklus, bez zamenske nule. Validna nula
ostaje validna. `/minute` sadrži trimovani prosek tih uzoraka, `/agg` i SC
dalje proseke. Nema faktora koji stalno visoke valjane vrednosti pretvara u
niske. CRC izbor uzoraka može promeniti prosek; učestalost grešaka na Ricu
još nije poznata. Nesinhronizovana redovna čitanja mogu vratiti poslednji
uzorak; DATA READY se sada posebno proverava u ciljanoj dijagnostici.

## Dijagnostika

Primarni izvor: [Sensirion SPS30 datasheet v2.0](https://sensirion.com/file/datasheet_sps30),
odeljci 4.4 i 6.3. I²C verzija je major/minor firmware-a. Status D206 podržan
je od 2.2; stariji/neočitan modul se ne proglašava pokvarenim. Bitovi su
SPEED=21, LASER=5, FAN=4; čuva se i ceo sirovi uint32, uključujući rezervisane
bitove. Status 0 nije potvrda fizičke tačnosti. Tipičnu veličinu čestica pre
firmware-a 2.0 ne tumačiti kao podržano merenje.

Prvo `observe` čita verziju D100, proizvod D002, serijski broj D033 i podržani
status, bez STOP/RESET/cleaning komandi. Ako je potreban START 0010, sledi
čekanje 30 s kroz glavnu petlju. DATA READY 0202 prethodi čitanju 0300.
Po fazi se čuva do deset novih okvira, uz najviše 20 pokušaja spremnosti na
2 s i rok 120 s. Rok se proverava pri narednom prolasku glavne petlje;
postojeće mrežne i meteo operacije mogu odložiti taj prolazak.

`sps30_probe.py` radi kratke korake, bez dugog sleep-a, taska ili nove retry
petlje. Dok je aktivan, SPS30 redovni PM sampling pauzira; ispravni meteo
podaci mogu da se šalju. Probe uzorci ne ulaze u produkcione minute,
agregate, SC proseke ili minutni RAM buffer. PM minut tokom testa može izostati.
WDT, mreža, OTA i LED ostaju u glavnoj petlji. Postojeći BME sampling i dalje
može trajati oko 20 s. `sps30_service.py` prati aktuelni drajver i posle
normalne reinicijalizacije; izostanak PM-a tokom probe-a ne pokreće reinit.

Tek posle uspešnog slanja početnog report-a dozvoljen je jednokratni
`restart`: STOP 0104, 100 ms čekanja u petlji, START i nova provera. Tek posle
slanja njegovog report-a dozvoljen je zaseban `reset`: D304 resetuje SPS30,
ne ESP32, pa se merenje ponovo pokreće. Status se beleži pre resetovanja.
Nema fan cleaning-a niti brisanja statusa. Intervencije se ne ponavljaju na boot-u.

## Komande i rezultati

Topic: `pengy/rs/dimitrovgrad/pengy-wifi-rico-3e42/cmd`.

```json
{"op":"sps30_diag","action":"observe","test_id":"rico-20261112-a","seq":1,"token":"<iz lokalnog configa>"}
```

Alat čita token iz lokalnog configa, proverava UID i koristi poseban nasumični
MQTT client ID. Podrazumevano prikazuje plan; `--send` šalje QoS1/retain=false
i čeka PUBACK. Token ne treba pisati u komandnu liniju ili logove.

```powershell
# Prijem, u posebnom terminalu; može i pre nadogradnje:
python -u tools/rico_mqtt.py --config config.json --device pengy-wifi-rico-3e42 --action watch --seconds 300 --send --log deploy/rico-watch.jsonl
# Tek po potvrdi novog firmware-a na Ricu:
python -u tools/rico_mqtt.py --config config.json --device pengy-wifi-rico-3e42 --action observe --test-id rico-20261112-a --seq 1 --send
```

Report je na postojećem `/diag`, označen uređajem, firmware-om, `test_id` i
fazom, u `sensor_diagnostics.Sps30Sensor`:

- `info`: identitet/verzija, početni/krajnji sirovi i dekodirani status,
  izvršene komande i tipovi grešaka;
- `ready`: spremni/nespremni/neuspešni upiti; `ready_crc_errors` je CRC podskup;
- `raw_all`: PM1, PM2.5, PM4, PM10, NC0.5, NC1, NC2.5, NC4, NC10, size_um;
  `crc_bad_all_fields` prati isti redosled;
- `samples.raw_pm`: iste PM vrednosti i prihvatanje, pre filtriranja;
  `samples.result`: prosek upravo te grupe po postojećem trim/opseg pravilu;
- `samples`: validni uzorci, CRC i read greške, min/max, greške po PM polju i
  odbacivanje celog ciklusa. CRC-neispravno polje je null, NaN/Inf su tekst.

`command_failed`, `timeout`, `cancelled` i `refused` su zasebni ishodi;
`complete` znači završen postupak, ne potvrđenu ispravnost senzora. Odsutan
senzor daje `result:null`, a ne čist vazduh. Jedan report slot ima najviše
tri pokušaja slanja na 30 s, bez retain-a. Postojeći mrežni omotač može
neuspeo diag upisati u već ograničen fajl buffer. Uspešan publish je mrežni
upis, ne nezavisna potvrda da je operator pročitao report.

Posle pregleda report-a moguće je promeniti `--action` u `restart` i seq u 2,
zatim eventualno `reset` sa seq 3. Ne raditi intervencije samo zato što postoje.
`cancel` sa istim test ID-jem i novim seq prekida test; normalan rad se i bez
njega nastavlja posle završetka/isteka. Posle reboot-a prvo ide novi `observe`.

Seq je strogo rastući za uređaj, preko svih testova i boot-ova. Upisuje se
pre prihvatanja u `sps30_command.json`. Duplikati i retained SPS30 komande se
odbijaju. Oštećen/neupisiv dnevnik odbija akciju. Jedan restart/reset dozvoljen
je po posmatranju. Neispravan token, seq i retained odbijanje ne šalju report.
Stare `ota`/`reboot` komande nemaju ovu SPS30 zaštitu: slati bez retain-a.

Visoki raw PM i nizak rezultat traže pregled CRC izbora/trimovanja. Niski raw
PM sa dobrim CRC-om usmeravaju na protok, optiku, napajanje i stvarni aerosol,
bez dokaza koji uzrok važi. Potrebno je i poređenje na istom mestu/vremenu;
različiti gradovi nisu referentni par.

## OTA zaštita i granice

Novi updater zahteva HTTP 200, size/SHA-256, dozvoljene putanje, uređaj,
verziju, ograničen manifest i prostor; svi fajlovi se preuzimaju pre aktivacije.
HTTP socket timeout je 15 s, WDT se hrani pri napredovanju. Ovo nije ukupni
rok za DNS/ceo paket. OTA je sinhron: privremeno pauzira merenje/slanje;
restart gubi minutni RAM buffer, dok fajl buffer ostaje.

`ota_recovery.py` zapisuje plan pre aktivacije, vraća celu grupu na grešku i
pri boot-u oporavlja prekinutu aktivaciju. Novododati fajlovi se uklanjaju.
`boot.py` radi recovery pre aplikacije. Probna verzija ima najviše dva boot-a,
sa WDT 120 s. Tek diag publish na komandnom brokeru, komandna pretplata i
30 s rada omogućavaju potvrdu. PM nije uslov. Komandni/publish put dele istu
MQTT konekciju. To nije potvrda dugoročne stabilnosti ili svih budućih OTA.
Vraća se prethodna aplikacija sa OTA, bez posebnog debug programa.
Ako petlja radi ali nema potvrđene MQTT veze, nepotvrđeni trial se resetuje
posle 180 s; i taj slučaj ulazi u ograničenje od dva probna boot-a. Nakon
potvrde ovaj rok se više ne primenjuje na kasnije mrežne prekide. Ta grana je
testirana simulacijom; namerno neispravna sintaksa i watchdog recovery jesu
provereni na stvarnoj rezervnoj ploči.

Kasniji paketi ne menjaju boot/recovery/config/buffer/runtime dnevnike i
moraju sadržati verzionisan main.py. Nema config-only update-a, proizvoljnog
brisanja fajlova ili OTA zamene MicroPython runtime-a.

**Prva aktivacija kroz Ricov stari updater i dalje nema transakcijski recovery.**
Novi kod ne menja već učitani stari updater. Ako aktivacija završi i novi boot
krene, recovery usvaja završeni paket i može ga vratiti posle loših boot-ova.
Prekid napajanja/WDT pre tog mesta može ostaviti mešovite fajlove i izgubljen
OTA. Sam `.bak` nije garancija; uspeh na rezervnoj ploči ne uklanja taj rizik.

## Paket za pregled — još nije objavljen

ZIP: `deploy/rico-sps30-2026-11-12_06/rico-sps30-2026-11-12_06.zip`.
Manifest: `deploy/rico-sps30-2026-11-12_06/package/manifest.json`.
Verzija `2026-11-12_06`, 14 firmware fajlova, **122621 bajtova**.
Manifest SHA-256:
`1d145267c8a579cc3669832a4dbac5806c7b9a8543e3cb3920cad3dbeea37377`.
Config, tokeni, buffer i runtime state nisu uključeni. Uključene su nove
senzorske/OTA zavisnosti; recovery ide prvi, boot drugi, main poslednji.
Redosled smanjuje neke prozore, ne uklanja rizik prvog prelaska.

Pripremljeni URL-ovi koriste GitHub tag `rico-sps30-2026-11-12_06` i putanju
`ota/releases/rico-sps30-2026-11-12_06/`. **Tag/paket/manifest nisu objavljeni.**
Pre slanja treba objaviti baš te bajtove, proveriti URL-ove/hash-eve i postaviti
manifest na Ricovu postojeću putanju `C3mini-SEN55/ota/latest/manifest.json`.
Stari updater ignoriše URL iz MQTT payload-a. Pre toga potvrditi aktuelnu
verziju iz `/diag`. Ne forsirati upisom runtime state-a. Root
`ota_manifest.json` je stari razvojni primer i nije paket za slanje.

```powershell
# Konkretna OTA komanda za pregled — ovo ne šalje ništa:
python -u tools/rico_mqtt.py --config config.json --device pengy-wifi-rico-3e42 --action ota
# Stvarni zahtev tek posle pregleda/odobrenja objave; NIJE izvršen na Ricu:
python -u tools/rico_mqtt.py --config config.json --device pengy-wifi-rico-3e42 --action ota --send
```

## Provere i ponavljanje lokalnog testa

**84/84 host testova prolazi**. Simulirani su CRC/status, stare verzije,
NaN/Inf, isti raw/prosek, odsutan senzor, rokovi, faze intervencija,
duplikati/retained/token/seq, promena drajvera, HTTP/hash/size greške,
nadogradnje, prekidi aktivacionih rename tačaka i neuspešni boot-ovi.
To nisu SPS30 hardverska merenja ili fizički prekidi napajanja.

Rezervna S3: UID `1cdbd45c00f8`, 16 MB flash, 8 MB PSRAM. Po korisnikovom
odobrenju obrisana bez bekapa. MicroPython 1.19.1 → Rico runtime 1.27.0
Octal-SPIRAM, flash hash proveren. COM10 → COM11 bootloader → COM12 runtime;
drugi portovi nisu otvarani. Test UID `pengy-lab-sps30-00f8`, zaseban hardverski
MQTT client ID; host alati imaju nasumične ID-jeve. Wi-Fi preuzet iz lokalnog
backend configa samo za test, bez izmene backenda. SC isključen. Poseban test
UID odvaja topike unutar brokerski dozvoljenog base topic-a.

Dokazi: ignorisani `deploy/sps30-lab-2026-11-12/events.jsonl`,
`serial-authorized.log`, `host-tests-final.log` i `http/` manifesti. Bez SPS30 potvrđeni
su mreža/MQTT uprkos ENODEV, `.03` → `.01`, `.01` → `.02` uz započet probe,
`.02` → `.03` i report `lab-absence/command_failed` bez zamenskih PM nula.
Završni [laboratorijski zapis](RICO_SPS30_LAB_2026-11-12.md) navodi i lošu
`.04`, automatski povratak na `.03`, ispravan OTA na `.05` i konačnu `.06`.
Loša `.04` je isključivo u lab `http/bad-boot/`, van Rico ZIP-a.

Za ponavljanje koristiti `prepare_sps30_local_test.py` (odvojen output/config),
`build_rico_diagnostic_release.py` (nov prazan output po paketu),
`monitor_sps30_lab.py` i `rico_mqtt.py`. Ne koristiti root pun upload za Rico:
uključuje config. Posle pripreme proveriti UID, sačuvati odobrene config bajtove,
posmatrati oba naredna boot-a i proveriti sledeći OTA iz nove verzije.

Predlog commit poruke: `Add bounded SPS30 diagnostics and recoverable OTA trials`.
