#!/usr/bin/env python3
"""Time the live MCP server over stdio against ripgrep, and check that outside edits show up.

Usage: python3 scripts/bench_mcp_stdio.py build/bloodglass /path/to/vault
Changes no notes: it adds one temporary note to the vault and removes it again.
"""

import json
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

binary, vault = sys.argv[1], Path(sys.argv[2])
query = sys.argv[3] if len(sys.argv) > 3 else "Synthetic"
server = subprocess.Popen(
    [binary, "mcp", str(vault), "--read-only"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
)
last_id = 0


def send(message):
    server.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
    server.stdin.flush()


def request(method, params):
    global last_id
    last_id += 1
    send({"id": last_id, "method": method, "params": params})
    return json.loads(server.stdout.readline())["result"]


def search(text):
    result = request("tools/call", {"name": "search_notes", "arguments": {"query": text, "limit": 10}})
    assert not result.get("isError"), result
    return result["structuredContent"]["hits"]


def timed(run, times):
    samples = []
    for _ in range(times):
        start = time.perf_counter()
        run()
        samples.append((time.perf_counter() - start) * 1000)
    return sorted(samples)


request(
    "initialize",
    {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "bench", "version": "0"}},
)
send({"method": "notifications/initialized"})
assert search(query), f"no note contains {query!r}"
ours = timed(lambda: search(query), 200)
print(f"MCP search_notes  p50 {statistics.median(ours):.2f} ms  p95 {ours[189]:.2f} ms")

if shutil.which("rg"):
    rg = timed(lambda: subprocess.run(["rg", "-n", query, str(vault)], capture_output=True), 20)
    print(f"rg -n             p50 {statistics.median(rg):.2f} ms  ({statistics.median(rg) / statistics.median(ours):.0f}x)")

note = vault / "bloodglass-bench-outside-edit.md"
seen = []
try:
    for i in range(20):
        time.sleep(0.05)
        token = f"outsideedit{i}token"
        note.write_text(token)
        start = time.perf_counter()
        while not search(token):
            assert time.perf_counter() - start < 5, "an outside edit never showed up"
        seen.append((time.perf_counter() - start) * 1000)
finally:
    note.unlink(missing_ok=True)
print(f"outside edit seen p50 {statistics.median(seen):.1f} ms  max {max(seen):.1f} ms")
server.stdin.close()
server.wait(5)
