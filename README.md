# Bloodglass

Bloodglass gives AI agents fast access to your Obsidian vault. It is an MCP server, a command-line tool, and a native read-only viewer in one 8.9 MB binary, written in Blood. Point it at an Obsidian folder and keep the same `.md` files, YAML frontmatter, `[[wikilinks]]`, and `#tags`.

![The Bloodglass viewer: file list, Markdown source, rendered preview, and backlinks](assets/viewer.png)

## Obsidian compatibility

- Reads plain Markdown notes in nested folders. Agents can create notes and append to them.
- An append changes nothing else in the note: frontmatter, line endings, and every other byte stay as they are.
- Resolves `[[wikilinks]]` by path, then file name, then alias, then title. The file name wins, as in Obsidian.
- Reads `#tags` in any language. Like Obsidian, `#2026` is not a tag and Git-ignored notes are included.
- Never writes, deletes, or rewrites `.obsidian/` or `.git/`.
- Stores the SQLite index cache outside the vault. The cache holds a copy of your note text, in `~/.cache/bloodglass/`.

## v1 non-goals

- No Obsidian JavaScript plugin API and no community plugin marketplace.
- No real-time sync, accounts, or hosted service.
- No editor. The desktop app shows notes and creates the daily note. Edit in Obsidian or any text editor, and the app follows along.
- No mobile apps.

## Blood pre-alpha warning & v1 status

This project is built with Blood `0.0.25`, which is pre-alpha. Keep your vault in Git or another backup before you let an agent write to it.

- **Ready today:** Vault indexer, `[[wikilink]]` / backlink / graph engine, CLI, and 7-tool MCP stdio server (including `--read-only` mode and path-traversal protection).
- **Limits of the viewer (Blood `0.0.25`):** Read only, because Blood does not yet hand typed text back to the app. The preview draws headings, lists, tasks, quotes, tables, and code blocks, but bold, italic, and inline code look like plain text. Mermaid blocks show as code. A paragraph with several links opens the first one, and the side panel lists them all.
- **Platforms:** CI builds and tests it on macOS (Apple silicon) and Linux (x86-64). Nobody has used the desktop window on Linux yet.

## Measured benchmarks

Measured on **Apple M4 (16 GB RAM, macOS, Blood `0.0.25`)** across **10,000 Markdown notes and 50,000 `[[wikilinks]]`** (5 links per note, seed `1`). These are measured values, not targets.

| Metric | Value | Notes |
|---|---|---|
| Release binary size | **8.9 MB** (`8,906,151 B`) | Obsidian `1.15.1` takes `526 MB` on this Mac |
| Cold index | **692 ms** | 3-run `./bench` median (`681-700 ms`), `107 MB` peak RAM |
| Warm vault load (SQLite cache) | **290 ms** | `bloodglass index` on an unchanged vault, `117 MB` peak RAM |
| Single-note edit re-index | **10.35 ms** | 3-run `./bench` median (`10.23-11.40 ms`) |
| In-app fuzzy quick-switch (`p50` / `p95`) | **0.84 ms / 0.89 ms** | 3-run `./bench` medians over 10,000 notes |
| Live MCP stdio search (`p50` / `p95`) | **1.33 ms / 1.55 ms** | 200 JSON-RPC queries over stdio, `157 MB` RAM |
| Outside edit visible to MCP search | **32 ms** (max `39 ms`) | Time from another program's write to the first search that finds it |
| Graph force-layout step (256 nodes) | **0.25 ms** | 3-run `./bench` median (`0.23-0.29 ms`) |

**More than 40x faster per search than `rg -n`.** ripgrep took `63 ms` in its fastest session on this Mac and `115 ms` in the latest one. The comparison is a running server with the vault in memory against a tool that reads every file each time, which is the choice an agent has.

The speed does not cost freshness. The server listens for file changes, and compares the vault with its index only after one arrives, before every write, and when the last comparison is more than a minute old. An edit saved less than about 5 ms before a search can be missed by that one search. See [ARCHITECTURE.md](ARCHITECTURE.md#how-the-mcp-server-stays-fresh).

Reproduce:

```bash
./bench
```

That builds `build/bloodglass`, generates a 10,000-note vault with 5 links per note, and prints the Markdown table plus JSON.

Time the live MCP server against ripgrep, on any vault (the last argument is a word that is in it):

```bash
python3 scripts/bench_mcp_stdio.py build/bloodglass /path/to/vault "query"
```

Compare on your machine:

```bash
# Persistent MCP server (warm in-memory search: ~1.3 ms per query)
./build/bloodglass mcp /path/to/vault --read-only

# One-shot CLI search (reloads the SQLite cache on each invocation: ~290 ms on 10k notes)
./build/bloodglass search /path/to/vault "query"

# ripgrep over the same 10,000-note vault (63 to 115 ms median on Apple M4)
rg -n "query" /path/to/vault

# Obsidian: compare app bundle size (`du -sh /Applications/Obsidian.app`) and live memory in Activity Monitor
```

## Install

Install Blood `0.0.25` first (macOS 15+ on Apple silicon, or Linux with Clang 16+), then build from a clone:

```bash
curl -fsSLO https://github.com/anomalyco/blood/raw/HEAD/tools/install/install.sh
sh install.sh --version 0.0.25

git clone https://github.com/sohaibt/bloodglass && cd bloodglass
export PATH="$HOME/.blood/bin:$PATH"
blood pkg fetch
blood build bloodglass.main --release -o build/bloodglass
./build/bloodglass /path/to/vault
```

## CLI and GUI

```bash
# Native GPU window on a vault
bloodglass /path/to/vault

# No path: reuse the last vault, or pick a folder
bloodglass

# Headless PNG of the UI
bloodglass --headless-render /tmp/bloodglass-split.png /path/to/vault --view split
bloodglass --headless-render /tmp/bloodglass-graph.png /path/to/vault --view graph

# Index, search, MCP, bench
bloodglass index /path/to/vault --stats
bloodglass search /path/to/vault "query" --fuzzy
bloodglass mcp /path/to/vault
bloodglass bench --notes 10000 --links-per-note 5
```

Desktop shortcuts: `Cmd+O` quick switcher, `Cmd+P` command palette, `Cmd+Shift+F` search, `Cmd+D` daily note, `Cmd+G` graph.

Recent vaults and theme live in `~/.config/bloodglass/config.toml`, never inside the vault.

## MCP for Claude Code and Cursor

Read-write:

```json
{
  "mcpServers": {
    "bloodglass": {
      "command": "/absolute/path/to/build/bloodglass",
      "args": ["mcp", "/absolute/path/to/vault"]
    }
  }
}
```

Read-only:

```json
{
  "mcpServers": {
    "bloodglass": {
      "command": "/absolute/path/to/build/bloodglass",
      "args": ["mcp", "/absolute/path/to/vault", "--read-only"]
    }
  }
}
```

`--read-only` blocks `create_note` and `append_note`.

When a name fits more than one note, the tools list the matching paths and do not pick one. `append_note` with a `section` that is not in the note writes nothing and says so. It also writes nothing if the note changes on disk between the read and the write. Edits that Obsidian has not saved yet are not visible to it.

## License

MIT
