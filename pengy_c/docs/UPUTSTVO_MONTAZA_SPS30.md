# Uputstvo: montaža SPS30 senzora napolju

Datum: 2026-12-09. Nastalo posle kvarova na Kowalskom i Ricu
([analiza](ANALIZA_SPS30_KOWALSKI_I_RICO_2026-12-09.md)) i pretrage interneta o sličnim
problemima. Čišćenje: [UPUTSTVO_CISCENJE_SPS30.md](UPUTSTVO_CISCENJE_SPS30.md).

## Ukratko

- Pauci i insekti u optičkoj komori su **poznat i čest uzrok** kvarova laserskih PM
  senzora. Dešava se i proizvođačima i državnim mernim stanicama.
- **SPS30 nije predviđen za direktan spoljni vazduh zimi.** Preporučeni uslovi su
  10–40 °C i 20–80 % vlage, a apsolutna granica vlage je 95 %.
- Sadašnja orijentacija (otvori nadole, senzor zaptiven uz kućište) **odgovara**
  Sensirion-ovom primeru ugradnje. Nedostaje zaštita za napolje: zaklon od kiše, magle i
  sunca, prepreka za insekte i ublažavanje vlage.
- Rešenje: uređaj u **spoljni štit** (npr. Sensor.Community „U“ cev od HT kolena ili
  zaštita sa lamelama), mrežica na otvoru štita, a ne na senzoru, i mesto pod strehom.

## 1. Iskustva drugih

| Izvor | Šta se desilo | Sličnost |
| --- | --- | --- |
| [Smart Citizen forum](https://forum.smartcitizen.me/t/solar-powered-pm-kit-is-a-perfect-home-for-spiders/1921), decembar 2024. | Spoljni komplet sa Sensirion SEN5x (ista optička tehnologija kao SPS30), u kućištu „designed to protect the kit“. „PM data went flat to 0“; uzrok je bio pauk. | Kowalski |
| [PurpleAir: održavanje](https://community.purpleair.com/t/sensor-maintenance/1531) | Zvaničan odgovor: laserski brojač može biti „congested with debris, an insect, or a spider“. Očitavanje „at or near 0“ može da napravi i pokvaren ventilator, ne samo insekti. | oba |
| [PurpleAir: povišena očitavanja](https://community.purpleair.com/t/what-would-cause-an-elevated-reading/6427) | Blokiran laser može da skoči na ekstremne vrednosti. Korisnik je našao paučinu u laserskom brojaču pošto je video pauka kako izlazi iz uređaja. | Kowalski |
| [PurpleAir: očitavanje 2375](https://community.purpleair.com/t/sensor-reading-2375/4851) | Senzor stalno pokazuje 2375. | Kowalski |
| [Clarity](https://help.clarity.io/knowledge/how-do-i-clean-the-clarity-inlet-if-there-are-erratic-or-high-pm2.5-values) | Profesionalni monitori: buba ili paučina u prolazu za vazduh „is often the cause“ nestabilnih ili previsokih PM2.5. | Kowalski |
| [Envirotech](https://www.envirotech-online.com/news/air-quality-monitoring/113/breaking-news/spider-distorts-air-quality-readings-in-canada/36070), [CBC](https://amp.cbc.ca/lite/story/1.3206200) | Državna merna stanica u Kalgariju pokazivala je naduvane vrednosti zbog pauka u instrumentu. | Kowalski |
| [Smart Citizen: SPS30](https://docs.smartcitizen.me/knowledge/air/pm/Sensirion_SPS30/) | „As all optical PM sensors, the SPS30 is affected by relative humidity“. | Rico |
| [PurpleAir: kvar senzora](https://community.purpleair.com/t/sensor-malfunction/6930) | Laserski brojači sa nedovoljnim napajanjem mogu da daju pogrešna očitavanja. | napajanje (kod Kowalskog isključeno novim punjačem) |

## 2. Šta kaže SPS30 datasheet

Izvor: [Sensirion SPS30 datasheet](https://cdn.sparkfun.com/assets/4/e/e/f/8/Sensirion_PM_Sensors_Datasheet_SPS30.pdf)
(verzija 1.0, mart 2020).

| Stavka | Vrednost | Kod nas |
| --- | --- | --- |
| Preporučeni uslovi | 10–40 °C, 20–80 % vlage | zimi napolju oba senzora van preporuke |
| Apsolutne granice rada | −10…60 °C, 0–95 % vlage | Rico je imao i 100 % |
| Vek | preko 10 godina pri radu 24 h dnevno (proračun MTTF; „might vary depending on different operating conditions“) | oba su radila do 2 godine |
| Napajanje | 4.5–5.5 V; 45–65 mA pri merenju, do 80 mA prvih 200 ms | |
| Automatsko čišćenje | ventilator 10 s na najvećoj brzini, podrazumevano jednom nedeljno; brojač se resetuje pri gašenju senzora | |

Status registar:

| Bit | Značenje | Napomena iz datasheet-a |
| --- | --- | --- |
| 21 | brzina ventilatora van opsega | ne proverava se prve 3 s posle starta i tokom čišćenja |
| 5 | struja lasera van opsega | sam se briše kad se struja vrati; javlja se na previsokoj temperaturi ili kad je laserski modul neispravan |
| 4 | ventilator stoji (0 RPM) | ne briše se sam; ventilator mehanički blokiran ili pokvaren |

## 3. Kako Sensirion preporučuje ugradnju

Izvor: [Sensirion, primer ugradnje za SEN5x](https://sensirion.com:443/media/documents/4130AF38/61E959A9/Sensirion_Mechanical_Design-In_Example_SEN5x.pdf)
(jun 2021). SEN5x koristi isti optički princip kao SPS30.

- Senzor uspravno, **otvori okrenuti nadole**.
- **Ulaz i izlaz vazduha međusobno odvojeni**, sa zaptivanjem između senzora i nosača.
  Prema dokumentu, to je najvažniji deo ugradnje.
- Otvori u kućištu ne smeju da ograniče protok: svaki otvor (posebno ulaz, posebno izlaz)
  treba da bude veći od ulaza senzora, oko 45 mm².
- Oblik otvora (proreze ili rupe) bira proizvođač uređaja.

Sensirion takođe objavljuje „Mechanical design and assembly guidelines SPS30“ (01/2019)
na [stranici proizvoda](https://www.sensirion.com/sps30). Taj dokument nisam uspeo da
preuzmem; prema pretrazi, savetuje da senzor ne bude blizu izvora toplote i da se ulazi i
izlaz ne zaklanjaju.

**Zaključak za Kowalskog i Rica:** sadašnja ugradnja (otvori nadole, senzor zaptiven uz
rupe kućišta) odgovara ovom primeru. Primer je, međutim, za uređaj u zatvorenom; za napolje
nedostaju zaklon i zaštita.

## 4. Kako ga montirati napolju

### 4.1 Spoljni štit

Uređaj ide u zaklon, tako da otvori senzora ne gledaju direktno u spoljni svet.

**Varijanta A: Sensor.Community „U“ cev.** Dva HT kolena DN75 od 87° spoje se u „U“
cev, okrenutu otvorom nadole, a senzor ide unutra. Delovi se nalaze u svakoj prodavnici
vodoinstalaterskog materijala. Izvori:
[KNX forum](https://knx-user-forum.de/forum/%C3%B6ffentlicher-bereich/knx-eib-forum/diy-do-it-yourself/1412571-dusti-preview-und-diskussionsthread-feinstaubsensorik-am-knx),
[kit za cev od 75 mm](https://github.com/Naesstrom/Airrohr-kit),
[nosač za cev](https://www.printables.com/model/181286-airrohr-75mm-pipe-holder),
[3D štampana verzija kućišta](https://github.com/basilfx/Sensor-Community-Enclosure).
Zvanično uputstvo na [sensor.community](https://sensor.community/en/sensors/airrohr/)
nisam mogao da pročitam (server je odbio pristup), pa detalje treba proveriti tamo.

**Varijanta B: zaštita sa lamelama**, kao kod meteo stanica: štiti od kiše i sunca, a
vazduh slobodno prolazi.

**Varijanta C: kapica na postojećem kućištu.** Ako se zadržava sadašnje kućište sa
senzorom zalepljenim uz rupe:
1. Spolja, preko oba otvora, zalepiti malu kapicu otvorenu nadole (npr. odsečen deo
   plastične kutije), dubine 2–3 cm.
2. Mrežicu staviti na donji, otvoreni deo kapice. Površina mrežice treba da bude nekoliko
   puta veća od površine otvora senzora, pa je otpor vazduhu zanemarljiv.
3. Ulaz i izlaz razdvojiti pregradom do mrežice, da izduvani vazduh ne ide nazad u ulaz.

Varijanta C štiti od insekata i delimično od kiše, ali ne od hladnoće i vlage. Uz nju je i
dalje poželjan zaklon (streha).

### 4.2 Mrežica protiv insekata

- Na otvor **štita**, ne direktno na senzor. Ravna mrežica zalepljena preko otvora senzora
  smanjuje protok, skuplja prašinu i daje bubi mesto da se zadrži tik uz ulaz.
- Mrežica oko 1 mm, od nerđajućeg čelika ili fiberglasa. U praksi se koristi čelična
  mrežica i zaptivka na kućištu (KNX forum, gore). Sasvim mali pauci mogu da prođu i kroz
  mrežicu od 1 mm, ali većina insekata ne može.

### 4.3 Zaptivanje i svetlo

- Ulaz i izlaz senzora odvojeni i zaptiveni (Sensirion).
- Svi ostali procepi zatvoreni: kabl kroz uvodnicu ili silikon, da bube nemaju drugi put.
- Bez svetla u optičkoj komori; jedan dizajn za 3D štampu zato preporučuje tamni
  filament ([Printables](https://www.printables.com/model/79784-particulates-sensor-case)).

### 4.4 Mesto

- Pod strehom, zaklonjeno od kiše i direktnog sunca.
- Dalje od dimnjaka, ventilacije, klima uređaja i grejnih tela.
- Sa slobodnim protokom vazduha, ne u ćošku ili niši.

### 4.5 Vlaga i hladnoća

Ovo je najteži deo i nema potpunog DIY rešenja:
- zaklon ublažava maglu i kišu, ali ne i vlagu u samom vazduhu;
- ESP32 i ostala elektronika u zajedničkom kućištu blago greju vazduh, što spušta
  relativnu vlagu oko senzora; senzor ipak ne sme da bude tik uz izvor toplote;
- profesionalni monitori zagrevaju ili suše uzorak vazduha, što je za ovaj projekat
  verovatno previše.

Realan korak u softveru (samo predlog, nije urađen): PM minute označiti kao nepouzdane
kad BME280 pokaže preko 95 % vlage ili temperaturu ispod −10 °C, jer je senzor tada van
apsolutnih granica iz datasheet-a.

### 4.6 Napajanje

Senzoru treba stabilnih 4.5–5.5 V i do 80 mA pri pokretanju ventilatora. Koristiti dobar
punjač i kratak, dovoljno debeo kabl. Kod Kowalskog je to rešeno novim punjačem.
Za duži kabl: 12 V do uređaja i buck modul na 5 V pored pločice, vidi
[UPUTSTVO_NAPAJANJE.md](UPUTSTVO_NAPAJANJE.md).

## 5. Provera posle montaže

1. Status registar: bitovi 4, 5 i 21 ne smeju biti postavljeni.
2. Odnos kanala u normalnom radu: PM1/PM2.5 oko 0.9, PM10/PM2.5 oko 1.0.
3. Vrednosti uporediti sa vrednostima pre montaže i sa okolnim senzorima u istom gradu.
4. Prvih nekoliko dana pratiti nule i skokove preko 1000.

## 6. Održavanje

- Pregled otvora štita i senzora baterijskom lampom na nekoliko meseci, obavezno pre
  hladne sezone, kad bube traže zaklon.
- Mrežicu očistiti mekanom četkicom.
- Automatsko čišćenje ventilatora (jednom nedeljno) ne isključivati. Ako se senzor često
  gasi, brojač se resetuje, pa čišćenje treba pokrenuti ručno bar jednom nedeljno.
- Ako se problem ipak pojavi: [UPUTSTVO_CISCENJE_SPS30.md](UPUTSTVO_CISCENJE_SPS30.md).

## 7. Šta nije provereno

- Sensirion „Mechanical design and assembly guidelines SPS30“ (01/2019) nije pročitan;
  preuzimanje nije uspelo.
- Zvanično Sensor.Community uputstvo za kućište nije pročitano (server je odbio pristup).
- Varijante A, B i C nisu isprobane na našim uređajima.
- Veći deo iskustava je sa foruma i iz projekata entuzijasta, ne iz proverenih studija.
