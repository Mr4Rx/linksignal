# LinkSignal

**Tell a local disconnect from a remote reachability problem.**

LinkSignal records paired, low-frequency ICMP checks to your gateway and one explicitly chosen internet endpoint. The result is a local HTML report with a latency timeline, unanswered probes, p50/p95 timings and a sample-by-sample log. It does not log the endpoint addresses or upload results.

## Try the demo offline

Requires Python 3.10 or newer. From the repository root:

```sh
python -m linksignal demo --out demo.jsonl --html demo.html
```

Open `demo.html` in your browser. The synthetic trace shows a shared outage, a remote-only gap, a gateway-only miss and a latency spike. No network calls are made in demo mode. The report itself has no external assets.

## Record a real session

The operating system must provide `ping`. Replace both IPs below with your actual gateway and a known internet endpoint you are permitted to probe. The remote address shown is documentation-only and must be replaced.

```sh
python -m linksignal record --gateway 192.168.1.1 --remote 192.0.2.1 --count 60 --interval 5 --out my-session.jsonl
python -m linksignal report my-session.jsonl --html report.html
```

On Windows, use `ipconfig` to find the IPv4 default gateway for your active adapter. On Linux, look for the default route in `ip route`; on macOS, use `route -n get default`. No scanning or discovery is performed by LinkSignal.

The capture checks each of the two configured addresses once per pair. The minimum interval is five seconds and each subprocess has a three-second cap. Ctrl+C stops the process without dropping previously saved complete pairs, and existing output files are not overwritten. Probe times are recorded in UTC; sample timestamps correspond to the start of the pair.

| Observation | What it suggests |
| --- | --- |
| Both endpoints fail | The local link or gateway may be down; check cable, adapter or Wi-Fi first. |
| Only remote fails | The gateway responded; the upstream path or selected endpoint is the next thing to check. |
| Only gateway fails | The gateway could be forwarding normally while ignoring ICMP echo. |
| Both respond | Neither check caught a problem at that point. |

These signals are not proof of the cause. ICMP may be blocked or deprioritized; the two checks are sequential and only sample the link. “Unanswered” is not Valorant or other game-packet loss. Latency percentiles are nearest-rank values over timed replies; on Windows a reply reported as below 1 ms is represented as 0.5 ms.

## Tests

```sh
python -m unittest discover -s tests -v
```

Tests use synthetic replies and never probe a live host. The GitHub Actions workflow runs the suite on Windows and Linux. Implementation is organized into capture and analysis (`core.py`), a versioned JSON Lines format (`store.py`), CLI (`cli.py`), and offline report rendering (`report.py`).
