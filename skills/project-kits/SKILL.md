---
name: project-kits
description: Turn groups of skills, plugins and MCP servers on or off for the current project. Use when setting up a project, when a session-start note says kits match, when a task needs a specialist skill or tool that is not listed, when you find something that should become a new kit, when the user installs a new skill, plugin or MCP server and it needs sorting, or when the user wants to sort their whole setup into kits.
---

# Project kits

Specialist skills, plugins and MCP servers are installed but switched off globally. A kit switches a group of them on for one project. The user's catalog is `~/.claude/kits/kits.json`. If it does not exist, start with "First-time setup".

The script is `${CLAUDE_PLUGIN_ROOT}/kits.py`, written as `kits.py` below. It writes to `.claude/` in the project and to `~/.claude`. If the sandbox blocks that, run it with the sandbox off.

## Set up a project

1. In the project, run `kits.py detect`. It prints the kits whose marker files exist, then the kits that have no marker files.
2. Choose the detected kits that fit, plus any that the user's task needs. Add few kits, because each one adds text to every session in the project. `kits.py list` describes them all.
3. When the user agrees, run `kits.py add <kit>...`.
4. Tell the user which kits are on, and pass on the reload step that `add` prints.

`kits.py remove <kit>...` puts back the values from before the kit. In a git worktree, both commands change the main checkout, and the kits then apply to all its worktrees.

## One-off use

For a single task, read `~/.claude/skills/<name>/SKILL.md` and follow it. No kit is needed. The user can also type `/<name>` for any switched-off personal skill. Plugin skills do need their kit on.

## When no kit fits

Use this when the work needs specialist knowledge or a tool that no kit covers, or when you come across a skill, plugin or MCP server that would help in other projects of this kind.

1. Look for candidates. Start with what is already installed. Then run `npx autoskills@latest --dry-run` in the project root, which reads the project's stack, lists matching skills and writes nothing. After that, try `npx skills@latest find <topic>`, the user's plugin marketplaces and the web.
2. Compare them with `kits.json`. Search results often repeat a skill that a kit already has under another name.
3. Read each candidate at its original source, including its scripts. A listing, a star count or a scan result is not a safety check.
4. When your current task is done, offer the result in one line. Name the skill, its source, and the kit it would go in. Offer each one once per session.
5. When the user agrees, install it for all projects (`npx skills@latest add <owner>/<repo> --skill <name> -g`, or `/plugin install`). Add it to a kit whose `about` fits, or create a new kit. For `detect`, use the file that showed you the need. Then run `kits.py sync` and `kits.py add <kit>`.

If something fits only this one project, install it in the project (the same command without `-g`) and leave the catalog alone. The new files show up in git, so tell the user.

## Sort something new

New personal skills and plugins start on everywhere. If one is useful in nearly every project, leave it. Otherwise add its name to a kit in `kits.json`, then run `kits.py sync`. `sync` also lists catalog names that are no longer installed. After a rename, fix the name in `kits.json`, because the renamed skill is on everywhere until you do.

For an MCP server, put its definition in `~/.claude/kits/mcp.json`, add its name to a kit's `mcp` list, and remove it with `claude mcp remove <name> --scope user`.

For reference files, such as datasheets or a brand guide, write a small personal skill that names their folder and says when to read them. Then add that skill to a kit.

## Catalog fields

```json
"web": {
  "about": "One line that says when to choose this kit",
  "needs": ["ui"],
  "detect": ["vite.config.*", "package.json~\"(react|vue)\""],
  "skills": ["vercel-react-best-practices"],
  "plugins": ["chrome-devtools-mcp@claude-plugins-official"],
  "mcp": ["my-server"]
}
```

- `about` is required. The other fields are optional.
- `needs` names other kits that this kit also turns on.
- `detect` lists file name patterns. `pattern~regex` also requires the regex to match the file's text. Leave `detect` out when no file shows that the kit fits, and say in `about` when to choose it.
- `skills` are folder names in `~/.claude/skills`. `plugins` are `name@marketplace`. `mcp` are keys in `mcp.json`.

## First-time setup

1. Copy `~/.claude/settings.json` to `~/.claude/kits/backup/settings.json`. Save the user-scope MCP servers (`mcpServers` in `~/.claude.json`) beside it with mode 600, because they can hold keys.
2. List what is installed: the folders in `~/.claude/skills`, `claude plugin list --json`, and the user-scope MCP servers.
3. Sort the list. Keep what helps in nearly every project on. Group the rest by the kind of project that needs it. An item can be in more than one kit. `${CLAUDE_PLUGIN_ROOT}/examples/kits.json` shows the shape and useful `detect` patterns.
4. Show the user the groups and what stays on. Continue when they agree.
5. Write `~/.claude/kits/kits.json`. Move the definitions of kit MCP servers to `~/.claude/kits/mcp.json` with mode 600, and remove those servers from user scope.
6. Run `kits.py sync`. Setup is done when it reports no missing names and `kits.py detect` gives the right kits in two or three of the user's real projects.

## Account plugins from claude.ai

The terminal loads them as `<name>@synced`. The Claude desktop app loads them as `<name>@inline`. To put one in a kit, list both names. New account plugins start on.
