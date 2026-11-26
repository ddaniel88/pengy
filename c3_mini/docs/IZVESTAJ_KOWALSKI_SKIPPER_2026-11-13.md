# Izveštaj: Kowalski, OTA i pokušaji Skipper firmware-a na C3

Datum: **13.11.2026.** Vremena u tabeli su lokalna za Beograd, CET.
Izveštaj je sastavljen iz prethodno sačuvanih fajlova, serijskih logova,
MQTT zapisa i izvršenih komandi. Pri pisanju izveštaja uređaji nisu kontaktirani.
Rad na C3 je zaustavljen na zahtev korisnika; ovaj dokument ne nastavlja taj rad.

## Rezultat po uređaju

| Uređaj | Šta je postignuto | Šta nije rešeno ili potvrđeno |
| --- | --- | --- |
| Kowalski, S3 + SPS30 | Instaliran i runtime-om potvrđen `2026-11-13_04`; rade MQTT minute/agg i odvojena raw dijagnostika | PM očitavanja su i dalje nepouzdana; fizički uzrok nije utvrđen |
| Skipper, LOLIN C3 Mini + SEN55 | Napravljen originalni bekap, pripremljen zaseban identitet, SEN55 očitavan u probama, aktivirane četiri probne verzije | Nijedna verzija nije potvrđena kao funkcionalna aplikacija sa HiveMQ TLS vezom |
| Rico | Tokom Skipper pokušaja nije menjan | Ranija sumnja u niska očitavanja nije potvrda trajnog kvara SPS30 |

**Kowalskijeva nadogradnja jeste završena. Skipper nadogradnja na C3 nije uspešno završena.**

## 1. Kowalski: dijagnostika, driver i OTA

Pripremljena je SPS30 dijagnostika koja čuva kopiju kompletnog 60-bajtnog
merenja sa CRC bajtovima pre dekodiranja, filtriranja i usrednjavanja. Uz isti
odgovor beleže se DATA READY, vreme, dekodiranih deset polja i odluka o
prihvatanju. Maseni kanali su u µg/m³, brojčane koncentracije u #/cm³, a
tipična veličina u µm. Slanje ide odvojeno na `/sps30_raw`, sa ograničenjem
broja primera i učestalosti i sa brojačima grešaka i prihvatanja.

Pregledani su float format, dužina odgovora, raspored CRC reči, big-endian
redosled i indeksi kanala. Napravljen je PC dekoder koji ne koristi funkciju
firmware drajvera. Provereni su i PM filter i obračun ciklusa/agregata kada
PM nedostaje. Nisu uvedeni PM korekcioni faktori ili novi obračun.

U okviru zasebnog OTA rada dodati su request ID i zasebni statusi komande,
izbor manifesta sa URL/hash pin-om, zaštite od retained/duplih/zauzetih
zahteva i zaštita od legacy update putanja koje zaobilaze transakciju.
Postojeći oporavak i trial potvrda su zadržani. Lokalna OTA grana je
`codex/ota-stability`; Skipper pokušaji nisu nova javna isporuka te grane.

Na stvarnom Kowalskom, COM14:

- Pre nadogradnje uhvaćena su tri puna CRC-ispravna odgovora bez slanja
  START/STOP/RESET/CLEAN komandi iz početne probe. PM2.5 je bio oko 2,08–2,19.
- Napravljen je zaseban Kowalski bekap od 42 fajla; njegova konfiguracija je
  sačuvana. Ovo nije C3 bekap za koji je korisnik kasnije tražio samo kopiranje.
- Instaliran je objedinjeni paket `.04`, 15 fajlova / 140.927 bajtova.
  Paket i installer prošli su 126 host testova. Stigli su novi boot,
  `ota_status: confirmed`, minuti, agregat i raw izveštaji.
- Zatečena stara OTA oznaka `test-ota-1` objašnjava konkretnu blokadu starog
  tekstualnog poređenja verzija. Nova verzija stanja potvrđena je stvarnim
  trial postupkom, bez ručnog proglašavanja uspeha.
- ESP32 je restartovan radi aktivacije. SPS30 RESET nije slat; uobičajena
  inicijalizacija i postojeći reinit mogu slati START.

### Šta je dokazano o pogrešnim vrednostima

Uhvaćen je kompletan odgovor sa READY=true i svih 20 CRC reči ispravnih:
PM1 **1073,3235**, PM2.5 **1134,9996**, PM4 **1135,0005** i PM10
**1134,9989 µg/m³**. Nezavisni PC dekoder daje iste vrednosti.
Takvi uzorci pravilno su izostavljeni iz regularnog PM slanja; meteo je nastavio.

Nakon korisnikove nove prijave pogrešnih 200+, pasivno su uhvaćeni novi
odgovori sa PM2.5 **298,116119 / 299,436523 / 299,000824 µg/m³**, opet sa
ispravnim CRC-om i istim PC rezultatom. Provera deset uzoraka i trim proseka
daje **297,58337**, dok isti MQTT minut sadrži **297,58336 µg/m³**. Razlika je
u granicama float/JSON preciznosti, bez uvećanja u obradi.

**Veliki brojevi već postoje u digitalnim SPS30 odgovorima. U pregledanim
paketima nije nađena greška koja ih uvodi pri dekodiranju ili usrednjavanju.**
To ne utvrđuje fizički uzrok niti samo po sebi dokazuje trajno uništen senzor.
I skoro jednak PM2.5/PM10 već postoji u izvornim poljima; nije nađeno njihovo
kopiranje u našem drajveru.

### Jedno odobreno čišćenje

Posle sačuvanih dokaza završen je observe seq 1, zatim jedan clean seq 2.
Pre čišćenja deset uzoraka davalo je PM2.5 **2291–4966**, a posle čišćenja i
stabilizacije **3,58–5,40 µg/m³**. Vratili su se regularni PM minuti.
Kasniji povratak 200+ pokazuje da ovo nije trajno rešilo simptom.
Nije ponavljano čišćenje prilikom naknadne terenske provere.

Filter **0–1000** je očuvan. On propušta konačne vrednosti 200–400 i zato
ne može da ih prepozna kao fizički netačne. Nije spuštan prag da bi se prikrio problem.

Detaljan prethodni zapis: [Kowalski .04 i dokazi](KOWALSKI_COMBINED_DEPLOYMENT_2026-11-13.md).

## 2. Originalni C3 bekap i Skipper konfiguracija

Na zahtev korisnika sa **COM15** kopirana su **22 fajla**, sa strukturom
foldera, direktno u:

`D:\Daniel\mikrokontroleri\pengy\c3_mini_mamut`

Nije napravljena arhiva niti rađena provera podudaranja hash vrednosti.
Posle kopiranja taj folder nije korišćen za razvoj niti prepisivan.
Sve Skipper varijante pripremane su u novim `c3_mini\deploy\skipper-sen55-*`
folderima; pomoćne skripte su u `c3_mini\tools`.

Očitano je:

- LOLIN C3 / ESP32-C3; fizički UID `188b0e0408e8`.
- MicroPython **v1.26.1**, build 11.09.2025.
- Početno približno **143 KB** koje prijavljuje `gc.mem_free()`.
- Stara konfiguracija imala je drugi UID i stari format MQTT podešavanja.

Za novi uređaj pripremljeno je:

- ime **Skipper**, UID **`pengy-wifi-skipper-08e8`**;
- profil `c3_lolin`, samo `sensors: ["sen55"]`;
- Wi-Fi, HiveMQ i odgovarajuća ostala podešavanja preuzeta iz privatne
  Kowalskijeve konfiguracije, bez objavljivanja pristupnih podataka;
- isključen i uklonjen javni sekundarni broker iz aktivne konfiguracije;
- isključeni Sensor.Community i Pengy API;
- LED na **GPIO7**, umesto S3 GPIO48.

Stari offline red na uređaju zamenjen je praznim u okviru instalacione
transakcije, da novi identitet ne šalje stare poruke. Originalni red ostaje
u netaknutom C3 bekapu, a transakcija je čuvala njegov prethodni fajl za rollback.
Kowalskijevi i Ricovi fajlovi ili konfiguracije nisu menjani tokom ovih C3 pokušaja.

## 3. Promene SEN55 drajvera i učitavanja modula

U zasebnim Skipper izvorima:

- Učitavaju se drajveri tek za izabrani senzor; proba je pokazala da SPS30,
  SDS011, BME280, SPS30 servis, SC uploader i OTA manager nisu tada bili učitani.
  Neki od tih fajlova i dalje postoje u paketu na flash-u; to nije isto što i
  zauzimanje RAM-a učitanim modulom.
- OTA manager se učitava kada je potreban. SC uploader se u početnim
  varijantama ne učitava kada je isključen.
- SEN55 DATA READY dobio je čekanje od 20 ms i proveru dužine i CRC-a.
- Zadržane su dokumentovane skale: PM /10, RH /100, temperatura /200,
  VOC/NOx indeksi /10, uz obradu signed vrednosti i nedostajućeg `0xFFFF`.
- Uklonjen je fallback na poslednji dobar minut. Staro merenje se ne vraća kao novo.
- Merenje ostaje kontinuirano između ciklusa, umesto STOP/START svakog minuta.
- CRC ili nedostajuće maseno polje izostavlja PM grupu tog uzorka.
  Prekoračenje ne može da se sakrije trimom u prihvaćen PM ciklus.
  Postojeće granice 0 i 1000 ostaju uključene.

Nije eksplicitno pokretano čišćenje ili reset SEN55. Slat je START za merenje.
Nisu uvedeni novi PM faktori ili kalibracija.

## 4. Redosled pokušaja na C3 i rezultati

Prvo je provereno kompajliranje velike Python aplikacije na samom C3.
Ono je palo sa **`MemoryError: memory allocation failed, allocating 4320 bytes`**,
iako je pre toga bilo prijavljeno oko 147 KB slobodne memorije.

Zatim je u novom lokalnom folderu instaliran `mpy-cross 1.26.1.post2`, a
moduli su unapred kompajlirani u `.mpy` za postojeći MicroPython runtime.
Mali `main.py` učitava `skipper_app.mpy`. **MicroPython .bin nije menjan,
flash nije brisan i nije rađen erase/reflash pločice.**

Za `.mpy` paket proširena je validacija OTA nastavaka uz zaštitu boot/recovery
aliasa. Skipper konfiguracija zahteva poseban profil `c3-sen55-mpy-v1` i
`skipper_app.mpy`, da običan paket drugog profila ne bude prihvaćen.
Te izmene su proverene na hostu; puna mrežna OTA isporuka ovog C3 profila
nije potvrđena na uređaju.

Sva četiri paketa imaju 40 datoteka sadržaja. Instalacioni dnevnik obuhvata
**52 stavke** jer uključuje i config, novi offline red i stare `.py` aliase
koje treba skloniti da ne zasene nove `.mpy` module. Prethodni aliasi čuvani
su transakcijom za eventualni povratak.

| Verzija | Vreme zapisa aktivacije | Pokušano | Rezultat normalnog pokretanja |
| --- | --- | --- | --- |
| `2026-11-13_05` | 15:45 | `.mpy`, odloženi importi, samo SEN55/HiveMQ, SC off; 80.060 B | SEN55 proba radi; HiveMQ TLS pada zbog memorije; nema runtime potvrde |
| `2026-11-13_06` | 15:54 | Raniji GC: `gc.threshold(8192)` i kolekcija pre povezivanja; 80.117 B | TLS memorijske greške ostaju; nema runtime potvrde |
| `2026-11-13_07` | 16:00 | Iz glavne C3 petlje izbačeni isključeni SC/SPS30 i HTTP status delovi; 77.343 B | TLS memorijske greške ostaju; nema runtime potvrde |
| `2026-11-13_08` | 16:05 | Prvi TLS pokušaj pomeren pre formiranja izveštaja/prozora; dodate serijske heap metrike; 77.544 B | TLS i dalje pada; nema runtime potvrde; rad zatim prekinut na zahtev korisnika |

Vremena su iz lokalnih `install.json` zapisa, nisu dokaz tačnog trenutka
završetka boota. Svaki zapis ima `activated: true` i `runtime_confirmed: false`.
Aktivirani fajlovi nisu isto što i uspešno pokrenut i potvrđen uređaj.
Kod `.07`/`.08` SC deo glavne petlje je uklonjen u ovom posebnom C3 profilu;
samo vraćanje config zastavice na true ne bi vratilo SC funkcionalnost.

### Šta je radilo

U prvoj probnoj sesiji posle učitavanja jezgra prijavljeno je **97.648 B**,
a posle inicijalizacije i čitanja SEN55 **89.664 B** slobodno.
Kasnije probe prijavljivale su približno 69–78 KB posle senzorskog čitanja.
Sesije nisu bile identične svežem pokretanju, pa ovo nije uporediv trend
potrošnje niti dokaz da je TLS imao dovoljno raspoloživog prostora.

SEN55 je pronađen na `0x69`; instanciran je samo `Sen55Sensor`. Probni
rezultati PM2.5 bili su **3,25 / 4,7 / 7,0 / 4,5 µg/m³** kroz četiri verzije.
Čitani su i ostali PM kanali, temperatura, vlaga i gasni indeksi.
To potvrđuje komunikaciju i funkcionalno očitavanje, ne kalibracionu tačnost.

U odvojenim REPL probama uspeo je:

1. minimalni HiveMQ TLS klijent posle eksplicitnog Wi-Fi povezivanja;
2. TLS klijent sa učitanom aplikacijom, senzorskim i MQTT objektima i ranijim GC-om.

Druga proba prijavila je približno 83,9 KB pre i 53,3 KB posle veze.
Prva ranija mrežna proba sa `wifi False` nije bila valjan TLS test i ponovljena
je tek po potvrđenom Wi-Fi povezivanju.

**Uspeh tih odvojenih proba nije prenet na normalno pokretanje firmware-a.**
Nije potvrđena ni stabilna ponovna TLS konekcija cele aplikacije.

### Šta je padalo

Serijski logovi normalnog rada beleže:

```text
MBEDTLS_ERR_RSA_PUBLIC_FAILED+MBEDTLS_ERR_MPI_ALLOC_FAILED
MBEDTLS_ERR_X509_ALLOC_FAILED
OSError(12)
```

Pojavio se i timeout `116`. U `.08` pre neuspelog handshake-a zabeleženo je
`gc.mem_alloc() = 66016`, `gc.mem_free() = 84512`, ali u glavnom ESP-IDF heap
regionu svega oko **22,99 KB slobodno**, sa najvećim blokom **22.528 B**.
Kasnije je u istom regionu ostajalo i manje prostora.

To potvrđuje memorijski problem u zabeleženim TLS pokušajima. Pythonov
`gc.mem_free()` sam nije dovoljan dokaz da TLS može da završi handshake.
Tačan doprinos veličine GC oblasti, rasporeda alokacija i fragmentacije nije
do kraja izdvojen. Nije dokazano da C3 nikada ne može raditi sa SEN55 i HiveMQ;
dokazano je da ovi konkretni paketi nisu uspeli u normalnom pokretanju.

Nije sačuvan uspešan Skipper MQTT boot/minute/agg zapis. Posmatrači su radili
na zasebnoj Skipper temi, ali log koji se pravi po prijemu poruke nije nastao.
Ni u sačuvanim serijskim logovima ovih verzija nema `MQTT connected.`.

## 5. Testovi, oporavak i ograničenja rada

Svaka od završnih `.05`–`.08` host provera prošla je **136 testova**.
Deset dodatnih provera pokriva SEN55 format, signed/skale/missing vrednosti,
READY čekanje, CRC/PM grupu, granice i outlier, izostanak stale fallback-a,
kontinuirano merenje, odložene importe i C3 OTA profil/zaštićene putanje.
Postojeće OTA/PM/mrežne provere zadržane su u tom skupu.

Prvi host pokušaj imao je osam grešaka zbog nedostajućeg arhiviranog
Kowalski paketa potrebnog USB testovima. Dodat je samo taj testni paket u
izolovani testni izvor, pa je kompletan skup prošao. To nije bio kvar pločice.

Bilo je i host grešaka koje su ispravljene: blokirano pokretanje kompajlera
u sandbox-u, Windows kodiranje konzole/teksta i neuspešna shell navodna komanda.
One nisu rešile TLS kvar i ne računaju se kao uspešne provere uređaja.

Instalacije su koristile transakciju i trial potvrdu. Uspeh nisam ručno
upisivao u OTA stanje. Pre narednih pokušaja korišćen je postojeći rollback;
pre `.07` i `.08` očitano je `PENDING True` i izvršen je rollback.
Predviđen je i automatski povratak posle neuspešnih trial pokretanja.

**Na kraju, posle korisnikovog zahteva za pauzu, zaustavljeni su samo host
posmatrači. Nije izvršena dodatna provera da li je poslednja `.08` već
automatski vraćena na stari firmware. Trenutni sadržaj C3 zato nije potvrđen.**
Nije opravdano tvrditi da je pločica sada uspešno na Skipperu, niti da je
povratak baš poslednjeg pokušaja fizički provereno završen.

Pokušaji na C3 trajali su duže nego što je bilo korisno. Trebalo je ranije
postaviti granicu nakon ponavljanja iste TLS memorijske greške, posebno posle
korisnikovog upozorenja na raniji C3 memorijski problem i zahtev da se ne
troše tokeni. Izveštaj ne proglašava te pokušaje uspehom na osnovu host testova.

## 6. Sačuvani materijal i status nastavka

- Originalni C3 bekap: `D:\Daniel\mikrokontroleri\pengy\c3_mini_mamut`.
- Kowalski dokazi: `deploy/kowalski-combined-2026-11-13_04/`.
- C3 pokušaji: `deploy/skipper-sen55-2026-11-13_05/` do `_08/`.
  U svakom su `source/`, `device/`, `payload.json`, `install.json`,
  `preflight.txt`, `host-tests.log`, `serial.log` i privatni `skipper.local.json`.
- Pomoćne skripte: `tools/prepare_skipper.py`, `prepare_skipper_slim.py`,
  `build_skipper.py`, `install_skipper.py`, `monitor_skipper.py`.
  Trenutno su build/install/monitor vezani za poslednju C3 `.08` varijantu.
- Kompajler je lokalno u `.05/tooling/`; poslednji build helper ga tu koristi.
- C3 paketi nisu objavljeni na GitHub i shared OTA latest nije menjan ovim pokušajima.

Rad na C3 ostaje zaustavljen. Eventualni nastavak na S3 zahteva nov zahtev i
S3 profil/pinove; C3 `.08` paket nije spreman paket za S3.
Originalni bekap ne treba koristiti kao razvojni folder.
