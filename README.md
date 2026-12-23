# claude-kits

Keep specialist Claude Code skills, plugins and MCP servers installed but switched off, and turn groups of them on per project.

Claude Code loads every enabled skill, plugin and MCP server in every project. The [skill list has a budget](https://code.claude.com/docs/en/skills) of 1% of the context window. When the list is over budget, Claude Code drops the descriptions of the skills you use least, and Claude is then less likely to pick them. A Swift project does not need your React skills in that list.

A kit is a named group, such as `web` or `ios`. When you start Claude in a project whose files match a kit, Claude offers to turn it on. If you say yes, the kit applies to that project only.

When no kit matches a project that uses a specialist stack, such as a game engine or a PCB tool, Claude offers to look for skills that fit and make a new kit from them.

## Install

You need [uv](https://docs.astral.sh/uv/), git 2.31 or later, and macOS or Linux. Windows is not supported.

```
/plugin marketplace add RichardJSun/claude-kits
/plugin install kits@claude-kits
```

The plugin contains a script, `kits.py`, and a skill, `project-kits`, that teaches Claude to use it. Start a new session and ask Claude: "Load the project-kits skill and sort my setup into kits."

Claude lists what you have installed and proposes which items stay on everywhere and which go into kits. When you agree, it backs up your settings, writes your kits to `~/.claude/kits/kits.json`, and switches everything in them off.

## Use

Claude runs these commands for you.

| Command | What it does |
| --- | --- |
| `kits.py list` | Shows every kit and which ones are on in this project |
| `kits.py detect` | Shows the kits that match the files in this project |
| `kits.py add web` | Turns a kit on for this project |
| `kits.py remove web` | Turns it off and restores the settings that this project had before |
| `kits.py dismiss web` | Stops the offer for this project; without a kit name, stops every offer |
| `kits.py sync` | Switches the skills and plugins in `kits.json` off globally; projects that have a kit on keep it |

To run them yourself, clone this repo, or use the installed copy at `~/.claude/plugins/cache/claude-kits/kits/<version>/kits.py`.

## Write a kit

Claude writes `~/.claude/kits/kits.json` during setup, and you can edit it. [`examples/kits.json`](examples/kits.json) has more examples. Run `kits.py sync` after a change.

```json
{
  "ui": {
    "about": "Visual and interaction design on any platform",
    "plugins": ["frontend-design@claude-plugins-official"]
  },
  "web": {
    "about": "Web code: React practices, Chrome DevTools",
    "needs": ["ui"],
    "detect": ["vite.config.*", "package.json~\"(react|vue)\""],
    "skills": ["vercel-react-best-practices"],
    "plugins": ["chrome-devtools-mcp@claude-plugins-official"]
  },
  "blender": {
    "about": "Blender scenes",
    "detect": ["*.blend"],
    "mcp": ["blender"]
  }
}
```

| Field | Meaning |
| --- | --- |
| `about` | When to choose this kit. The only required field. |
| `needs` | Other kits to turn on with this one |
| `detect` | File names that show the kit fits. `pattern~regex` also checks the file's text. |
| `skills` | Folder names in `~/.claude/skills` |
| `plugins` | Names as `claude plugin list` shows them |
| `mcp` | Names of servers in `~/.claude/kits/mcp.json` |

Claude Code can switch an MCP server off in one project at a time, but not in all of them at once. A kit therefore keeps the definition in `mcp.json`, in the format that `claude mcp add-json` takes:

```json
{ "blender": { "type": "stdio", "command": "blender-mcp" } }
```

Remove the original with `claude mcp remove blender --scope user`. The setup does both steps for you.

## Reference files

A kit can also give Claude reference files, such as datasheets for a circuit board. Keep the files in any folder and write a small skill that says when to read them, for example `~/.claude/skills/pcb-reference/SKILL.md`:

```markdown
---
name: pcb-reference
description: Datasheets and pinouts for the parts on our boards. Use when a question names a part number.
---

The datasheets are in `~/Reference/pcb`. File names are lower-case part numbers. Read the one you need.
```

Add the skill to a kit in `kits.json`, then run `kits.py sync`:

```json
"pcb": {
  "about": "Circuit boards: datasheets and pinouts",
  "detect": ["*.kicad_pro", "*.kicad_pcb"],
  "skills": ["pcb-reference"]
}
```

Claude asks before it opens a file outside the project. To stop the question, add `Read(~/Reference/pcb/**)` to `permissions.allow` in `~/.claude/settings.json`.

## Files it changes

`sync` edits `~/.claude/settings.json`. It sets plugins to `false` and skills to `user-invocable-only`, so you can still type `/name` for a skill that is off.

`add`, `remove` and `dismiss` change one project:

- `.claude/settings.local.json` turns the skills and plugins on.
- `.claude/kits.local.json` records which kits are on or dismissed, and the settings that `remove` restores.
- `claude mcp` adds and removes the project's MCP servers.

Both files stay out of git through `.git/info/exclude`. If your project already tracks `settings.local.json`, `add` still works, but the change shows up in `git status` and you should not commit it.

In a git worktree, the kits apply to the main checkout and all its worktrees.

## Limits

- Detection looks three folders deep and at no more than 5,000 files and folders. Outside a git repo it looks only at the top folder.
- Skills change at once. Plugins need `/reload-plugins`, and MCP servers need a new session. `add` tells you which applies.
- `claude -p` and Agent SDK sessions use the kits that are on, but get no offer, because nobody is there to answer.
- Skills, plugins and MCP servers that you install later are on everywhere until you add them to a kit.

## Uninstall

1. In each project that uses kits, run `kits.py list`, then `kits.py remove` with the names of the kits that are on.
2. In `~/.claude/settings.json`, delete the `skillOverrides` and `enabledPlugins` entries for the items in `kits.json`. The setup's backup in `~/.claude/kits/backup/` shows the values from before.
3. Add back the MCP servers in `mcp.json` with `claude mcp add-json <name> '<definition>' --scope user`.
4. Run `/plugin uninstall kits@claude-kits` and delete `~/.claude/kits`.

## Tests

```
./test_kits.py
```

The tests use a temporary home folder and a fake `claude` command, so they do not touch your setup.
