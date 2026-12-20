import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from linksignal.core import (Probe, classify, demo_samples, parse_ping, percentile,
                             ping_command, ping_function, summarize, verify_ipv4)
from linksignal.store import read_samples


class ProbeTests(unittest.TestCase):
    def test_ping_platform_arguments(self):
        self.assertEqual(ping_command("ping", "127.0.0.1", True),
                         ["ping", "-n", "1", "-w", "1200", "127.0.0.1"])
        self.assertEqual(ping_command("ping", "127.0.0.1"), ["ping", "-n", "-c", "1", "127.0.0.1"])

    def test_numeric_unicast_only(self):
        self.assertEqual(verify_ipv4("192.168.1.1"), "192.168.1.1")
        for bad in ("example.com", "-i", "https://example.com", "224.0.0.2", "0.0.0.0",
                    "255.255.255.255", "fe80::1", "1.2.3.4/24"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                verify_ipv4(bad)

    def test_unix_reply(self):
        self.assertEqual(parse_ping(0, "64 bytes: icmp_seq=1 ttl=64 time=0.4 ms"), Probe(True, .4))

    def test_windows_sub_millisecond_and_decimal_comma(self):
        self.assertEqual(parse_ping(0, "Reply: bytes=32 time<1ms TTL=128", True), Probe(True, .5))
        self.assertEqual(parse_ping(0, "Antwort: Zeit=0,5 ms TTL=128", True), Probe(True, .5))

    def test_unreachable_and_untimed(self):
        self.assertEqual(parse_ping(0, "Reply from gateway: Destination host unreachable.", True), Probe(False))
        self.assertEqual(parse_ping(1, ""), Probe(False))
        self.assertEqual(parse_ping(0, "Reply TTL=12", True), Probe(True))

    def test_timeout_and_missing_process(self):
        with patch("linksignal.core.shutil.which", return_value=None), self.assertRaises(ValueError):
            ping_function()
        with patch("linksignal.core.shutil.which", return_value="ping"):
            ping = ping_function()
        with patch("linksignal.core.subprocess.run", side_effect=subprocess.TimeoutExpired("ping", 3)):
            self.assertEqual(ping("127.0.0.1"), Probe(False))


class SummaryTests(unittest.TestCase):
    def test_nearest_rank(self):
        self.assertEqual(percentile([9, 1, 3, 4], .5), 3)
        self.assertEqual(percentile([3, 2], .95), 3)
        self.assertIsNone(percentile([], .95))

    def test_demo(self):
        samples = list(demo_samples())
        self.assertEqual(samples, list(demo_samples()))
        self.assertEqual(len(samples), 36)
        self.assertEqual(classify(samples[6]), "Both failed")
        self.assertEqual(classify(samples[16]), "Remote only failed")
        self.assertEqual(classify(samples[29]), "Gateway only failed")
        self.assertEqual(summarize(samples, "remote")["successes"], 31)
        self.assertEqual(summarize(samples, "gateway")["successes"], 33)


class EndToEndTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "linksignal", *map(str, args)],
                              capture_output=True, text=True, check=False)

    def test_demo_and_report_round_trip(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            data = root / "demo.jsonl"
            html = root / "demo.html"
            html2 = root / "rerender.html"
            result = self.run_cli("demo", "--out", data, "--html", html)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(demo_samples()), read_samples(data))
            result = self.run_cli("report", data, "--html", html2)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(html.read_bytes(), html2.read_bytes())
            self.assertIn("36 paired checks", html.read_text(encoding="utf-8"))
            self.assertIn("No endpoint addresses recorded", html.read_text(encoding="utf-8"))
            self.assertNotIn("http", html.read_text(encoding="utf-8"))
            self.assertNotEqual(self.run_cli("report", data, "--html", data).returncode, 0)

    def test_validate_corrupt_input(self):
        with tempfile.TemporaryDirectory() as root:
            data = Path(root) / "bad.jsonl"
            data.write_text(json.dumps({"version": 1, "utc": "2026-01-01"}), encoding="utf-8")
            result = self.run_cli("report", data, "--html", data.with_suffix(".html"))
            self.assertEqual(result.returncode, 1)
            self.assertIn("line 1", result.stderr)

    def test_reject_fast_capture_or_invalid_network(self):
        with tempfile.TemporaryDirectory() as root:
            out = Path(root) / "test.jsonl"
            args = ["record", "--out", out, "--gateway", "192.168.1.1"]
            self.assertNotEqual(self.run_cli(*args, "--remote", "1.1.1.1", "--interval", 1).returncode, 0)
            self.assertNotEqual(self.run_cli(*args, "--remote", "example.com").returncode, 0)
            self.assertFalse(out.exists())
