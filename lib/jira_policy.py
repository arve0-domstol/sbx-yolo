"""Synkroniserer policy/jira-hviteliste.txt til sbx-nettverksregler.

Samme komplement-algoritme som github_policy, men alle metoder styres, også
lesing, siden Jira-tokenet gir tilgang til mer enn agenten skal se.
"""

from github_policy import SBX_DIR, synkroniser

STANDARD_FIL = SBX_DIR / "policy" / "jira-hviteliste.txt"
METODER = ("GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE")
# PUT .../issue/* skal endre én sak, men treffer også masse-arkivering.
# Saksnøkler (PROSJ-123) kan aldri hete dette.
EKSTRA_DENY = {
    ("api.atlassian.com", "PUT", f"/ex/jira/*/rest/api/2/issue/{sti}")
    for sti in ("archive", "unarchive")
}


def er_atlassian(vert):
    return vert == "api.atlassian.com"


if __name__ == "__main__":
    synkroniser(
        prog="sbx-jira-policy",
        beskrivelse="Synkroniserer hvitelisten for kall mot Jira (api.atlassian.com) til sbx policy (deny-regler).",
        navn="Jira",
        standard_fil=STANDARD_FIL,
        tillatte_metoder=METODER,
        styrt=er_atlassian,
        fjern_hjelp="fjern alle styrte regler (åpner for alle kall mot api.atlassian.com igjen)",
        ekstra_deny=EKSTRA_DENY,
    )
