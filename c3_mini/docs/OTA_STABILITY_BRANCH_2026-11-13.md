# Odvojena OTA grana — rezultat 2026-11-13

Trajni kontekst Kowalski USB pripreme upisan je na korisnikov izričit zahtev.
Njegov `.01` paket i ZIP ostaju identični; čeka se pravi COM port.

Lokalna grana: `codex/ota-stability`.

- Osnova: `c3351ae75a5d66e1e266475ba5743653ff3cf4bb` (snapshot proverenog izvora).
- OTA izmene: `2ff7a86efaddbcd2cb2a4cbd864df788760f8a59`.
- Aktivni originalni checkout ostaje `develop` na
  `a5f2b6e0980e983707a39279cdc5c77496614d8c`; nema checkout-a, stasha,
  menjanja korisnikovog indeksa ili GitHub push-a.
- Izolovana radna kopija: `deploy/ota-stability-2026-11-13/source/`.
  [Detaljan nalaz](../deploy/ota-stability-2026-11-13/source/docs/OTA_STABILITY_2026-11-13.md).

Nova razvojna `.04` dodaje OTA request ID i `/ota_status`, pinovan per-device
manifest bez zajedničkog latest-a, retained/pending/trial zaštite i blokadu
legacy boot update putanja izvan transakcije. PM, boot/recovery i konfiguracija
ostaju očuvani. Ovo je prva ciljana dorada na postojećoj Rico OTA osnovi, ne
tvrdnja da su svi mogući mrežni i električni kvarovi rešeni.

**125 host testova prolazi.** Rezervna COM12 S3 je stvarno nadograđena kroz
`.01 → .02 → .03 → .04`; pogrešan manifest hash odbačen je pre preuzimanja
firmware fajlova, a ispravan ID praćen je do `confirmed`. Ponovno čitanje svih
13 aktivnih fajlova, hash/compile, byte-identičan config i odsustvo trial
journal-a potvrđeni su na ploči. Ona sada ostaje na `.04`. Nema SPS30 senzora.

Rico i Kowalski nisu menjani ovom doradom. Lab server/posmatrači završeni,
lokalni active manifest vraćen. Za javnu isporuku nove grane tek treba napraviti
manifest sa stvarnim javnim URL-ovima i pregledati release; lab paketi nisu
objavljeni. Pri kasnijem Kowalski USB koraku ne zameniti sačuvani `.01` paket
razvojnim paketom bez odgovarajuće odluke.
