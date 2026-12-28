"""install.sh: die Adresse aus --host und arcade.conf.

Ausgeführt wird das echte Skript bis zum Anhalten des Dienstes. Alles, was am
Rechner etwas ändern würde, ersetzen Attrappen: Sie schreiben nur mit, was
aufgerufen wurde, und das Anhalten des Dienstes beendet den Lauf. Unter macOS
läuft das mit dem bash 3.2 des Systems.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASH = "/bin/bash"
STOPPED = 99
FOREIGN = "192.0.2.1"   # TEST-NET-1, gehört keinem Rechner

FAKES = r"""
source "$TEST_ROOT/install.sh"
APP_DIR="$TEST_DIR/app"; LINUX_UNIT="$TEST_DIR/arcade.service"; MAC_PLIST="$TEST_DIR/arcade.plist"
notiz() { printf '%s\n' "$*" >> "$TEST_DIR/aufrufe"; }
uname() { echo "$TEST_SYSTEM"; }
id() { echo 0; }
python3() { "$TEST_PYTHON" "$@"; }
python_finden_macos() { PY="$TEST_PYTHON"; }
systemd_laeuft() { return 0; }
systemctl() { notiz systemctl "$@"; case "$1" in stop) exit 99 ;; esac; }
launchctl() { notiz launchctl "$@"; case "$1" in bootout) exit 99 ;; esac; }
port_pids() { :; }
for befehl in apt-get useradd chown chmod dscl konto_macos programm_abgleichen venv_einrichten; do
  eval "$befehl() { notiz $befehl; }"
done
"""


@unittest.skipUnless(os.name == "posix" and os.path.exists(BASH), "braucht bash")
class InstallShTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="abw-install-test-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        os.mkdir(os.path.join(self.dir, "app"))
        self.conf = os.path.join(self.dir, "app", "arcade.conf")

    def bash(self, script, *args, system="Linux"):
        env = {k: v for k, v in os.environ.items() if k not in ("PORT", "THREADS", "ARCADE_PYTHON")}
        env.update(TEST_ROOT=ROOT, TEST_DIR=self.dir, TEST_SYSTEM=system, TEST_PYTHON=sys.executable)
        return subprocess.run([BASH, "-c", FAKES + script, "test"] + list(args), env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, encoding="utf-8", timeout=60)

    def write_conf(self, text):
        with open(self.conf, "w", encoding="utf-8") as fh:
            fh.write(text)

    def calls(self):
        try:
            with open(os.path.join(self.dir, "aufrufe"), encoding="utf-8") as fh:
                return fh.read()
        except FileNotFoundError:
            return ""

    def test_foreign_address_stops_before_the_service(self):
        conf = "PORT=5077\nHOST=127.0.0.1\n"
        for system in ("Linux", "Darwin"):
            with self.subTest(system=system):
                self.write_conf(conf)
                result = self.bash('main "$@"', "--host", FOREIGN, system=system)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("'%s' (angegeben) gibt es auf diesem Rechner nicht" % FOREIGN, result.stdout)
                self.assertEqual(self.calls(), "")
                with open(self.conf, encoding="utf-8") as fh:
                    self.assertEqual(fh.read(), conf)
                # Gegenprobe: Mit einer eigenen Adresse kommt der Lauf bis zum Dienst.
                for args in ((), ("--host", "127.0.0.1"), ("--host=localhost",)):
                    result = self.bash('main "$@"', *args, system=system)
                    self.assertEqual(result.returncode, STOPPED, result.stdout)
                os.remove(os.path.join(self.dir, "aufrufe"))

    def test_foreign_address_in_the_conf_is_named(self):
        self.write_conf("HOST=%s\n" % FOREIGN)
        for system in ("Linux", "Darwin"):
            with self.subTest(system=system):
                result = self.bash("main", system=system)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("'%s' (aus arcade.conf) gibt es" % FOREIGN, result.stdout)
                self.assertEqual(self.calls(), "")

    def test_empty_address_is_an_error(self):
        for args in (("--host", ""), ("--host=",)):
            with self.subTest(args=args):
                result = self.bash('main "$@"', *args)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("Adresse '' ist ungueltig", result.stdout)
                self.assertEqual(self.calls(), "")

    def test_which_addresses_stay_on_this_machine(self):
        check = 'for h in "$@"; do if host_ist_lokal "$h"; then echo "$h"; fi; done'
        local = ["127.0.0.1", "127.1.2.3", "localhost", "Localhost", "LOCALHOST", "::1",
                 "0:0:0:0:0:0:0:1", "0000:0000:0000:0000:0000:0000:0000:0001", "::0001"]
        others = ["0.0.0.0", "::", "192.168.0.1", "1::", "1::1", "::10", "::11", "::2",
                  "fe80::1", "2001:db8::1", "localhost.example", "arcade"]
        self.assertEqual(self.bash(check, *(local + others)).stdout.split(), local)


if __name__ == "__main__":
    unittest.main()
