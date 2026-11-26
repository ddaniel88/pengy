# Rico — stvarna OTA isporuka 2026-11-12

Korisnik je posle pregleda lokalnih testova izričito odobrio OTA i prihvatio
preostali rizik prve aktivacije starim updaterom. Ažuriran je samo Rico
`pengy-wifi-rico-3e42`. Nije bilo USB pristupa niti slanja config fajla.

## Isporuka

Pre slanja potvrđene su nove MQTT poruke sa starim firmware-om
`2026-11-06_03`, uključujući novu periodičnu dijagnostiku. Primljene retained
poruke nisu računane kao novi događaji.

Objavljen je tačan prethodno pregledani paket `2026-11-12_06`: 14 fajlova,
122621 bajt firmware sadržaja, bez konfiguracije, tokena i runtime dnevnika.

- [Nepromenljivi tag sa paketom](https://github.com/ddaniel88/pengy/tree/rico-sps30-2026-11-12_06/ota/releases/rico-sps30-2026-11-12_06)
- Assets commit: `fe8936d089f13b73d500d698b136592cfba35433`.
- [Commit postojećeg OTA manifesta](https://github.com/ddaniel88/pengy/commit/f3dca29633d30dfcf85300b3e7f888d8fecf1750).
- Manifest SHA-256:
  `1d145267c8a579cc3669832a4dbac5806c7b9a8543e3cb3920cad3dbeea37377`.

Svih 14 stvarnih javnih HTTPS URL-ova je pre OTA komande preuzeto i provereno
prema size/SHA-256 iz odobrenog manifesta. Tek zatim je manifest postavljen
na postojeću `C3mini-SEN55/ota/latest/manifest.json` putanju i nezavisno
preuzet/proveren. Stari manifest je sačuvan lokalno. Objavljivanje koristi
privremeni Git index i commit-tree, bez checkout-a ili staging-a korisnikovih
izmena; lokalna grana ostaje `develop`.

Poslata je **jedna** OTA komanda, QoS1/retain=false, sa tokenom pročitanim iz
lokalnog configa. Broker je vratio PUBACK. Komanda nije ponavljana tokom
čekanja preuzimanja/pokretanja. Token nije ispisivan u logove.

## Potvrda sa Rica

Vremena su prijem poruka, Europe/Belgrade (UTC+1), ne precizna vremena
pojedinačnih senzorskih čitanja. Sat uređaja i prijem nisu poistovećeni.

| Vreme | Potvrda |
| --- | --- |
| 11:07:58 | Novi, non-retained `kind=boot`, firmware `2026-11-12_06`, reset cause 2, prethodna faza `OTA_CYCLE`, Wi-Fi true, RSSI -62, net_errno null |
| 11:09:20 | Novi `/minute` sa PM i meteo vrednostima; PM2.5 približno 3.98 µg/m³ |
| 11:10:10 | Završen početni SPS30 izveštaj `rico-20261112-first`, faza observe |
| 11:11:18 | Redovan PM/meteo minut ponovo stigao posle probe-a; PM2.5 približno 3.62 µg/m³ |

Tokom probe-a očekivano je stigao i minut samo sa meteo podacima; PM nije
zamenjen nulom. U ovom prozoru praćenja viđen je jedan novi boot `.06`, bez
novog restarta/vidljivog povratka na staru verziju. Komandna obrada je potvrđena
izvršenim SPS30 observe zahtevom i njegovim izveštajem.

Ne postoji USB hash očitavanje Rica iz ove sesije. Provereni su javni bajtovi,
stari updater ima size/hash provere, a uređaj je potvrdio novu izvršnu verziju,
merenje i MQTT. Runtime `ota_state.json` nije direktno očitan. Ovo je kratka
provera rada, ne dokaz dugoročne stabilnosti ili svih budućih OTA nadogradnji.

## Prvi stvarni SPS30 nalaz

Posle povratka poslat je samo `observe`, test ID `rico-20261112-first`, seq 1.
Nisu slati STOP/START, reset, clear status ili fan cleaning zahtevi. Redovan
START drajvera posle ESP32 boot-a ostaje deo uobičajenog rada.

- SPS30 firmware **2.2**, product `00080000`.
- Početni i završni sirovi status **0**; FAN, LASER i SPEED nisu postavljeni.
- DATA READY: **10 yes, 0 no, 0 errors**.
- **10/10 prihvaćenih novih uzoraka**, 0 CRC-neispravnih, 0 grešaka čitanja;
  svih deset polja ima nula CRC grešaka, bez odbacivanja po opsegu.
- Sirovi PM2.5: **3.5608328–5.4544376 µg/m³**.
- Trimovani rezultat iste grupe: **4.676864 µg/m³**.

U ovoj konkretnoj grupi nisu primećeni CRC izbor uzoraka, stari/nepripremljeni
podaci ili računanje koje bi visoka sirova očitavanja pretvorilo u mali broj.
Male vrednosti već dolaze iz SPS30. To ne dokazuje fizičku tačnost senzora,
ispravan protok/napajanje ili uzrok ranijeg simptoma. Status 0 nije optička
kalibracija niti poređenje sa referentnim uređajem. Sledeća intervencija treba
da bude zasebna odluka posle ovog početnog nalaza; u ovoj isporuci nije izvršena.

## Lokalni dokazi i nastavak

U ignorisanom `deploy/rico-sps30-2026-11-12_06/`:

- `publication.json`: commit-i, javni manifest i rezultat provere URL-ova;
- `previous-latest-manifest.json`: prethodni manifest;
- `before-ota.jsonl`: početno pasivno praćenje;
- `ota-live.jsonl`: novi boot, minuti i ceo sirovi SPS30 izveštaj;
- `deployment-result.json`: sažetak stvarno potvrđenog ishoda.

Originalni ZIP ostaje nepromenjen. Lokalni config i prethodne korisnikove
izmene nisu menjani. Nisu otvarani serijski portovi. [Postupak dijagnostike i
ograničenja](RICO_SPS30_DIAGNOSTICS_2026-11-12.md) ostaje primenljiv; ovaj zapis
zamenjuje ranije stanje „nije objavljeno / nije preneto na Rico“.

Za sledeću SPS30 komandu koristiti seq **veći od 1**, uz isti test ID ako se
nastavlja ova sesija bez reboot-a. Ovaj početni observe je završen; redovan
rad se automatski nastavio. MQTT host praćenje je završeno posle provere.
