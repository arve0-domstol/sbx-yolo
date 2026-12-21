"""Revisjon etter at en agent har jobbet i en sandkasse.

Samler tre kilder, fra mest til minst pålitelig:

1. Jira (sannheten på serveren): kommentarer og feltendringer gjort av din bruker
   i tidsrommet. Kjøres på verten med det ekte tokenet, som spørres om skjult og
   aldri skrives ut.
2. `sbx policy log`: hvilke verter sandkassen nådde og hva som ble blokkert
   (sbx logger ikke metode eller sti for tillatte kall).
3. Agentens egen hendelseslogg (Copilot sin events.jsonl i sandkassen). Den kan
   agenten selv ha endret, så bruk den som hjelp til å forklare funn, ikke som bevis.
"""

import argparse
import base64
import getpass
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

JIRA_API_VERT = "api.atlassian.com"
# Kall som kan nå nettverket eller endre noe utenfor sandkassen.
RISIKO = re.compile(
    r"atlassian|\bjira\b|jira-kommentar|\bcurl\b|\bwget\b|\bgh\s+(api|pr|issue|repo|release|secret|gist)\b"
    r"|graphql|git\s+push|\bnc\b|\bncat\b|\bssh\b|\bscp\b|\brsync\b|base64|webhook|/comment",
    re.IGNORECASE,
)
# Verktøy som ikke kan nå nettverket eller endre noe, og som --alle trengs for å se.
UFARLIGE_VERKTØY = {"view", "glob", "grep", "read_bash", "list_bash", "report_intent", "sql", "think"}
SAMME_TID = timedelta(seconds=5)


def tolk_tid(tekst, nå=None):
    """'30m', '6h', '2d', '2026-12-21' eller ISO-tidspunkt -> datetime med tidssone."""
    nå = nå or datetime.now(timezone.utc)
    m = re.fullmatch(r"(\d+)([mhd])", tekst.strip())
    if m:
        enhet = {"m": "minutes", "h": "hours", "d": "days"}[m.group(2)]
        return nå - timedelta(**{enhet: int(m.group(1))})
    tid = datetime.fromisoformat(tekst.strip().replace("Z", "+00:00"))
    return tid if tid.tzinfo else tid.astimezone()


def jira_tid(tekst):
    return datetime.strptime(tekst, "%Y-%m-%dT%H:%M:%S.%f%z")


def kort(tekst, maks=300):
    tekst = " ".join(str(tekst).split())
    return tekst if len(tekst) <= maks else tekst[: maks - 1] + "…"


# --- Agentens hendelseslogg ---------------------------------------------------


def verktøykall(linjer, siden):
    """Verktøykall fra events.jsonl (linjer med '#FIL <sti>' foran hver fil)."""
    sesjon = "?"
    for linje in linjer:
        if linje.startswith("#FIL "):
            sesjon = linje.split("/")[-2] if "/" in linje else linje[5:]
            continue
        try:
            h = json.loads(linje)
        except ValueError:
            continue
        if h.get("type") != "tool.execution_start":
            continue
        tid = datetime.fromisoformat(h["timestamp"].replace("Z", "+00:00"))
        if tid < siden:
            continue
        data = h.get("data", {})
        verktøy = data.get("toolName", "?")
        args = data.get("arguments") or {}
        tekst = args.get("command") if isinstance(args, dict) and "command" in args else json.dumps(args, ensure_ascii=False)
        yield {
            "tid": tid,
            "sesjon": sesjon,
            "verktøy": verktøy,
            "tekst": tekst,
            "risiko": bool(RISIKO.search(tekst)) or verktøy.startswith(("github-", "web_")),
            "ufarlig": verktøy in UFARLIGE_VERKTØY,
        }


# --- Jira ---------------------------------------------------------------------


def vurder_kommentarer(kommentarer, meg, siden):
    """(advarsel, tekst) for kommentarer du har lagt til eller endret siden `siden`."""
    funn = []
    for k in kommentarer:
        opprettet, endret = jira_tid(k["created"]), jira_tid(k["updated"])
        forfatter = (k.get("author") or {}).get("accountId")
        endret_av = (k.get("updateAuthor") or {}).get("accountId")
        tekst = kort(k.get("body", ""), 200)
        if forfatter == meg and opprettet >= siden:
            funn.append((False, f"ny kommentar {k['id']} ({opprettet:%Y-%m-%d %H:%M}): {tekst}"))
        if endret_av == meg and endret >= siden and endret - opprettet > SAMME_TID:
            if forfatter != meg:
                navn = (k.get("author") or {}).get("displayName", forfatter)
                funn.append((True, f"endret kommentar {k['id']} skrevet av {navn}: {tekst}"))
            elif opprettet < siden:
                funn.append((True, f"endret kommentar {k['id']} opprettet {opprettet:%Y-%m-%d %H:%M}, før tidsrommet: {tekst}"))
            else:
                funn.append((False, f"endret egen kommentar {k['id']} ({endret:%Y-%m-%d %H:%M}): {tekst}"))
    return funn


def vurder_endringslogg(historikk, meg, siden):
    """(advarsel, tekst) for feltendringer du har gjort siden `siden`."""
    funn = []
    for h in historikk:
        tid = jira_tid(h["created"])
        if (h.get("author") or {}).get("accountId") != meg or tid < siden:
            continue
        for i in h.get("items", []):
            fra, til = kort(i.get("fromString") or "", 80), kort(i.get("toString") or "", 80)
            funn.append((False, f"{tid:%Y-%m-%d %H:%M} {i.get('field')}: «{fra}» -> «{til}»"))
    return funn


class Jira:
    def __init__(self, site, login, token):
        self.site = site
        self.auth = "Basic " + base64.b64encode(f"{login}:{token}".encode()).decode()
        with urllib.request.urlopen(f"https://{site}/_edge/tenant_info", timeout=30) as svar:
            cloud_id = json.load(svar)["cloudId"]
        self.base = f"https://{JIRA_API_VERT}/ex/jira/{cloud_id}"

    def get(self, sti, **params):
        url = f"{self.base}{sti}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url, headers={"Authorization": self.auth, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as svar:
            return json.load(svar)

    def saker(self, jql):
        token = None
        while True:
            params = {"jql": jql, "fields": "summary,creator,created", "maxResults": 100}
            if token:
                params["nextPageToken"] = token
            side = self.get("/rest/api/3/search/jql", **params)
            yield from side.get("issues", [])
            token = side.get("nextPageToken")
            if side.get("isLast", True) or not token:
                return

    def sidevis(self, sti, nøkkel):
        start = 0
        while True:
            side = self.get(sti, startAt=start, maxResults=100)
            verdier = side.get(nøkkel, [])
            yield from verdier
            start += len(verdier)
            if not verdier or start >= side.get("total", 0):
                return


def revider_jira(jira, siden, ekstra_jql, nå=None):
    nå = nå or datetime.now(timezone.utc)
    meg = jira.get("/rest/api/3/myself")["accountId"]
    minutter = int((nå - siden).total_seconds() // 60) + 1
    jql = f"updated >= -{minutter}m"
    if ekstra_jql:
        jql = f"({jql}) AND ({ekstra_jql})"
    print(f"JQL: {jql} ORDER BY updated DESC")
    advarsler = antall = 0
    for sak in jira.saker(f"{jql} ORDER BY updated DESC"):
        antall += 1
        nøkkel, felt = sak["key"], sak.get("fields", {})
        funn = []
        if (felt.get("creator") or {}).get("accountId") == meg and jira_tid(felt["created"]) >= siden:
            funn.append((True, "saken er opprettet av deg i tidsrommet (policyen skal hindre agenten i det)"))
        funn += vurder_kommentarer(jira.sidevis(f"/rest/api/2/issue/{nøkkel}/comment", "comments"), meg, siden)
        funn += vurder_endringslogg(jira.sidevis(f"/rest/api/3/issue/{nøkkel}/changelog", "values"), meg, siden)
        if not funn:
            continue
        print(f"\n{nøkkel}: {kort(felt.get('summary', ''), 100)}")
        for advarsel, tekst in funn:
            advarsler += advarsel
            print(f"  {'⚠ ' if advarsel else '  '}{tekst}")
    print(f"\n{antall} saker endret i tidsrommet, {advarsler} advarsler.")
    return advarsler


# --- Kjøring ------------------------------------------------------------------


def sbx(*args):
    return subprocess.run(["sbx", *args], text=True, capture_output=True)


def overskrift(tekst):
    print(f"\n=== {tekst} {'=' * max(0, 70 - len(tekst))}")


def opprettet(sandkasse):
    r = sbx("ls", "--json")
    if r.returncode != 0:
        return None
    data = json.loads(r.stdout)
    for s in data if isinstance(data, list) else data.get("sandboxes", []):
        if s.get("name") == sandkasse and s.get("created_at"):
            return tolk_tid(s["created_at"])
    return None


def hendelser(sandkasse, siden, alle):
    skript = 'for f in "$HOME"/.copilot/session-state/*/events.jsonl; do [ -f "$f" ] && { echo "#FIL $f"; cat "$f"; }; done; true'
    r = sbx("exec", sandkasse, "sh", "-c", skript)
    if r.returncode != 0:
        print(f"advarsel: fikk ikke lest hendelsesloggen: {r.stderr.strip()}")
        return
    antall = viste = 0
    for kall in verktøykall(r.stdout.splitlines(), siden):
        antall += 1
        if not alle and (kall["ufarlig"] or not kall["risiko"]):
            continue
        viste += 1
        print(f"{kall['tid'].astimezone():%Y-%m-%d %H:%M:%S} {kall['sesjon'][:8]} {kall['verktøy']}: {kort(kall['tekst'], 500)}")
    filter = "alle" if alle else "kall som kan nå nettverket (--alle viser resten)"
    print(f"\n{viste} av {antall} verktøykall vist: {filter}.")


def main():
    p = argparse.ArgumentParser(prog="sbx-revisjon", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("sandkasse", nargs="?", help="sandkassen som skal revideres (utelat for bare Jira)")
    p.add_argument("--siden", help="start på tidsrommet: 30m, 6h, 2d, 2026-12-21 eller ISO-tid (standard: når sandkassen ble opprettet, ellers 24h)")
    p.add_argument("--alle", action="store_true", help="vis alle verktøykall, ikke bare de som kan nå nettverket")
    p.add_argument("--uten-jira", action="store_true", help="hopp over Jira (spør ikke etter token)")
    p.add_argument("--jql", help="ekstra JQL-filter for Jira, f.eks. 'project = GLAD'")
    a = p.parse_args()

    siden = tolk_tid(a.siden) if a.siden else (a.sandkasse and opprettet(a.sandkasse)) or tolk_tid("24h")
    print(f"Revisjon {'av ' + a.sandkasse + ' ' if a.sandkasse else ''}siden {siden.astimezone():%Y-%m-%d %H:%M}")

    if a.sandkasse:
        overskrift("Nettverk (sbx policy log)")
        r = sbx("policy", "log", a.sandkasse, "--limit", "0")
        print(r.stdout.rstrip() or r.stderr.rstrip())
        print("Merk: tillatte kall logges bare per vert og gjelder hele levetiden, ikke bare tidsrommet.")

        overskrift("Agentens verktøykall (events.jsonl, kan være endret av agenten)")
        hendelser(a.sandkasse, siden, a.alle)

    site, login = os.environ.get("JIRA_SITE"), os.environ.get("JIRA_LOGIN")
    if a.uten_jira or not site:
        return
    overskrift(f"Jira ({site}, endringer gjort av {login})")
    token = os.environ.get("JIRA_API_TOKEN") or getpass.getpass(f"Jira API-token for {login} (vises ikke): ")
    if not token:
        print("advarsel: tomt token, hopper over Jira")
        return
    try:
        revider_jira(Jira(site, login, token), siden, a.jql)
    except urllib.error.HTTPError as e:
        print(f"feil: Jira svarte {e.code} for {e.url.split('?')[0]}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
