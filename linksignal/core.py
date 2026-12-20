"""Paired measurements and conservative inference about failures."""

import ipaddress
import math
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


@dataclass(frozen=True)
class Probe:
    reachable: bool
    latency_ms: float | None = None


@dataclass(frozen=True)
class Sample:
    utc: str
    gateway: Probe
    remote: Probe


def verify_ipv4(value):
    address = ipaddress.IPv4Address(value)
    if address.is_unspecified or address.is_multicast or address.is_reserved:
        raise ValueError("use a unicast IPv4 address")
    return str(address)


def ping_command(exe, address, windows=False):
    if windows:
        return [exe, "-n", "1", "-w", "1200", address]
    return [exe, "-n", "-c", "1", address]


def parse_ping(returncode, output, windows=False):
    # Windows may exit 0 for an ICMP unreachable message from a router.
    if returncode != 0 or (windows and not re.search(r"\bttl\s*=", output, re.I)):
        return Probe(False)
    # Match the reply's time field, not the Unix min/avg/max summary.
    for line in output.splitlines():
        if not re.search(r"\bttl\s*=", line, re.I):
            continue
        match = re.search(r"([=<])\s*(\d+(?:[.,]\d+)?)\s*ms\b", line, re.I)
        if match:
            return Probe(True, float(match[2].replace(",", ".")) / (2 if match[1] == "<" else 1))
    return Probe(True)


def ping_function():
    exe = shutil.which("ping")
    if exe is None:
        raise ValueError("the OS ping command is not installed or not in PATH")
    windows = sys.platform == "win32"

    def ping(address):
        try:
            result = subprocess.run(ping_command(exe, address, windows),
                                    capture_output=True, text=True, errors="replace", timeout=3,
                                    check=False)
        except subprocess.TimeoutExpired:
            return Probe(False)
        return parse_ping(result.returncode, result.stdout, windows)

    return ping


def classify(sample):
    if sample.gateway.reachable and sample.remote.reachable:
        return "Both responding"
    if sample.gateway.reachable:
        return "Remote only failed"
    if sample.remote.reachable:
        return "Gateway only failed"
    return "Both failed"


def percentile(values, fraction):
    """Nearest-rank percentile, or None when no timing was recorded."""
    ordered = sorted(values)
    if not ordered:
        return None
    return ordered[max(0, math.ceil(len(ordered) * fraction) - 1)]


def summarize(samples, name):
    probes = [getattr(s, name) for s in samples]
    successes = sum(p.reachable for p in probes)
    values = [p.latency_ms for p in probes if p.latency_ms is not None]
    return {"successes": successes, "total": len(probes),
            "unanswered_pct": 100 * (len(probes) - successes) / len(probes) if probes else None,
            "p50": percentile(values, .50), "p95": percentile(values, .95)}


def demo_samples():
    """Synthetic trace with two shared drops, an upstream-only gap and a spike."""
    start = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    for i in range(36):
        gateway = Probe(i not in {6, 7, 29}, None if i in {6, 7, 29}
                        else round(.5 + (i * 7 % 9) / 10, 1))
        remote = Probe(i not in {6, 7, 16, 17, 18}, None if i in {6, 7, 16, 17, 18}
                       else 181.2 if i == 25 else round(17 + (i * 3 % 17) / 2, 1))
        yield Sample((start + timedelta(seconds=5 * i)).isoformat(), gateway, remote)
