<p align="center">
  <img src="assets/banner-zh.svg" alt="mem：直接问，AI 自己去翻所有工具的记忆" width="100%">
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-22D3EE?style=flat-square" alt="MIT 许可证"></a>
  <img src="https://img.shields.io/badge/python-3.8%2B-A78BFA?style=flat-square" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/deps-stdlib%20(rg%20optional)-6EE7B7?style=flat-square" alt="依赖：Python 标准库（ripgrep 可选）">
  <img src="https://img.shields.io/badge/platform-macOS%20%7C%20Linux-93C5FD?style=flat-square" alt="macOS | Linux">
  <img src="https://img.shields.io/badge/retrieval-read--only-F9A8D4?style=flat-square" alt="检索只读">
</p>

<p align="center">
  <a href="README.md">English</a> · <b>简体中文</b>
</p>

---

Claude Code、Codex、ZCode、Grok、Antigravity 等编码工具用久了，各自都会记下你的习惯、做过的决定、踩过的坑。可它们互相看不见：在 Codex 里定下的事，换到 Claude 就得重讲一遍。

市面上的记忆工具想解决这个问题，往往会多塞给你三件麻烦事：**调用**要记专门的命令，**存储**要按它的格式重新存一遍，**共享**要在工具之间来回同步。mem 把这三件事都省掉了：

- **零调用**：直接说「你还记得我上周那个支付 bug 的对话吗？」「你去 Codex 那边找一下回滚方案」，AI 会自己去跑 `mem`。
- **零存储**：每个工具照常记自己的记忆，不迁移，不重新存。
- **零同步**：mem 原地直接读取已授权的本地记忆文件——不要数据库，不起后台服务，不联网。

<p align="center">
  <img src="assets/demo-zh.svg" alt="Claude Code 自动运行 mem search，找到 Codex 和 Grok 记下的回滚做法" width="100%">
</p>

## 直接说就行

装好以后，你不需要自己敲 `mem`。写进各工具的规则会教它们：凡是问到过去的事，就当成查记忆。

| 你说 | AI 会做 |
|---|---|
| 「你还记得我之前那个支付 bug 的对话吗？」 | `mem search 支付 bug`，搜遍所有工具 |
| 「你去 Codex 那边找一下回滚方案」 | `mem search 回滚方案 --agent codex` |
| 「你去 ZCode 那边找一下部署脚本」 | `mem search 部署脚本 --agent zcode` |
| 「缓存那个事我们上次怎么定的？」 | `mem search 缓存`，再按节或按行范围读命中内容 |
| 「这个报错以前遇到过吗？」 | `mem search 报错内容`（支持 `192.168.50.3`、`C++` 等带符号查询） |
| 「Grok 这周都在忙什么？」 | `mem recent --days 7 --agent grok` |

规则还明确要求：答案可能在别的工具的记忆里时，不许回答「我看不到之前的对话」。

## 为什么用 mem

| 特点 | 说明 |
|---|---|
| **无感调用** | 你一说起过去的事，AI 就自己去查，不用记任何命令。 |
| **记忆不搬家** | 记忆还在各工具自己的目录里。不复制、不合并、不迁移。 |
| **检索严格只读** | `map`、`search`、`show`、`recent`、`doctor` 均严格只读，并强制执行授权目录与分层边界（禁止越界读取与符号链接逃逸；`doctor` 还会只读检查已配置工具的全局指令文件及 Claude/Grok 白名单配置）。`snapshot` 是需主动调用的写命令，不包含在 AI 白名单里。 |
| **零服务、零必装依赖** | 一个 Python 文件，Python 3.8+ 标准库即可运行；不起后台进程，不要数据库，不联网，不注册账号。 |
| **主人说了算** | 共享哪些工具由你定，mem 不会自己猜；旧版 v1 配置默认保持 `explicit`，不会静默扩大检索范围。 |
| **一删就干净** | 所有规则改动都在 `mem:begin` 到 `mem:end` 标记之间，删掉就还原。 |

## 快速开始

**Windows：** Claude Code 与 Codex 请看 [Windows 原生安装说明](windows/README.zh-CN.md)。下面的命令用于 macOS/Linux。

### 方式一：让 AI 帮你装（推荐）

打开 [`INSTALL-PROMPT.zh-CN.md`](INSTALL-PROMPT.zh-CN.md)，把里面那段话复制给任意一个 AI 编码工具。它会检查环境与已有安装状态，问你要共享哪几个工具，在覆盖任何脚本或配置前先展示改动并等你同意。大约五分钟。

### 方式二：自己动手

> **从旧版升级？** 可先备份 `~/bin/mem`，然后只替换 `~/bin/mem` 脚本（第 ① 步），**跳过 `mem init`（第 ② 步）**以保留现有的 `~/.config/mem/config.json`（避免覆盖自定义的 `disabled`、`archived`、`weight` 等字段），再运行 `mem install` 预览规则块更新即可。

**准备**：macOS 或 Linux，装有 Python 3.8+。推荐安装 [ripgrep](https://github.com/BurntSushi/ripgrep)（`brew install ripgrep` 或 `sudo apt install ripgrep`）以获得更快速度；不装也能直接用，mem 会自动回退到纯 Python 扫描。

**① 放进 PATH**

```bash
mkdir -p ~/bin && curl -fsSL https://raw.githubusercontent.com/wyiky/mem-kit/main/mem -o ~/bin/mem && chmod +x ~/bin/mem
```

运行 `mem --help`，如果提示 `command not found`，把 `export PATH="$HOME/bin:$PATH"` 加进 `~/.zshrc` 或 `~/.bashrc`，然后重开终端。

**② 登记要共享的工具（仅首次安装执行）**

```bash
mem init --agents claude,codex,zcode,grok,antigravity
```

内置认识的名字：`claude` `codex` `zcode` `grok` `opencode` `dsh` `antigravity`。其他工具用 `--path 名字=记忆目录` 指定（可重复，按字面路径处理）。没有记忆目录的工具也可以加入——它能读别人的记忆，只是自己不贡献。

可用 `--discovery auto|explicit|hybrid`（默认 `auto`）控制是否自动发现内置工具下新建的记忆目录（如新 Claude Code 项目）。已有旧版 v1 配置未写 `"discovery"` 时，自动保持 `explicit`，不会静默扩权。

**③ 教会每个工具用它**

```bash
mem install           # 预演：只列出会改哪些文件
mem install --apply   # 真正写入
```

它会在每个工具的全局指令文件末尾追加一段规则：原有内容不动，重复运行只替换这一段，不会叠加。对 Claude Code 和 Grok，仅写入**只读子命令白名单**（`map`、`search`、`show`、`recent`、`doctor`），不会放行宽泛的 `mem:*` 或 `snapshot` 等写命令。装完后重开已经开着的 AI 会话，并可跑一次 `mem doctor` 做只读体检。

## 工作原理

<p align="center">
  <img src="assets/how-it-works-zh.svg" alt="每个工具的指令指向 mem，mem 以只读方式检索各工具的记忆目录" width="100%">
</p>

`mem search` 采用固定字符串字面匹配（`rg --json -i -F`，缺失或失败时自动回退纯 Python），因此像 `mem-kit`、`github.com`、`192.168.50.3`、`C++` 或 `-- --agent` 这类带符号的词都能稳定命中。结果按从粗到细的分层展示，并按词组覆盖率排序（完全覆盖优先，部分命中排后），综合考虑原词命中、标题匹配、新近度及可选库权重：

| 层 | 搜什么 | 什么时候搜 |
|---|---|---|
| L0 索引 | 各库的总目录（`MEMORY.md`、`memory_summary.md`） | 默认 |
| L1 条目 | 每一条具体记忆 | 默认 |
| L2 会话 | Codex 的会话摘要（`rollout_summaries/`） | 默认，共享了 Codex 才有 |
| L3 原始 | Codex 的原始记忆（`raw_memories.md`） | 加 `--raw` |
| L4 证据 | Codex 的活动流（`extensions/`） | 加 `--deep` |

每条结果都会标注修改日期与来源库徽标（`[YYYY-MM-DD | 库名]`）。对于超过 40 KB 的大文件，多词检索会按 Markdown 逻辑章节归组，直接给出命中的章节标题与精确行号范围。

## 命令一览

所有检索与诊断命令（`map`、`search`、`show`、`recent`、`doctor`）均严格只读，且支持 `--json` 输出。

| 命令 | 作用 |
|---|---|
| `mem init --agents a,b [--path 名字=目录] [--discovery auto\|explicit\|hybrid]` | 登记授权工具与目录发现模式 |
| `mem install [--apply]` | 预演（默认）或正式写入规则块与只读白名单 |
| `mem map [--agent a,b] [--json]` | 现算各授权记忆库现状与 Codex 索引新鲜度 |
| `mem search <词...> [选项]` | 跨库检索，按层分组并按词组覆盖率排序 |
| `mem show <路径> [选项]` | 在授权范围内读文件、`--section '标题'` 或 `--lines 起始:结束`；大文件默认给精简大纲 |
| `mem recent [--days 7] [--agent a,b] [--limit 12] [词...]` | 纯 Python 按修改时间倒序列出近期记忆文件（关键词支持别名） |
| `mem doctor [--raw] [--deep] [--json]` | 严格只读体检：检查授权记忆库以及已配置工具的全局指令文件与 Claude/Grok 白名单（查环境、缺失/未登记目录、超大文件、Codex 索引新鲜度与旧版宽泛白名单） |
| `mem snapshot` | **可选写命令**：给 `config.json` 中已登记且带 git 的记忆库打快照（含 `mem init` 写入配置的目录；不碰运行时动态发现且未写入配置的目录，不在 AI 白名单内） |
| `mem --version` | 查看版本（`2.0.0`） |

### 常用参数

- **`mem search`**：`--agent a,b`、`--and`（仅保留覆盖全部词组的结果）、`--since N`（仅看最近 N 天改过的文件）、`--limit N`（每层默认 `8` 条）、`--raw`（含 Codex L3）、`--deep`（含 Codex L4）、`--backend auto|rg|python`、`--json`。查询词以 `-` 开头时用 `--` 分隔（如 `mem search -- --agent`）。
- **`mem show`**：`--section '标题'`（识别 Markdown 代码围栏、保留嵌套子标题）、`--lines 起始:结束`（按原文件绝对行号切片，与 `--section` 二选一）、`--max-lines N`（默认 `200`）、`--max-chars N`（默认 `24000`）、`--outline-depth N`（大文件大纲默认层级 `2`，最多展示 80 个标题）、`--raw` / `--deep`（读取 Codex L3/L4 需显式开启）、`--json`。
- **`mem recent`**：`--days N`（默认 `7`）、`--agent a,b`、`--limit N`（默认 `12`）、`--raw`、`--deep`、`--json`，以及可选关键词。

输出语言跟随系统（中文或英文），也可以用 `MEM_LANG=zh` 或 `MEM_LANG=en` 指定。

## 记忆库高级配置（`config.json`）

在 `~/.config/mem/config.json` 中，可为单个记忆库配置可选字段：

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

- `"archived": true`：标记为历史归档库，结果带 `[归档]` 标记，默认排序权重降为 `0.35`。
- `"weight": <数值>`：自定义排序权重倍数（默认 `1.0`，最低 `0.05`）。
- `"disabled": true`：停用该库，且 `auto` / `hybrid` 动态发现不会将其重新拉起。

## 中英别名（可选）

有些工具的记忆主要是英文写的，你用中文搜会漏掉。可以建一个 `~/.config/mem/aliases.tsv`，每行一条，用 Tab 分隔：

```
部署	deploy|发布|上线
数据库	database|db|postgres
```

之后 `mem search 部署` 和 `mem recent 部署` 都会自动连 `deploy`、`发布`、`上线` 一起匹配。这个文件是你的私有配置，把 mem 分享给别人时不要带上。

## 常见问题

**会不会改动我的记忆？**
所有检索和体检命令（`map`、`search`、`show`、`recent`、`doctor`）都严格只读，且拒绝越界路径与逃逸符号链接（`doctor` 还会只读检查已配置工具的全局指令文件和 Claude/Grok 白名单配置）。`install --apply` 只改各工具全局指令文件里 `mem:begin` 到 `mem:end` 之间的段落以及只读命令白名单。`snapshot` 是唯一会写入 git 提交的可选命令，只在你主动调用时作用于已写入 `config.json` 的 git 记忆库（不碰未写入配置的运行时动态发现目录）。

**和各种记忆服务、MCP 记忆工具有什么区别？**
那些工具提供一个新的存储位置：你要跑一个服务，把记忆搬进去，还得专门去调用它。mem 不新建存储，也不用你养成新习惯：你一问起过去的事，它就在原地检索你的 AI 已经记下的东西。

**AI 还是没去查记忆？**
规则只能提高它主动去查的概率，没法保证每次都查。直接跟它说「先用 mem 搜一下」就行。

**搜不到？**
换个近义词或换种语言再搜，常中英混用的话可以配 `~/.config/mem/aliases.tsv`。换词两轮仍为 0 命中，说明在当前授权范围和检索条件下未找到（并非绝对不存在）；如怀疑漏了新目录，跑一次 `mem doctor` 即可核对。

**能直接改 Codex 的记忆文件吗？**
不要。Codex 会整体重新生成自己的索引文件，你改的内容会丢。

## 卸载

1. 删掉各工具指令文件里 `<!-- mem:begin -->` 到 `<!-- mem:end -->` 之间的内容
2. 删掉 Claude Code（`~/.claude/settings.json`）或 Grok（`~/.grok/config.toml`）配置里的只读 `mem` 白名单（如果加过）
3. 仅删除 `mem` 与它自己的配置文件（不要递归删除 `~/.config/mem`，避免误删存放在该目录下的记忆目录）：
   ```bash
   rm -f ~/bin/mem ~/.config/mem/config.json ~/.config/mem/aliases.tsv && rmdir ~/.config/mem 2>/dev/null || true
   ```

不会碰任何记忆数据。

## 限制

- 基于字面匹配与词组覆盖率排序，不做向量语义检索。
- 规则能提高 AI 主动查记忆的概率，不能保证每次都查。
- 原版 `mem` 命令支持 macOS/Linux；另有面向 Claude Code 与 Codex 的 [Windows 版](windows/README.zh-CN.md)。

## 许可证

[MIT](LICENSE)

感谢 [@zhr2038](https://github.com/zhr2038) 贡献 Windows 原生 Claude Code / Codex 记忆互查支持（[PR #1](https://github.com/wyiky/mem-kit/pull/1)）。
