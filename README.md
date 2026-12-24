<p align="center">
  <img src="assets/banner-en.svg" alt="mem — just ask; your agent searches every AI coding agent's memory" width="100%">
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-22D3EE?style=flat-square" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/python-3.8%2B-A78BFA?style=flat-square" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/deps-stdlib%20(rg%20optional)-6EE7B7?style=flat-square" alt="Dependencies: Python stdlib (ripgrep optional)">
  <img src="https://img.shields.io/badge/platform-macOS%20%7C%20Linux-93C5FD?style=flat-square" alt="macOS | Linux">
  <img src="https://img.shields.io/badge/retrieval-read--only-F9A8D4?style=flat-square" alt="Read-only retrieval">
</p>

<p align="center">
  <b>English</b> · <a href="README.zh-CN.md">简体中文</a>
</p>

---

Claude Code, Codex, ZCode, Grok, Antigravity and other coding agents each build up memory about how you work: your habits, past decisions, the bugs that bit you. But they can't see each other's. Decide something in Codex, and you explain it all over again in Claude.

Memory tools usually fix this by handing you three chores: **call** them with special commands, **store** memory in their format, and **sync** it between agents. mem removes all three.

- **No commands.** Just ask: "Remember our chat about the payment bug?", "Go check Codex for the rollback plan." Your agent runs `mem` by itself.
- **No new store.** Every agent keeps writing memory the way it already does. Nothing to migrate or re-save.
- **No sync.** mem reads authorized local memory files directly in place — no database, no daemon, no network.

<p align="center">
  <img src="assets/demo-en.svg" alt="Claude Code runs mem search and finds a rollback procedure recorded by Codex and Grok" width="100%">
</p>

## Just talk

After setup you never type `mem` yourself. The rule block teaches each agent to treat questions about the past as memory lookups:

| You say | Your agent does |
|---|---|
| "Do you remember our chat about the payment bug?" | `mem search payment bug` across every agent |
| "Go check Codex for the rollback plan." | `mem search rollback plan --agent codex` |
| "Go look in ZCode for the deploy script." | `mem search deploy script --agent zcode` |
| "What did we decide on the cache last time?" | `mem search cache`, then reads the matching section or line range |
| "Have we hit this error before?" | `mem search <error text>` (works with symbols like `192.168.50.3` or `C++`) |
| "What has Grok been working on this week?" | `mem recent --days 7 --agent grok` |

It is also told never to answer "I can't see previous conversations" when the answer might be in another agent's memory.

## Why mem

| Principle | What it means |
|---|---|
| **Invisible** | Agents call mem on their own when you talk about the past. |
| **Nothing moves** | Memory stays in each agent's own folder. No copying, no merging, no migration. |
| **Read-only retrieval** | `map`, `search`, `show`, `recent`, and `doctor` are strictly read-only and enforce authorized store & layer boundaries (no out-of-root reads, no symlink escapes; `doctor` also reads configured agent global instruction files and Claude/Grok allowlist configs). `snapshot` is an explicit opt-in write command excluded from agent allowlists. |
| **No server** | One Python file. No daemon, no database, no network, no account. Zero required dependencies beyond Python 3.8+. |
| **Owner decides** | mem refuses to guess which agents to share. It asks you first, and legacy configs never silently widen scope. |
| **Easy to undo** | Every rule sits between `mem:begin` / `mem:end` markers. Delete them and it's gone. |

## Quick start

**Windows:** use the [native Windows guide](windows/README.md) for Claude Code and Codex. The commands below are for macOS/Linux.

### Option A: let your AI install it (recommended)

Open [`INSTALL-PROMPT.md`](INSTALL-PROMPT.md), copy the prompt, and paste it into any AI coding agent. It checks your environment and any existing install, asks which agents to share, previews every file change before writing, and waits for your OK at each step. About five minutes.

### Option B: by hand

> **Upgrading from an older version?** Back up `~/bin/mem` if desired, replace only the `~/bin/mem` binary (step 1), and **skip `mem init` (step 2)** so your existing `~/.config/mem/config.json` (including any `disabled`, `archived`, or `weight` settings) stays intact. Then run `mem install` to preview rule-block updates.

**Requirements:** macOS or Linux and Python 3.8+. [ripgrep](https://github.com/BurntSushi/ripgrep) (`brew install ripgrep` / `sudo apt install ripgrep`) is optional and recommended for faster search; when absent, mem automatically falls back to pure Python.

**1. Put `mem` on your PATH**

```bash
mkdir -p ~/bin && curl -fsSL https://raw.githubusercontent.com/wyiky/mem-kit/main/mem -o ~/bin/mem && chmod +x ~/bin/mem
```

If `mem --help` says `command not found`, add `export PATH="$HOME/bin:$PATH"` to `~/.zshrc` or `~/.bashrc` and open a new terminal.

**2. Tell it which agents to share (first-time setup only)**

```bash
mem init --agents claude,codex,zcode,grok,antigravity
```

Built-in names: `claude` `codex` `zcode` `grok` `opencode` `dsh` `antigravity`. For anything else, use `--path name=/path/to/memory` (repeatable, treated literally). An agent with no memory folder can still join — it reads the others and contributes nothing.

Use `--discovery auto|explicit|hybrid` (default `auto`) to control whether newly created memory directories under built-in agent layouts (such as new Claude Code projects) are picked up automatically. Existing v1 configs without `"discovery"` stay `explicit` and never silently widen scope.

**3. Teach each agent to use it**

```bash
mem install           # dry run: shows what would change
mem install --apply   # write it
```

This appends a rule block to each agent's global instructions file (existing content untouched; re-running replaces the block and never duplicates it). For Claude Code and Grok, it adds **read-only** allowlist rules (`map`, `search`, `show`, `recent`, `doctor`) — never blanket `mem:*` and never write commands like `snapshot`. Restart any open agent sessions afterwards, and run `mem doctor` to verify the setup.

## How it works

<p align="center">
  <img src="assets/how-it-works-en.svg" alt="Each agent's instructions point to mem; mem reads every authorized agent's memory folder read-only" width="100%">
</p>

`mem search` uses literal fixed-string matching (`rg --json -i -F` with automatic pure-Python fallback) so symbol-heavy queries like `mem-kit`, `github.com`, `192.168.50.3`, `C++`, or `-- --agent` work reliably without regex pitfalls. Results are grouped from coarse to fine and ranked by term-group coverage (full matches first, partial matches below), exact-term hits, heading matches, recency, and optional store weights:

| Layer | What it searches | When |
|---|---|---|
| L0 index | Each store's index (`MEMORY.md`, `memory_summary.md`) | always |
| L1 entries | Individual memory files | always |
| L2 sessions | Codex session summaries (`rollout_summaries/`) | always, if Codex is shared |
| L3 raw | Codex raw memories (`raw_memories.md`) | `--raw` |
| L4 evidence | Codex activity logs (`extensions/`) | `--deep` |

Every hit includes its modified date and store badge (`[YYYY-MM-DD | store]`). Large multi-topic files (>40 KB) are scoped by logical Markdown section so multi-word queries match within a section and report exact line ranges.

## Commands

All retrieval commands (`map`, `search`, `show`, `recent`, `doctor`) are strictly read-only and support `--json`.

| Command | What it does |
|---|---|
| `mem init --agents a,b [--path name=dir] [--discovery auto\|explicit\|hybrid]` | Register authorized agents and store discovery mode |
| `mem install [--apply]` | Preview (default) or write rule blocks and read-only allowlists |
| `mem map [--agent a,b] [--json]` | Overview of every authorized store and Codex index freshness, measured live |
| `mem search <words...> [options]` | Search across stores, grouped by layer and ranked by term-group coverage |
| `mem show <path> [options]` | Read an authorized file, `--section 'Heading'`, or `--lines START:END`; large files return a bounded outline |
| `mem recent [--days 7] [--agent a,b] [--limit 12] [words...]` | Pure-Python newest-first list of recently modified memory files (alias-aware keyword filter) |
| `mem doctor [--raw] [--deep] [--json]` | Strictly read-only diagnostics: checks authorized memory stores plus configured agent instruction files & Claude/Grok allowlists (environment, missing/unregistered stores, oversized files, Codex freshness, legacy broad allowlists) |
| `mem snapshot` | **Opt-in write command:** commits git-backed stores saved in `config.json` (including stores discovered and written by `mem init`; never runtime auto-discovered dirs not in `config.json`; excluded from agent allowlists) |
| `mem --version` | Print version (`2.0.0`) |

### Key options

- **`mem search`**: `--agent a,b`, `--and` (strict full coverage across all term groups), `--since N` (modified within `N` days), `--limit N` (default `8` per layer), `--raw` (Codex L3), `--deep` (Codex L4), `--backend auto|rg|python`, `--json`. Use `--` before leading-dash terms (e.g. `mem search -- --agent`).
- **`mem show`**: `--section 'Heading'` (Markdown fence-aware and nested-heading-aware), `--lines START:END` (absolute line slice, mutually exclusive with `--section`), `--max-lines N` (default `200`), `--max-chars N` (default `24000`), `--outline-depth N` (default `2`, capped at 80 headings for files >40 KB), `--raw` / `--deep` (required for Codex L3/L4), `--json`.
- **`mem recent`**: `--days N` (default `7`), `--agent a,b`, `--limit N` (default `12`), `--raw`, `--deep`, `--json`, plus optional filter words.

Output follows your system language (English or Chinese). Override with `MEM_LANG=en` or `MEM_LANG=zh`.

## Store options (`config.json`)

Each store entry in `~/.config/mem/config.json` accepts optional fields:

```json
{
  "stores": {
    "legacy-notes": {
      "agent": "claude",
      "path": "/path/to/archive",
      "archived": true,
      "weight": 0.35
    },
    "old-temp": {
      "agent": "grok",
      "path": "/path/to/old",
      "disabled": true
    }
  }
}
```

- `"archived": true` — marks a store as an archive, tags hits with `[archived]`, and defaults its ranking weight to `0.35`.
- `"weight": <number>` — custom ranking multiplier (default `1.0`, minimum `0.05`).
- `"disabled": true` — excludes the store and prevents `auto` / `hybrid` discovery from re-adding it.

## Cross-language aliases (optional)

If some agents write memory in English and you ask in another language, you'll miss hits. Create `~/.config/mem/aliases.tsv`, one tab-separated line per term:

```
deploy	release|ship|上线
database	db|postgres|数据库
```

Now `mem search deploy` and `mem recent deploy` also match `release`, `ship`, and `上线`. This file is personal — don't ship it with mem.

## FAQ

**Will it change my memory?**
Retrieval commands (`map`, `search`, `show`, `recent`, `doctor`) are strictly read-only and refuse out-of-root paths or escaping symlinks (`doctor` also reads configured agent global instruction files and Claude/Grok allowlist configs). `install --apply` only updates the `mem:begin`–`mem:end` rule block in each agent's global instructions file and read-only allowlists. `snapshot` is the only command that touches a store, and only when you explicitly run it on git-backed stores listed in `config.json` (never runtime auto-discovered stores not saved in `config.json`).

**How is this different from a memory server or MCP memory tool?**
Those give you a new place to store memory: you run a service, move memory into it, and call it on purpose. mem adds no new store and no new habit. It searches the memory your agents already keep, where they already keep it, whenever you ask about the past.

**My agent still didn't check memory.**
The rule raises the odds; it can't force the agent every time. Just tell it: "check mem first".

**No hits?**
Try a synonym or another language, or add aliases in `~/.config/mem/aliases.tsv`. Two rounds with 0 hits means nothing matched within the authorized scope and current query terms — not absolute proof it never happened. Run `mem doctor` if you suspect a missing or unregistered store.

**Can I edit Codex's memory files?**
Don't. Codex regenerates its index files wholesale, and your edits will be lost.

## Uninstall

1. Delete everything between `<!-- mem:begin -->` and `<!-- mem:end -->` in each agent's instructions file
2. Remove the read-only `mem` allowlist entries from Claude Code (`~/.claude/settings.json`) / Grok (`~/.grok/config.toml`), if added
3. Remove only `mem` and its own config files (never recursively delete `~/.config/mem` in case you keep memory folders there):
   ```bash
   rm -f ~/bin/mem ~/.config/mem/config.json ~/.config/mem/aliases.tsv && rmdir ~/.config/mem 2>/dev/null || true
   ```

No memory data is touched.

## Limitations

- Lexical literal matching with term-group coverage ranking — no embeddings or semantic vector search.
- Rules make agents more likely to check memory, not certain to.
- The original `mem` CLI supports macOS and Linux. A separate [Windows bridge](windows/README.md) supports Claude Code and Codex on Windows.

## License

[MIT](LICENSE)

Thanks to [@zhr2038](https://github.com/zhr2038) for contributing native Windows Claude Code / Codex memory support ([PR #1](https://github.com/wyiky/mem-kit/pull/1)).
