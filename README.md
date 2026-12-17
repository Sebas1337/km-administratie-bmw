# km-administratie-bmw: automatische kilometeradministratie voor je BMW

*English summary: km-administratie-bmw reads the odometer and position of your BMW every hour through the
official BMW CarData API, turns that into trips, classifies them as business or private using
your own places and the distances it learns between them, and mails you a monthly mileage statement (Excel and PDF). It runs
serverless in your own AWS account for < 1 euro a month. The UI and documents are in Dutch.*

Rijd je zakelijk met je privé-BMW en declareer je de kilometers bij je eigen bv? Dan hoef je
met km-admin geen rittenadministratie meer bij te houden. De auto is de bron: elk uur wordt de
kilometerstand en de positie uitgelezen. Daaruit volgen de ritten met de exacte kilometers,
en op de 1e van de maand komt de maandstaat in je mail.

<p>
  <img src="docs/screenshots/month.png" alt="Maandoverzicht met de huidige kilometerstand, een kaartje, een openstaande vraag en de ritten per dag" width="640">
  <img src="docs/screenshots/month-mobile.png" alt="Maandoverzicht op een telefoon (donkere modus)" width="200">
</p>

## Wat het doet

- **Ritten uit de auto zelf.** De werkelijke kilometerstand na elke rit, via de officiële
  [BMW CarData API](https://bmw-cardata.bmwgroup.com/). Geen app op je telefoon, geen
  geofences, geen vaste afstanden.
- **Zakelijk of privé, automatisch.** Je legt eenmalig je plekken vast (thuis, klant,
  kantoor). De afstand ertussen leert km-admin zelf uit je ritten; een rit die daarbij past
  (tot 15% langer) telt zakelijk. Je eerste rit naar een nieuwe klant telt als hij aannemelijk is.
- **Conservatief bij twijfel.** Bij een flinke omweg telt alleen de verwachte afstand als
  zakelijk, en de webinterface (en een dagelijkse mail) vraagt je om bevestiging. Eén klik op
  "Omweg (alle km zakelijk)" of "Privé-stop" en het is verwerkt.
- **Privé zonder vragen.** Ritten naar een onbekende plek, en alles in het weekend of op een
  feestdag, tellen als privé. De maandmail noemt die plekken en weekendritten naar klanten, zodat
  je een vergeten zakelijke rit alsnog meetelt (plek opslaan als klant, of "Toch zakelijk").
  Dagen waarop je de auto niet gebruikt, staan ook niet op de maandstaat.
- **Maandstaat en jaaroverzicht** als Excel en als PDF (met dezelfde inhoud, als bijlage voor
  je boekhoudprogramma, bijv. Exact Online), met per dag gereden, zakelijke en
  privé-kilometers en de kilometerstand, en per rit een korte uitleg. Dagen met alleen
  privéritten staan niet in de Excel en PDF, wel op de maandpagina. Het tarief per km stel je per jaar in.
- **Uitbetaald is afgesloten.** Met de knop "Uitbetaald: maand afsluiten" op de maandpagina sluit
  je een maand af; een maand na afloop gebeurt dat vanzelf. Daarna verandert die maand niet meer,
  ook niet als km-admin later anders gaat rekenen.
- **Webinterface** voor telefoon en desktop: maand-, dag- en jaaroverzicht, kaartjes van
  elke aankomstplek, correcties, handmatige ritten (bijv. met een leenauto), instellingen, en
  het koppelen van de auto. Inloggen gaat zonder wachtwoord, met een link per mail.
- **Draait in je eigen AWS-account**, serverless, voor een paar euro per maand. Er gaat
  niets naar derden behalve de kaarttegels van OpenStreetMap in je browser en de zoektermen
  die je zelf invoert bij "locatie zoeken" (die gaan via je eigen Lambda naar OpenStreetMap).

| Dag met kaartjes per rit | Per rit, met kilometerstanden |
|---|---|
| <img src="docs/screenshots/day.png" alt="Dagpagina: drie ritten met kaartjes, km-standen en een vraag over een tussenstop" width="420"> | <img src="docs/screenshots/month-trips.png" alt="Alle ritten van een maand met vertrek, aankomst en kilometerstand" width="420"> |

| Auto koppelen | Instellingen: auto, vergoeding per jaar, uitlezen |
|---|---|
| <img src="docs/screenshots/car-link.png" alt="Pagina Auto: CarData Client ID invullen en koppelen" width="420"> | <img src="docs/screenshots/instellingen.png" alt="Instellingen: auto, kenteken, vergoeding per km per jaar en het uitleesvenster" width="420"> |

*(De screenshots tonen verzonnen ritten tussen openbare plekken.)*

## Hoe het werkt

```mermaid
flowchart LR
  BMW[BMW CarData API] -- elk uur --> P[Lambda kmlog-poller]
  P --> DB[(DynamoDB)]
  DB --> W[Lambda kmlog-web<br/>Function URL]
  W -- maillink --> You((jij))
  DB --> N[Lambda kmlog-notify<br/>dagelijks 20:00] -- vragen --> Mail[SES-mail]
  DB --> R[Lambda kmlog-report<br/>1e van de maand] --> S3[(S3: maandstaten)] & Mail
```

1. **Pollen.** Elk heel uur haalt de poller kilometerstand en positie op, binnen een venster
   dat je in de webinterface instelt (**Instellingen → Uitlezen**). Standaard is dat 06:00 tot en
   met 23:00, 18 calls per dag. Rijd je ook 's nachts, kies dan 00:00 tot en met 23:00 (24 calls).
   BMW staat 50 API-calls per 24 uur toe; km-admin stopt zichzelf bij 40 en weigert een venster
   dat daar niet ruim in past.
2. **Ritten afleiden.** Zolang de kilometerstand gelijk blijft, staat de auto stil. Tussen
   twee stilstanden ligt een rit met precies het verschil in kilometerstand.
3. **Classificeren.** Ritten tussen je plekken worden vergeleken met de afstand die km-admin uit
   eerdere ritten heeft geleerd (+15%). Een flinke omweg wordt een vraag, met een veilige
   standaard als je niets antwoordt.
4. **Rapporteren.** Op de 1e van de maand gaat de maandstaat als Excel en PDF naar je mail en
   naar S3. In december komt het jaaroverzicht mee.

Het volledige ontwerp, met alle regels en voorbeelddagen, staat in
[`docs/ONTWERP.md`](docs/ONTWERP.md).

## Wat je nodig hebt

- Een **BMW** waarvan jij in de My BMW-app de **hoofdgebruiker** bent (BMW noemt dat
  "PRIMARY"). Getest met een BMW i4. Andere merken worden niet ondersteund.
- Een **AWS-account**, plus een IAM-gebruiker om mee te deployen (zie stap 1).
- Een **mailadres op een eigen domein** waarvan je de DNS kunt beheren. Daar komen de
  maandstaten, de vragen en de inloglinks binnen, en vanaf dat adres worden ze ook verstuurd.
  Gmail- of Outlook.com-adressen werken niet als afzender.
- Op je computer: [Terraform](https://developer.hashicorp.com/terraform/install) ≥ 1.10,
  [uv](https://docs.astral.sh/uv/), de [AWS CLI](https://aws.amazon.com/cli/) en `git`.
  Of open de repo in de **devcontainer** (VS Code: *Reopen in Container*), daar staat dit
  allemaal klaar.

## Installeren

Reken op een uur, vooral door het wachten op mails en DNS. Alle commando's draai je vanuit de
root van de repo.

### 1. AWS: deploy-gebruiker aanmaken

Terraform draait met een eigen IAM-gebruiker met beperkte rechten. Die mag alleen resources
met de naam `kmlog-*` beheren, en elke rol die hij maakt krijgt een *permissions boundary*.
Maak in de AWS-console, als admin:

1. Een policy **`kmlog-boundary`** met de inhoud van
   [`infra/iam/boundary-policy.json`](infra/iam/boundary-policy.json). Hang die nergens aan.
2. Een policy **`kmlog-deployer`** met de inhoud van
   [`infra/iam/deployer-policy.json`](infra/iam/deployer-policy.json).
3. Een IAM-gebruiker (bijv. `kmlog-deployer`, zonder console-toegang) met de policy
   `kmlog-deployer`, plus een access key voor de CLI.

Zet de access key in `.env`. Dat bestand is gitignored.

```sh
cp .env.example .env        # vul AWS_ACCESS_KEY_ID en AWS_SECRET_ACCESS_KEY in
set -a; . ./.env; set +a    # in elke nieuwe shell
aws sts get-caller-identity # controle
```

Meer uitleg, ook over waarom er een boundary is, staat in
[`infra/iam/README.md`](infra/iam/README.md). De policies gaan uit van regio `eu-central-1`
(Frankfurt). Kies je een andere regio, vervang die dan in beide JSON-bestanden en zie
[`infra/README.md`](infra/README.md).

### 2. Terraform-state bucket (eenmalig)

```sh
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap apply
```

Dit maakt de S3-bucket `kmlog-tfstate-<account>-<regio>` voor de Terraform-state. De
bootstrap-state zelf staat lokaal in `infra/bootstrap/` (gitignored); bewaar die.

### 3. Lambda-code bouwen

```sh
./scripts/build_lambda.sh   # → dist/lambda.zip
```

### 4. Deployen

```sh
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
terraform -chdir=infra init -backend-config="bucket=kmlog-tfstate-$ACCOUNT-eu-central-1"
terraform -chdir=infra apply -var report_email=jij@jouwdomein.nl
```

Zet `report_email` (en eventuele andere variabelen uit
[`infra/variables.tf`](infra/variables.tf)) in een bestand `infra/terraform.tfvars`
(gitignored), dan hoef je ze niet elke keer mee te geven:

```hcl
report_email = "jij@jouwdomein.nl"
# alert_email = "andere@jouwdomein.nl"   # alarmen en budget, standaard report_email
```

### 5. Mail activeren

Na de apply komen er twee mails van AWS binnen:

- **SES-verificatie**: klik de link, anders kan km-admin geen mail versturen.
- **SNS-abonnement** voor de alarmen: bevestig het.

Zet daarna de DKIM-records van je maildomein in de DNS. Zonder DKIM wordt de mail bij
domeinen met een strikt DMARC-beleid geweigerd.

```sh
terraform -chdir=infra output dkim_dns_records   # drie CNAME-records
```

Kan je DNS-provider geen CNAME onder `_domainkey` aanmaken, gebruik dan je eigen sleutel met
één TXT-record (Bring Your Own DKIM, zie [`infra/README.md`](infra/README.md#mail-en-dkim)).

### 6. Inloggen

```sh
terraform -chdir=infra output web_url
```

Open de URL. Het handigst is als bladwijzer of op je beginscherm. Vul je e-mailadres in (het
adres uit `report_email`) en klik op **Stuur inloglink**: de link komt naar dat adres en werkt
één keer, binnen 15 minuten. Je blijft daarna 30 dagen ingelogd op dat apparaat.

### 7. Auto koppelen

1. Log in op het [My BMW-portaal](https://www.bmw.nl/) → **Voertuigenoverzicht** →
   **BMW CarData**.
2. Maak een **CarData Client** aan en abonneer hem op **CarData API**. Doe dat vóór de
   volgende stap, anders mist de koppeling de juiste rechten.
3. Ga in km-admin naar **Auto**, plak de **Client ID** en klik op **Koppelen**.
4. km-admin toont een code. Open de BMW-link die verschijnt (of ga zelf naar My BMW →
   **Voertuigenoverzicht** → **BMW CarData**), log in, **vul de code in** en keur de toegang
   goed. De code is een paar minuten geldig.
5. Klik in km-admin op **Ik heb bevestigd**.

De BMW-tokens komen in AWS Secrets Manager (`kmlog/cardata`) en worden daarna alleen nog door
de Lambdas gebruikt. Je BMW-wachtwoord komt nooit in km-admin. De volgende poll (op het hele
uur) haalt de eerste kilometerstand op. Ontkoppelen kan op dezelfde pagina; je ritten blijven
dan bewaard.

### 8. Instellingen invullen

Ga naar **Instellingen**:

- **Auto**: naam en kenteken. Die komen in de kop van de maandstaat.
- **Vergoeding per km**: per kalenderjaar. De maanden van een jaar gebruiken het tarief van dat
  jaar; heeft een jaar geen eigen tarief, dan geldt dat van het laatste eerdere jaar (zonder
  enig tarief: € 0,25 vanaf 2026). Je kunt
  dus meerdere jaren vastleggen, en een nieuw jaar hoef je alleen toe te voegen als het tarief
  verandert. Een wijziging werkt direct door in de overzichten en in elke Excel die je daarna
  maakt. Verandert een maandstaat nadat hij gemaild is, dan zie je dat op de maandpagina, met de
  knop **Opnieuw mailen**. Een afgesloten maand verandert niet meer, ook niet door het tarief.
- **Uitlezen**: het venster waarin de auto elk uur wordt uitgelezen (standaard 06:00–23:00).
- **Locaties**: in elk geval **Thuis** en je klant of kantoor, met coördinaten (rechtsklik in
  Google Maps → kopieer de coördinaten), of zoek een adres of bedrijf op naam (via
  OpenStreetMap). Een plek waar je bent geweest sla je op de dagpagina op als klant, zakelijk of
  privé; eenmalige privéplekken hoef je niet op te slaan.
- **Afstanden**: hoef je niet in te vullen. Instellingen toont wat km-admin uit je ritten heeft
  geleerd: per paar plekken de meest voorkomende afstand van de laatste 10 ritten.

Liever auto, tarieven en locaties in een bestand? Kopieer
[`data/samples/stamdata.example.toml`](data/samples/stamdata.example.toml) naar
`data/stamdata.toml` en laad het met `uv run kmlog --store dynamodb stamdata`.

Klaar. Vanaf nu:

- **elke avond om 20:00** een mail als er nieuwe vragen zijn;
- **op de 1e van de maand** de maandstaat (Excel en PDF) in je mail.

Een maandstaat tussendoor kan altijd via de knoppen **Excel** en **PDF** op de maandpagina.

## Kosten

Bij normaal gebruik een paar euro per maand, meestal minder:

- DynamoDB on-demand, ~550 Lambda-runs per maand en wat S3 vallen grotendeels binnen de
  gratis laag;
- twee secrets in Secrets Manager kosten samen ~$0,80 per maand.

Terraform maakt een budget `kmlog-monthly` aan dat mailt bij 80% en 100% van $5. Activeer
daarvoor eenmalig de cost-allocation-tag `project` (Billing → Cost allocation tags).

## Bijwerken

Elke versie is een git-tag (`v0.2.0`) met een GitHub Release; wat er per versie verandert staat in
[CHANGELOG.md](CHANGELOG.md). Bijwerken naar een versie, of terugzetten naar een oudere:

```sh
git checkout main && git pull
scripts/deploy.sh v0.2.0
```

Het script checkt de tag uit (code én infra), haalt `lambda.zip` van die release (met
controle van de checksum), toont het AWS-account en draait `terraform apply`, dat het plan laat
zien en om bevestiging vraagt. Daarna staat je map weer op `main`. Eerst alleen kijken wat er
verandert: `scripts/deploy.sh v0.2.0 --plan` (en daarna `--apply` voor precies dat plan). De versie die draait staat
onderaan de webinterface. Je gegevens blijven bij terugzetten staan (zie AGENTS.md, *Versions*).

Zelf gebouwd vanaf de broncode (zonder release): `./scripts/build_lambda.sh && terraform -chdir=infra apply`.

## Problemen oplossen

| Symptoom | Oplossing |
|---|---|
| Geen inlogmail | Precies het adres van `report_email` ingevuld? (Een ander adres krijgt geen mail, maar wel dezelfde melding.) SES-verificatie geklikt? Kijk in je spam. Maximaal 5 inlogmails per uur. |
| Mail komt niet aan, bounce "DMARC" | DKIM-records uit stap 5 staan nog niet (goed) in de DNS. |
| Alarm `kmlog-poller-errors` | Meestal een verlopen BMW-koppeling (bijv. na een nieuw BMW-wachtwoord). **Auto → Ontkoppelen**, dan opnieuw koppelen. |
| "BMW weigert de aanvraag" bij koppelen | Client ID klopt niet, of de client is niet geabonneerd op *CarData API*. |
| Geen gegevens na koppelen | Alleen de hoofdgebruiker (PRIMARY) van de auto krijgt CarData-gegevens. |
| Rit verkeerd ingedeeld | Op de dagpagina: **Corrigeren**, of de stop als locatie opslaan. Antwoorden en correcties blijven bewaard als ritten opnieuw worden berekend. |

Logs: `aws logs tail /aws/lambda/kmlog-poller --since 1d` (één regel per poll, zonder
coördinaten).

## Lokaal ontwikkelen

```sh
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

Werk je met een AI-assistent? Die vindt in [`AGENTS.md`](AGENTS.md)
de aanwijzingen voor deployen, beheren en aanpassen.

De rekenregels zijn getest op de voorbeelddagen uit `docs/ONTWERP.md` §7.3
(`tests/test_voorbeelddagen.py`). Lokaal kan km-admin ook met SQLite werken
(`uv run kmlog --help`), bijvoorbeeld om een maandstaat te maken uit een database-export.

## Beperkingen

- Alleen BMW, en één auto per installatie.
- Eén gebruiker per installatie: de mail naar `report_email` is de enige manier om in te
  loggen.
- km-admin ziet alleen wat de auto bij elke poll (elk uur) meldt. Meerdere korte stops binnen
  één uur worden daardoor één rit; de kilometers kloppen wel.
- km-admin is geen fiscaal advies. Controleer zelf of het tarief en je rittenregistratie
  voldoen aan wat je bv en de Belastingdienst verlangen.

## Licentie

[MIT](LICENSE). Gebruiken, aanpassen en delen mag, ook commercieel.

BMW en CarData zijn merken van de BMW Group. Dit project is niet verbonden aan BMW.
