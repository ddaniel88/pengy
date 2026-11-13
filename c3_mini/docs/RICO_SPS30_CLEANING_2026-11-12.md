# Rico SPS30 — jednokratno čišćenje, 2026-11-12

Korisnik potvrđuje da su ESP32 i SPS30 ranije istovremeno ostajali bez
napajanja, bez promene PM-a. Zato se preskaču stop/start i softverski reset.
Traži ručno čišćenje ventilatora; ne pamti prethodno pokretanje tokom oko
godinu dana rada. Istorija automatskih ciklusa nije poznata. Korisnik navodi
da privremeni pogrešni podaci nisu problem zbog njegovog planiranog čišćenja
baze; obrada baze nije deo ovog zadatka.

## Promena `.07`

`sps30_diag/clean` zahteva završen i poslat novi `observe` u istoj sesiji/test
ID-ju. Dozvoljena je jedna clean akcija po posmatranju. Token, retain=false,
trajni rastući seq i zaštita od duplikata ostaju. Nema čišćenja na boot-u ili
automatskog ponavljanja posle greške/restarta.

Drajver čita automatski interval (`8004`, CRC provera), bez promene parametra:
0 znači isključeno, 604800 sedam dana. Interval ne daje datum poslednjeg ciklusa.
Ručno čišćenje šalje samo `5607` u već aktivnom Measurement režimu, bez
STOP/RESET/clear-status komandi. Pre i posle beleže se status i novi uzorci.
`info.cleaning_command_sent=true` znači uspešan I²C write, ne nezavisno
merenje brzine ventilatora ili potvrdu očišćene optike.

Prema [Sensirion SPS30 datasheet-u](https://sensirion.com/file/datasheet_sps30),
odeljci 4.2, 6.3.7 i 6.3.8, ventilator se ubrzava oko 10 s, dok se vrednosti
ne osvežavaju. Kod čeka 40 s kroz glavnu petlju (ciklus + stabilizacija), pa
uzima do deset novih DATA READY uzoraka. Clean rok je 180 s, observe 120 s;
postojeći mrežni/meteo pozivi mogu odložiti prolazak petlje.

PM sampling tog senzora kratko pauzira; meteo, MQTT, LED i OTA ostaju dostupni.
Pauza obuhvata i cancel tokom čišćenja ili write grešku posle mogućeg prijema
komande. Nema cleaning retry-a, novih taskova ili dugih sleep-ova. WDT,
OTA recovery i buffer mehanizmi nisu menjani. Redovan rad se zatim nastavlja.

## Provere i isporuka

- **88/88 host testova** prolazi, uključujući clean gating, jednokratnost,
  interval CRC, čekanje, cancel i write grešku. Retained/duplikat/reboot/token
  provera takođe koristi clean akciju.
- Rezervna S3 UID `1cdbd45c00f8`, COM12, MicroPython 1.27.0, stvarno je
  nadograđena `.06 → .07` preko OTA; novi boot i periodični MQTT potvrđeni
  bez priključenog senzora.
- `tools/check_sps30_cleaning_target.py` prošao je na toj ploči: simulirani
  I²C, jedna `5607`, 40 s simuliranog čekanja, 10 uzoraka, bez STOP/RESET-a.
  To nije hardverska provera stvarnog ventilatora/SPS30.
- Običan OTA paket: **12 fajlova, 118370 bajtova**, bez boot/recovery/config
  i runtime dnevnika. Javni URL-ovi i svi size/hash podaci provereni pre OTA.

Manifest SHA-256:
`9de6aff8475882b5b8f07ecfb6ad8f5525b7d80bca8b9d9820dea9d240e2a519`.
[Paket](https://github.com/ddaniel88/pengy/tree/rico-sps30-2026-11-12_07/ota/releases/rico-sps30-2026-11-12_07).
Assets commit `811b45e0323416ddf08a6295534483db9a60a39f`,
manifest commit `829819e0f6eec64d83c4606bc9ab5e3d95c102e5`.
Lokalni ZIP, manifest i dokazi: `deploy/rico-sps30-2026-11-12_07/`.
Lab dokazi: `deploy/sps30-clean-lab-2026-11-12/`.

## Postupak

Posle potvrde `.07`: test ID `rico-clean-20261112`, observe seq 2, zatim
clean seq 3, tek po uspešnom početnom report-u. Token se čita iz configa.
Alat bez `--send` prikazuje samo plan.

```powershell
python -u tools/rico_mqtt.py --config config.json --device pengy-wifi-rico-3e42 --action observe --test-id rico-clean-20261112 --seq 2 --send
python -u tools/rico_mqtt.py --config config.json --device pengy-wifi-rico-3e42 --action clean --test-id rico-clean-20261112 --seq 3 --send
```

Report je u `sensor_diagnostics.Sps30Sensor` na postojećem `/diag` topic-u.
Promena broja posle jednog ciklusa nije sama dokaz popravke jer se i vazduh
menja. Status 0 i CRC ne potvrđuju fizičku tačnost PM-a. Konačna opažanja sa
Rica dopunjuju ovaj zapis.

## Stvarno izvršeno na Ricu

`.07` OTA je izvršen jednim zahtevom. Novi non-retained boot izveštaj potvrdio
je `.07`; zatim su obrađene observe seq 2 i **jedna clean komanda seq 3**.
Nije bilo STOP/RESET zahteva, brisanja statusa ili promene automatskog intervala.
U prozoru praćenja viđen je jedan `.07` boot, bez dodatnog restarta.

Vremena su prijem MQTT izveštaja, Europe/Belgrade (UTC+1).

| Izveštaj | Vreme | PM2.5 prosek | Sirovi PM2.5 opseg |
| --- | --- | --- | --- |
| Pre čišćenja, observe | 11:35:21 | 3.5576532 µg/m³ | 2.9799392–4.0050736 |
| Posle cleaning/čekanja, clean | 11:37:40 | 3.44762668 µg/m³ | 3.2203626–3.61290632 |

Oba izveštaja: outcome complete, 10 DATA READY/10 prihvaćenih uzoraka,
0 CRC-neispravnih, 0 read grešaka, početni/završni status 0. Posle clean-a
`cleaning_command_sent=true`, čekanje/stabilizacija 40000 ms.

Očitani automatski interval je **604800 s (sedam dana)**. To znači da je
automatsko čišćenje podešeno, ali ne potvrđuje kada je poslednji put izvršeno.
Brojač se po specifikaciji vraća na početak pri prekidu napajanja.

Komanda je primljena i posle njenog ciklusa ponovo su očitani novi podaci;
nema nezavisnog fizičkog merenja ventilatora u ovom udaljenom radu. Uočene
vrednosti pre/posle su praktično u istom opsegu: nije dobijena vidljiva
promena prijavljenog simptoma. To ne dokazuje fizičku tačnost ni tačan uzrok
niskog PM-a. Ciklus nije ponavljan.

Posle završnog report-a potvrđen je i redovan PM/meteo minut: PM2.5
3.62281668 µg/m³. Rico nastavlja rad sa mrežom i komandnim pristupom.
Kratka provera nije dokaz dugoročne stabilnosti.

Ceo raw report i telemetrija su u `rico-live.jsonl`, sažetak u
`cleaning-result.json` u navedenom ignorisanom release direktorijumu. Javni
paket nije menjan posle hash provere. Korisnikove radne izmene/config nisu
prepisivani; trenutna grana ostaje develop. Host nadzor je završen posle provere.

Sledeći seq mora biti **veći od 3**. Čišćenje se ne ponavlja automatski;
preporuka posle ovog nalaza je dalje poređenje/fizička provera kad bude dostupna,
bez ponavljanja istog čišćenja ili naponskog restarta bez novog razloga.
