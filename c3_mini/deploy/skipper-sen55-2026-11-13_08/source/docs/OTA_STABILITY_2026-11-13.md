# OTA stabilnost — odvojena grana, 2026-11-13

Korisnik je zatražio unapređenje OTA na novoj grani, uz očuvanje pripremljene
Kowalski USB nadogradnje. Rad je na lokalnoj grani `codex/ota-stability` i u
izdvojenoj kopiji `deploy/ota-stability-2026-11-13/source/`. Glavni checkout
ostaje `develop`. Nijedan proizvodni uređaj nije menjan niti je nova verzija
objavljena na GitHub ili shared latest. Spremni Kowalski `.01` USB/OTA paket
i njegov manifest ostaju identični. Nova razvojna oznaka je `2026-11-13_04`;
`.02` i `.03` bili su međukoraci laboratorijske provere.

## Šta već postoji iz Rico rada

Ovo ne kreće od starog OTA pregleda od 09.11. Aktuelna osnova iz Rico `.06/.07`
već zahteva size/SHA-256, štiti config/runtime/boot/recovery, ograničava
manifest/fajlove, proverava HTTP status i slobodan prostor, hrani WDT između
I/O operacija i koristi transakciju grupe sa pre-app boot oporavkom. Trial
traži MQTT komandnu pretplatu, diag publish i najmanje 30 s rada. PM nije uslov.
Te zaštite i postojeći rollback testovi ostaju.

Uzrok neuspešnih Kowalski `.03` OTA pokušaja nije potvrđen. Promene ispod
otklanjaju konkretne vidljive nedostatke protokola i validacije; ne dokazuju
retroaktivno zašto Kowalski nije izvršio komandu.

## Prva ciljano implementirana dopuna

### Potvrda prijema i ishoda

OTA zahtev ima opcioni `request_id` (1–48 slova/cifara/`-`/`_`). Stara token/op
komanda ostaje podržana i dobija lokalni `legacy-N` ID. MQTT callback samo
validira i smešta zahtev/receipt, ne objavljuje poruku rekurzivno. U RAM-u su
najviše četiri receipt-a i jedan zahtev; pending/aktivni zahtev se ne prepisuje.

Main šalje na `<base>/<uid>/ota_status`, retain=false i bez offline reda:
`accepted`, `rejected` sa razlogom, `starting`, `manifest_validated`,
`downloading` sa putanjom fajla, `activating`, `rebooting`, `failed`,
`not_newer` ili `confirmed`. `confirmed` nastaje tek posle postojeće stvarne
trial potvrde. Objave su best effort; ne tvrdi se garantovana isporuka svakog
međukoraka, naročito neposredno pre restarta. HTTP/update ne zavisi od uspeha
status objave. Koriste se postojeći MQTT timeout/retry/cooldown i WDT feed;
pri reconnect-u status poruke odmah se vraća komandna pretplata.

Request ID se atomarno čuva u postojećem OTA state-u, bez tokena ili URL-a.
Boot i periodični diag dobijaju odabrana OTA state polja. Zahtev tokom otvorenog
trial-a odbija se pre promene state-a ili preuzimanja manifesta, da raniji
trial ne bi bio pogrešno potvrđen pod ID-jem nove komande.

### Tačan manifest za jedan uređaj

Komanda može opciono navesti `manifest_url`, `manifest_sha256` i tačan `device`
UID. URL i hash moraju biti zadati zajedno; override traži podudaranje UID-ja.
HTTPS se zahteva kada postojeći `security.require_secure_ota` to traži;
laboratorijski HTTP ostaje dozvoljen pod postojećom false politikom.

SHA-256 proverava se nad identičnim sirovim bajtovima HTTP manifesta **pre**
JSON parsiranja, snimanja manifesta i preuzimanja bilo kog firmware fajla.
Pogrešan hash daje `manifest_hash_mismatch`. Size/hash/zaštićene putanje svake
datoteke se zatim proveravaju kao i ranije. Komanda ne menja config i ne mora
da preusmerava shared latest. Bez override-a koristi se postojeća config URL
politika. Tokeni i puni komandni payload se ne beleže; status nema token/URL.

`tools/ota_request.py` je namerni host ulaz: default dry-run bez mreže, proverava
UID i policy, pin-uje lokalni manifest, a uz `--send` prvo proverava udaljeni
manifest i sve artefakte pa šalje retain=false/QoS1 komandu. PUBACK nije dokaz
izvršenja; čeka se isti ID na `/ota_status` i novi firmware boot.

### Legacy boot zaobilaznica i HTTP cleanup

Potvrđena je putanja van transakcije: boot mapa izvršava root
`update_sensor_community.py`, `update_pengy_api.py`, `update_setup.py` kopirajući
ih na druge putanje. Prethodni OTA validator ih je dozvoljavao kao obične `.py`
fajlove; naredni boot bi mogao menjati fajl koji nije u recovery journal-u.
Sada su ta tri imena zabranjena u redovnom OTA manifestu. Ako već postoje na
uređaju, update odbija aktivaciju sa `legacy_update_pending`; postojeći sadržaj
se ne briše automatski. Ne menjamo boot/recovery mehanizam OTA paketom.

Manifest entry koji nije dict sada ima jasno odbijanje. Greška HTTP `close()`
više ne maskira validan download ili prvobitni razlog odbijanja. Izlazni
serijski log ne ispisuje puna artifact URL polja. Nema novog beskonačnog retry-a.

## Uticaj i granice

Nema promene PM drajvera/filtera/računa, SC akumulatora, minute/agg buffera,
konfiguracije ili LED rasporeda. Pri normalnom radu bez OTA zahteva nema novih
periodičnih mrežnih poslova. OTA je i dalje sinhron posao u glavnoj petlji;
tokom preuzimanja sampling čeka kao ranije. Status poruke mogu dodati mrežnu
latenciju tokom update-a; memorija je ograničena, poruke se ne gomilaju u flash-u.
WDT se hrani pre/posle status slanja i između postojećih I/O operacija.

Boot/recovery fajlovi ostaju byte-identični proverenoj `.01` osnovi. Ova dorada
se zato isporučuje običnim paketom bez boot/recovery/config sadržaja. Stari
Kowalski `.03` i dalje ne razume override/receipt; do ove osnove treba prvo
pripremljeni USB/bootstrap korak. Prva stara aktivacija nema naknadno izmišljenu
garanciju atomarnosti. Pinned hash nije potpis proizvođača niti zamena za
poverljivost/autentifikaciju MQTT kanala. Nije dodata nezavisna DNS granica,
globalni rok cele OTA transakcije, menjanje/brisanjem fajlova ili config merge.

## Provere

125 host testova prolazi. Novi testovi pokrivaju retained/auth/UID/hash policy,
ograničeni receipt red, pending/aktivne komande, pogrešan manifest hash pre I/O,
trajno sačuvan request ID, callback/HTTP-close greške, legacy putanje, vraćanje
pretplate i očuvanje originalnog request ID-ja tokom trial-a. Postojeći hash,
download failure, power-cut/rename, bad-boot i trial-health testovi prolaze.

Laboratorija koristi samo rezervnu COM12 S3 `1cdbd45c00f8`, config UID
`pengy-lab-sps30-00f8`. Nema SPS30 senzora i to nije hardverska PM provera.
Lokalni HTTP server je samo za lab; nije menjan GitHub latest. Poseban
`lab_ota_bad_hash.py` ima fiksnu zabranu svih proizvodnih UID-jeva.

Stvarno izvršeno na labu:

- `.01 → .02` običnim OTA putem sa postojeće config adrese; novi boot i prava
  trial potvrda prijavljeni su MQTT-om.
- Namerno pogrešan pin za `lab-bad-hash`: stigli `accepted`, `starting`,
  `failed` sa razlogom `manifest_hash_mismatch`. Nije preuzet firmware fajl niti
  promenjena aktivna verzija zbog te komande.
- `.02 → .03` komandom `lab-pinned-03` sa eksplicitnim URL-om i digestom, uz
  config koji i dalje pokazuje na `.02`. Isti request ID došao je do `confirmed`.
- Završni `.03 → .04`, `lab-pinned-04`: prijem, validacija, preuzimanje svih
  13 fajlova, aktivacija, novi boot i `confirmed` sa istim ID-jem.
- Posle toga sa same COM12 očitano svih 13 aktivnih fajlova, provereni size/hash
  i MicroPython compile. Config je byte-identičan prethodnom. State je idle,
  current version `.04`, request ID `lab-pinned-04`, journal ne postoji.
- Lab vraćen u normalan rad na `.04`; privremeni server i MQTT posmatrač
  zaustavljeni, raniji lokalni active manifest vraćen. Nema SPS30 intervencija.

Normalni lab paket ima 13 fajlova / 134952 bajta. Manifest za lokalnu `.04`
probu ima SHA-256
`b2331f786aa764a8988a86a588647cbc79928765bdd940a1504da080b2af0bf3`.
To su lab URL-ovi; nije paket za javnu proizvodnu objavu.

Dokazi su u `deploy/ota-stability-2026-11-13/`: `ota-tests.log`, `lab-live.jsonl`,
`lab-result.json`, `lab-verification.json`, `baseline-commit.json` i
`changes-commit.json`. Početni commit osnove je
`c3351ae75a5d66e1e266475ba5743653ff3cf4bb`. Završni commit je u
`changes-commit.json`, da sam dokument ne zavisi od sopstvenog commit hash-a.

Izolovani izvor sadrži test-only kopiju originalnog `.01` paketa u svom
ignorisanom `deploy/` direktorijumu zbog regresije starog USB postupka. Ona
nije nova javna konfiguracija/release. Postojeći Kowalski `.01` ZIP-ovi u
glavnom checkout-u nisu menjani; budući Kowalski USB korak ostaje odvojen.
