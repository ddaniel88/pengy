# Pengy — kontekst za agente

## Ova izdvojena kopija: OTA grana — 2026-11-13

- Grana `codex/ota-stability`, lokalni razvojni `2026-11-13_04`.
  [Promene i dokazi](docs/OTA_STABILITY_2026-11-13.md). 125 host testova i prava
  lab OTA serija `.01 → .02 → .03 → .04`, uključujući odbijanje pogrešnog
  manifest hash-a, isti request ID do confirmed-a, config nepromenjen.
- COM12 lab sada `.04`, identitet 1cdbd45c00f8/pengy-lab-sps30-00f8; nije
  produkcioni Kowalski. Proizvodni uređaji i shared latest nisu dirani.
- Glavni checkout i Kowalski USB paket ostaju `.01`. Ne prepisivati ga ovim
  draftom. Ovaj izvor je izdvojena radna kopija za granu, nije aktivni develop.
- Nova komanda opciono prihvata device/request_id/manifest_url/manifest_sha256;
  override zahteva tačan UID i hash. Retained OTA odbijen. Pratiti /ota_status
  i OTA metapodatke /diag, ne poistovećivati PUBACK sa potvrđenim update-om.

## Kowalski spreman USB upgrade / PM kanali — 2026-11-13

- [USB postupak](docs/KOWALSKI_USB_UPGRADE_2026-11-13.md),
  [pregled PM2.5/PM10](docs/SPS30_PM25_PM10_REVIEW_2026-11-13.md).
- Nije nađeno mešanje kanala u stvarnom `.03` drajveru niti `.01` paketu;
  različiti kanali provereni do SC/MQTT agregacije. Sensirion navodi procenu
  PM4/PM10 iz manjih frakcija; slični kanali sami nisu dokaz kvara ili tačnosti.
- Firmware ostaje neizmenjeni `2026-11-13_01`; 109 host testova. USB postupak
  fizički proveren na lab COM12 (`.01 → .01`), config identičan, svih 15 hash-eva
  i compile prolaze, pravi trial automatski potvrđen (journal uklonjen).
- Kada korisnik poveže pravi Kowalski, izabrati njegov stvarni port i koristiti
  `python -u tools/upgrade_kowalski_usb.py --port COMx --apply` (bez `--lab`).
  Skripta proverava fiksni fizički/config UID, pravi svež privatan bekap svih
  fajlova, prenosi samo manifestovane fajlove i čuva config/filter/runtime.
  Ne koristiti opšti `upload.ps1`, ne raditi erase/reflash MicroPython-a.
- Native S3 USB koristi standardni mpremote transport; CH343/UART ne menja
  DTR/RTS na otvaranju. Aktivacija na labu trajala je 10.229 s; host timeout 60 s.
  Plan bez uređaja: `python tools/upgrade_kowalski_usb.py`.
- Portable `deploy/kowalski-sps30-2026-11-13_01/kowalski-sps30-2026-11-13_01-usb-kit.zip`
  nema config/lozinke/logove. Kowalski u ovoj pripremi nije kontaktiran.

## Kowalski stvarni OTA pokušaj — 2026-11-13

- [Stvarno stanje](docs/KOWALSKI_OTA_ATTEMPT_2026-11-13.md): `.01` paket je
  objavljen/javno proveren, ali nadogradnja Kowalskog nije potvrđena. Poslednji
  potvrđeni firmware `.03`, nema novog boota ili raw-a. Tri OTA zahteva i jedna
  posebno odobrena obnova MQTT sesije nisu doveli do potvrde. Ne ponavljati
  nasumično. Korisnik kaže USB sada nije dostupan; potreban serijski nalaz.
- Shared latest vraćen na prethodni sadržaj; zasebna release grana ostaje.
  Radna grana/indeks nisu menjani. Nema SPS30 reset/clean/observe/reboot komandi.
- PM se tokom praćenja vratio, 725 → 384 µg/m³, uz `.03` i bez novog boota.
  To nije dokaz OTA uspeha ili uzroka. Host MQTT posmatrač je zaustavljen.

## Kowalski raw capture — 2026-11-13

- [Paket, testovi i komande](docs/KOWALSKI_SPS30_CAPTURE_2026-11-13.md).
- Lokalni `2026-11-13_01`, 98 host testova, stvarni bootstrap `.03` na lab
  COM12 i četiri MicroPython simulacije nezavisno dekodirane na PC-u. Kowalski
  nije nadograđen; paket nije objavljen. Lab ostaje na `.01`, config sačuvan.
- Capture automatski samo za Kowalski/lab UID, bez config promene. Raw ide
  `/sps30_raw`, najviše 3 puna primera/16 PM redova po ciklusu, ograničenje
  60 s za anomalije/600 s za normalne, bez offline reda. PM račun/filter isti.
- Ne pokretati clean/reset/restart pre prvog snimka. Boot šalje START, ne
  SPS30 RESET. Koristiti `tools/kowalski_capture.py ota --send`: pre slanja
  proverava tačan javni manifest i sve artefakte; stari `.03` ignoriše URL iz
  MQTT komande i koristi zajednički configured latest. Detalji u dokumentu.

Ovaj direktorijum sadrži MicroPython firmware za Pengy, uređaj za merenje kvaliteta
vazduha. Naziv `c3_mini` ne određuje aktivnu ploču: proveriti `config.json` i
`boards/selector.py`. Pri dokumentovanju 2026-10-28 lokalna konfiguracija bira
ESP32-S3 N16R8 sa SPS30 i BME280.

## Pročitati pre rada

- [Pregled i mapa koda](docs/PENGY_CONTEXT.md)
- [Istorija, odluke i izvori iz razgovora](docs/HISTORY_AND_DECISIONS.md)
- [Problemi, lokalne izmene i sledeći koraci](docs/ISSUES_AND_NEXT_STEPS.md)

## Način rada

- Prednost imaju stabilan rad na uređaju i male, obrazložene izmene.
- Najpre utvrditi konkretan problem; ne dodavati zaštite, retry slojeve i refaktore
  za hipotetičke kvarove. Ako se problem više ne ponavlja, posmatranje može biti
  bolji sledeći korak od dodatnog koda.
- Odvojiti potvrđenu grešku, hipotezu, predlog, lokalnu implementaciju i proveru na
  uređaju. Prolazak testova na računaru nije potvrda terenske stabilnosti.
- Pre izmena pročitati odgovarajući kod. Raniji odgovor iz chata nije dokaz da je
  predloženi kod zaista primenjen ili da je problem rešen.
- Objasniti uticaj na tajming, watchdog, slanje, buffer i OTA kada ga izmena ima.
- Sačuvati korisnikove postojeće izmene. Lozinke, tokene i druge pristupne podatke
  iz konfiguracije ne prepisivati u dokumentaciju, primere ili logove.
- Posle značajne izmene osvežiti odgovarajući dokument i zapisati šta je provereno.
- Pri svakoj izmeni izvršnog firmware-a ažurirati `FIRMWARE_VERSION` u `main.py`
  na novu oznaku `YYYY-MM-DD_NN`; za više izmena istog dana povećati sufiks.
  Izmene samo dokumentacije ne zahtevaju novu firmware verziju. Pre OTA isporuke
  uskladiti manifest sa stvarnim fajlovima, verzijom, veličinama i hash vrednostima;
  ne prepisivati runtime OTA stanje kao zamenu za novu verziju.
- PM politika korisnika: ako je makar jedno prisutno PM polje izvan 0..1000 µg/m³
  ili nije ispravan konačan broj, izostaviti celu PM grupu iz tog merenja za
  MQTT i Sensor.Community, uključujući proseke i buffer. Ne ograničavati vrednost
  na 1000 i ne menjati je nulom. Ispravna meteo polja mogu da se šalju; 0 i 1000
  su uključene granice. Nula sama po sebi nije dokaz greške senzora.

## Važne tehničke razlike

- `net/mqtt_client.py` koristi lokalni `umqtt/simple.py`; `connect()` prima
  `timeout`. Zadržati eksplicitni `client.connect(timeout=sock_timeout)`.
- HTTP TCP probe koristi drugi socket i ne postavlja timeout stvarnom POST-u.
- Boot dijagnostika kombinuje reset razlog i prethodnu RTC oznaku sa metrikama
  iz novog pokretanja. `last_stage_ms` nije trajanje poziva niti prethodni uptime.
- Kod `1` u standardnom MicroPython ESP32 portu obuhvata power-on i brownout;
  kod `3` je watchdog. Ne zaključivati da je svaki reset mrežni zastoj.
- ESP-IDF/C PostgreSQL eksperiment iz ranijih razgovora je zaseban pravac rada;
  njegov izvor nije pronađen u ovom direktorijumu.
- LED raspored koristi fiksni UTC iz `config.led`, bez automatskog letnjeg/zimskog
  vremena. Zadržati proveru u postojećoj petlji, bez novih tajmera, čekanja ili
  mrežnih poziva radi LED-a.

## Lokalna provera

Iz ovog direktorijuma: `python -B -m unittest discover -s tests -v`.
Testovi koriste simulirane socket-e; ne zahtevaju uređaj ni mrežu.
Prenos preko `tools/upload.ps1` menja fajlove na uređaju, uključujući lokalni
`config.json`; ne mešati to sa pokretanjem lokalnih testova.

## Rico SPS30 dijagnostika — 2026-11-12

- [Implementacija, paket, komande i OTA granice](docs/RICO_SPS30_DIAGNOSTICS_2026-11-12.md).
- `sps30_diag` MQTT komanda ne traži promenu configa. Prvo `observe`; zasebni
  `restart`, zatim `reset`, samo posle poslatih izveštaja. `cancel` prekida.
  Od `.07` postoji zaseban jednokratni `clean` posle poslatog observe-a;
  interval automatskog čišćenja se samo čita. Status se ne briše.
- Potrebni su OTA token, retain=false, test ID i trajno rastući seq.
  `sps30_command.json` je runtime dnevnik, nikada OTA sadržaj.
- Tokom probe-a pauzira PM sampling tog senzora. Probe uzorci ne ulaze u
  produkcione proseke. Service prati trenutnu instancu drajvera i posle reinit-a.
- Boot poziva root `ota_recovery.py` pre aplikacije. Novi updater koristi
  `ota_transaction.json`; trial potvrđuje tek uz komandnu pretplatu, diag
  publish i 30 s rada. PM nije uslov. Kasniji paketi ne menjaju boot/recovery,
  config ili runtime dnevnike. Početni `--bootstrap` je samo za stari updater:
  prva stara aktivacija i dalje nema garantovan recovery od prekida.
- `tools/rico_mqtt.py` bez `--send` samo prikazuje plan. Ne koristiti Rico UID
  za laboratorijsku ploču i ne logovati tokene. Korisnik je zatim izričito
  odobrio Rico deploy: `.06` je objavljen i potvrđen na Ricu. Izvršen je samo
  početni observe (seq 1), bez senzorskih intervencija; sledeći seq mora biti
  veći od 1. [Stvarna isporuka i nalaz](docs/RICO_OTA_DEPLOYMENT_2026-11-12.md).
- Rezervna S3 je odobrena za brisanje/lokalne OTA testove: COM12, hardverski
  UID `1cdbd45c00f8`, test UID `pengy-lab-sps30-00f8`. SPS30 nije priključen;
  ovo nije potvrda njegovog hardvera. 88 host testova prolazi.
- Korisnik potvrđuje zajedničko isključivanje napajanja ESP32/SPS30 bez promene
  PM-a: ne ponavljati reset kao isti dijagnostički korak. Odobrio je jednokratno
  čišćenje; [postupak i nalaz](docs/RICO_SPS30_CLEANING_2026-11-12.md).
- `.07` je zatim potvrđen na Ricu; izvršeni observe seq 2 i jedan clean seq 3.
  Automatski interval 604800 s, status 0, po deset novih CRC-ispravnih uzoraka:
  PM2.5 pre 3.56, posle 3.45 µg/m³, bez vidljive promene simptoma. Normalan
  PM/meteo minut se vratio. Sledeći seq >3; nema razloga za automatsko ponavljanje.
