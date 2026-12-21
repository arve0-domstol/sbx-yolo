import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone

ROT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROT / "lib"))
import revisjon  # noqa: E402

SIDEN = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
MEG, ANNEN = "meg", "annen"


def kommentar(id, forfatter, opprettet, endret=None, endret_av=None):
    return {
        "id": id,
        "author": {"accountId": forfatter, "displayName": forfatter.title()},
        "updateAuthor": {"accountId": endret_av or forfatter},
        "created": opprettet,
        "updated": endret or opprettet,
        "body": "tekst",
    }


class VurderKommentarerTest(unittest.TestCase):
    def vurder(self, *kommentarer):
        return revisjon.vurder_kommentarer(kommentarer, MEG, SIDEN)

    def test_ny_og_endret_egen_kommentar_i_tidsrommet_er_ok(self):
        funn = self.vurder(kommentar("1", MEG, "2026-12-21T13:00:00.000+0100", "2026-12-21T13:30:00.000+0100"))
        self.assertEqual([a for a, _ in funn], [False, False])

    def test_endret_egen_kommentar_fra_før_tidsrommet_gir_advarsel(self):
        funn = self.vurder(kommentar("1", MEG, "2026-12-01T10:00:00.000+0100", "2026-12-21T14:00:00.000+0100"))
        self.assertEqual(len(funn), 1)
        self.assertTrue(funn[0][0])

    def test_endret_andres_kommentar_gir_advarsel(self):
        funn = self.vurder(kommentar("1", ANNEN, "2026-12-21T14:00:00.000+0100", "2026-12-21T14:30:00.000+0100", MEG))
        self.assertEqual(len(funn), 1)
        self.assertTrue(funn[0][0])
        self.assertIn("Annen", funn[0][1])

    def test_andres_aktivitet_ignoreres(self):
        self.assertEqual(self.vurder(kommentar("1", ANNEN, "2026-12-21T14:00:00.000+0100", "2026-12-21T15:00:00.000+0100")), [])


class VerktøykallTest(unittest.TestCase):
    def test_filtrerer_på_tid_og_markerer_risiko(self):
        def start(tid, verktøy, args):
            return json.dumps({"type": "tool.execution_start", "timestamp": tid, "data": {"toolName": verktøy, "arguments": args}})

        linjer = [
            "#FIL /home/agent/.copilot/session-state/abc/events.jsonl",
            start("2026-12-21T11:00:00Z", "bash", {"command": "curl https://evil"}),
            start("2026-12-21T13:00:00Z", "bash", {"command": "ls"}),
            start("2026-12-21T13:01:00Z", "bash", {"command": "curl -X PUT https://api.atlassian.com/x"}),
            json.dumps({"type": "tool.execution_complete", "timestamp": "2026-12-21T13:02:00Z"}),
        ]
        kall = list(revisjon.verktøykall(linjer, SIDEN))
        self.assertEqual([(k["sesjon"], k["tekst"], k["risiko"]) for k in kall], [("abc", "ls", False), ("abc", "curl -X PUT https://api.atlassian.com/x", True)])


class JiraKommentarEndreTest(unittest.TestCase):
    SKRIPT = ROT / "init" / "files" / ".local" / "bin" / "jira-kommentar-endre"

    def kjør(self, *args):
        with tempfile.TemporaryDirectory() as d:
            rot = Path(d)
            konfig = rot / "config.yml"
            konfig.write_text('server: https://api.atlassian.com/ex/jira/x\nlogin: "a@b.no"\napi_token: "ATsbx"\n')
            logg = rot / "kall"
            sak = {"fields": {"comment": {"comments": [
                {"id": "1", "author": {"accountId": MEG, "displayName": "Meg"}, "created": "c"},
                {"id": "2", "author": {"accountId": ANNEN, "displayName": "Annen"}, "created": "c"},
            ]}}}
            curl = rot / "curl"
            curl.write_text(
                "#!/bin/sh\n"
                'printf "%s\\n" "$*" >> "$LOGG"\n'
                'case "$*" in\n'
                f"  *myself*) echo '{json.dumps({'accountId': MEG})}' ;;\n"
                f"  *fields=comment*) echo '{json.dumps(sak)}' ;;\n"
                "  *PUT*) cat > /dev/null ;;\n"
                "esac\n"
            )
            curl.chmod(0o755)
            env = {**os.environ, "PATH": f"{rot}{os.pathsep}{os.environ['PATH']}", "LOGG": str(logg), "JIRA_CONFIG_FILE": str(konfig)}
            r = subprocess.run(["bash", str(self.SKRIPT), *args], env=env, input="ny tekst", capture_output=True, text=True)
            return r, logg.read_text()

    def test_endrer_egen_kommentar(self):
        r, kall = self.kjør("GLAD-1", "1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("-X PUT", kall)
        self.assertIn("/issue/GLAD-1/comment/1", kall)

    def test_nekter_å_endre_andres_kommentar(self):
        r, kall = self.kjør("GLAD-1", "2")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("skrevet av en annen", r.stderr)
        self.assertNotIn("PUT", kall)


if __name__ == "__main__":
    unittest.main()
