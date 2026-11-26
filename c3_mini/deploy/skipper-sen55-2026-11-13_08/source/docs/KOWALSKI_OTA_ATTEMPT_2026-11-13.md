# Kowalski — objavljivanje i nepotvrđena OTA isporuka, 2026-11-13

Korisnik je zatražio izvršenje pripremljenog postupka, zatim izričito odobrio
javno objavljivanje tačnog `2026-11-13_01` paketa u `ddaniel88/pengy`, privremenu
promenu zajedničkog latest manifesta i OTA. Kasnije je posebno odobrio jednu
obnovu postojeće MQTT sesije. USB samog Kowalskog trenutno nije dostupan.

## Objavljeno i provereno

- [Release grana i paket](https://github.com/ddaniel88/pengy/tree/kowalski-sps30-2026-11-13_01/ota/releases/kowalski-sps30-2026-11-13_01).
- Assets commit: `763b9b985f7bfd7fb38f5f04dbb1d606f8c3adc8`.
- 15 fajlova, 133872 bajta; javni manifest i svi artefakti provereni preko
  stvarnih javnih URL-ova, veličina i SHA-256. Paket nije menjan od lab provere.
- Manifest SHA-256:
  `a92120a91fb63c65de44a7edf8547c71c8237a8a7c21b645fe0029da72e72246`.
- Lokalno provereno da poznate stvarne pristupne vrednosti iz Kowalski/lab
  configa nisu u objavljenim fajlovima. Nema configa/runtime dnevnika u paketu.
- Privremeni latest commit: `ba8e699ab70cae95a671fef66e44c4b5c8fa9de1` na
  `C3mini-SEN55`; javni configured manifest proveren pre slanja komande.
- Prethodni latest vraćen commitom
  `fedd02bfd7ff42b5fa56d81e6d4148a0caf1796e`. Release grana ostaje dostupna.
  Za novi OTA pokušaj potreban je novi eksplicitni prozor za configured latest;
  hash-gate alata namerno odbija prethodni zajednički manifest.

Objavljivanje koristi zaseban privremeni Git indeks i commit-tree, bez checkout-a
ili staging-a korisnikovih radnih izmena. Radna grana ostaje `develop`.

## Šta je poslato i opaženo

Prikupljanje na primarnom brokeru počelo je pre OTA i filtrira komandne topic-e
iz logova. Retained početni izveštaji izdvojeni su od novih poruka.

1. Jedan standardni OTA zahtev na `/cmd`, posle pune javne provere paketa.
2. Jedan ponovni standardni zahtev nakon što `.03` i dalji rad potvrđuju da
   nema očekivanog novog boota.
3. Jednokratna obnova samo MQTT sesije poznatim native client ID-jem
   `pengy_9c139eaba9a4`, posebno odobrena. To privremeno istiskuje postojeću
   MQTT vezu, bez ESP32/SPS30 reset komande. Posle sledećeg novog minuta jedan
   OTA zahtev na `/cmd/ota`. Broker je prihvatio sve tri komande.

Nisu slati `observe`, `restart`, `reset`, `clean`, `reboot` ili drugi senzorski
zahtevi. Nije bilo USB pristupa Kowalskom, upisa configa ili OTA runtime stanja.

**Nadogradnja nije potvrđena.** U logu nema novog boota ni `.01` firmware
izveštaja, niti `/sps30_raw`. Poslednji potvrđeni firmware ostaje `.03`.
PUBACK dokazuje prihvat komande na brokeru, ne njenu obradu na uređaju.
Bez serijskog ispisa ne razlikujemo nedostavljenu/neobrađenu komandu od
odbijanja, problema s tokenom, manifestom ili preuzimanjem. Odvojene publish/
downlink instance u starom kodu jesu potvrđene u izvoru, ali nisu dokazan uzrok
ovog konkretnog neuspeha. Nema osnova za dodatno nasumično ponavljanje.

## PM se vratio tokom praćenja

Primljeno je **15 novih `/minute` i 2 nova `/agg`** izveštaja. Prvi minuti imaju
samo meteo, zatim **11 novih minuta sadrži PM**. Nije viđen novi boot;
periodični dijagnostički izveštaji i dalje prijavljuju `.03` i rastući uptime.

Europe/Belgrade, UTC+1, 13.11.2026:

| Događaj | Vreme prijema | Timestamp merenja | PM2.5 |
| --- | --- | --- | --- |
| Prvi vraćeni PM minut | 10:33:15 | 10:32:41 | 725.3911 µg/m³ |
| Poslednji uhvaćeni PM minut | 10:43:14 | 10:42:41 | 383.97232 µg/m³ |

Vrednosti su u dozvoljenom opsegu filtera, ali to ne potvrđuje fizičku tačnost.
Ovaj povratak PM-a nije dokaz uspešne OTA nadogradnje. Sirovi SPS30 odgovor još
ne postoji u dokazima, pa se ne može zaključiti da li veliki brojevi nastaju u
senzoru, dekodiranju ili kasnijoj obradi. Filter nije menjan.

## Sledeći potreban pristup

Korisnik je potvrdio da USB sada nije dostupan. Za nastavak treba očitati
stvarni Kowalski serijski ispis/OTA grešku i proveriti aktivnu konfiguraciju
bez izlaganja pristupnih podataka. Ako je moguće ostaviti SPS30 napajan dok se
ESP32 povezuje, zadržava se bolja šansa snimanja iste anomalije. Ne pokretati
SPS30 reset ili čišćenje kao pripremu. Postojeći potpuni bekap i config ostaju.

MQTT posmatrač je zaustavljen nakon ovog snimanja; nema obećanog daljeg host
nadzora. Ograničeni raw capture još nije potvrđen na Kowalskom.

Lokalni dokazi: `deploy/kowalski-sps30-2026-11-13_01/`, posebno
`publication.json`, `prepublication-check.json`, `deployment-timing.json`,
`mqtt-reconnect.json`, `deployment-status.json`, `observation-result.json` i
`kowalski-live.jsonl`. Prvobitne host/lab provere su u
[pripremi paketa](KOWALSKI_SPS30_CAPTURE_2026-11-13.md).
