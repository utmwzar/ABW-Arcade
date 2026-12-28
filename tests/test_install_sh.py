"""install.sh: die Adresse aus --host und arcade.conf und die Meldungen am Ende.

Ausgeführt wird das echte Skript. Alles, was am Rechner etwas ändern würde,
ersetzen Attrappen: Sie schreiben nur mit, was aufgerufen wurde. In
InstallShTest beendet das Anhalten des Dienstes den Lauf, in MessageTest geht
er bis zum Schluss. Unter macOS läuft das mit dem bash 3.2 des Systems.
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


# Für den Lauf bis zum Schluss. Firewall, Netz und Dienst stellen die
# Variablen TEST_* ein.
FULL_RUN = r"""
MAC_FIREWALL="$TEST_DIR/firewall"
venv_einrichten() { VENV_PY="$TEST_PYTHON"; }
for befehl in find plutil host_vorab_pruefen port_frei_vor_start seite_abwarten js_pruefen; do
  eval "$befehl() { :; }"
done
systemctl() { :; }
systemd_laeuft() { [ "${TEST_SYSTEMD:-1}" = 1 ]; }
launchctl() {
  case "$1" in
    print) [ "${TEST_DIENST:-0}" = 1 ] && [ ! -e "$TEST_DIR/angehalten" ] ;;
    bootout) : > "$TEST_DIR/angehalten" ;;
  esac
}
route() { printf '   route to: default\n  interface: %s\n' "$TEST_ROUTE"; }
ifconfig() { echo "lo0 gif0 utun4 en3 en0 bridge0"; }
ipconfig() {   # getifaddr KARTE; TEST_ADRESSEN: "en0=192.0.2.7 ..."
  local eintrag
  for eintrag in $TEST_ADRESSEN; do
    [ "${eintrag%%=*}" != "$2" ] || { echo "${eintrag#*=}"; return 0; }
  done
  return 1
}
hostname() { echo "$TEST_ADRESSEN"; }
ufw() { [ "$*" = "status verbose" ] && printf '%s\n' "$TEST_UFW"; }
"""

# Wie socketfilterfw: --getappblocked nennt auch Unbekanntes erlaubt.
FIREWALL = r"""#!/bin/bash
echo "$1" >> "$TEST_DIR/firewall-aufrufe"
case "$1" in
  --getglobalstate) echo "Firewall (State = $TEST_STATE)" ;;
  --add) [ "${TEST_FEHLER:-0}" = 1 ] || echo "$2" >> "$TEST_DIR/eintraege" ;;
  --getappblocked) echo "Incoming connection to $2 is permitted." ;;
  --listapps)
    printf 'Total number of apps = 2 \n1 : /usr/bin/anderes \n             (Allow incoming connections) \n'
    [ ! -e "$TEST_DIR/eintraege" ] || while read -r pfad; do
      printf '2 : %s \n             (Allow incoming connections) \n' "$pfad"
    done < "$TEST_DIR/eintraege" ;;
esac
"""


class BashTestCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="abw-install-test-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        os.mkdir(os.path.join(self.dir, "app"))
        self.conf = os.path.join(self.dir, "app", "arcade.conf")

    def bash(self, script, *args, system="Linux", **extra):
        env = {k: v for k, v in os.environ.items() if k not in ("PORT", "THREADS", "ARCADE_PYTHON")}
        env.update(TEST_ROOT=ROOT, TEST_DIR=self.dir, TEST_SYSTEM=system, TEST_PYTHON=sys.executable)
        env.update(extra)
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


@unittest.skipUnless(os.name == "posix" and os.path.exists(BASH), "braucht bash")
class InstallShTest(BashTestCase):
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


@unittest.skipUnless(os.name == "posix" and os.path.exists(BASH), "braucht bash")
class MessageTest(BashTestCase):
    """Kein Lauf nennt eine Adresse oder eine Freigabe, die nicht stimmt."""

    HERE = ">> Fertig! ABW Arcade auf diesem Rechner:  http://127.0.0.1:%d"
    LAN = ">> Im lokalen Netz:  http://192.0.2.7:%d"

    def setUp(self):
        super().setUp()
        self.base = self.dir

    def write_firewall(self, text):
        path = os.path.join(self.dir, "firewall")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(path, 0o755)

    def install(self, *args, system="Darwin", **extra):
        """Ein ganzer Lauf in einem frischen Ordner. Gibt die Zeilen der Ausgabe zurück."""
        self.dir = tempfile.mkdtemp(dir=self.base)
        os.mkdir(os.path.join(self.dir, "app"))
        self.write_firewall(FIREWALL)
        settings = dict(TEST_STATE="0", TEST_ROUTE="en0", TEST_ADRESSEN="en0=192.0.2.7", TEST_UFW="")
        if system == "Linux":
            settings["TEST_ADRESSEN"] = "192.0.2.7 198.51.100.3"
        settings.update(extra)
        result = self.bash(FULL_RUN + 'main "$@"', *args, system=system, **settings)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("http://<", result.stdout)
        return result.stdout.splitlines()

    def firewall_calls(self):
        try:
            with open(os.path.join(self.dir, "firewall-aufrufe"), encoding="utf-8") as fh:
                return fh.read().split()
        except FileNotFoundError:
            return []

    def assertAddresses(self, lines, port, lan):
        self.assertIn(self.HERE % port, lines)
        after = lines[lines.index(self.HERE % port) + 1]
        if lan:
            self.assertEqual(after, self.LAN % port)
        else:
            self.assertNotIn("Im lokalen Netz", "\n".join(lines))

    # -- macOS -------------------------------------------------------------
    def test_macos_firewall_off(self):
        lines = self.install(TEST_STATE="0")
        self.assertAddresses(lines, 5050, lan=True)
        self.assertNotIn("Firewall", "\n".join(lines))
        self.assertNotIn("--add", self.firewall_calls())

    def test_macos_firewall_on(self):
        lines = self.install(TEST_STATE="1")
        self.assertAddresses(lines, 5050, lan=True)
        self.assertRegex("\n".join(lines), r">> Firewall: eingehende Verbindungen fuer \S+ erlaubt\.")

    def test_macos_entry_fails(self):
        lines = self.install(TEST_STATE="1", TEST_FEHLER="1")
        self.assertIn("--add", self.firewall_calls())
        self.assertNotIn("erlaubt", "\n".join(lines))
        self.assertRegex("\n".join(lines), r"!! Firewall: \S+ liess sich nicht freigeben\.")

    def test_macos_blocks_everything(self):
        lines = self.install(TEST_STATE="2")
        self.assertAddresses(lines, 5050, lan=False)
        text = "\n".join(lines)
        self.assertIn("!! Firewall: macOS blockiert alle eingehenden Verbindungen.", text)
        self.assertIn("Systemeinstellungen > Netzwerk > Firewall > Optionen", text)
        self.assertNotIn("erlaubt", text)
        self.assertNotIn("--add", self.firewall_calls())
        # Mit einer bestimmten Adresse geht auch von diesem Rechner nichts.
        lines = self.install("--host", "192.0.2.7", TEST_STATE="2")
        self.assertIn("Ueber 192.0.2.7 erreicht sie auch dieser Rechner nicht", "\n".join(lines))

    def test_macos_address_comes_from_a_network_card(self):
        for route, addresses, lan in (
                ("utun4", "utun4=198.51.100.9 en0=192.0.2.7", True),   # VPN mit eigener Adresse
                ("utun4", "en0=192.0.2.7", True),
                ("en0", "en3=198.51.100.9 en0=192.0.2.7", True),       # die Standardroute geht vor
                ("en0", "en0=169.254.10.1", False),
                ("utun4", "", False), ("", "", False)):
            with self.subTest(route=route, addresses=addresses):
                lines = self.install(TEST_ROUTE=route, TEST_ADRESSEN=addresses)
                self.assertAddresses(lines, 5050, lan)

    def test_macos_chosen_address_stays(self):
        lines = self.install("--host", "127.0.0.1", TEST_STATE="1")
        self.assertIn(">> Fertig! ABW Arcade:  http://127.0.0.1:5050", lines)
        self.assertIn(">> Erreichbar nur von diesem Rechner (HOST=127.0.0.1 in arcade.conf).", lines)
        self.assertNotIn("Netz:", "\n".join(lines))
        self.assertNotIn("--add", self.firewall_calls())
        lines = self.install("--host", "192.0.2.7")
        self.assertIn(">> Fertig! ABW Arcade:  http://192.0.2.7:5050", lines)

    def test_macos_stops_only_an_existing_service(self):
        self.assertNotIn(">> Dienst anhalten ...", self.install())
        self.assertIn(">> Dienst anhalten ...", self.install(TEST_DIENST="1"))
        self.assertTrue(os.path.exists(os.path.join(self.dir, "angehalten")))

    def test_macos_app_in_the_firewall_list(self):
        """Die Liste kann statt des Programms die .app nennen; gesperrt bleibt gesperrt."""
        program = "/x/Python.app/Contents/MacOS/Python"
        script = 'MAC_FIREWALL="$TEST_DIR/firewall"; if macos_ist_freigegeben "$1"; then echo ja; else echo nein; fi'
        for entry, state, expected in (
                (program, "Allow", "ja"), ("/x/Python.app", "Allow", "ja"),
                ("/x/Python.app", "Block", "nein"), ("/y/Python.app", "Allow", "nein")):
            with self.subTest(entry=entry, state=state):
                self.write_firewall("#!/bin/bash\necho '3 : %s '\necho '     (%s incoming connections) '\n"
                                    % (entry, state))
                self.assertEqual(self.bash(script, program).stdout.strip(), expected)

    def test_macos_finds_the_newest_python(self):
        script = r"""
        source "$TEST_ROOT/install.sh"; ARG_PYTHON=""; MAC_PYTHON_ORG="$TEST_DIR/Versions"
        python_finden_macos; echo "${PY#"$MAC_PYTHON_ORG/"}"
        """
        # Statt eines echten Python: Endet die Prüfung mit 0, ist es neu genug.
        for version, status in (("3.9", 1), ("3.14", 0), ("3.27", 0), ("3.28", 1), ("3.27t", 0), ("Current", 0)):
            folder = os.path.join(self.dir, "Versions", version, "bin")
            os.makedirs(folder)
            path = os.path.join(folder, "python3")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("#!/bin/bash\nexit %d\n" % status)
            os.chmod(path, 0o755)
        result = self.bash(script)
        self.assertEqual(result.stdout.strip(), "3.27/bin/python3", result.stdout)

    # -- Linux -------------------------------------------------------------
    @staticmethod
    def ufw(*rules, default="deny"):
        """Ausgabe von „ufw status verbose“."""
        rows = [("To", "Action", "From"), ("--", "------", "----")] + list(rules)
        return ("Status: active\nLogging: on (low)\n"
                "Default: %s (incoming), allow (outgoing), disabled (routed)\nNew profiles: skip\n\n"
                % default) + "\n".join("%-26s %-12s%-26s" % row for row in rows)

    def test_linux_ufw_blocks_the_port(self):
        for name, status in {
            "keine Regel": self.ufw(),
            "anderer Port": self.ufw(("22/tcp", "ALLOW IN", "Anywhere"), ("5001:5010/tcp", "ALLOW IN", "Anywhere")),
            "nur UDP": self.ufw(("5000/udp", "ALLOW IN", "Anywhere")),
            "nur IPv6": self.ufw(("5000/tcp (v6)", "ALLOW IN", "Anywhere (v6)")),
            "nur ausgehend": self.ufw(("5000/tcp", "ALLOW OUT", "Anywhere")),
            "gesperrt": self.ufw(("5000/tcp", "DENY IN", "Anywhere")),
            "nur lo": self.ufw(("Anywhere on lo", "ALLOW IN", "Anywhere")),
        }.items():
            with self.subTest(name):
                lines = self.install(system="Linux", TEST_UFW=status)
                self.assertAddresses(lines, 5000, lan=False)
                self.assertEqual(lines[-1], "!! deshalb nicht. Freigeben:  sudo ufw allow 5000/tcp")

    def test_linux_ufw_lets_the_port_through(self):
        for name, status in {
            "aus": "Status: inactive",
            "nicht installiert": "",
            "Port": self.ufw(("22/tcp", "ALLOW IN", "Anywhere"), ("5000/tcp", "ALLOW IN", "Anywhere")),
            "ohne Protokoll": self.ufw(("5000", "LIMIT IN", "192.0.2.0/24")),
            "Liste": self.ufw(("80,443,5000/tcp (Web Full)", "ALLOW IN", "Anywhere")),
            "Bereich": self.ufw(("4990:5010/tcp on eth0", "ALLOW IN", "Anywhere")),
            "Adresse": self.ufw(("192.0.2.7 5000/tcp", "ALLOW IN", "Anywhere")),
            "alles": self.ufw(("Anywhere", "ALLOW IN", "192.0.2.0/24")),
            "Standard": self.ufw(default="allow"),
        }.items():
            with self.subTest(name):
                lines = self.install(system="Linux", TEST_UFW=status)
                self.assertAddresses(lines, 5000, lan=True)
                self.assertNotIn("ufw", "\n".join(lines))

    def test_linux_ufw_does_not_matter_for_this_machine_only(self):
        lines = self.install("--host", "127.0.0.1", system="Linux", TEST_UFW=self.ufw())
        self.assertIn(">> Fertig! ABW Arcade:  http://127.0.0.1:5000", lines)
        self.assertNotIn("ufw", "\n".join(lines))

    def test_linux_without_systemd_is_not_finished(self):
        """Dort startet niemand den Dienst; die Adressen gelten erst nach dem Start von Hand."""
        here, lan = ">> ABW Arcade auf diesem Rechner:  http://127.0.0.1:5000", self.LAN % 5000
        for args, addresses in (((), [here, lan]),
                                (("--host", "127.0.0.1"), [">> ABW Arcade:  http://127.0.0.1:5000"])):
            with self.subTest(args=args):
                lines = self.install(*args, system="Linux", TEST_SYSTEMD="0")
                self.assertNotIn("Fertig!", "\n".join(lines))
                start = lines.index(">> Installiert, aber noch nicht gestartet. "
                                    "Nach dem Start von Hand (Befehl oben) erreichbar:")
                self.assertEqual(lines[start + 1:start + 1 + len(addresses)], addresses)
                self.assertIn(">> Manueller Start:", lines[:start])

    def test_linux_without_an_address(self):
        for addresses in ("", "2001:db8::7"):
            with self.subTest(addresses=addresses):
                lines = self.install(system="Linux", TEST_ADRESSEN=addresses)
                self.assertAddresses(lines, 5000, lan=False)


if __name__ == "__main__":
    unittest.main()
