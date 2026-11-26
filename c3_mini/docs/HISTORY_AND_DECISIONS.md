# Pengy — istorija, odluke i izvori

## Dopuna 2026-11-13: Skipper C3 pokušaji i korisnikova pauza

Kopirana22 originalna COM15 fajla u `c3_mini_mamut`, bez arhive/hash provere;
bekap dalje nije menjan. Novi izolovani Skipper UID `pengy-wifi-skipper-08e8`,
samo SEN55/HiveMQ, SC off. Zbog C3 kompajlerskog MemoryError-a korišćen je
mpy-cross1.26.1 i postojeći MicroPython1.26.1, bez .bin/erase-a.
Četiri aktivirane probe `.05`–`.08` nisu dobile potvrđen HiveMQ runtime:
TLS RSA/X509/malloc greške ostaju, uprkos GC-u i smanjenju aplikacije.
SEN55 čitanje i odvojene TLS probe rade; 136 host testova prolazi.
Korisnik je zaustavio pokušaje i ostavio mogućnost prelaska na S3.
Host posmatrači su zatvoreni; konačni `.08` rollback nije posle pauze očitan.
[Izveštaj](IZVESTAJ_KOWALSKI_SKIPPER_2026-11-13.md).

## Dopuna 2026-11-13: stvarni objedinjeni Kowalski USB i jedno čišćenje

Korisnik je zatražio zajednički `.04` paket, priključio Kowalskog na COM14 i
dozvolio opciono čišćenje. Pre restarta sačuvana tri puna SPS30 odgovora bez
intervencija. Zatečena OTA oznaka `test-ota-1` i prethodni `.01` manifest daju
konkretan razlog blokiranog starog poređenja verzija. USB: bekap42, fajlovi15,
hash/compile/config i stvarni boot/trial/kanali potvrđeni. Raw je uhvatio >1000
već u CRC-ispravnom SPS30 odgovoru, PC se poklapa. Tek potom observe1/clean2;
novi uzorci pali sa 2291..4966 na 3.58..5.40, normalni PM minuti se vratili.
[Dokazi i granice](KOWALSKI_COMBINED_DEPLOYMENT_2026-11-13.md). Nema tvrdnje
o trajnom rešenju ili potvrđenom fizičkom uzroku; sledeći seq >2.

## Dopuna 2026-11-13: izričito pamćenje i odvojena OTA grana

Korisnik traži pamćenje prethodne USB pripreme i unapređenje OTA na novoj grani.
Kontekst je upisan u trajnu memoriju. Lokalna `codex/ota-stability` ima izdvojeni
izvor i razvojni `.04`: prijem/rezultati komande, request ID, pinned manifest
override bez shared latest, retained/busy/trial guard i legacy boot zaštita.
125 host testova, prava lab OTA serija i završni hash/config/compile/trial
prolaze. COM12 ostaje na `.04`; glavni develop i pripremljeni Kowalski `.01`
paket nisu menjani. Nema novog GitHub ili produkcionog deploy-a.

## Dopuna 2026-11-13: USB priprema i odvojena sumnja u PM kanale

Korisnik će kasnije povezati Kowalskog USB-om i želi da tada ostane samo
firmware upgrade. Traži zasebnu proveru skoro jednakih PM2.5/PM10. Pregledani
zvanični Sensirion protokol, C drajver i specification statement: PM10 je
senzorska procena; naš `.03` i `.01` pravilno razdvajaju kanale. Dodati testovi
namerno različitih kanala i bezbedan USB postupak sa svežim bekapom i pravom
recovery transakcijom. 109 host testova, stvarna `.01 → .01` USB proba na
rezervnoj S3, byte-identičan config i automatski potvrđen trial. Firmware
paket nije menjan, Kowalski nije kontaktiran.
[Detalji](KOWALSKI_USB_UPGRADE_2026-11-13.md).

## Dopuna 2026-11-13: odobrena stvarna isporuka, bez potvrde nadogradnje

Korisnik je odobrio objavljivanje konkretnog paketa i OTA, zatim i jednu
MQTT obnovu native client ID-jem. Javni paket/hash-evi provereni; tri OTA
zahteva nisu dala novi boot/.01/raw. Zajednički latest vraćen, izvor/config
Kowalskog nisu dirani preko USB-a. PM se vratio na `.03`, 725 → 384; uzrok
neutvrđen bez raw-a. Korisnik kaže da USB sada nije dostupan.
[Dokazi i ograničenja](KOWALSKI_OTA_ATTEMPT_2026-11-13.md).

## Dopuna 2026-11-13: Kowalski skok i nestanak PM-a

Korisnik prijavljuje `.03` na Kowalskom: od 09:17 lokalno PM2.5 oko 3 → 909,
zatim PM nedostaje uz normalan meteo/MQTT, ranije i >10000 sa spontanim oporavkom.
Traži raw odgovor sa CRC pre parsera, istovetno PC dekodiranje, bez promene PM
računa/faktora i bez clean/reset pre početnog snimanja. Odobrena rezervna COM12
S3 bez senzora. Pripremljen/testiran `.01` od 13.11, stvarni lab bootstrap sa
`.03`, 98 host testova i četiri MicroPython simulirana report-a bez PC neslaganja.
Kowalski nije nadograđen, paket nije objavljen. [Dokazi, komande i granice](KOWALSKI_SPS30_CAPTURE_2026-11-13.md).

## Dopuna 2026-11-12: jedan cleaning umesto novog resetovanja

Korisnik potvrđuje zajedničko napajanje pločice/senzora i ranije gašenje celog
uređaja bez promene. Odabrao je čišćenje, uz zahtev da se ne troši vreme na
dodatnu obradu pogrešnih podataka zbog njegovog planiranog čišćenja baze.
Napravljena/testirana i isporučena `.07` dopuna, pa izvršen jedan cleaning
posle novog observe-a. Status 0, interval 7 dana, novi uzorci ispravni,
PM2.5 3.56 → 3.45, bez vidljive promene simptoma. Nema STOP/RESET-a, menjanja
intervala ili ponavljanja clean-a. [Stvarni zapis](RICO_SPS30_CLEANING_2026-11-12.md).

## Dopuna 2026-11-12: udaljeni Rico i lokalna OTA provera

Korisnik je naknadno izričito odobrio Rico OTA i prihvatio preostali rizik.
Objavljen je pregledani `.06` paket; Rico je potvrdio novi boot, rad merenja,
komandnu obradu i prvi SPS30 observe. Status 0, verzija senzora 2.2, svih deset
novih uzoraka CRC-ispravno, sirovi PM2.5 3.56–5.45 i prosek 4.68. Nisu slati
reset/cleaning zahtevi. [Dokazi i granice](RICO_OTA_DEPLOYMENT_2026-11-12.md).
Sledeći pasus opisuje raniju pripremu pre odobrenja.

Korisnik traži ciljanu SPS30 dijagnostiku i pripremu OTA bez samostalnog
slanja na Rico, jer uređaj ostaje fizički nedostupan nedeljama. Rezervna
S3 N16R8 je odobrena za brisanje bez bekapa i stvarne OTA testove.
Pripremljen `2026-11-12_06`; 84 host testa, stvarni niz OTA nadogradnji i
oporavak posle loše sintakse potvrđeni su na rezervnoj ploči bez senzora.
Rico nije menjan. Prva aktivacija starim updaterom ostaje poseban rizik;
uzrok niskih PM vrednosti nije potvrđen. Detalji su u
[implementaciji](RICO_SPS30_DIAGNOSTICS_2026-11-12.md) i
[laboratorijskom zapisu](RICO_SPS30_LAB_2026-11-12.md).

Dokumentovano: 2026-10-28; dopunjeno 2026-11-10. Cilj je preneti koristan kontekst iz razgovora u
projekat, tako da budući rad ne kreće od nule.

## Kako čitati status

- **Potvrđeno u kodu:** prisutno u pregledanom lokalnom izvoru.
- **Prijavljeno:** korisnik ili raniji pregled navodi opažanje; nije ponovo izmereno.
- **Predloženo / diskutovano:** postoji ideja ili kod u odgovoru, bez potvrde primene.
- **Lokalno testirano:** provereno na računaru; ne podrazumeva rad na ESP32.
- **Potvrđeno na uređaju:** potrebna izričita potvrda i, kada je bitno, log/verzija.

## Pregledani izvori

| Izvor | Obuhvat i ograničenje |
| --- | --- |
| [Pengy AI Stabilization Review](https://chatgpt.com/c/69eb8aea-633c-838e-9d58-73e2201338b9) | Dostupnih 5 razmena, poslednja izmena 2026-09-28; mrežna stabilizacija, ZIP audit i predlog AGENTS konteksta |
| [Pregled Pengy ESP32 projekta](https://chatgpt.com/c/6abd74eb-b870-83eb-8700-e2411fa87bd1) | Dostupna 1 razmena, poslednja izmena 2026-10-08; ranija inventura funkcionalnosti, problema, ideja i jezika |
| [Pengy Backend Recall](https://chatgpt.com/c/6ade758e-7564-83eb-b5da-5b97e2f4c006) | Dostupnih 5 razmena, poslednja izmena 2026-10-27; ESP-IDF Wi-Fi događaji i prvi PostgreSQL test |
| Aktuelni razgovor „Istraži ponovljena restartovanja Pengy-ja“ | Logovi i timeout izmene 2026-10-28; potvrda instalacije i PM nule/skokovi 2026-10-29 |
| Lokalni izvor `c3_mini/` | Kod pregledan 2026-10-28; završno zabeležen Git HEAD `1ace251`, uz preostale lokalne izmene |

Datumi chatova su datumi poslednje izmene prikazani kroz aplikaciju, ne dokaz
datuma implementacije. Alat za tri pročitana chata nije ponudio dodatne strane.
Pregledana lista skorijih razgovora ograničena je na 50 stavki; nije potvrđeno
da obuhvata sve stare ili projektne razgovore. Lista arhiviranih nije pokazala
dodatne očigledne Pengy razgovore.

Ovo nije potpun izvoz svih ChatGPT poruka. Slike i prilozi označeni u razgovorima
nisu pojedinačno analizirani; njihov sadržaj se ne smatra potvrđenim samo zato
što ga raniji odgovor opisuje. Nisu kopirani sirovi razgovori, pristupni podaci,
precizne koordinate, niti nepovezane lične teme.

## Tok dosadašnjeg rada

### MicroPython senzorski uređaj

Izgrađen je modularan firmware za više ESP32 ploča, sa zajedničkim interfejsom
senzora, minutnim merenjima, agregacijom, MQTT-om, Sensor.Community slanjem,
konfiguracijom, LED prikazom i OTA ažuriranjem fajlova.

Ranija inventura navodi da je C3 + SEN55 bio stabilan, dok je S3 + SPS30 imao
problem hladnog starta. Bez SPS30 uređaj se, prema tom pregledu, podizao i slao
meteo podatke. Napajanje i I²C ostali su hipoteze; uzrok nije potvrđen.

Mali OLED je, prema ranijoj inventuri, radio uz senzor. Posebno je razmatran ekran
koji rezultate prima preko MQTT-a. Ti projekti nisu pronađeni u pregledanom kodu.

### Mrežna stabilizacija do 2026-09-28

Prijavljivani su MQTT connect/publish zastoji i SC HTTP zastoji sa WDT resetima.
Pominjane su greške `OSError(-202)`, 128 i 113, preskočeni minuti, iste vremenske
oznake i sporije osvežavanje ekrana. To su istorijski simptomi, ne konačne
dijagnoze jedinstvenog uzroka.

Pripremljeni su kraći retry pokušaji, cooldown, TCP probe, socket cleanup,
detaljniji stage markeri, periodične memorijske metrike i ograničen flush.
Lokalna Git istorija uključuje:

| Commit | Zabeležen sadržaj |
| --- | --- |
| `225694b` | SC intervalni proseci i ograničeni retry |
| `450d32b` | Detaljnije crash oznake i računanje starosti poslednje faze |
| `28d73a3`, `ffad0b1` | Dodatne oznake oko MQTT/OTA i serijalizacije/publish/GC |
| `20ba095` | TCP probe i cleanup za MQTT i SC |
| `c2daf32` | Dalja MQTT/SC stabilizacija i WDT oporavak |
| `1ace251` | HTTP/MQTT timeout ispravke i 7 host testova od 2026-10-28; commit naslov nije dokaz rešenja reset koda `1` |

Raniji audit je našao da `client.connect()` sa podrazumevanim `timeout=None`
poništava željeni MQTT timeout. Eksplicitno prosleđivanje timeout-a sada postoji
u lokalnom `net/mqtt_client.py`.

U istom razgovoru predloženo je da safe mode blokira i boot dijagnostiku i OTA
connect. To nije potpuno primenjeno u lokalnom `main.py`; ne prepisivati taj
predlog u status „završeno“.

Korisnik je prijavio promenu rutera i internet provajdera i da poslednja sređena
verzija tada još nije bila postavljena. Dogovor je bio prvo posmatrati rad na
novoj mreži, pa menjati samo ono što se zaista ponovi. Današnji logovi potvrđuju
da se restarti sada dešavaju, ali ne utvrđuju tačnu mrežnu i verzijsku istoriju
svake pojedinačne izmene.

### ESP-IDF/C i PostgreSQL eksperiment

„Pengy Backend Recall“ opisuje poseban ESP32-C3/ESP-IDF pravac. Korisnik je
potvrdio jedan uspešan build. Potom je predložen `postgres_client.c` sa TCP
testom i PostgreSQL `SSLRequest` porukom, bez pune TLS/auth/upis implementacije.

Korisnikov prikazani `wifi_event_handler()` pokretao je PostgreSQL task van
`IP_EVENT_STA_GOT_IP` grane. Predloženo je pokretanje MQTT-a i jednokratnog DB
testa tek nakon dobijanja IP-a, pri čemu DB test radi u zasebnom FreeRTOS tasku.

Poslednji dostupan odgovor prenosi log sa DNS greškom i posle Wi-Fi povezivanja.
Pošto izvorna slika nije pregledana, to je ovde tvrdnja prethodnog asistenta,
a ne nezavisno potvrđen rezultat. Predložen je `nslookup` Aiven hosta sa računara;
rezultat nije dostupan. Nema potvrde uspešnog TCP testa, TLS handshake-a,
autentifikacije ili upisa u bazu. Ne tumačiti numerički DNS kod bez tačne verzije
SDK-a i definicija korišćenih u tom eksperimentu.

### Prijava i lokalne izmene 2026-10-28

Korisnik je dostavio boot poruke sa kodovima `1` i `3`, fazama oko SC/MQTT i
čestim `SLEEP_MS_CN`. Pripremljene su dve lokalne izmene:

1. Stvarni SC POST dobija eksplicitan socket timeout.
2. MQTT čitanje posle neblokirajućeg poll-a vraća ograničeni connection timeout.

Sedam host regresionih testova prolazi; izmene su u završno zabeleženom commitu
`1ace251`. Prenos na uređaj i duži rad nisu potvrđeni.
Detalji su u [evidenciji problema](ISSUES_AND_NEXT_STEPS.md).

### Prijava SPS30 nula i velikih vrednosti 2026-10-29

Korisnik potvrđuje instalaciju novog firmware-a prethodnog dana. Prvo su sve PM
vrednosti bile nula, posle restarta je merenje proradilo, pa su se nule vratile.
Jedna dostavljena MQTT poruka potvrđuje `0.0` za PM1, PM2.5, PM4 i PM10 uz
prisutne BME280 vrednosti. Pre instalacije povremeno su se pojavljivale PM
vrednosti preko 10000 sa spontanim oporavkom; njihovo pojavljivanje posle
instalacije korisnik ne može da potvrdi.

Pregled pokazuje da commit `1ace251` ne menja SPS30 drajver ili `main.py`.
Simulacija otkriva staru grešku u glavnoj petlji: `or` pretvara validne PM nule
u `None` za proveru zdravlja, iako MQTT payload zadržava `0.0`. To izaziva
nepotrebno ponovno pravljenje senzora posle tri takva ciklusa. Nije dokazano da
ta greška stvara početne nule ili ranije skokove. Hardverski uzrok nije potvrđen.
Firmware tokom ovog dijagnostičkog pregleda nije menjan.

### PM politika i lokalna verzija `2026-10-29_01`

Korisnik je zatim zatražio da se pri svakoj izmeni firmware-a menja i firmware
verzija, kao i da se PM podaci van specifikovanog opsega ne šalju ni MQTT-om
ni na Sensor.Community. Dozvoljeno je poslati dijagnostiku ili preskočiti PM.
Pravilo verzionisanja i PM politika sačuvani su u `AGENTS.md`.

Implementirano je odbacivanje cele PM grupe ako bilo koje prisutno PM polje
nije konačan broj u uključivom opsegu 0..1000 µg/m³. Meteo podaci se zadržavaju.
SPS30 odbacuje ceo minutni PM rezultat i kada samo jedan sirovi uzorak izađe iz
opsega, tako da trim/prosek ne sakrije problem. Validna nula se čuva i više ne
pokreće nepotrebnu reinicijalizaciju. Zaštićeni su i proseci i buffer replay.

Lokalno prolaze 22 host testa. Ova verzija nije tokom ove sesije preneta na
uređaj; ne predstavlja potvrdu rešenja uzroka trajnih nula. Status senzora i
napajanje ostaju zasebna dijagnostička stavka.

### LED raspored — lokalna verzija `2026-11-06_01`

Korisnik traži manju jačinu LED-a od 18:00 do 07:00 i prihvata fiksni UTC
raspored bez dodatne logike za letnje/zimsko vreme. Prema sadašnjem zimskom
UTC+1 to je 17:00–06:00 UTC. Leti isti UTC raspored odgovara 19:00–08:00 lokalno;
automatsko pomeranje nije zatraženo.

Sati, uključivanje i procenat intenziteta dodati su u `config.led`. Vreme se
čita jednom u 30 sekundi iz postojeće LED petlje. Podešavanje se učitava jednom
na boot-u; nema dodatnog NTP-a, tajmera, thread-a, čekanja ili upisa konfiguracije.
Prigušenje važi i za Wi-Fi/OTA boje, uz postojeće prioritete treptanja.

Lokalno prolaze 34 testa, od kojih je 12 novih LED testova. Rad na fizičkom
uređaju nije proveren i nova verzija nije preneta u ovoj sesiji.

### Čista instalacija Rico S3 — `2026-11-06_02`

Na COM8 očitani su Pengy `2025-11-21_02` i MicroPython `1.27.0` sa Octal PSRAM-om.
Pre brisanja sačuvano je svih 40 fajlova i potvrđena je jednakost SHA-256 vrednosti.
Korisnikov `config-rico.json` identičan je očitanom configu. Spajanje dodaje samo
nedostajuće SC/recovery/LED opcije i čuva sve postojeće vrednosti. Prethodni lokalni
config sačuvan je pre postavljanja Rico konfiguracije kao aktivne lokalne.

Flash je obrisan, ista MicroPython varijanta ponovo instalirana i novi Pengy paket
prenesen USB-om. Prva provera je otkrila `SSLSocket` bez `settimeout()`, pa timeout
u `umqtt/simple.py` sada koristi sačuvani osnovni TCP socket. To je potvrđena
kompatibilnosna greška, ne zaključak o svim ranijim restartima. Tri nova host testa
pokrivaju TLS subscribe, prazan/neuspešan poll i delimičan paket; ukupno 37 prolazi.
Na uređaju je zatim potvrđena TLS pretplata na komandni topic. Korisnik potvrđuje
da SPS30 tokom instalacije nije priključen/napajan. Status slanja je u evidenciji
problema; kratka provera ne dokazuje dugoročnu stabilnost.

### MQTT parovi poruka — lokalna verzija `2026-11-06_03`

Posle povezivanja zasebnog SPS30 napajanja korisnik prijavljuje parove MQTT
poruka na oko pet sekundi. Pasivna pretplata sa zasebnim client ID-jem potvrđuje
dva živa prijema identične minutne poruke: isti `ts`, isti SHA-256 payload-a,
bez RETAIN/DUP oznaka, razmak 8,395 s. PM i BME280 polja su prisutna. Grafikon
sam nije bio dovoljan za ovu potvrdu; USB nije korišćen za prekid rada uređaja.

Simulacija stvarnih funkcija iz `main.py` reprodukuje uzrok: neuspešno slanje
sekundarnom brokeru ubacuje minutnu poruku u zajednički RAM buffer, a flush
primarnog brokera ponovo je šalje iako je primarno slanje već uspelo.
Lokalna ispravka čuva i filtrira oznaku brokera, zadržava ukupan limit 30 stavki,
poštuje postojeći cooldown pri RAM replay-u i prekida replay posle prve mrežne
greške. Šest novih testova proverava usmeravanje, oporavak oba brokera, zaostale
poruke, cooldown i limit; ukupno 43 testa prolazi. SC raspored i fajl buffer nisu
menjani. COM8 u početku nije bio prisutan; korisnik je potom ponovo povezao
pločicu. Pre prenosa potvrđeni su fizički UID, board/config identitet i hash
prethodnog `main.py`, koji je zasebno sačuvan. Prenet je samo novi `main.py`;
hash i MicroPython sintaksa provereni su pre restarta. Rezultat provere posle
prenosa: tri nove MQTT minutne poruke, svaka jednom, bez duplikata pri i dalje
neuspešnom sekundarnom brokeru; dva SC meteo ciklusa sa HTTP `201`. SPS30 tokom
USB provere ponovo nema odgovor, pa je provera posle prenosa sa meteo podacima.
Detalji i granice kratke provere su u evidenciji problema.

### Niske PM vrednosti uz dim — 2026-11-07

Korisnik prijavljuje da uređaj ceo dan meri, ali je PM oko 5 µg/m³ uprkos
vidljivom dimu u okolini i mirisu dima. Senzor je napolju, otvori su slobodni,
a broj se vidi u MQTT `minute` poruci. Pregled i simulacija aktuelnog SPS30
drajvera ne nalaze skaliranje koncentracije; trim može da ukloni pojedinačan
kratak skok, ali stalno visoki uzorci ne postaju niski. Fizička tačnost nije
proverena referentnim uređajem ili sirovim uzorcima/statusom senzora.
Firmware u ovom pregledu nije menjan. Detalji su u evidenciji problema.

### Detaljno poređenje SPS30 i odsustvo pristupa Ricu — 2026-11-09

Korisnik prijavljuje trajno niske vrednosti od nadogradnje Rica, sa ranijim
skokovima preko 50 i 100. Restartovao je uređaj i posebno isključivao/uključivao
SPS30 bez promene. Potvrđuje da Rico nije na USB-u i da mu nije uskoro fizički
dostupan; Kowalski u Nišu može da dobije novi firmware narednih dana. Stvarni
trenutni Kowalski firmware nije očitan u ovom pregledu.

Upoređen je stvarni Rico bekap `2025-11-21_02` sa prenetim paketom i `.03`
izvorom. Isti su START/čitanje/float parsiranje, sampling config i trimovanje.
Razlike su odbacivanje ciklusa van opsega i stroži izbor uzorka koji zahteva CRC
sva četiri PM polja. Simulacija delimičnog CRC kvara samo u visokim uzorcima
reprodukuje niži prosek po novom pravilu (51 naspram 2); 200 valjanih nasumičnih
ciklusa daje isti rezultat u obe verzije. Ovo ne dokazuje da Rico ima te greške.

Odobrena pasivna MQTT pretplata, bez komandi ili restartovanja uređaja, potvrdila
je produkcioni `.03` i četiri nova PM minuta na razmacima 60 s, PM2.5 oko
1.718–2.091. Posmatranje je završeno. Pripremljen je lokalni `2026-11-09_01`
diagnostički dodatak, podrazumevano isključen, bez novih I²C čitanja ili tajmera.
Detaljno je dokumentovan test na Kowalskom; 55 testova prolazi. Nova verzija nije
preneta na fizički uređaj. [Pregled](SPS30_UPGRADE_REVIEW.md).

### Kowalski dobio Rico produkcioni paket — 2026-11-10

Korisnik je priključio Kowalski na COM3 i zatražio isti firmware kao na Ricu,
merge stvarnog configa, noćno prigušenje LED-a i obavezan prethodni bekap svega
u `D:\Daniel\mikrokontroleri\pengy\kowalski_20261110`.
Potvrđeni su S3/16 MB/8 MB, fizički UID i stara aplikacija `2026-09-28_01`.
Cela flash slika je očitana i poređenjem proverena pre MicroPython rada;
zatim je svih 41 fajlova zasebno preuzeto i SHA-256 provereno pre upisa.

Instaliran je Rico `2026-11-06_03` (38 proverenih fajlova), uz isti postojeći
MicroPython `1.27.0`. Sve postojeće config vrednosti sačuvane su; nedostajući
recovery parametri i LED 17–06 UTC/10% dodati su merge-om. Lokalna dijagnostika
`2026-11-09_01` nije preneta. Na pripremljenom paketu prolaze 43 host testa,
a na uređaju hash/sintaksna provera, Wi-Fi, primarni TLS/sekundarni MQTT i
SC meteo HTTP `201`. SPS30 nema napajanje tokom USB rada po korisnikovoj najavi;
provera PM-a i poređenje sa Ricom tek predstoje.
[Zapis instalacije](KOWALSKI_DEPLOYMENT_2026-11-10.md).

## Odluke i smernice koje vredi sačuvati

| Tema | Zabeležen stav / status |
| --- | --- |
| Stabilizacija | Male lokalne izmene prema opaženom problemu; ne gomilati zaštite ako se kvar ne ponavlja |
| Refaktor | Ima smisla kada rešava konkretan problem ili bitno pojednostavljuje rad |
| Eksperimentisanje | Raniji pregled prenosi oprez oko core/mreže/OTA/WDT, a više slobode za ekran |
| MicroPython | Zadržan u ovom izvoru; praktičan za senzore, proseke, konfiguraciju i jednostavan prikaz |
| C/C++ / ESP-IDF | Ranije procenjivan za mrežu, taskove, složenije ekrane i OTA cele aplikacije; zaseban eksperiment sada postoji u chatu |
| Promena jezika | Nema potvrde odluke da se ceo MicroPython projekat prepisuje; isti blokirajući tok može ostati problem u drugom jeziku |
| Predaja agentu | Korisnik želi trajan pregled ideja, problema i sledećeg koraka, bez ponovnog istraživanja od nule |

## Ideje koje nisu završene funkcionalnosti

- Veći i čitljiviji kućni ekran: razmatrani veći OLED i ST7735/ST7789 TFT.
- Zaseban MQTT ekran, odvojen od senzorskog uređaja.
- Dalje kombinacije ESP32-S3 sa SEN55 i SDS011; drajver nije dokaz gotovog testa.
- Evidencija imena, identiteta i lokacija uređaja, uključujući deterministički sufiks.
- Sopstveni backend/API i PostgreSQL putanja; serverska arhitektura i šema nisu
  rekonstruisane iz dostupnih izvora.
- Procena ESP-IDF OTA particija/rollback-a i naprednijeg queue-a ako potrebe to
  opravdaju. Nije deo potvrđene MicroPython implementacije.

## Šta još nedostaje iz istorije

Za potpuniju rekonstrukciju potrebni su dodatni razgovori ili izvori za backend,
bazu, ekran i eventualne druge uređaje. Kada postanu dostupni, dopuniti tabelu
izvora i status svake tvrdnje. Ne popunjavati praznine pretpostavkama i ne
prihvatati ranije tvrdnje asistenta o „gotovom“ radu bez potvrde.
