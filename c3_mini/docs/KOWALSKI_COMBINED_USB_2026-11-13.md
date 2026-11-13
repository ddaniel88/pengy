# Kowalski — objedinjeni USB paket 2026-11-13_04

Korisnik je odobrio jedan update koji spaja raw SPS30 dijagnostiku iz `.01`
i OTA dorade grane `codex/ota-stability`. To sada zamenjuje raniji plan da se
Kowalski nadogradi samo na `.01`. Stari `.01` paket ostaje sačuvan kao prethodna
verzija, ali nije paket za ovaj objedinjeni upgrade.

## Sadržaj

- 15 Python fajlova, 140927 bajtova. Uključen je isti neizmenjeni boot/recovery
  za prvo USB uvođenje zaštita na `.03` uređaj, plus tačni `.04` runtime bajtovi
  već testirani na rezervnoj S3.
- Sirovi SPS30 odgovori sa CRC, READY, svih deset polja, odlukom i obračunom;
  ograničeni `/sps30_raw` report-i. PM 0..1000 filter i račun nisu menjani.
- Novi OTA request ID, `/ota_status`, pinovani per-device manifest i retained/
  pending/trial zaštite; očuvan oporavak i provere fajlova.
- Config i runtime dnevnici nisu sadržaj paketa. Čuva se stvarni config sa
  priključenog uređaja, ne kopija iz arhive. Nema erase-a ili MicroPython .bin.

Manifest SHA-256:
`1938f9f7cd374a7ad9183a3e12ec54e9634d6cd213189bbe5c1a4c67cb77875d`.
Manifest je **samo za USB**, a njegove `example.invalid` adrese se ne koriste
pri prenosu. Za budući mrežni OTA napraviti običan paket bez boot/recovery i
sa stvarnim proverljivim URL-ovima; ovaj bootstrap manifest nije za taj put.

## Iz korena projekta ili raspakovanog kita

Plan bez pristupa uređaju/mreži:

```powershell
python tools/kowalski_combined.py plan
```

Kada je poznat pravi Kowalski port:

```powershell
python -u tools/kowalski_combined.py upgrade --port COM14
```

COM14 je port prijavljen u ovoj sesiji; pri budućem povezivanju ponovo proveriti.
Ne koristiti `--lab` na Kowalskom. Alat pre upisa proverava fizički UID
`9c139eaba9a4`, config UID `pengy-wifi-kowalski-a9a4`, board, epoch i postojeći
PM filter. Podržane osnove su `.03` od 06.11, `.01` od 13.11 i isti `.04`.

Pravi svež hash-proveren bekap svih uređajevih fajlova u
`usb-kit/deploy/kowalski-combined-2026-11-13_04/usb-installs/<UTC>/before/`,
ili ekvivalentnu putanju unutar raspakovanog kita. Bekap uključuje config,
stari OTA state/manifest i preostale `.ota`/`.bak` dokaze. Staging se proverava
čitanjem i MicroPython compile-om; zatim transakcija aktivira grupu, proveravaju
se aktivni hash-evi i identičnost configa, pa se restartuje samo ESP32.
WDT se hrani tokom prenosa; aktivacioni host timeout je 60 s.

Postoji automatski trial/rollback, ali se uspeh ne upisuje unapred. Nova
aplikacija sama potvrđuje verziju nakon komandne pretplate, diag publish-a i
30 s rada. Kod prvog bootstrap-a i dalje ne tvrditi atomarnost za svaki trenutak
prekida napajanja; USB i novi bekap ostaju put za pregled/oporavak.

## Prikupljanje

U ovom projektu je sačuvan sveže očitan privatni config; posmatrač ga bira
automatski, uz prednost sveže USB kopije sa odgovarajućim UID-jem:

```powershell
python -u tools/kowalski_combined.py watch --seconds 1200
```

Portable ZIP nema config. Ako još nema privatne USB kopije, zadati stvarni
`--config` fajl. Putanja se apsolutno razrešava pre pokretanja podprocesa.
Tokeni i komandni topic-i ne ulaze u MQTT log.

Opciona početna USB raw provera, pre restarta/čišćenja, dostupna je kroz
`python -u tools/kowalski_usb_preflight.py --port COM14`. Ona zaustavlja app
petlju u raw REPL-u, pa odmah nastaviti upgrade-om; ne ostavljati uređaj tako
zaustavljen dok radi WDT. Ne šalje SPS30 START/STOP/RESET/CLEAN.

Posle novog `.04` boota proveriti `/ota_status: confirmed`, `/minute`, prvi
novi `/agg` posle agregacionog prozora i `/sps30_raw`. Retained početne poruke
nisu dokaz novog boota ili novog merenja. PM može biti izostavljen uz validan
meteo ako ga filter odbaci. Nova inicijalizacija šalje START float formata,
ne SPS30 reset ili čišćenje. Za nezavisno dekodiranje:

```powershell
python tools/kowalski_combined.py decode
```

## Provereno pri pripremi

126 host testova prolazi **nad tačnim kombinovanim payload-om i njegovim
zamrznutim installer-om**, uključujući `.03` osnovu, backup/config, trial i
loš-boot rollback i stvarnu trial potvrdu preko zatečene stare oznake
`test-ota-1`. Svih 13 runtime fajlova identično je fizički proverenom
lab `.04` paketu; dva boot/recovery fajla su neizmenjena proverena osnova.
Ovo nije isto što i potvrda rada stvarnog Kowalskog; nju beležimo odvojeno.

ZIP se pravi po izričitoj listi dozvoljenih fajlova. Privatni backup-i i
`connected-kowalski.local.json` se nikada ne dodaju u arhivu, čak ni posle
stvarne instalacije kada već postoje unutar radnog kit direktorijuma.
