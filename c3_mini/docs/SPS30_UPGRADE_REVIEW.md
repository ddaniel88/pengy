# SPS30 — provera nadogradnje i plan testa na Kowalskom

Datum: 2026-11-09. Rico je u drugom gradu i korisnik nema skori fizički pristup.
Kowalski u Nišu je kandidat za kasniju nadogradnju i kontrolisano posmatranje.
Nijedan uređaj nije u ovom radu restartovan, preprogramiran ili promenjen OTA-om.

## Stvarni izvori poređenja

- Prethodni Rico izvor očitan pre instalacije:
  `deploy/rico-2026-11-06/backup/device/`, Pengy `2025-11-21_02`.
- Paket prenet pri instalaciji: `deploy/rico-2026-11-06/package/`.
- Naknadno preneti `main.py`: `deploy/rico-2026-11-06/fix-03/`, verzija
  `2026-11-06_03`. Drajver SPS30 iz paketa identičan je izvoru `.03`.
- Sadašnja lokalna priprema: `2026-11-09_01`, opciona SPS30 dijagnostika.

Bekap je stvaran izvor sa Rico pločice, ne pretpostavljena Git verzija. Kod i
runtime na Kowalskom nisu očitani u ovom pregledu. Korisnik navodi da je stariji
firmware i da nema najnovije zaštite; to treba potvrditi pre prenosa. Pravilo u
novom firmware-u dopušta validnu nulu i ne šalje neispravne PM vrednosti.

Poređenje nadogradnje `.03` sa bekapom pokazuje isti I²C START (`0x0010`, float
format `0x0300`), isto čitanje 60 bajtova (`0x0300`), CRC algoritam i raspored
četiri PM float-a. Isti su board profil, sensor manager/factory, broj uzoraka
10, razmak 2 s i trimovanje po jednog minimuma/maksimuma. Nema faktora koji
koncentracije deli sa 10 ili množi LED procentom.

## Razlike koje mogu promeniti objavljene podatke

1. Pre nadogradnje uzorak je bio prihvaćen kada je PM1 imao ispravan CRC, čak i
   ako je neki drugi PM field bio `None`. Verzija `.03` zahteva sva četiri PM
   polja sa ispravnim CRC-om. Zato se neki uzorci sada odbacuju.
2. Ako bilo koje PM polje izađe iz 0..1000 ili nije konačan broj, sada se odbacuje
   ceo minutni PM rezultat. Takvi periodi mogu nedostajati u grafikonu.
3. Nula više ne postaje `None` u proveri zdravlja senzora. To sprečava nepotrebne
   reinicijalizacije, a ne smanjuje normalne pozitivne vrednosti.

Za valjana ulazna merenja stari i novi drajver daju identične rezultate: 50
ostaje 50, 100 ostaje 100, kao i svih 200 nasumično generisanih ispravnih ciklusa.
Trimovanje jednog kratkog skoka postojalo je i pre nadogradnje.

**Dokazani uslovni efekat CRC izbora:** pet uzoraka PM2.5=2 i pet PM2.5=100,
pri čemu samo visokih pet ima pogrešan CRC u PM10, daju PM2.5=51 po starom
pravilu, a PM2.5=2 po novom. To pokazuje da izbor uzoraka može sniziti rezultat.
Ne dokazuje da je ovo uzrok na Ricu: sirovi okviri i brojači grešaka sa Rica
nisu dostupni. CRC zaštitu ne treba uklanjati ili prihvatati neispravne podatke
samo zato da bi brojevi izgledali veći.

Reprodukcija na računaru, bez uređaja ili mreže:

```powershell
python -B tools/compare_sps30_upgrade.py
```

Alat zahteva lokalni bekap (ili odgovarajući `--baseline` direktorijum). Izveštaji
za produkcionu `.03` i novu dijagnostičku pripremu nalaze se u ignorisanom
`deploy/rico-2026-11-06/investigation-2026-11-09/`. Ne sadrže pristupne podatke.

## Pasivna provera Rica 2026-11-09

Uz odobren mrežni pristup, posebna MQTT pretplata sa jedinstvenim client ID-jem
tokom oko 190 sekundi primila je četiri nove `minute` poruke, sve sa PM poljima,
na razmacima `ts` od 60, 60 i 60 s. PM2.5 je bio 1.718–2.091 µg/m³. Prva
retained poruka nije brojana kao novo merenje. Periodična dijagnostika potvrđuje
verziju `2026-11-06_03`. Nisu slane komande uređaju ili menjana podešavanja.

U tom kratkom prozoru nije bilo PM-praznih minuta ili duplih merenja. To ne
isključuje odbačene uzorke unutar minuta niti ranije odbačene cele cikluse.
Postojeća dijagnostika ne daje broj tih uzoraka. Posmatranje je završeno i veza
zatvorena. Sažetak je u lokalnom `mqtt-passive.jsonl` u gornjem direktorijumu.

## Pripremljena opciona dijagnostika — `2026-11-09_01`

U **postojeći** `device` odeljak radnog Kowalski configa dodati samo:

```json
"sps30_diagnostics": true
```

Ne zamenjivati ceo `device` odeljak ili koristiti Rico config. Bez ove stavke,
ili za bilo šta osim JSON `true`, dijagnostika je isključena. Ne menja se lokalni
maskirani `config.json` da bi se simulirao stvarni radni config.

Kada je uključena, postojeći MQTT `diag` dobija:
`sensor_diagnostics.Sps30Sensor` sa sledećim podacima:

- `totals`: ciklusi, prihvaćeni uzorci, uzorci sa lošim CRC-om, greške čitanja,
  greške START-a i ciklusi odbačeni zbog opsega; brojači važe za trenutnu
  instancu senzora i resetuju se pri reinicijalizaciji/resetu.
- `last`: poslednji ciklus, broj traženih/prihvaćenih uzoraka, greške, odbacivanje
  po opsegu, min/max i CRC brojevi po PM polju, poslednji tip greške/errno i
  konačan rezultat.
- `last.raw_pm`: najviše 16 redova oblika
  `[PM1, PM2.5, PM4, PM10, accepted]`, pre trimovanja. `null` znači da CRC tog
  polja nije prošao; NaN/Inf su tekst radi ispravnog JSON-a. `pm_min`, `pm_max`
  i `crc_bad_fields` koriste isti redosled četiri polja. Min/max pokrivaju sva
  očitana konačna polja, uključujući polja iz delimično CRC-neispravnog uzorka.

Trace je samo za poslednji ciklus; ukupni brojači olakšavaju uočavanje grešaka
između periodičnih poruka, dokle god senzor nije reinicijalizovan. Neispravne
sirove vrednosti pojavljuju se samo u dijagnostici, nikad kao MQTT/SC merenje.
Ovo ne očitava SPS30 hardverski status niti potvrđuje ispravnost lasera/protoka.

Nema novih I²C komandi, čitanja senzora, sleep-ova, tajmera, NTP-a ili dodatnog
rasporeda MQTT poruka. Postojeći `diag` payload je veći kada se uključi ova
opcija; u RAM-u se čuvaju fiksni brojači i jedan ograničen trace. Dijagnostički
izuzeci se hvataju tako da ne prekinu normalno merenje. Pravila prihvatanja,
trimovanje, PM granice, watchdog, buffer, OTA i LED raspored nisu menjani ovim
dodatkom. Postojeći periodic diag ritam ostaje kakav je konfigurisan.

Provera: **55/55 host testova prolazi**. Testirani su isti rezultati, I²C pozivi
i čekanja sa uključenom/isključenom dijagnostikom, delimičan CRC kvar, opseg,
NaN/Inf JSON, greške čitanja/START-a, ograničavanje memorije, konfiguraciono
uključivanje i preživljavanje dijagnostičke greške. Test na fizičkom uređaju i
prenos nisu obavljeni.

## Kasniji test na Kowalskom

**Stanje 2026-11-10:** korisnik je zatražio prvo instalaciju istog produkcionog
paketa kao na Ricu. Kowalski je dobio `2026-11-06_03`, sa proverenim punim
bekapom i sačuvanim sopstvenim configom/runtime-om. SPS30 je tokom USB rada bez
napajanja, pa PM nije proveren. `.09` i njegova opciona dijagnostika nisu preneti;
donji postupak ostaje moguć naredni korak ako poređenje to zahteva.
[Detalji instalacije](KOWALSKI_DEPLOYMENT_2026-11-10.md).

1. Pre prenosa potvrditi pločicu/runtime/verziju i sačuvati njene fajlove i radni
   config. Snimiti početna MQTT merenja. Rico i Niš nisu uporediva referentna
   lokacija za apsolutnu koncentraciju.
2. Zadržati Kowalski napajanje, položaj, board/senzore i sampling opcije.
   Nadograditi provereni komplet, sa njegovim radnim configom i uključenom
   gornjom opcijom. Repo `config.json` je maskiran i nije za direktan upload.
   Ne brisati flash i ne menjati MicroPython samo radi ovog testa bez posebnog
   razloga. Novoj pripremi su obavezni i `sensors/sps30_diag.py`, ažurirani
   `sensors/sps30.py`, `sensors/factory.py`, `sensors/manager.py` i `main.py`, uz
   ostale već potrebne module paketa.
3. Posle inicijalnog stabilisanja posmatrati i `minute` i postojeći `diag` tokom
   više ciklusa, po mogućnosti i tokom prirodnog porasta čestica. Bez namernog
   izlaganja senzora gustoj čađi ili promene mesta između poređenja.
4. Ako su sirova PM2.5 polja visoka a rezultat nizak, proveriti prihvaćeni broj i
   `crc_bad_fields`. Ako su ciklusi `range_rejected`, visoki periodi su preskočeni.
   Ako su svi sirovi podaci niski i CRC ispravan, računanje/prosek ih ne smanjuje;
   za fizičku tačnost i dalje treba referentni uređaj ili pregled samog senzora.

Promena koncentracije pre/posle na različitom vremenu sama nije dokaz regresije,
jer se i vazduh menja. Ključni dokaz je sirovi ulaz i konačan rezultat istog
ciklusa. Sam uspešan test na Kowalskom ne isključuje specifičan problem Rica.
