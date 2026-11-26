# Rico `.07`: observe command_failed, bez nove intervencije

14.11.2026. Korisnik je dostavio stvarni observe odgovor i zatim izvod
RawMqttMessages. Rico nije dostupan USB-om, samo preko OTA/MQTT.
Konfiguracija nije menjana, nije poslata nova observe/START/RESET/CLEAN/OTA
komanda. Izvršen je samo pasivni MQTT watch od 80 sekundi; scan nije izvršen.

## Potvrđen uzrok završetka probe

Firmware je `2026-11-12_07`; test `rico-observe-20261114-01`, seq4 prema
korisnikovom komandnom zapisu. Prijavljeni su OSError na version, product,
serial, cleaning_interval i start, uz `initial_started=false`.

Završni `command_failed` nastaje u fazi **start**:

```text
sensors/sps30_probe.py:132 -> sensor._start_measurement()
sensors/sps30.py:73       -> self.i2c.writeto(0x69, packet)
packet                   -> 00 10 03 00 ac
```

Ovo je START merenja u float formatu, a ne reset ili čišćenje. U toj funkciji
izvor OSError-a je I²C write; `_started=true` se postavlja tek posle uspešnog
upisa. Raniji metadata pozivi koriste `_read_words`: write na liniji101 ili
read na102; dostavljeni odgovor ne otkriva koja od te dve operacije je pala.

DATA READY i uzorkovanje nisu ni započeti. Zato `crc_bad=0`, `read_errors=0`
i `last_errno=null` u samples nisu dokaz ispravne I²C veze: ti brojači
pokrivaju drugi deo probe, do kog ova sesija nije stigla.

## Zatražene vrednosti i stvarna dostupnost

| Podatak | Rezultat |
| --- | --- |
| Tip izuzetka | `OSError` |
| Puni `repr(exc)` | Nije sačuvan u `.07` izveštaju; nepoznat |
| `exc.args` | Nisu sačuvani; nepoznati |
| Stvarni errno | Nepoznat; ne izmišljati ENODEV/EIO/ETIMEDOUT |
| Mesto završne greške | START, `sensors/sps30.py:73`, `i2c.writeto` na0x69 |
| I²C profil iz lokalnog Ricovog configa/koda | I2C0, SDA GPIO4, SCL GPIO5,100kHz |
| Trenutni pinovi očitani iz živog I²C objekta | Nisu očitani |
| Jednokratni scan postojeće magistrale | Nije izvršen; `.07` nema takvu MQTT komandu |
| Trenutni ACK0x69 | Nije potvrđen; START write je prijavio OSError |
| BME280 ACK/chip ID | Nije očitan; lokalni config uključuje BME280, default0x76 |

Tačan `.07` probe kod na liniji165 radi samo
`self.info[stage + "_error"] = type(exc).__name__`. Originalni repr/args/errno
ne mogu se rekonstruisati iz tog stringa. Postojeće MQTT komande i HTTP
status/info putanje ne izlažu I²C scan ili proizvoljan read/exec.

## Telemetrija pre intervencije

Vremena u ovom odeljku su **Europe/Belgrade**, po DB `ReceivedAtUtc` +1h.
Korisnikov izvod je korišćen samo za ovaj sažetak; komandni token nije kopiran.

| DB Id | Vrsta | Prijem | Nalaz |
| --- | --- | --- | --- |
|18927|minute|21:50:06|PM prisutan, PM2.5 oko4,36; nema temperature/vlage/pritiska |
|18931|agg|21:53:07|PM prisutan, PM2.5 oko4,26; nema meteo polja |
|18936–18988|diag|21:55:37–22:35:37|Pet periodičnih poruka u koraku oko10min, wifi=true, wifi_fail_count=0, net_errno=null |
|18991|cmd|22:37:12|Korisnikov observe seq4, retain=false |

Uptime raste od210183712 do212583992ms u četrdeset minuta, bez resetovanja
brojača u prikazanom intervalu. Python `mem_free` je približno8MB.
To pokazuje aktivan rad dijagnostičke petlje i MQTT-a; samo po sebi ne
dokazuje ispravnost svih aplikacionih ili hardverskih delova.

Pasivni watch oko22:42 primio je samo tri retained poruke koje odgovaraju
istom starom minute/agg/periodic stanju. Tokom80s nije zabeležen novi
non-retained minut/meteo podatak. Nije potvrđeno da BME280 sada odgovara.

Nedostatak BME polja prethodi dostavljenom observe-u. To ne dokazuje da je
BME prestao u istom trenutku kad i SPS30, niti da je uopšte tada bio uspešno
inicijalizovan. Ostaje otvorena mogućnost problema zajedničke magistrale,
veze ili napajanja; sam trajni kvar SPS30 nije ovim dokazima utvrđen.

## Granica daljeg postupka

Puni izuzetak, stvarni bus/pinovi i jednokratni scan zahtevaju direktni
pristup ili novu ugrađenu dijagnostičku komandu. Postojeći `.07` ih ne daje.
OTA bi zahtevao restart ESP32 i redovnu inicijalizaciju, koja šalje SPS30
START i čiji BME280 konstruktor može resetovati BME280. Zato OTA nije
korišćen kao zamena za snimanje istog postojećeg stanja pre resetovanja.

Ako se naknadno odobri promena tog uslova, post-OTA rezultat mora se
označiti kao rezultat posle ESP32 restarta, a ne prvobitni scan/izuzetak.
Sledeći observe seq mora biti veći od4 ako nije bilo drugih prihvaćenih komandi.

Dokazi: `deploy/rico-observe-failure-2026-11-14/user-observe.json` (kopija
korisnikovog odgovora bez ključa) i `rico-live.jsonl` (pasivna telemetrija).
Firmware artefakti pregledani u `deploy/rico-sps30-2026-11-12_07/package/`.
