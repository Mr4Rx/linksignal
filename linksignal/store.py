"""Versioned JSON Lines: completed pairs survive an interrupted capture."""

from dataclasses import asdict
from datetime import datetime
import json
import math

from .core import Probe, Sample

MAX_ROWS = 3600


def write_sample(stream, sample):
    stream.write(json.dumps({"version": 1, **asdict(sample)}, allow_nan=False) + "\n")
    stream.flush()


def read_samples(path):
    samples = []
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, start=1):
            if number > MAX_ROWS:
                raise ValueError(f"input exceeds {MAX_ROWS} rows")
            try:
                row = json.loads(line)
                if not isinstance(row, dict) or row.get("version") != 1:
                    raise ValueError("unsupported schema version")
                utc = row["utc"]
                date = datetime.fromisoformat(utc)
                if date.utcoffset() is None or date.utcoffset().total_seconds() != 0:
                    raise ValueError("timestamp must be UTC")
                entries = []
                for name in ("gateway", "remote"):
                    item = row[name]
                    status, ms = item["reachable"], item["latency_ms"]
                    if type(status) is not bool or (ms is not None and (
                            not status or type(ms) not in (int, float) or
                            not math.isfinite(ms) or not 0 <= ms < 60000)):
                        raise ValueError(f"invalid {name} measurement")
                    entries.append(Probe(status, ms))
                samples.append(Sample(date.isoformat(), *entries))
            except (KeyError, TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"invalid measurement at line {number}: {exc}") from exc
    if not samples:
        raise ValueError("no completed measurement pairs found")
    return samples
