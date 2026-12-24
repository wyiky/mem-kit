# Changelog

## 2.0.0 · 2026-12-24

### Search & ranking
- Fixed-string literal search via `rg --json -i -F` with automatic pure-Python fallback (`--backend auto|rg|python`); ripgrep is now optional/recommended rather than required, and symbol-heavy queries (`mem-kit`, `github.com`, `192.168.50.3`, `C++`, `-- --agent`) work reliably.
- Term-group coverage ranking: full-coverage hits rank above partial matches, with exact-term, heading, recency, layer, and store-weight boosts.
- New `mem search` flags: `--and` (strict full-group match), `--since N` (modified within `N` days), `--limit N` (default `8` per layer), `--backend auto|rg|python`, and `--json`.
- Logical-section scoping for large multi-topic files (>40 KB), displaying section headings and line ranges `(Lstart-Lend)` plus modified dates and store badges on every result.
- Per-store config options in `config.json`: `"archived": true` (down-ranks with default weight `0.35`), `"weight"`, and `"disabled": true`.

### Reading, recency & diagnostics
- Upgraded `mem show`: Markdown code-fence and nested-heading aware `--section`, absolute line slicing `--lines START:END`, output caps (`--max-lines`, default `200`; `--max-chars`, default `24000`), bounded large-file outlines (`--outline-depth`, default `2`, max 80 headings), and `--json`.
- Pure-Python newest-first `mem recent` with `--days`, `--agent`, `--limit` (default `12`), `--raw`, `--deep`, `--json`, and alias-aware keyword filtering.
- New strictly read-only `mem doctor [--json]` diagnostic command checking Python/ripgrep, `aliases.tsv`, missing/unreadable/duplicate stores, newly discovered unregistered directories, oversized files, suspected frozen snapshots, Codex index freshness, instruction blocks, and legacy broad allowlists.
- Structured `--json` output across `map`, `search`, `show`, `recent`, and `doctor`.

### Agents, boundaries & safety
- Added built-in support for `dsh` and `antigravity` alongside `claude`, `codex`, `zcode`, `grok`, and `opencode` (7 built-in agents total).
- Strict authorization & layer boundaries on all retrieval commands (`map`, `search`, `show`, `recent`, `doctor`): no out-of-root file reads, no symlink escapes outside store roots, and explicit `--raw` / `--deep` required to read Codex L3/L4 in `mem show`.
- Authorization-safe discovery modes via `mem init --discovery auto|explicit|hybrid`; legacy v1 configs without `"discovery"` stay `explicit` and never silently widen scope.
- Tightened `mem install` allowlists for Claude Code and Grok to read-only subcommands only (`map`, `search`, `show`, `recent`, `doctor`), excluding write commands (`snapshot`, `install`, `init`) and warning when legacy broad rules (`Bash(mem:*)` / `Bash(mem *)`) are present.
- Clarified product contract: retrieval commands are strictly read-only; `mem snapshot` is an opt-in write command limited to explicitly configured git-backed stores.
- Updated rule block & zero-hit messaging: two rounds with 0 hits means nothing matched within the authorized scope and current query terms.

## 1.1.1 · 2026-09-30

- Added native Windows Claude Code and Codex memory bridge under `windows/` with UTF-8 output and Chinese path regression coverage (PR #1 by [@zhr2038](https://github.com/zhr2038)).

## 1.1.0 · 2026-09-29

- Implicit use: the rule block now lists everyday phrasings ("do you remember…", "go check Codex for…") so agents search memory without being told to, and forbids answering "I can't see previous conversations".
- `--agent name[,name]` for `mem search` and `mem recent`, to search only the agents the owner names.
- Bilingual output: English or Chinese, following the system language. Override with `MEM_LANG=en|zh`.
- The rule block written by `mem install` matches the output language.
- `mem --version`.
- `mem search` gives a clear message when ripgrep is missing.
- `mem map` no longer fails when the Codex index file is absent.
- English and Chinese READMEs, install prompts, and illustrations.
- MIT license.

## 1.0.0 · 2026-09-28

- First release: `init`, `install`, `map`, `search`, `show`, `recent`, `snapshot`.
