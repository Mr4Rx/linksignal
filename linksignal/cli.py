"""Command-line interface for capture, offline demo, and report rendering."""

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys
import time

from .core import Sample, demo_samples, ping_function, verify_ipv4
from .report import render
from .store import MAX_ROWS, read_samples, write_sample


def paths_differ(a, b):
    if a.resolve() == b.resolve():
        raise ValueError("input and report must be different files")
    if a.exists() and b.exists() and a.samefile(b):
        raise ValueError("input and report must be different files")


def bounded(low, high):
    def parse(value):
        try:
            parsed = int(value)
        except ValueError:
            raise argparse.ArgumentTypeError("use a whole number") from None
        if not low <= parsed <= high:
            raise argparse.ArgumentTypeError(f"use a number from {low} to {high}")
        return parsed
    return parse


def parser():
    p = argparse.ArgumentParser(prog="linksignal", description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("record", help="record pairs of ICMP echo probes")
    capture.add_argument("--gateway", required=True, help="IPv4 address of your gateway")
    capture.add_argument("--remote", required=True, help="IPv4 address that is permitted to receive probes")
    capture.add_argument("--interval", type=bounded(5, 300), default=5, help="seconds between pair starts (minimum 5)")
    capture.add_argument("--count", type=bounded(1, MAX_ROWS), default=60, help="number of pairs to record")
    capture.add_argument("--out", type=Path, required=True, help="new JSONL file")
    demo = commands.add_parser("demo", help="generate a deterministic offline trace and report")
    demo.add_argument("--out", type=Path, required=True, help="new JSONL file")
    demo.add_argument("--html", type=Path, required=True, help="new HTML report")
    report = commands.add_parser("report", help="render an existing JSONL capture")
    report.add_argument("input", type=Path)
    report.add_argument("--html", type=Path, required=True, help="new HTML report")
    return p


def save_report(path, samples):
    with path.open("x", encoding="utf-8") as stream:
        stream.write(render(samples))
    print(f"Wrote report: {path}")


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "demo":
            paths_differ(args.out, args.html)
            if args.html.exists():
                raise FileExistsError(f"report already exists: {args.html}")
            samples = list(demo_samples())
            with args.out.open("x", encoding="utf-8") as stream:
                for sample in samples:
                    write_sample(stream, sample)
            save_report(args.html, samples)
        elif args.command == "report":
            paths_differ(args.input, args.html)
            save_report(args.html, read_samples(args.input))
        else:
            gateway, remote = verify_ipv4(args.gateway), verify_ipv4(args.remote)
            if gateway == remote:
                raise ValueError("choose two different IPv4 addresses")
            ping = ping_function()
            with args.out.open("x", encoding="utf-8") as stream:
                print(f"Recording {args.count} pairs to {args.out}. Ctrl+C stops the recording.",
                      flush=True)
                for i in range(args.count):
                    start = time.monotonic()
                    utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    write_sample(stream, Sample(utc, ping(gateway), ping(remote)))
                    if i + 1 < args.count:
                        time.sleep(max(0, args.interval - (time.monotonic() - start)))
            print(f"Saved {args.count} pairs.")
    except KeyboardInterrupt:
        print("\nStopped. Any completed pairs are saved.", file=sys.stderr)
        return 130
    except (OSError, ValueError) as exc:
        print(f"linksignal: {exc}", file=sys.stderr)
        return 1
    return 0
