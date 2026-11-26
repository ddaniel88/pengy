# Kowalski — objedinjeni .04 USB upgrade i SPS30 nalaz

Izvršeno 13.11.2026. na korisnikov zahtev: dijagnostika i novi OTA idu zajedno.
Korisnik je priključio Kowalskog na **COM14**, potvrdio da se čuje SPS30
ventilator i izričito dozvolio jedno opciono čišćenje. Nije korišćen COM12
rezervne ploče niti drugi serijski portovi.

## Paket i stvarna isporuka

### Naknadna prijava i provera na terenu

Korisnik je posle vraćanja uređaja u rad prijavio ponovo netačnih 200+ µg/m³.
Pasivna MQTT provera 13.11.2026. od 14:52 po Beogradu potvrđuje `.04`, idle
OTA bez pending verzije ili greške, poslednji retained agregat PM2.5
374.75128 i **nov non-retained minut PM2.5 285.1003 µg/m³**. Povratak simptoma
znači da čišćenje nije trajno rešilo problem. Nijedna nova cleaning/reset/OTA
komanda nije poslata pri ovoj proveri. Dokazi su u
`deploy/kowalski-combined-2026-11-13_04/kowalski-returned-field.jsonl`.

Postojeći filter 0..1000 namerno propušta konačne vrednosti 200..400; on
proverava broj i granice, ne fizičku tačnost senzora. Nije promenjen prag niti
uveden faktor.

U istoj pasivnoj proveri stigao je novi raw ciklus 43 sa tri puna 60-bajtna
primera, READY=true, svih 20 CRC reči ispravno. Nezavisni PC dekoder daje
PM2.5 **298.116119, 299.436523, 299.000824 µg/m³**, isto kao uređaj. PC provera
svih deset dekodiranih uzoraka ciklusa i postojeće trim aritmetike daje
297.58337, a stvarni isti MQTT minut 297.58336 µg/m³; razlika je u granicama
JSON/float preciznosti. Nema CRC/decode/odluka/aritmetika neslaganja.
`kowalski-returned-field-decoded.json` čuva rezultat nezavisne provere.

Dakle i sadašnji opseg 200+ već postoji u digitalnom SPS30 odgovoru, bez
uvećanja u dekodiranju/usrednjavanju. Ovo ne dokazuje fizičku tačnost niti
razdvaja hardverski/senzorski/naponski uzrok. Tokom nove sesije do ciklusa43:
430 prihvaćenih čitanja, 0 CRC/read/READY grešaka, 0 overrange, START brojač1.
Host watcher je zatvoren posle snimka; ograničeni firmware capture ostaje.

### Proverena instalacija

- Potvrđeni fizički UID `9c139eaba9a4`, config UID
  `pengy-wifi-kowalski-a9a4`, S3 profil i MicroPython epoch 2000.
- Izvorni `main.py` na uređaju prijavljivao je `2026-11-06_03`.
- Objedinjeni paket **`2026-11-13_04`**, 15 Python fajlova / 140927 bajtova.
  Manifest SHA-256:
  `1938f9f7cd374a7ad9183a3e12ec54e9634d6cd213189bbe5c1a4c67cb77875d`.
- 13 runtime fajlova identično je fizički provereno na lab `.04`; boot/recovery
  su ista neizmenjena proverena osnova. Nema nove firmware izmene pri pakovanju.
- **126 host testova prolazi nad tačnim payload-om i zamrznutim installer-om**,
  uključujući novu regresiju stvarno zatečene stare OTA oznake.
- Pre upisa napravljen je svež, ponovo hash-proveren bekap svih **42 fajla**.
  Stari config/state/manifest/.ota dokazi sačuvani su privatno.
- Svih 15 staged fajlova očitano je i kompajlirano na MicroPython-u, zatim
  transakciono aktivirano. Aktivni hash-evi i config byte-identičnost provereni
  su pre jednog traženog ESP32 restarta. Nema erase-a ili runtime .bin upisa.
- Stigao je nov non-retained `.04` boot, zatim `/ota_status: confirmed`.
  Periodični `/diag.ota` sada pokazuje `current_version: 2026-11-13_04`,
  `state: idle`, bez pending verzije i greške. To je učinila sama aplikacija
  posle stvarne trial provere; nije ručno prepisan runtime state.
- Potvrđeni su novi `/minute`, `/agg` i zasebni `/sps30_raw` izveštaji.
  Prvi novi agregat od 10 minuta sadrži meteo, jer su dotadašnji PM ciklusi
  pravilno odbijeni. Posle čišćenja stigli su redovni PM/meteo minuti.

Konfiguracija, PM račun i filter 0..1000 ostali su očuvani. Nova verzija ima
OTA request ID/status/pinned URL/hash i postojeći oporavak. Novi paket nije
objavljen na GitHub niti je menjana shared latest putanja. Rico nije menjan.

## Zašto prethodni stari OTA nije mogao prihvatiti paket

Pre USB upisa očitani su stvarni `ota_state.json` i poslednji preuzeti manifest:

- state je bio idle, bez greške, ali `current_version` je bio **`test-ota-1`**;
- lokalni `ota_manifest.json` bio je sadržinski jednak stvarno pokušanom
  `2026-11-13_01` manifestu.

Dakle, uređaj je imao preuzeti ciljni manifest. Stari updater poredi verzije
kao tekst i `"2026-11-13_01" <= "test-ota-1"` je tačno. To je konkretna blokada
prihvatanja datumske verzije; ta grana starog koda ne postavlja `last_error`,
što odgovara zatečenom stanju. Ne tvrdimo da imamo serijski zapis svakog starog
MQTT zahteva, ali prethodni manifest i state sada daju neposredan dokaz ove
prepreke. Nova stvarna trial potvrda ispravno je uskladila verziju na `.04`.

## Početni snimak bez SPS30 intervencija

Pre update-a, dok je aktivni `.03` drajver još bio u RAM-u, uhvaćena su **tri
puna 60-bajtna odgovora** sa svim CRC bajtovima i DATA READY odgovorom. Nije
slata START/STOP/RESET/CLEAN komanda iz te probe. Byte/hex kopija napravljena je
pre parsiranja. Nezavisni PC dekoder daje isti rezultat za svih deset polja.

Sva tri: READY=true, svih 20 CRC reči ispravno, PM2.5 približno
2.082960 / 2.134295 / 2.194827 µg/m³. Odgovarajući PM10 je
2.082958 / 2.134293 / 2.194825 µg/m³. To pokazuje da skoro jednake vrednosti
već postoje u digitalnom SPS30 odgovoru, a ne nastaju kopiranjem PM kanala.

Posle ESP32 update restarta inicijalizacija šalje postojeći START float
formata. Nije slat SPS30 reset. Kontinuitet fizičkog napajanja nije nezavisno
meren; korisnik je prijavio rad ventilatora. Postojeći sensor reinit tokom
odbijenih ciklusa može ponoviti START, što broji `starts`; nije dodat novi
retry, senzor reset ili korekcioni faktor.

## Uhvaćena anomalija u produkcionom raw capture-u

Posle `.04` boota jedan kompletan CRC-ispravan odgovor sadrži:

| Kanal | Nezavisno dekodirana vrednost, µg/m³ |
| --- | --- |
| PM1 | 1073.323486328125 |
| PM2.5 | 1134.9996337890625 |
| PM4 | 1135.00048828125 |
| PM10 | 1134.9989013671875 |

READY je true, dužina 60, svih 20 CRC reči ispravno. PC IEEE754/CRC
implementacija je nezavisna od drajvera. Kasniji sačuvani odgovori takođe daju
visoke PM vrednosti; u proverenim report-ima nema decoder/arithmetic mismatch-a.
Ceo pogođeni PM ciklus je odbijen i nije poslat kao regularna PM vrednost.
Meteo MQTT nastavlja. Ovo potvrđuje pravilno resetovanje ciklusnih uzoraka i
granice filtera: visoki uzorci nisu trimovanjem pretvoreni u prihvaćen prosek.

**Zaključak koji dokazi podržavaju: veliki brojevi već su u digitalnom SPS30
odgovoru; ne nastaju u parseru ili kasnijem usrednjavanju.** CRC ne dokazuje
fizičku tačnost koncentracije i ne razdvaja optiku/prljavštinu/napajanje od
interne obrade senzora. Za taj fizički uzrok još nema dovoljno dokaza.

## Jedno odobreno čišćenje, tek posle dokaza

Tek nakon početnih i više novih anomalnih raw snimaka poslati su observe seq 1
i **jedan clean seq 2**, isti test ID `kowalski-clean-20261113`. Observe je prvo
potpuno završen i primljen. Nisu slati restart/reset/cancel ili clear-status,
nije menjan automatski interval. Sledeći komandni seq mora biti **veći od 2**.

SPS30 firmware 2.2, product `00080000`, automatski cleaning interval 604800 s.
Status pre/posle obe probe 0; status nije brisan. Clean report potvrđuje jednu
poslatu cleaning komandu i 40000 ms cleaning/stabilization čekanja.

| Proba | Novi uzorci | PM2.5 min..max, µg/m³ | Dijagnostički aritmetički prosek |
| --- | --- | --- | --- |
| Observe pre clean-a | 10 READY, svi CRC-ispravni | 2291.438..4965.710 | 3691.6813 |
| Posle clean-a i stabilizacije | 10 READY, svi CRC-ispravni | 3.579065..5.403293 | 4.56580388 |

Prvi prosek je samo naknadni dijagnostički opis nevalidnih očitavanja,
**nije regularno merenje**. Pre clean-a prihvaćeno 0/10, posle 10/10.
Zatim su stigli normalni MQTT minuti: PM2.5 3.61268732, pa 2.7891788 µg/m³;
PM10 4.2201776, pa 3.2376472 µg/m³. Kanali tada jasno nisu identični.

Simptom je nestao u ovom kratkom prozoru posle čišćenja. Ne proglašavati trajnu
popravku ili tačan fizički uzrok: ranije su se očitavanja i spontano vraćala.
Ograničeni firmware raw capture ostaje aktivan za sledeću pojavu. Probe uzorci
nisu ušli u produkcione proseke.

## Lokacije dokaza i paketa

`deploy/kowalski-combined-2026-11-13_04/` sadrži:

- `kowalski-combined-2026-11-13_04-usb-kit.zip` — allowlist arhiva bez privatnih
  configa, backup-a ili logova; `usb-kit-review.json` sa hash-om ZIP-a.
- `preflight.json`, `old-ota-state-finding.json` — stvarno prethodno stanje.
- `pre-update-sps30.json`, `pre-update-independent.json` — početna tri odgovora.
- `kowalski-live.jsonl`, `overrange-evidence.json`, `kowalski-independent-decoded.json`
  i `deployment-summary.json` — MQTT i nezavisni odgovori.
- `cleaning-result.json` — obe potpune probe/sažeci, bez tokena.
- `combined-host-tests.log` — 126 testova.
- `usb-kit/deploy/kowalski-combined-2026-11-13_04/usb-installs/20261113T115641_780063Z/`
  — svež privatni bekap i `install.json` sa potvrdom hash-eva/configa.

Ne ponavljati USB upgrade, cleaning ili OTA kao isti dijagnostički korak bez
novog razloga. Sledeće korisno je normalan rad i novi raw snimak ako se simptom
ponovi, uz zapis koliko dugo je rad bio posmatran. Host posmatrač nije trajni
servis; konačno trajanje snimanja je u JSONL vremenskim oznakama.
