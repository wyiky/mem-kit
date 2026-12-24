# Install mem by asking your AI

Windows users: follow the [native Windows guide](windows/README.md). The prompt below uses macOS/Linux shell commands.

Copy everything between the two lines below and paste it into any AI coding agent you use: Claude Code, Codex, ZCode, Grok, Antigravity, or any other.

If you already downloaded mem-kit, replace `[optional: local path]` with the folder's path (drag the folder into a terminal window to get it). Otherwise leave it as is, and the agent will download mem from GitHub.

> 中文版：[INSTALL-PROMPT.zh-CN.md](INSTALL-PROMPT.zh-CN.md)

---

Please install mem for me. Local copy: [optional: local path]. Project: https://github.com/wyiky/mem-kit

mem is a small local command-line tool that lets the AI coding agents on my machine search each other's memory in place (its retrieval commands are strictly read-only, with no database, daemon, or network). Read the project README first (the local `README.md`, or https://github.com/wyiky/mem-kit), then follow the steps below. **Wherever a step says STOP, ask me and wait for my answer. Do not decide for me.**

**Step 1: Check the environment**
- Run `python3 --version`. Needs 3.8 or later.
- Run `rg --version` to check for ripgrep. ripgrep is optional and recommended for faster search; if it isn't installed, mem automatically falls back to pure Python.
- If Python 3.8+ is missing, tell me and give me the install command for my system. **STOP** and wait for my OK before installing.
- If Python 3.8+ is present and only `rg` is missing, let me know I can install ripgrep for speed or continue right away with the pure-Python fallback. **STOP** and wait for my choice.
- If both are present, go to step 2.

**Step 2: Ask which agents to share**
- **STOP** and ask me: "Which AI agents on this machine should share memory?"
- You may mention which agent folders you can see (`~/.claude`, `~/.codex`, `~/.zcode`, `~/.grok`, `~/.config/opencode`, `~/.dsh`, `~/.gemini/antigravity/memory`) as a hint, but I make the list.
- Built-in names: `claude`, `codex`, `zcode`, `grok`, `opencode`, `dsh`, `antigravity`. If I name an agent that isn't built in, ask me where its memory folder is.

**Step 3: Check existing install and put mem on PATH**
- First check whether `~/bin/mem` or `~/.config/mem/config.json` already exists.
  - If `~/bin/mem` already exists, tell me its current version (`mem --version`) and that installing will replace it (offer to back it up first). **STOP** and wait for my OK before overwriting.
  - If `~/bin/mem` does not exist yet, tell me the exact target path `~/bin/mem` and wait for my OK before installing. **STOP**.
- Once approved:
  - With a local copy: `mkdir -p ~/bin && install -m 755 [local path]/mem ~/bin/mem`
  - Without one: `mkdir -p ~/bin && curl -fsSL https://raw.githubusercontent.com/wyiky/mem-kit/main/mem -o ~/bin/mem && chmod +x ~/bin/mem`
- Run `command -v mem` to confirm it's found.
- If it isn't, `~/bin` is not on PATH. The fix is one line, `export PATH="$HOME/bin:$PATH"`, at the end of `~/.zshrc` (macOS) or `~/.bashrc` (Linux). **STOP**, tell me which file and which line, and wait for my OK.

**Step 4: Register or keep configuration**
- First check if `~/.config/mem/config.json` already exists:
  - If it already exists, show me its current contents and warn me that running `mem init` will rewrite `config.json` (which removes custom per-store `disabled`, `archived`, or `weight` fields). Ask whether to keep the existing config (skip straight to Step 5) or re-initialize with `mem init`. **STOP** and wait for my answer.
  - If it does not exist (or I explicitly choose to re-initialize), tell me the exact `mem init --agents ...` command you will run (default `--discovery auto`; pass `--discovery explicit` or `--discovery hybrid` only if I ask; add `--path name=memory_dir` for custom agents). **STOP** and wait for my OK, then run it and show me the resulting store list as-is. **STOP** and ask me whether the list is right.

**Step 5: Preview the changes**
- Run `mem install`. This is a dry run and changes nothing.
- Explain the output in plain words: which files it will touch, whether each one is created, appended to or replaced, and which **read-only** allowlist rules (`map`, `search`, `show`, `recent`, `doctor` — never `snapshot` or blanket `mem:*`) it will add for Claude Code or Grok.
- **STOP** and wait for me to say go.

**Step 6: Write**
- Run `mem install --apply`.
- If the output says a file needs manual editing (for example, Grok's config already has a `[permission]` section, or a legacy broad allowlist warning appears), tell me the exact line to add or update and where. **STOP** and wait for my OK.

**Step 7: Verify**
- Run `mem map` and show me the stores.
- Run `mem doctor` (read-only diagnostics) and show me any warnings or suggestions.
- Pick a word that's probably in my memory, such as a project name, run `mem search <that word>`, and show me the result as proof it works across agents.
- Remind me to restart any open agent sessions so they pick up the new rules. After restarting, I can test it without any command, e.g. "Do you remember what we did about X?" or "Go check Codex for X."

**Throughout:**
- Never modify, move or delete any agent's memory files, and do not run `mem snapshot` during installation.
- Don't create `~/.config/mem/aliases.tsv` unless I ask.
- Don't run anything with sudo unless I agree.
- When done, summarize what you did in three to five sentences, and tell me how to uninstall safely: delete the content between `<!-- mem:begin -->` and `<!-- mem:end -->` in each instructions file, remove any read-only `mem` allowlist entries, then run `rm -f ~/bin/mem ~/.config/mem/config.json ~/.config/mem/aliases.tsv && rmdir ~/.config/mem 2>/dev/null || true` (do not recursively delete `~/.config/mem` in case memory directories live inside it).

---
