# Wijzigingen

Versies volgen [SemVer](https://semver.org/lang/nl/): in 0.x is een minor-versie (0.2.0) nieuwe
functionaliteit en een patch (0.2.1) een reparatie. Elke versie is een git-tag `vX.Y.Z` met een
GitHub Release (`lambda.zip`); installeren, bijwerken of terugzetten gaat met
`scripts/deploy.sh vX.Y.Z` (zie README, *Bijwerken*).

## [Unreleased]

## [0.7.1] - 2026-12-17

### Opgelost
- `kmlog vergelijk` toonde de ritten van een afgesloten maand als verdwenen.
- De uitleg bij een rit noemt je antwoord ("Bevestigd: alle 84 km zakelijk."), een vraag zonder
  antwoord ("Niet beantwoord: …") en een correctie ("Gecorrigeerd: 70 van 70 km zakelijk.").
  Voorheen bleef de tekst van vóór het antwoord staan.

## [0.7.0] - 2026-12-17

### Toegevoegd
- Maand afsluiten: de knop **Uitbetaald: maand afsluiten** op de maandpagina sluit een voorbije
  maand af, samen met alle eerdere. Een maand na afloop gebeurt dat vanzelf (de maandjob van de
  1e sluit de maand van twee maanden terug). Een afgesloten maand wordt nooit meer opnieuw
  berekend; antwoorden, correcties, handmatige ritten en het tarief van dat jaar liggen vast.
  Heropenen kan met `kmlog afsluiten JJJJ-MM --heropen`.

### Gewijzigd
- Een nacht op een privé- of onbekende plek (bij iemand thuis, een hotel) beëindigt de reis.
  De rit van of naar een klant of zakelijke plek telt vanaf zo'n overnachtingsplek als woon-werk:
  zakelijk tot de normale afstand thuis ↔ die plek (plus marge); is hij langer, dan komt de
  bekende vraag *Omweg* / *Privé-stop*. De rit van huis naar de overnachtingsplek (en terug naar
  huis) is privé. Voorheen telde thuis → vriend ('s avonds) → klant (volgende ochtend) als één
  reis met tussenstop, waardoor de avondrit zakelijke km kreeg.

### Opgelost
- Een stilstand ligt op de plek die de auto het vaakst meldde, niet op de eerste meting. De
  teller kan zijn laatste kilometer al halen vóór de parkeerplek; die meting lag soms net buiten
  de straal van een klant, waardoor de rit privé werd.
- Het uitleesvenster opslaan zette de instelling voor de "gemist?"-mail terug op uit.
- Opgeslagen gegevens krijgen alleen nieuwe velden (`parked_since` op een rit, `closed_through` in
  de instellingen); terugzetten naar 0.6.0 kan, maar die versie kent het afsluiten niet en
  herberekent dan weer de laatste 31 dagen.

## [0.6.0] - 2026-11-03

### Toegevoegd
- Maandstaat en jaaroverzicht ook als PDF, met dezelfde inhoud als de Excel: als bijlage voor je
  boekhoudprogramma (bijv. Exact Online) en voor het archief. De maandmail heeft beide als
  bijlage, S3 bewaart beide, de maandpagina heeft een knop **PDF** en `kmlog maandstaat` /
  `kmlog jaaroverzicht` maken een PDF met `--pdf`. Tekens die een PDF zonder ingebed lettertype
  niet kan tonen, worden daarin vervangen (`ň` → `n`; emoji vallen weg, andere alfabetten worden
  `?`); de Excel en de opgeslagen gegevens houden de oorspronkelijke tekst. Geen nieuwe
  afhankelijkheden: het Lambda-pakket blijft ~1,2 MB. Opgeslagen gegevens veranderen niet;
  terugzetten naar 0.5.0 kan zonder meer.

## [0.5.0] - 2026-10-27

### Toegevoegd
- Storing bij BMW: een rit over een gat in de metingen (3 of meer gemiste polls) staat op de
  aankomstdag, telt hooguit de verwachte afstand zakelijk en geeft geen omwegvraag meer. De
  dagpagina noemt het gat.
- Mail bij een storing: op een werkdag waarop BMW 's avonds nog niet bereikbaar is ("reed je
  vandaag zakelijk?"), en één keer zodra de metingen terug zijn, met de km die de auto in die tijd
  reed. Geen mail als de auto stilstond.
- Dagpagina: knoppen om met één tik een handmatige rit toe te voegen met de geleerde afstanden
  (bijv. *Thuis → Klant → Thuis*). Een handmatige rit op een dag van een gat maakt de rit over het
  gat privé (geen dubbeltelling), met een waarschuwing bij meer km dan de auto reed.

### Gewijzigd
- Een rit na een nacht op een onbekende of privéplek (of een hotel) staat op zijn eigen dag; alleen
  na een nacht bij een klant of zakelijke plek (nachtdienst) hoort hij bij de dag van vertrek.
- Tijden op een andere dag dan de rit tonen de datum (bijv. "vertrokken na vr 23-10 19:00"), op de
  dag- en maandpagina en in de Excel.
- `kmlog vergelijk` neemt het uitleesvenster en de laatste meting vóór de periode mee.

## [0.4.1] - 2026-10-21

### Beveiliging
- Met een eigen domein weigert de webapp verzoeken die niet via CloudFront komen (geheime header);
  de kale Function URL geeft dan 403.
- Kostenplafond: de web-Lambda draait met hooguit 5 uitvoeringen tegelijk
  (`web_max_concurrency`).

## [0.4.0] - 2026-10-21

### Toegevoegd
- Optioneel eigen domein voor de webinterface (`web_domain`), via CloudFront met een
  ACM-certificaat; ook de links in de mails gebruiken het dan. Nodig: een DNS-provider die
  CNAME-records met een underscore kan maken, zoals Cloudflare. Zie infra/README, *Eigen domein*
  (PR #3, door @dutchdinosaur639).

## [0.3.2] - 2026-10-21

### Gerepareerd
- De maandpagina toont weer alle dagen en ritten, ook die alleen privé zijn (de ingang naar de
  dagpagina). Alleen de Excel laat ze weg.

## [0.3.1] - 2026-10-21

### Gewijzigd
- Dagen en ritten die alleen privé zijn, staan niet meer op de maandstaat (Excel en
  maandpagina). Ze staan op de dagpagina; de lijsten in de maandmail blijven.
- Zonder ingesteld tarief geldt vanaf 2026 € 0,25 per km; het formulier stelt € 0,25 voor.

## [0.3.0] - 2026-10-21

### Gewijzigd
- **Afstanden worden geleerd** in plaats van ingevuld: per paar plekken de meest voorkomende
  afstand van de laatste 10 aannemelijke ritten. Een rit tot 15% langer telt volledig zakelijk
  (was ±5 km van een route); de eerste rit naar een nieuwe plek telt als hij aannemelijk is
  (1×–2× hemelsbreed). Routes invullen kan niet meer; Instellingen toont de geleerde afstanden.
- **Onbekende plekken zijn privé zonder vraag**, ook op werkdagen. Een tussenstop op een
  onbekende plek telt als privé-stop (zakelijk = verwachte afstand), zonder vraag.
- **Weekend en feestdag zijn altijd privé**, ook bij een klant, met de knop *Toch zakelijk* op de
  dagpagina. Voorheen telde zo'n rit zakelijk tot je *Privé* koos.

### Toegevoegd
- Op de dagpagina bij elke onbekende plek: *Opslaan als klant / zakelijk / privé*; de ritten
  vanaf de 1e van de vorige maand worden opnieuw berekend.
- Maandmail en maandpagina: *Onbekende plekken* (werkdagen, vanaf 10 km) en *Weekendritten naar
  klanten*, met links naar de dagen.
- Per rit een korte uitleg (dagpagina, maandpagina per rit, Excel-tabblad "Ritten").
- Maandpagina: "gewijzigd na verzending" met de knop *Opnieuw mailen*.
- `kmlog vergelijk VAN TOT`: ritten op een kopie opnieuw indelen en de verschillen tonen.

## [0.2.1] - 2026-10-21

### Beveiliging
- Inloggen vraagt je e-mailadres. Alleen het adres van de installatie (`report_email`) krijgt een
  inloglink en alleen die aanvragen tellen mee voor de limiet van 5 per uur. Bots die de site
  vinden kunnen je zo niet meer mailen of buitensluiten.

## [0.2.0] - 2026-10-21

### Toegevoegd
- Versiebeheer: release per git-tag met `lambda.zip` (GitHub Actions), `scripts/deploy.sh vX.Y.Z`
  om een bepaalde versie te installeren of terug te zetten. De versie staat onderaan de
  webinterface, in elke logregel en in `kmlog --version`.
- Instellingen: locatie zoeken op adres of bedrijfsnaam (OpenStreetMap) en het formulier
  "locatie toevoegen" voorgevuld openen, met kaartje (PR #4).

## [0.1.0] - 2026-10-13

Eerste versie, zoals live sinds 10 oktober 2026 (stand van PR #2).

- Elk uur kilometerstand en positie via BMW CarData; ritten afleiden met doorrijpunten.
- Indeling zakelijk/privé met locaties en routes (ONTWERP §7), vragen ter bevestiging.
- Webinterface: maand, dag, jaar, instellingen, auto koppelen; inloggen met een maillink.
- Maandstaat en jaaroverzicht als Excel, maandelijks per mail; dagelijkse melding van open vragen.
- "gemist?"-mail als instelling, standaard uit.

[Unreleased]: https://github.com/Sebas1337/km-administratie-bmw/compare/v0.4.1...HEAD
[0.4.1]: https://github.com/Sebas1337/km-administratie-bmw/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/Sebas1337/km-administratie-bmw/compare/v0.3.2...v0.4.0
[0.3.2]: https://github.com/Sebas1337/km-administratie-bmw/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/Sebas1337/km-administratie-bmw/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/Sebas1337/km-administratie-bmw/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/Sebas1337/km-administratie-bmw/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/Sebas1337/km-administratie-bmw/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Sebas1337/km-administratie-bmw/releases/tag/v0.1.0
