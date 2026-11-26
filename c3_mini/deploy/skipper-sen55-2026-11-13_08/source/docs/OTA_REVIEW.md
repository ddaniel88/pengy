# OTA pregled — 2026-11-09

Ovo je **istorijski pregled pre dorade**. Aktuelne izmene, novi testovi,
boot recovery i preostali rizik prve stare aktivacije opisani su u
[Rico SPS30 pripremi 2026-11-12](RICO_SPS30_DIAGNOSTICS_2026-11-12.md).
`tools/check_ota_scenarios.py` proverava tadašnje ponašanje i očekuje neke
stare nedostatke; za aktuelnu regresiju koristiti `unittest discover -s tests`.

## Zaključak i obim

Postoji upotrebljiva osnova za OTA zamenu MicroPython aplikacionih fajlova.
Svi fajlovi se najpre preuzmu, pa tek onda aktiviraju. To dobro pokriva običan
neuspeh preuzimanja. Aktivacija više fajlova i neuspešan naredni boot nisu
zaokruženi: mogu ostati pomešane verzije ili uređaj bez funkcionalne aplikacije.
Pre udaljene upotrebe bez dostupnog USB-a potrebne su ciljane dorade.

Ovo nije ažuriranje MicroPython runtime-a, bootloadera ili ESP-IDF particija.
Podržani su fajlovi na postojećem filesystem-u; MicroPython `.bin` se ovim
mehanizmom ne instalira. Promena Python biblioteke može, ali kompatibilnost sa
runtime-om nije proverena automatski.

Pregledani su `ota/ota_manager.py`, `ota/ota_state.py`, `maintenance_handler.py`,
`boot.py`, odgovarajuće putanje u `main.py`, MQTT i HTTP omotač, lokalni manifest,
OTA state i odabrana konfiguraciona polja. Firmware nije menjan niti prenet.
`FIRMWARE_VERSION` ostaje `2026-11-09_01`.

**COM7 pripada aktivnom pengy-mini-backend eksperimentu i korisnikovom snimanju
logova. Ne otvarati, proveravati, resetovati ili koristiti taj port za OTA test.**
Nijedan serijski port nije otvaran u ovom pregledu. Prazna C3 Super Mini pločica
je zaseban budući test, tek nakon utvrđivanja njenog identiteta i porta.

## Kako sada radi

1. Prvi omogućeni MQTT izlaz sa `allow_ota_commands` postaje komandni broker.
   Ako je `require_secure_ota`, taj izlaz mora imati `tls: true`.
2. Pretplata je `<base_topic>/<uid>/cmd/#`; payload određuje `op`, ne završetak
   topic-a. Za OTA važe `ota_enabled` i token ako je konfigurisan.
3. `main.handle_ota_cycle()` uzima zahtev i poziva `start_update(config)`.
   Dodatna polja MQTT payload-a, npr. URL, verzija ili kanal, ne koriste se.
4. URL bira konfiguracija: `manifest_url`, zatim kanal i odgovarajući URL,
   zatim hardkodirani fallback. `beta` bez beta URL-a pada na latest/fallback.
5. Manifest se preuzme i sačuva kao `ota_manifest.json`, čak i pre odluke da li
   je paket noviji. Taj fajl predstavlja poslednji preuzeti manifest, ne dokaz
   poslednje uspešne instalacije.
6. Verzija se poredi sa `ota_state.current_version`, proveri se prostor i svi
   navedeni fajlovi preuzimaju kao `<path>.ota`, u blokovima od 1024 bajta.
7. Aktivacija ide redom: stari `.bak` se ukloni, original postane `.bak`, a
   `.ota` postane original. Posle svih fajlova upisuje se `try_update` i reset.
8. Novi `main.py` označava uspeh pre ulaska u glavnu petlju, koristeći svoj
   `FIRMWARE_VERSION`. Do tog mesta MQTT nije obavezno povezan niti je potvrđeno
   uspešno merenje/slanje. Ne proverava se jednakost sa `pending_version`.

`boot.py` ne obrađuje OTA state, `.ota` ili `.bak`. Ima odvojen stari mehanizam
za tri konkretna `update_*.py` fajla. To nije OTA recovery; ostaci tog starog
mehanizma mogu pri boot-u ponovo prepisati odgovarajuće fajlove.

Nema periodičnog traženja nove verzije: nova objava na serveru sama ne pokreće
update, potreban je zahtev. Posle neuspeha nema automatskog ponavljanja OTA-a.
Nema namenskog MQTT odgovora sa prihvatanjem, napretkom ili konačnim rezultatom;
osnovna evidencija su lokalni state i serijski log, uz kasniji redovni `diag`.
Postoje i lokalni/debug ulaz za već sačuvan manifest, bez mrežnog preuzimanja
samog manifesta, ali se fajlovi i tada preuzimaju preko HTTP-a.

## Realni slučajevi

| Slučaj | Sadašnje ponašanje | Granica |
| --- | --- | --- |
| Zamena jednog ili više postojećih fajlova | Radi kada svi download-i i rename operacije uspeju | Nema transakcije cele grupe |
| Novi fajl u root-u ili postojećem prvom direktorijumu | Radi | Mora biti naveden u manifestu; zavisnosti nisu automatske |
| Novi direktorijum jednog nivoa | Kreira se i fajl se instalira | Novi Python paket mora dobiti i potrebne paketne fajlove |
| Dublji direktorijum, npr. `pkg/nested/helper.py` | Ne radi pouzdano; reprodukovan neuspeh i kada već postoji | Provera koristi root `listdir()`, pa pokušava `mkdir()` celog puta |
| Fajl izostavljen iz narednog manifesta | Ostaje na uređaju | Manifest je lista za zamenu, nije sinhronizacija stabla |
| Brisanje fajla ili promena njegovog imena | Nema podrške za brisanje/rename | Dodavanje novog imena ostavlja staro; `delete` polje se ignoriše |
| `config.json` nije u manifestu | Postojeći config ostaje | Najbezbednija sadašnja opcija za zajednički paket |
| `config.json` jeste u manifestu | Zamenjuje se ceo fajl i pravi `.bak` | Nema merge-a, provere JSON-a/šeme ili čuvanja identiteta i pristupnih podataka |
| Samo promena konfiguracije | Prenos radi, ali verzionisanje nije ispravno za taj slučaj | Stari `main.py` potvrđuje svoju verziju; novi config paket se može prihvatiti ponovo |
| Pogrešan size ili SHA-256 | Odbija download pre aktivacije | Provere važe samo ako su polja zadata; `.ota` ostaje |
| Prekinuto preuzimanje drugog fajla | Prvi original ostaje nepromenjen | Preuzeti/partial `.ota` ostaci ostaju; nema resume-a |
| HTTP greška za manifest | Odbija update | HTTP status za pojedinačne fajlove se ne proverava |
| HTTP 404 telo umesto fajla | Bez hash-a i size-a prihvata ga kao fajl | Sa ispravnim očekivanim hash-om normalno bi bio odbijen |
| Nema dovoljno prostora | Procena odbija paket | Oko `2 × total_size`; netačni/nedostajući size i neuspešan `statvfs` slabe proveru |
| Greška aktivacije drugog fajla | Drugi se, ako može, vrati iz `.bak`; prvi ostaje nov | Pomešana verzija na disku, nema automatskog reseta/opoziva cele grupe |
| Nestanak napajanja tokom download-a | Originali još nisu dirani | Zaključak iz redosleda operacija; stvarni filesystem treba proveriti na pločici |
| Nestanak napajanja između original→bak i ota→original | Original može nedostajati pri narednom boot-u | Reprodukovano ubacivanjem prekida; nema boot oporavka |
| Loša Python sintaksa/import ili neupotrebljiv config | Paket se aktivira ako bajtovi odgovaraju manifestu | Nema provere izvršivosti niti automatskog povratka posle lošeg boota |
| Paket za drugu ploču | Ne odbija se po `device_type` | Polje se čita, ali se ne koristi za proveru |
| Ponovljena/starija verzija | Odbija se samo prema state fajlu | Stvarni `FIRMWARE_VERSION` nije izvor provere pri pokretanju OTA |
| OTA moduli i `boot.py` u paketu | Mogu se zameniti kao drugi fajlovi | Trenutni poziv nastavlja stari učitani kod; naredni boot može ostati bez updatera |

## Konkretni problemi koje treba rešiti

### 1. Verzija zavisi od zastarelog ili nepostojećeg state-a

Lokalni `ota_state.json` ima `current_version: test-ota-1`. Poređenje je obično
string poređenje: datumska `2026-...` se smatra manjom i odbija se. Ovo je nalaz
lokalnog fajla, ne tvrdnja da isti state postoji na Ricu ili drugoj pločici.

Posle USB instalacije bez state-a dobija se `unknown`, pa se može prihvatiti i
paket stariji od stvarne aplikacije. `ensure_initialized()` postoji, ali ga
`main.py` ne poziva; ni kasnije USB nadogradnje ne usklađuju postojeći state.
Config-only paket otkriva i potrebu da se razdvoje verzija aplikacije i revizija
uspešno primenjenog paketa, ili da se izričito podrži samo jedan model.

### 2. `.bak` nije rollback cele aplikacije

Nema dnevnika primenjenih fajlova, vraćanja prethodno aktiviranih fajlova,
uklanjanja novododatih fajlova pri povratku, niti obrade neuspešnih boot pokušaja.
`attempt` se uveća pri aktivaciji, ne pri svakom boot-u, i nigde se ne koristi
za odluku o povratku. Pogrešan config može izgubiti Wi-Fi/MQTT pristup bez
ikakvog automatskog vraćanja.

State upis uklanja stari fajl pre rename-a privremenog, pa postoji i prozor bez
state-a. Greške upisa se samo ispišu; aktivacija i reset se nastavljaju čak i
kada nije zabeležen `try_update`. Reprodukovano je ubacivanjem greške rename-a.

### 3. OTA blokira glavnu petlju i ne hrani watchdog

Manifest i fajlovi nemaju eksplicitan OTA timeout. Na runtime-u koji podržava
`socket.setdefaulttimeout` mogu naslediti globalnu vrednost postavljenu drugde;
to nije garancija koju OTA sam obezbeđuje. `urequests.py` je samo omotač za
runtime `requests`; njegova stvarna verzija ovde nije nezavisno očitana.

WDT se hrani u glavnoj petlji oko drugih poziva, ali OTA nema ni WDT argument
ni feed u download/activate petlji. Ako ceo OTA potraje duže od preostalog WDT
roka, moguć je reset i dok prenos napreduje. Konfigurisani lokalni rok je 120 s;
stvarni rok zavisi i od uspeha inicijalizacije na uređaju. Ovo je nalaz koda,
ne izmereni timeout ili reset na hardveru.

Dok OTA radi, nema redovnog merenja, MQTT/SC slanja, flush-a, HTTP status obrade
ni LED tick-a. OTA LED režim se postavi, ali njegovo periodično treptanje tada
ne nastavlja glavna petlja. Uspešan OTA reset briše minutni RAM buffer i tekuće
SC/minutne proseke. Fajl buffer ostaje ako ga paket izričito ne prepiše.
Za povremeni planski update kratak prekid merenja je prihvatljiv; zasebni taskovi
i framework za retry nisu potrebni radi toga.

### 4. Osnovni ugovor manifesta i komandi treba dovršiti

Za normalnu isporuku treba proveriti oblik manifesta, jedinstvene relativne
putanje, ciljnu vrstu uređaja, HTTP 200 za fajlove i obavezne veličine/hash-eve.
Ne dozvoliti slučajno menjanje runtime state/buffer fajlova kroz običan paket.
Prazan ili neispravan manifest može sada dati izuzetak umesto urednog odbijanja.

`require_secure_ota` proverava samo MQTT TLS flag, ne zahteva HTTPS URL-ove
manifesta/fajlova. SHA-256 iz istog manifesta potvrđuje integritet prenosa,
ne predstavlja potpis paketa. Repo MQTT putanja prosleđuje `server_hostname`,
ali ne postavlja CA/CERT_REQUIRED; ovim pregledom nije potvrđena validacija
identiteta servera na uređaju. Ovo nije zahtev da se odmah pravi PKI sistem.

Kompletan komandni payload se ispisuje pre provere tokena, uključujući token.
`reboot` ne prolazi OTA token proveru. Komande nemaju obradu RETAIN zastavice
ili identifikator zahteva: ponovo dostavljena valjana komanda opet se prihvata.
Ista pravilno evidentirana verzija obično spreči ponovnu instalaciju, ali ne i
novo čitanje manifesta; config-only/state problemi slabe i tu zaštitu. U testu
slati komande sa `retain=false`, a u logovima ne ispisivati token.

Komandni `ota_slot` i izlazni MQTT entry imaju odvojene pokazivače na klijenta.
Probe konekcija ne ažurira izlazni entry, pa naredni publish može napraviti novu
konekciju sa istim client ID-jem na istom brokeru. To je konkretna mogućnost u
kodu za proveru reconnect scenarija na test uređaju, ne potvrđena terenska greška.

## Lokalno potvrđeno

`python -B -m unittest discover -s tests -v`: **55/55 postojećih testova prolazi**.
Pre ovog pregleda nisu postojali namenski OTA testovi u toj kolekciji.

`python -B tools/check_ota_scenarios.py`: **21/21 provera sadašnjeg ponašanja
prolazi**. Alat učitava stvarne OTA module i boot kod, koristi stvarne privremene
fajlove, simulirani HTTP i ciljano ubacuje greške čitanja/rename-a i prekid.
Proverava i javni `start_update`, obradu komande i ignorisanje URL-a iz payload-a.
Prolaz ovih provera potvrđuje i opisane nedostatke; ne znači da su ispravljeni.

Granice: CPython/Windows filesystem nije MicroPython/LittleFS; nisu provereni
DNS/TLS, fizički gubitak napajanja, RAM/flash granice C3, WDT trajanje ili puni
boot aplikacije na pločici. Pozivi `mark_successful` u testu simulišu odgovarajući
korak iz `main.py`; ne pokreću celu aplikaciju. Pokušaj spoljnog čitanja GitHub
kanala nije dao upotrebljiv HTTP rezultat; dostupnost tih URL-ova nije potvrđena.

Lokalni `ota_manifest.json` ostaje stari razvojni primer `2025-11-21_01` sa LAN
URL-ovima i ne odgovara sadašnjim fajlovima. Nije pripremljen release paket.
Nema namenskoj OTA isporuci prilagođenog generatora manifesta u `tools/`.
Pri budućem pakovanju koristiti konačne bajtove za size/hash i nepromenljive
URL-ove konkretnog izdanja; pomeranje grane između čitanja manifesta i fajlova
može inače dati hash mismatch. Paket mora uključiti sve potrebne nove zavisnosti.

## Razuman obim dorade

1. **Osnovna isporuka:** ispravna evidencija verzije, provera manifesta/HTTP-a,
   obavezni hash/size, pravljenje direktorijuma po nivoima, eksplicitni timeout-i
   i WDT feed tokom napredovanja. Jedan stvarni MQTT klijent za komandni i
   publish put; testirati reconnect. Token ukloniti iz komandnog loga.
2. **Pre udaljenog višefajlnog update-a:** mali trajni dnevnik izmena i recovery
   pre importa aplikacije, vraćanje cele grupe posle greške aktivacije/lošeg
   boota, ograničen broj probnih boot-ova i kasnija potvrda zdravog rada. Obuhvatiti
   i novododate fajlove i config; sam `.bak` nije dovoljan. Greška čuvanja
   neophodnog state-a treba da prekine postupak.
3. **Potrebne operacije:** eksplicitna lista brisanja sa bekapom do potvrde
   uspeha; rename kao dodavanje novog + kontrolisano brisanje starog. Za config
   prvo definisati ograničeni patch odabranih podešavanja koji čuva identitet,
   mrežu i pristupne podatke. Pun replace samo namenskim configom za taj uređaj.

Za prvi kontrolisani test nije neophodno sve implementirati unapred: originalni
kod može demonstrirati mali uspešan paket uz dostupan USB. Za Ricu ili drugi
udaljeni uređaj bez fizičkog pristupa prvo završiti tačke relevantne za paket,
posebno recovery. Nisu predloženi dodatni retry slojevi, resume preuzimanja,
kompresija/delta paketi, A/B firmware particije ili opšti migracioni framework.

## Predlog fizičke provere na zasebnoj C3 Super Mini

1. Kada bude priključena zasebna pločica, utvrditi njen COM i identitet; **COM7
   ostaje isključen iz svih koraka**. Sačuvati eventualni postojeći sadržaj pre
   instalacije. Nije potrebno povezivati senzore za prvi OTA smoke test.
2. Koristiti MicroPython za stvarni C3 i poseban test config/UID/topic. Lokalni
   repo config je maskirani primer za S3, ne gotov C3 config. `led_status.py`
   hardkodira GPIO 48 već pri importu; taj fajl mora biti prilagođen stvarnoj
   C3 pločici ili test mora koristiti mali namenski harness bez tog LED modula.
   Sam izbor C3 board profila ne rešava LED import.
3. Poseban test manifest i server, bez menjanja produkcionog `latest` kanala.
   Prvi paket: jedan pomoćni fajl, zatim njegova zamena uz proveru hash-a,
   state-a i restarta. Potom ažuriranje `main.py` i zavisnog modula kao grupe.
4. Proveriti dodavanje fajla, novog i ugnježdenog direktorijuma, namerno pogrešan
   hash, nepostojeći URL i prekid mreže tokom drugog download-a. Očitati da su
   originali ostali celi i da naredni uredan pokušaj može uspeti.
5. Posebno menjati bezazleno config polje; potvrditi da identitet i mreža ostaju.
   Brisanje test fajla proveriti tek kada postoji implementacija brisanja.
6. Na praznoj pločici, uz USB za oporavak, ispitati loš boot i prekid tokom
   aktivacije. Sa sadašnjim kodom očekivanje je ručni oporavak; posle dorade
   kriterijum je automatski povratak svih fajlova i prethodne konektivnosti.
7. Sa uključenim WDT-om proveriti spor prenos, ceo restart, MQTT reconnect i
   novu komandu posle reconnect-a. Pravi C3 potvrđuje osnovni protokol i manji
   memorijski budžet, ali ne dokazuje S3/SPS30 terensku stabilnost.

Do ovog trenutka ništa od fizičkog postupka nije izvršeno.
