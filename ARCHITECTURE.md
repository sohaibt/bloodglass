# Bloodglass Architecture Blueprint (Blood 0.0.25)

Bloodglass is a native, GPU-rendered, Obsidian-compatible Markdown knowledge base and MCP server written in Blood (`0.0.25`).

## Hard Rules (Enforced at Code Review)

1. **Blood 0.0.25 Idioms & Skill:** Follow `~/.blood/toolchains/v0.0.25/share/skill/SKILL.md` and check exact package signatures in `pkg.sig` / `std.sig` before writing code.
2. **Untrusted Keys Security:** Every map keyed by vault strings (paths, filenames, titles, aliases, tags, frontmatter keys, link targets) MUST use `std.SecureMap`, never `std.Map` or `std.OrderedMap`.
3. **Vault Containment & Atomic Saves:**
   - Every write (`create_note`, `append_note`) MUST canonicalize and verify containment inside the canonical vault root, rejecting `..` traversal, symlink escapes outside the vault, and any target inside `.git/` or `.obsidian/`.
   - Every write MUST use atomic temp-file (`<target>.bloodglass.tmp`) + rename, preserving unknown YAML frontmatter fields and original line endings.
   - Never modify or delete `.obsidian/`.
   - Store Bloodglass's SQLite index cache outside the vault at `~/.cache/bloodglass/<vault-hash>/index.sqlite` (configurable via env/flag for tests).
4. **Zero Network Capability:** No workspace package may request `.Net` in `caps` or open outbound sockets.
5. **No Em Dashes:** Never use em dashes in README, docs, comments, or UI copy. Use colons, commas, parentheses, or hyphens (`-`).
6. **Honest Benchmarks:** Publish only real measured numbers from `./bench` and `scripts/bench_mcp_stdio.py`.

## Workspace Layout

```text
bloodglass/
  workspace.blood               # toolchain: "0.0.25", members: ["pkg/core", "pkg/mcp", "pkg/bench", "app"]
  pkg/
    core/                       # package "bloodglass.core" (pure engine, zero UI/FFI)
      package.blood
      parser.blood              # Markdown, YAML frontmatter (pkg/yaml), [[wikilinks]], #tags, headings, code-fence skip
      security.blood            # Vault path containment, symlink escape rejection, atomic file writes
      index.blood               # Vault scanner (pkg/walk), incremental SQLite cache (pkg/bsqlite)
      graph.blood               # Wikilink resolution (path, relative, closest file name, alias, title, ghost links), pkg/graph + force layout (pkg/math)
      search.blood              # Fuzzy quick switcher (pkg/fuzzy) + full-text snippet search
      *_tests.blood             # Deterministic MemFs + pkg/verify property tests (AC-02, AC-03, AC-04, AC-10, AC-11)
    mcp/                        # package "bloodglass.mcp"
      package.blood
      server.blood              # MCP stdio JSON-RPC server (pkg/mcp, pkg/mcp.stdio), 7 tools, --read-only guard, file watcher (pkg/watch)
      *_tests.blood             # E2E JSON-RPC protocol tests + read-only & path-traversal tests (AC-09, AC-10)
    bench/                      # package "bloodglass.bench"
      package.blood
      generator.blood           # Deterministic seeded synthetic vault generator (frontmatter, wikilinks, code, Mermaid)
      runner.blood              # Measures binary size, cold index, incremental re-index, fuzzy p50/p95, graph step, MCP p95, RSS
      *_tests.blood
  app/                          # package "bloodglass" (single native binary)
    package.blood               # deps: bloodglass.core, bloodglass.mcp, bloodglass.bench, ui, ui.app, ui.desktop, watch, md, image, config, toml
    main.blood                  # CLI router: GUI launch, --headless-render, mcp, index, search, bench
    state.blood                 # App state, 3-pane collapsible layout, recent vaults, daily note, dark/light theme
    views.blood                 # File tree (v.list), read-only source and rendered preview, right panel (backlinks/outline), overlays (Cmd+O, Cmd+Shift+F)
    preview.blood               # Turns a note into the blocks the preview draws (pkg/md)
    graph_view.blood            # GPU interactive knowledge graph on v.canvas (local depth 1-2 & global, pan/zoom, hover, click-to-open, tag colors)
    watcher.blood               # Picks up outside changes and updates index & UI within 250 ms
    headless.blood              # Deterministic --headless-render PNG smoke renderer (AC-07)
    *_tests.blood               # Headless UI & dispatch tests (ui.Window.headless / ui.FakeShell)
  bench                         # Builds the release binary and runs `bloodglass bench` (AC-12)
  scripts/
    test_mcp_e2e.py             # End-to-end test of the built binary over stdio
    bench_mcp_stdio.py          # Times the live MCP server against ripgrep
  blood-resource.json           # HOL Blood Registry metadata
  README.md                     # Measured benchmarks, install, MCP config snippets, pre-alpha honesty
```

## How the MCP Server Stays Fresh

Obsidian and other tools edit the same files, so an answer from memory can be out of date. The server subscribes to file events before it builds the index. Before each call it asks, without waiting, if anything arrived:

- No event: answer from memory. This is the fast path.
- An event, a lost event, or no working watcher: compare the time and size of every file with the index first, and read only the files that differ.
- `create_note` and `append_note` always compare first, and so does any call more than 60 seconds after the last full comparison. Some network drives report no events.

macOS delivers an event 2 to 5 ms after the write, so a read in that gap can miss an edit. The next one has it.

## CLI Surface (Single Binary `bloodglass`)

- `bloodglass [vault-path]` - Launch native GPU desktop app (folder dialog via `ui.desktop` if omitted).
- `bloodglass --headless-render <out.png> [vault-path] [--view split|graph|source]` - Render a PNG frame. Exits 1 when the vault is missing or the machine cannot draw.
- `bloodglass mcp <vault-path> [--read-only]` - Run MCP stdio JSON-RPC server exposing 7 tools:
  1. `search_notes(query, tag?, limit?)`
  2. `read_note(path_or_title)`
  3. `list_backlinks(path_or_title)`
  4. `graph_neighbors(path_or_title, depth=1..2)`
  5. `list_tags()`
  6. `create_note(path, content, overwrite=false)`
  7. `append_note(path_or_title, section?, content)`
- `bloodglass index <vault-path> [--stats]` - Index vault and print JSON/human stats.
- `bloodglass search <vault-path> "<query>" [--tag <tag>] [--limit N]` - Search vault from CLI.
- `bloodglass bench [--notes N] [--links-per-note K] [--seed S] [--json] [--markdown]` - Run benchmark suite.
