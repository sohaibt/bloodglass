# Bloodglass Engineering Execution Plan

This is the original build plan, kept as history. `README.md` says what works today: for example, the desktop app became a read-only viewer because Blood `0.0.25` cannot hand typed text back to the app.

## Milestone 1: Core Vault Engine, Security & Deterministic Tests
- **Covers:** AC-02, AC-03, AC-04, AC-10 (core write guards), AC-11
- **Deliverables:**
  - `workspace.blood` pinned to Blood `0.0.25` + `pkg/core` (`bloodglass.core`) with `package.lock`.
  - Markdown + YAML frontmatter parser (`pkg/yaml`, `pkg/md`): `[[wikilinks]]`, `[[Note|Alias]]`, `#heading` anchors, `#tags` and `#nested/tags` (skipping fenced code blocks), H1-H6 headings, lossless frontmatter & line-ending preservation on save.
  - Security module (`security.blood`): canonical vault containment rejecting `..`, symlink escapes, `.git/`, `.obsidian/`; atomic write (`.bloodglass.tmp` + rename); all untrusted maps use `std.SecureMap`.
  - Incremental SQLite cache (`pkg/bsqlite` + `pkg/sql.sqlite`) stored outside vault (`~/.cache/bloodglass/<vault-hash>/index.sqlite` or custom cache dir) with `notes`, `aliases`, `tags`, `links`, `headings` tables keyed by `(rel_path, mtime_ns, size_bytes, hash)`.
  - Shortest-path Obsidian wikilink resolution, backlinks (linked + unlinked mentions), outgoing links, ghost links, `pkg/graph` neighborhood traversal, and `pkg/math` force-directed layout engine.
  - `pkg/fuzzy` quick switcher across titles, aliases, paths, and headings, plus full-text ranked snippet search.
  - Deterministic `std.sys.MemFs` + `pkg/verify` property tests passing via `blood test`.
- **Gate:** `blood check`, `blood lint`, `blood test` all pass cleanly with zero warnings/errors.

## Milestone 2: MCP Stdio Server, CLI & Reproducible Benchmark Harness
- **Covers:** AC-03 (measured 10k vault), AC-04 (measured p95), AC-09, AC-10 (MCP `--read-only` & traversal), AC-12
- **Deliverables:**
  - `pkg/mcp` (`bloodglass.mcp`) using `pkg/mcp` + `pkg/mcp.stdio` exposing all 7 tools with exact schemas and `--read-only` flag blocking `create_note` and `append_note`.
  - `pkg/bench` (`bloodglass.bench`) deterministic seeded synthetic vault generator + real benchmark runner measuring binary size, cold index ms, single-file incremental re-index ms, fuzzy search p50/p95 ms, graph layout step ms, MCP `search_notes` p95 ms, and RSS memory (MB).
  - CLI entrypoint in `app/` supporting `bloodglass index`, `bloodglass search`, `bloodglass mcp`, `bloodglass bench`.
  - Executable `./bench` harness script outputting reproducible JSON + Markdown tables.
  - Automated E2E JSON-RPC stdio test covering all 7 MCP tools, `--read-only`, and path traversal rejection.
- **Gate:** `blood check`, `blood lint`, `blood test`, `blood build --release`, MCP stdio E2E test, and `./bench` all pass.

## Milestone 3: Native GPU Desktop UI, Live Watch, Headless Render & Docs
- **Covers:** AC-01, AC-02 (live Obsidian vault edit/save), AC-05, AC-06, AC-07, AC-08, AC-12 (README sync)
- **Deliverables:**
  - Full `app/` native GPU desktop app using `ui`, `ui.app`, `ui.desktop`, `watch`, `md`, `syntax`, `mermaid`, `svg`, `config`, `toml`.
  - Collapsible 3-pane layout: virtualized file tree (`v.list`) + tag filter pills + vault stats; `v.editor` (`SharedDocument`) with undo/redo, `Cmd+S` atomic save, auto-save badge, split/toggle preview (`pkg/md`, `pkg/syntax`, `pkg/mermaid` SVG, clickable `[[wikilinks]]`); right panel with backlinks (linked + unlinked toggle), outgoing links, and H1-H6 outline.
  - `Cmd+O` Quick Switcher, `Cmd+P` Command Palette, `Cmd+Shift+F` full-text search, `Cmd+D` Daily Note (`YYYY-MM-DD.md`), dark/light theme toggle, recent vaults + folder picker (`ui.desktop`).
  - `Cmd+G` GPU Interactive Knowledge Graph on `v.canvas`: local (depth 1-2) & global toggle, pan/zoom, hover highlight, click-to-open, tag colors.
  - Live `pkg/watch` integration re-indexing external edits within 250 ms.
  - `--headless-render <out.png>` PNG smoke check rendering editor/split and graph views.
  - `blood-resource.json` and `README.md` with ONLY measured `./bench` numbers, zero em dashes, install & MCP config snippets, and pre-alpha honesty disclaimers.
- **Gate:** Full QA sign-off across AC-01..AC-12, `blood test`, `blood check`, `blood lint`, `blood build --release`, measured binary size, `--headless-render`, MCP stdio E2E, and `./bench`.
