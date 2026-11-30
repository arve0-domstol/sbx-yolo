import os
from pathlib import Path
import subprocess
import tempfile
import unittest


INIT = Path(__file__).resolve().parents[1] / "init" / "mise.sh"


class MiseInitTest(unittest.TestCase):
    def test_jira_install_uses_direct_go_proxy_without_changing_other_installs(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            mise = home / ".local" / "bin" / "mise"
            mise.parent.mkdir(parents=True)
            mise.write_text(
                '#!/bin/sh\nprintf "%s|%s\\n" "${GOPROXY-}" "$*" >> "$LOG"\n'
            )
            mise.chmod(0o755)
            install = home / "bin" / "install"
            install.parent.mkdir()
            install.write_text('#!/bin/sh\nmkdir -p "$(dirname "$5")"\ncp "$4" "$5"\n')
            install.chmod(0o755)
            log = home / "calls"
            env = {**os.environ, "HOME": str(home), "LOG": str(log),
                   "GOPROXY": "https://example.invalid",
                   "PATH": f"{install.parent}{os.pathsep}{os.environ['PATH']}"}
            result = subprocess.run(
                ["bash", str(INIT)], env=env, capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = log.read_text().splitlines()
            self.assertIn("https://example.invalid|install --yes", calls)
            self.assertIn(
                "direct|install --yes --force "
                "go:github.com/ankitpokhrel/jira-cli/cmd/jira@main", calls
            )
            self.assertIn("https://example.invalid|reshim", calls)


if __name__ == "__main__":
    unittest.main()
