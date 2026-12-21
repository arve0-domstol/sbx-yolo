# sbx-yolo – tryggere yolo for agenten din

Bygger en lokal **base-template** for [Docker Sandboxes (`sbx`)](https://docs.docker.com/ai/sandboxes/)
med fish, mise-verktøy og global konfigurasjon ferdig installert, og starter nye sandkasser for
et git-repo fra denne på sekunder. Skills, GitHub-token og nettverkspolicy holdes på verten.

Detaljer om hvordan alt henger sammen, designvalg og åpne spørsmål står i [SPEC.md](SPEC.md).
Risikoer ved å kjøre agenter i yolo-modus, og hvordan de begrenses, står i [SIKKERHET.md](SIKKERHET.md).

## Installasjon

Krav: [`sbx`](https://docs.docker.com/ai/sandboxes/) og [`mise`](https://mise.jdx.dev/):
```sh
# sbx
brew trust docker/tap
brew install docker/tap/sbx
sbx login

# mise
curl -fsSL https://mise.run | sh
```

Installere sbx-yolo:
```sh
git clone https://github.com/arve0-domstol/sbx-yolo
cd sbx-yolo
mise trust && mise install
./install.sh
```

`install.sh` gjør scriptene kjørbare og lenker [fish/sbx.fish](fish/sbx.fish) til
`~/.config/fish/conf.d/sbx.fish`. Det legger `bin/` i `PATH` og gir abbr og completion.
Bruker du ikke fish, legg `bin/` i `PATH` selv:

```sh
# OBS! sjekk at stien er riktig for deg
export PATH="$HOME/git/sbx-yolo/bin:$PATH"
```

Første gang `sbx-bygg-base` kjøres uten en global GitHub-secret, lagrer den
`gh auth token` som kommando-secret (`sbx secret set github --command …`) hvis
du er innlogget med `gh`. sbx kjører kommandoen på verten og henter tokenet på
nytt hvert 55. minutt, og `gh` fornyer tokenet selv når det utløper. Tokenet
havner ikke i sandkassen. En eksisterende GitHub-secret beholdes.

Har du en eldre secret med et fast `gh`-token som nå utløper (`gh auth status`
viser «Expiring token»), bytt den til kommando:

```sh
sbx secret rm github -f && sbx-bygg-base
```

Vil du heller bruke en fin-granulert PAT med mindre tilgang, eller har du ikke
en aktiv `gh`-innlogging, kan du sette secreten selv:

```sh
sbx secret set github
```

Et `gh`-token kan ha bredere tilgang enn nødvendig; se [SIKKERHET.md](SIKKERHET.md).

Begrens hvilke skrivekall sandkassene kan gjøre mot GitHub (se
[GitHub-hviteliste](#sbx-github-policy--hviteliste-for-skrivekall-mot-github)):

```sh
sbx-github-policy
```

Bygg base-template-en:

```sh
sbx-bygg-base
```

### GitHub Packages (Gradle)

Kjør `mise build` som vanlig i nye sandkasser. Har det aktive `gh`-tokenet
`read:packages` (`gh auth refresh -s read:packages`), lagrer `sbx-bygg-base`
`gh auth token` som kommando-secret, slik at tokenet fornyes automatisk. Et
eldre fast `gh`-token byttes ut automatisk. Ellers spør den etter et klassisk
PAT med `read:packages` (Enter hopper over). Tokenet blir på verten og må ha
tilgang til pakkene, inkludert SSO-godkjenning der det kreves.

Får du `401` i en eldre sandkasse, fjern en eventuell gammel `GITHUB_TOKEN`
fra `~/.gradle/gradle.properties` og opprett sandkassen fra den oppdaterte basen.

### JiraCLI

Base-template-en installerer [JiraCLI](https://github.com/ankitpokhrel/jira-cli)
ved å kompilere `main` med Go, også på Linux ARM64. Den oppdateres når
mise-steget kjøres; et inkrementelt bygg uten endringer kjører ikke steget på nytt.
JiraCLI og Go-avhengighetene hentes direkte fra kilde-repoene for å unngå
TLS-problemer med `storage.googleapis.com`; Go sin checksumkontroll slås ikke av.

Jira settes opp av `sbx-bygg-base` ut fra `JIRA_SITE`, `JIRA_LOGIN` og
`JIRA_PROJECT` i [config.env](config.env) (tom `JIRA_SITE` slår det av):

- [init/jira.sh](init/jira.sh) skriver `~/.config/.jira/.config.yml` i sandkassen
  (tilsvarer `jira init`), så `jira` virker uten oppsett.
- [hooks/30-jira.sh](hooks/30-jira.sh) spør etter API-token (skjult) hvis det
  ikke er lagret. Det lagres på verten som custom secret for `api.atlassian.com`;
  sandkassen ser bare en stub, og proxyen bytter den ut. Kjør
  `sbx-jira-secret` for å bytte token (f.eks. når det utløper).
- [hooks/20-policy.sh](hooks/20-policy.sh) kjører `sbx-jira-policy`, som blokkerer
  alle kall mot `api.atlassian.com` utenom [policy/jira-hviteliste.txt](policy/jira-hviteliste.txt):
  søke (`jira issue list`), lese (`jira issue view`), kommentere
  (`jira issue comment add`), endre kommentarer (`jira-kommentar-endre`), endre
  felter (`jira issue edit`, men ikke assignee med `-a`) og `jira me`. Endringer
  i lista gjelder etter `sbx-jira-policy`, uten nytt bygg.
- JiraCLI kan ikke endre kommentarer, så sandkassen har
  [jira-kommentar-endre](init/files/.local/bin/jira-kommentar-endre)
  (`jira-kommentar-endre SAK` lister, `jira-kommentar-endre SAK ID < tekst` endrer).
  Den nekter å endre andres kommentarer, men policyen kan ikke håndheve det.
  Sjekk med `sbx-revisjon` i etterkant (se [SIKKERHET.md](SIKKERHET.md#revisjon-etter-en-økt)).

```sh
sbx-jira-secret          # lagre/bytt Jira-token (spør skjult, sjekkes mot Jira først)
sbx-jira-policy --vis    # vis endringer i Jira-policyen uten å gjøre dem
sbx-revisjon <sandkasse> # hva agenten gjorde i Jira, nettverk og verktøykall (spør skjult etter token)
```

Lag tokenet i [webgrensesnittet](https://id.atlassian.com/manage-profile/security/api-tokens)
med «Create API token with scopes», appen Jira og scopene `read:jira-work` og
`write:jira-work`. Atlassian har ikke API for å opprette token. Skrivescopet gir
også mulighet til å opprette, endre og slette saker; det er policyen som
begrenser agenten til kommentarer og endring av eksisterende saker. Se [SIKKERHET.md](SIKKERHET.md).

Token med scopes må brukes mot `api.atlassian.com/ex/jira/<cloudId>`, ikke
`<site>.atlassian.net`, derfor peker `server` i konfigen dit og `browse_server`
til nettstedet.

### pi

Base-template-en installerer [pi](https://pi.dev) med den offisielle metoden
(`curl -fsSL https://pi.dev/install.sh | sh`) og Node.js fra mise. [init/pi.sh](init/pi.sh)
setter opp samme leverandør som på verten: llama.cpp-serveren på `PI_LLAMA_URL`
(`http://100.90.19.108:8080`) med `PI_MODEL` (`qwen4-35b`) som standardmodell. Begge settes i
[config.env](config.env), og tom `PI_LLAMA_URL` slår av pi-oppsettet. Modellkatalogen hentes
under bygget, så serveren må være tilgjengelig da. Ellers henter pi den ved første oppstart.

## Bruk

### `sbx-shell`, `sbx-copilot`, `sbx-pi` og `sbx-vscode` – fish, copilot, pi eller vscode i sandkassen for et git-repo

```
sbx-shell   [katalog] [--navn NAVN] [--mount] [--ingen-push] [--base TEMPLATE] [-- kommando]
sbx-copilot [katalog] [--navn NAVN] [--mount] [--ingen-push] [--base TEMPLATE] [-- agent-argumenter]
sbx-pi      [katalog] [--navn NAVN] [--mount] [--ingen-push] [--base TEMPLATE] [-- pi-argumenter]
sbx-vscode  [katalog] [--navn NAVN] [--mount] [--ingen-push] [--base TEMPLATE] [-- code-argumenter]
```

Kommandoene tar de samme argumentene og bruker **samme sandkasse** for en katalog
(`copilot-<katalognavn>`). Den som kjøres først, oppretter sandkassen fra `sbx-base:latest`.
`sbx-copilot` starter agenten, `sbx-pi` starter [pi](#pi) med llama.cpp, og `sbx-shell` åpner
fish i repoet. Har du copilot i én fane, kan du derfor åpne pi eller et skall i samme
sandkasse i en annen fane.

```sh
sbx-copilot .                          # copilot i copilot-<katalognavn>
sbx-shell .                            # fish i samme sandkasse
sbx-shell . -- go test ./...           # kjør én kommando i stedet for fish
sbx-pi .                               # pi med qwen4-35b i samme sandkasse
sbx-pi . -- -p "forklar repoet"        # argumenter videre til pi
sbx-copilot ~/git/app --navn app-fix   # eget navn
sbx-copilot . --mount                  # monter repoet direkte i stedet for privat klone
sbx-copilot . --ingen-push             # blokker git push til github.com
sbx-copilot . --base sbx-base:20261125-1055   # rull tilbake til en eldre base
sbx-copilot . -- --continue            # argumenter videre til agenten
```

- Finnes sandkassen fra før, brukes den. `--mount`, `--ingen-push` og `--base` gjelder bare
  når sandkassen opprettes.
- Som standard jobber agenten på en **privat klone** av repoet (`sbx create --clone`), slik
  at den ikke kan endre filer på verten. Klonen har samme sti og `origin` som repoet ditt,
  men bare commits blir med, ikke ucommittede endringer. Hent agentens commits på verten med
  `git fetch sandbox-<navn>`. `--mount` monterer repoet direkte i stedet (se
  [SIKKERHET.md](SIKKERHET.md)).
- Er katalogen en **git-worktree**, klones hovedrepoet (sbx `--clone` støtter ikke
  worktrees), og worktreens gren (eller commit) sjekkes ut i klonen. Sandkassen får navn
  etter worktree-katalogen, men workspace-stien i sandkassen er hovedrepoets sti.
  `git fetch sandbox-<navn>` virker fra både worktreen og hovedrepoet.
- Copilot starter alltid i yolo-modus (alle verktøy godkjent, workspace er klarert), både
  via `sbx-copilot` og når du kjører `copilot` i fish fra `sbx-shell`. Sandkassen og
  nettverkspolicyen er sikkerhetsgrensen.
- Inne i copilot kan du kjøre enkeltkommandoer med `!`, f.eks. `!git status`.
- pi spør ikke om godkjenning av verktøykall, og prosjektressurser (`.pi/` i repoet) lastes
  uten spørsmål (`defaultProjectTrust: "always"`). Sandkassen er sikkerhetsgrensen, som for copilot.
- Agenten kan pushe til GitHub og lage/kommentere PR selv (krever at tokenet har
  skrivetilgang), begrenset av [hvitelisten](policy/github-hviteliste.txt). `--ingen-push`
  blokkerer i tillegg `git push` over HTTPS til github.com for sandkassen.
- Nettverkspolicyen tillater TCP til alle verter, blant annet dokumentasjon og pakkeregistre.
  Eksplisitte deny-regler gjelder fortsatt, inkludert GitHub-hvitelisten. Policy-hooken
  kjøres ved bygg av base og endrer policyen globalt, også for eksisterende sandkasser.

> **Sikkerhet:** copilot kjører uten å spørre, og kan gjøre alt GitHub-tokenet og
> nettverkspolicyen tillater. Bruk et fin-granulert token begrenset til egne repo og uten
> Workflows-rettighet, krev review før merge til `main`, og vær forsiktig med `--mount`.
> Åpent nettverk kan brukes til å sende ut kode og data før review. Se
> [SIKKERHET.md](SIKKERHET.md).

### `sbx-vscode` – VS Code mot sandkassen over SSH

```
sbx-vscode [katalog] [--navn NAVN] [--mount] [--ingen-push] [--base TEMPLATE] [-- code-argumenter]
```

Åpner VS Code med Remote - SSH i workspace-katalogen til **samme sandkasse** som
`sbx-copilot`/`sbx-shell`. Sandkassen opprettes eller startes ved behov.

```sh
sbx-vscode .                           # VS Code mot copilot-<katalognavn>
sbx-vscode . -- --new-window           # argumenter videre til code
```

Krav på verten: VS Code med `code` i `PATH` («Shell Command: Install 'code' command in PATH») og
utvidelsen [Remote - SSH](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-ssh).

Slik fungerer det:

- SSH går gjennom sbx sin innebygde SSH-støtte (eksperimentell). `sbx setup ssh` legger en
  `Include` i `~/.ssh/config` for `Host *.sbx` med `ProxyCommand sbx ssh proxy`. `sbx-vscode`
  kjører den automatisk hvis den mangler. Det trengs ingen sshd, nøkler eller publiserte porter
  i sandkassen. Sandkassen nås som `<navn>.sbx`, f.eks. `ssh copilot-app.sbx` eller
  `code --remote ssh-remote+copilot-app.sbx /sti/til/app`.
- VS Code Server for samme versjon som VS Code på verten bakes inn i base av
  [hooks/60-vscode.sh](hooks/60-vscode.sh). Oppdaterer du VS Code, lastes ny server ned ved
  første tilkobling, eller du kan kjøre `sbx-bygg-base` på nytt.
- Remote - SSH sender et sh-skript på stdin. Fish leser hele stdin før noe kjøres, så
  [config.fish](init/files/.config/fish/config.fish) i sandkassen sender slike økter
  (login, ikke-interaktiv, uten `-c` og uten TTY) videre til bash. Terminaler og
  `ssh <navn>.sbx` gir fortsatt fish.
- Sandkasser laget fra en eldre base mangler disse endringene. Bygg base på nytt og
  opprett sandkassen på nytt med `sbx rm <navn>`.

### `sbx-bygg-base` – bygg base-template

```
sbx-bygg-base [--full] [--tving] [--behold] [--ingen-hooks]
```

Lager `sbx-base:<ÅÅÅÅMMDD-TTMM>` og `sbx-base:latest`, og beholder de tre siste dato-tagene.
Bygg på nytt når du endrer oppsettet eller vil ha oppdaterte pakker.

Bygget er inkrementelt. Det starter fra `sbx-base:latest` og kjører bare stegene som er
endret siden sist, og alle steg etter det første endrede:

| Steg       | Sjekksum av |
|------------|-------------|
| `root`     | [init/root.sh](init/root.sh) og `SBX_APT_EXTRA` |
| `mise`     | [init/mise.sh](init/mise.sh) og [mise-konfigen](init/files/.config/mise/config.toml) |

Mise-oppgaver bruker sandkassens Java-truststore, som vedlikeholdes av
`ca-certificates-java`. Dermed kan også JDK-er installert av mise stole på
proxyens CA når den er registrert i sandkassens systemlager.
| `dotfiles` | [init/dotfiles.sh](init/dotfiles.sh), alt i [init/files/](init/files/), `GIT_USER_NAME` og `GIT_USER_EMAIL` |
| `jira`     | [init/jira.sh](init/jira.sh), `JIRA_SITE`, `JIRA_LOGIN`, `JIRA_PROJECT` og token-stuben |
| `pi`       | [init/pi.sh](init/pi.sh), `PI_LLAMA_URL` og `PI_MODEL` |
| `hook:NN-*.sh` | hver hook `50–99`, og utdata fra en eventuell `# sbx-nøkkel: <kommando>`-linje i hooken |

Sjekksummene lagres i `/etc/sbx-base/steg` i template-en. Er ingenting endret, avslutter
scriptet uten å lagre en ny tag. En endring i fish-konfigen tar sekunder, mens et fullt
bygg tar et par minutter.

Det bygges fra bunnen av når root-steget er endret, en hook er fjernet, agenten er byttet,
`latest` mangler, eller når siste fulle bygg er eldre enn `SBX_FULLT_BYGG_DAGER` (7 dager).
Det siste gir oppdaterte apt-pakker og mise-verktøy, og fjerner rester etter inkrementelle
bygg (f.eks. slettede filer i `init/files/` eller fjernede mise-verktøy).

- `--full` bygger fra bunnen av.
- `--tving` kjører alle steg på nytt oppå `latest`, selv om ingenting er endret.
- `--behold` lar byggesandkassen `sbx-base-bygg` stå igjen etterpå.
- `--ingen-hooks` hopper over `hooks/*.sh`.
- Feiler bygget, står byggesandkassen igjen. Da kan du feilsøke med `sbx exec -it sbx-base-bygg fish`.

### `sbx-github-policy` – hviteliste for skrivekall mot GitHub

```
sbx-github-policy [--vis] [--fjern] [--fil FIL] [--sandbox NAVN]
```

All lesing mot GitHub er tillatt. Skrivekall (POST, PUT, PATCH, DELETE) til vertene i
[policy/github-hviteliste.txt](policy/github-hviteliste.txt) er bare tillatt hvis de står i
fila. Som standard kan agenten:

- `git fetch`/`clone`/`push` (og git lfs)
- lage PR, kommentere på PR/issues og svare på review-kommentarer
- bruke GraphQL (`gh` bruker det også til lesing, og det trengs for å resolve review-tråder)

Fila har kommenterte forslag til flere skrivetilganger. Ser du i `sbx policy log` at agenten
blir stoppet av noe den burde få lov til, legger du stien til i fila og kjører
`sbx-github-policy` igjen. Det gjelder umiddelbart for alle sandkasser, uten nytt bygg.

- `--vis` viser hvilke regler som legges til og fjernes, uten å endre noe.
- `--fjern` fjerner alle reglene igjen (åpner for alle skrivekall).
- `--sandbox NAVN` legger reglene på én sandkasse i stedet for globalt (nyttig for testing).
- Sjekk et enkelt kall med `sbx policy check http --method POST https://api.github.com/…`.

> sbx lar deny-regler vinne over allow-regler, og copilot-kitet tillater hele `api.github.com`.
> Scriptet oversetter derfor hvitelisten til deny-regler for alt annet (globale HTTP-deny-regler
> for `github.com` og `*.github.com` eies av scriptet). GraphQL-mutations kan ikke skilles fra
> queries på sti, så for GraphQL er det tokenets rettigheter som setter grensen. Bruk et
> fin-granulert token og branch protection.

### Abbr i fish

| Abbr  | Utvides til     | Eksempel        |
|-------|-----------------|-----------------|
| `sc`  | `sbx-copilot`   | `sc .`          |
| `ss`  | `sbx-shell`     | `ss .`          |
| `sp`  | `sbx-pi`        | `sp .`          |
| `sv`  | `sbx-vscode`    | `sv .`          |
| `snb` | `sbx-bygg-base` | `snb`           |
| `sl`  | `sbx ls`        | `sl`            |
| `sx`  | `sbx exec -it`  | `sx <navn> fish`|
| `srm` | `sbx rm`        | `srm <navn>`    |

Completion finnes for kataloger, sandkassenavn (`--navn`) og templates (`--base`).

### Nyttige `sbx`-kommandoer

```sh
sbx ls                       # sandkasser
sbx template ls              # templates (sbx-base:*)
sbx exec -it <navn> fish     # skall i en sandkasse
sbx policy log               # se blokkerte nettverkskall
sbx skills ls                # skills som deles med sandkassene
```

### x86-64-containere (f.eks. SQL Server)

Sandkassene er ARM64 med 16 KiB minnesider. `linux/amd64`-images, som SQL Server
(`mcr.microsoft.com/mssql/server` finnes bare for x86-64), kjøres derfor med QEMU.
Standard-QEMU, f.eks. fra `tonistiigi/binfmt`, feiler med 16 KiB-sider allerede på
`apt-get` (`failed to map segment from shared object`).
[hooks/50-qemu-x86_64.sh](hooks/50-qemu-x86_64.sh) bygger QEMU med patchene i
[qemu/patcher/](qemu/patcher/) inn i template-en. `sbx-copilot`, `sbx-shell`, `sbx-pi` og
`sbx-vscode` slår den på når de oppretter en sandkasse: containeren `sbx-binfmt-x86_64`
(`--restart always`) registrerer den som binfmt-handler hver gang sandkassen starter.

```sh
docker run --rm --platform linux/amd64 alpine uname -m   # x86_64
docker logs sbx-binfmt-x86_64                             # registreringen
docker rm -f sbx-binfmt-x86_64                            # slå av emuleringen
```

- Sandkasser som er opprettet før template-en fikk hooken, må opprettes på nytt.
- Emulert kode er tregere. Med Lovisas database på en M5 Pro svarer SQL Server etter om lag
  30 sekunder, kald oppstart med tomt volum og alle migrasjoner tar knapt 4 minutter, og varm
  oppstart tar 45 sekunder.
- Patchene løser fem problemer: filkartlegginger som ikke er 16 KiB-justert, adresser over
  47 bit, manglende Linux AIO (`io_submit`), `trapno` i signalkonteksten, og vaktsider
  (`PROT_NONE`) som deler vertsside med brukbart minne. Detaljene står øverst i hver patch.

## Tilpasse oppsettet

Etter endringer i `init/` eller `hooks/` kjører du `sbx-bygg-base` på nytt. Endringer i
skills, secrets og policy gjelder uten nytt bygg.

| Hva                         | Hvor |
|-----------------------------|------|
| Agent, navn, minne, CPU, git-navn/e-post, antall tags, intervall for fullt bygg | [config.env](config.env), eller `config.local.env` for lokale overstyringer (ikke versjonert) |
| apt-pakker                  | [init/root.sh](init/root.sh) eller `SBX_APT_EXTRA` i `config.env` |
| pi: llama.cpp-server og standardmodell | `PI_LLAMA_URL` og `PI_MODEL` i [config.env](config.env), oppsettet i [init/pi.sh](init/pi.sh) |
| mise-verktøy (go, java, python, …) | [init/files/.config/mise/config.toml](init/files/.config/mise/config.toml) |
| fish-konfig og abbr i sandkassen | [init/files/.config/fish/](init/files/.config/fish/) |
| global git-konfig           | [init/files/.config/git/config](init/files/.config/git/config) |
| andre filer i `$HOME`       | legg dem i [init/files/](init/files/). Alt der kopieres til `/home/agent` |
| skills                      | [hooks/10-skills.sh](hooks/10-skills.sh): `SKILL_REPOS` for git-repo. Lokale skills importeres automatisk |
| nettverksregler             | [hooks/20-policy.sh](hooks/20-policy.sh): generell TCP-tilgang og GitHub-hviteliste. `SBX_GLOBAL_DENY_PUSH=1` gir global push-blokkering |
| skrivetilgang mot GitHub    | [policy/github-hviteliste.txt](policy/github-hviteliste.txt), deretter `sbx-github-policy` (ikke nytt bygg) |
| VS Code Server i base       | [hooks/60-vscode.sh](hooks/60-vscode.sh) (hoppes over hvis `code` mangler på verten) |
| x86-64-emulering (QEMU)     | [qemu/](qemu/) og [hooks/50-qemu-x86_64.sh](hooks/50-qemu-x86_64.sh), se [x86-64-containere](#x86-64-containere-feks-sql-server) |
| egne kommandoer i base      | [hooks/90-ekstra.sh](hooks/90-ekstra.sh), eller nye `hooks/NN-navn.sh` |

Hooks kjøres **på verten** i alfabetisk rekkefølge. `SBX_BUILD_NAME` og variablene fra
`config.env` er tilgjengelige. Hooks med nummer `00–49` kjøres *før* init-scriptene
(f.eks. policy som må være på plass før `mise install`), og `50–99` kjøres *etter*.
Hooks `00–49` kjøres ved hvert bygg og bør bare endre tilstand på verten. Hooks `50–99`
kjøres bare når de er endret (se [sbx-bygg-base](#sbx-bygg-base--bygg-base-template)). Avhenger
en hook av noe utenfor fila, legg inn en linje `# sbx-nøkkel: <kommando>`. Utdata fra
kommandoen tas da med i sjekksummen, slik [hooks/60-vscode.sh](hooks/60-vscode.sh) gjør med VS Code-versjonen.

Feiler `mise install` eller `apt-get` på grunn av nettverk, sjekk `sbx policy log` og
eventuelle eksplisitte deny-regler eller overordnet policy.

## Struktur

```
bin/sbx-bygg-base   bygger base-template
bin/sbx-copilot     copilot i sandkasse for en git-katalog (oppretter ved behov)
bin/sbx-shell       fish/kommando i samme sandkasse
bin/sbx-pi          pi (llama.cpp) i samme sandkasse
bin/sbx-vscode      VS Code (Remote - SSH) mot samme sandkasse
bin/sbx-github-policy  synkroniserer GitHub-hvitelisten til sbx policy
bin/sbx-revisjon    revisjon etter en økt: Jira-endringer, nettverkslogg og agentens verktøykall
policy/             hviteliste for skrivekall mot GitHub
lib/felles.sh       laster config og felles hjelpefunksjoner
lib/sandkasse.sh    felles argumenter, navngiving og oppretting for sbx-copilot/sbx-shell/sbx-pi
init/               kopieres inn i byggesandkassen (root.sh, mise.sh, dotfiles.sh, jira.sh, pi.sh, files/)
hooks/              kjøres på verten under bygging
qemu/               patchet qemu-x86_64 for x86-64-containere (bygges av hooks/50-qemu-x86_64.sh)
fish/sbx.fish       fish-integrasjon for verten
config.env          felles variabler
install.sh          installasjon på verten
SIKKERHET.md        risikoer og anbefalinger for yolo-modus
```

Hvordan bygget fungerer steg for steg, hvordan GitHub-tilgang og policy er tenkt, og hva som
er verifisert, står i [SPEC.md](SPEC.md).
