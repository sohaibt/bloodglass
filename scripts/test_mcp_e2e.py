#!/usr/bin/env python3
"""End-to-end MCP stdio checks for the compiled bloodglass binary."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def fail(msg: str) -> None:
    print(f"FAIL: {msg}", file=sys.stderr)
    raise SystemExit(1)


class McpClient:
    def __init__(self, proc: subprocess.Popen[str]) -> None:
        self.proc = proc
        self.next_id = 1

    def send(self, payload: dict) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(payload) + "\n")
        self.proc.stdin.flush()

    def recv(self) -> dict:
        assert self.proc.stdout is not None
        line = self.proc.stdout.readline()
        if not line:
            err = ""
            if self.proc.stderr is not None:
                err = self.proc.stderr.read()
            fail(f"server closed stdout: {err}")
        return json.loads(line)

    def request(self, method: str, params: dict | None = None) -> dict:
        req_id = self.next_id
        self.next_id += 1
        msg: dict = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        self.send(msg)
        while True:
            resp = self.recv()
            if resp.get("id") == req_id:
                return resp

    def notify(self, method: str, params: dict | None = None) -> None:
        msg: dict = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self.send(msg)

    def call(self, name: str, arguments: dict) -> dict:
        return self.request("tools/call", {"name": name, "arguments": arguments})


def tool_text(resp: dict) -> str:
    result = resp.get("result") or {}
    content = result.get("content") or []
    if not content:
        return json.dumps(result)
    return content[0].get("text") or ""


def is_tool_error(resp: dict) -> bool:
    if "error" in resp:
        return True
    result = resp.get("result") or {}
    return bool(result.get("isError"))


def write_vault(root: Path) -> None:
    (root / "notes").mkdir(parents=True)
    (root / ".obsidian").mkdir()
    (root / "Alpha.md").write_text(
        "---\ntitle: Alpha\ntags:\n  - core\ncustom: keep\n---\n# Alpha\nLink to [[Beta]].\nHello vault.\n",
        encoding="utf-8",
    )
    (root / "notes" / "Beta.md").write_text(
        "---\ntitle: Beta\n---\n# Beta\nBack to [[Alpha]].\n",
        encoding="utf-8",
    )
    (root / ".obsidian" / "app.json").write_text("{}", encoding="utf-8")


def spawn(binary: str, vault: Path, cache: Path, read_only: bool) -> subprocess.Popen[str]:
    cmd = [binary, "mcp", str(vault), "--cache", str(cache)]
    if read_only:
        cmd.append("--read-only")
    return subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def handshake(client: McpClient) -> None:
    init = client.request(
        "initialize",
        {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "bloodglass-e2e", "version": "0"},
        },
    )
    if "error" in init:
        fail(f"initialize failed: {init}")
    client.notify("notifications/initialized")
    listed = client.request("tools/list")
    tools = ((listed.get("result") or {}).get("tools")) or []
    names = sorted(t.get("name") for t in tools)
    expected = [
        "append_note",
        "create_note",
        "graph_neighbors",
        "list_backlinks",
        "list_tags",
        "read_note",
        "search_notes",
    ]
    if names != expected:
        fail(f"tools/list mismatch: {names}")


def run_rw(binary: str, vault: Path, cache: Path) -> None:
    proc = spawn(binary, vault, cache, False)
    client = McpClient(proc)
    try:
        handshake(client)
        search = client.call("search_notes", {"query": "Hello"})
        if is_tool_error(search) or "Alpha.md" not in tool_text(search):
            fail(f"search_notes failed: {search}")
        read = client.call("read_note", {"path_or_title": "Alpha"})
        text = tool_text(read)
        if is_tool_error(read) or "custom" not in text or "Beta" not in text:
            fail(f"read_note failed: {read}")
        backs = client.call("list_backlinks", {"path_or_title": "Alpha"})
        if is_tool_error(backs) or "notes/Beta.md" not in tool_text(backs):
            fail(f"list_backlinks failed: {backs}")
        graph = client.call("graph_neighbors", {"path_or_title": "Alpha", "depth": 1})
        if is_tool_error(graph) or "nodes" not in tool_text(graph):
            fail(f"graph_neighbors failed: {graph}")
        tags = client.call("list_tags", {})
        if is_tool_error(tags) or "core" not in tool_text(tags):
            fail(f"list_tags failed: {tags}")
        created = client.call(
            "create_note",
            {"path": "notes/Gamma.md", "content": "---\ntitle: Gamma\n---\n# Gamma\nNew.\n"},
        )
        if is_tool_error(created) or not (vault / "notes" / "Gamma.md").exists():
            fail(f"create_note failed: {created}")
        appended = client.call("append_note", {"path_or_title": "Gamma", "content": "More.\n"})
        body = (vault / "notes" / "Gamma.md").read_text(encoding="utf-8")
        if is_tool_error(appended) or "More." not in body:
            fail(f"append_note failed: {appended}")
        trav = client.call("read_note", {"path_or_title": "../secret.md"})
        if not is_tool_error(trav):
            fail(f"traversal was not rejected: {trav}")
        obs = client.call("create_note", {"path": ".obsidian/pwn.md", "content": "x"})
        if not is_tool_error(obs):
            fail(f".obsidian write was not rejected: {obs}")
        git = client.call("create_note", {"path": ".git/config", "content": "x"})
        if not is_tool_error(git):
            fail(f".git write was not rejected: {git}")
        print("rw tools: ok")
    finally:
        proc.kill()
        proc.wait(timeout=5)


def run_ro(binary: str, vault: Path, cache: Path) -> None:
    before = (vault / "Alpha.md").read_text(encoding="utf-8")
    proc = spawn(binary, vault, cache, True)
    client = McpClient(proc)
    try:
        handshake(client)
        created = client.call("create_note", {"path": "Nope.md", "content": "x"})
        if not is_tool_error(created):
            fail(f"read-only create_note succeeded: {created}")
        if (vault / "Nope.md").exists():
            fail("read-only create_note wrote a file")
        appended = client.call("append_note", {"path_or_title": "Alpha", "content": "SHOULD_NOT_APPEAR\n"})
        if not is_tool_error(appended):
            fail(f"read-only append_note succeeded: {appended}")
        after = (vault / "Alpha.md").read_text(encoding="utf-8")
        if after != before:
            fail("read-only append_note modified disk")
        print("read-only: ok")
    finally:
        proc.kill()
        proc.wait(timeout=5)


def run_bad_args(binary: str, vault: Path, cache: Path) -> None:
    v, c = str(vault), ["--cache", str(cache)]
    cases = [([v, *c, flag], f"unknown option {flag}") for flag in ("--readonly", "--read_only", "-read-only", "--read-only=true")]
    cases += [
        (["--readonly", v, *c], "unknown option --readonly"),
        ([v, *c, "read-only"], "unexpected argument read-only"),
        ([v, "--cache"], "--cache needs a path"),
        (c, "missing vault path"),
    ]
    for args, want in cases:
        done = subprocess.run([binary, "mcp", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
        if done.returncode != 1 or want not in done.stderr:
            fail(f"mcp {args} must refuse to start: exit {done.returncode}, stderr {done.stderr!r}")
    good = subprocess.run(
        [binary, "mcp", "--read-only", f"--cache={cache}", v], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10
    )
    if good.returncode != 0:
        fail(f"valid mcp options were refused: {good.stderr!r}")
    print("bad arguments: ok")


def main() -> None:
    binary = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("BLOODGLASS_BIN", "")
    if not binary:
        fail("usage: test_mcp_e2e.py <bloodglass-binary>")
    if not Path(binary).exists():
        fail(f"binary not found: {binary}")
    with tempfile.TemporaryDirectory(prefix="bloodglass-mcp-e2e-") as tmp:
        vault = Path(tmp) / "vault"
        cache = Path(tmp) / "index.sqlite"
        vault.mkdir()
        write_vault(vault)
        run_rw(binary, vault, cache)
        run_ro(binary, vault, Path(tmp) / "index-ro.sqlite")
        run_bad_args(binary, vault, Path(tmp) / "index-args.sqlite")
    print("MCP E2E passed")


if __name__ == "__main__":
    main()
