# claude-kits

Keep specialist Claude Code skills, plugins, MCP servers and claude.ai connectors installed but switched off, and turn groups of them on per project.

Claude Code loads every enabled skill, plugin and MCP server in every project. It also loads the connectors from your claude.ai account, such as Gmail. The [skill list has a budget](https://code.claude.com/docs/en/skills) of 1% of the context window. When the list is over budget, Claude Code drops the descriptions of the skills you use least, and Claude is then less likely to pick them. A Swift project does not need your React skills in that list. MCP servers and connectors add their tool names and instructions to every session. In one setup, 37 connectors took about 19,000 tokens.

A kit is a named group, such as `web` or `ios`. When you start Claude in a project whose files match a kit, Claude offers to turn it on. If you say yes, the kit applies to that project only. You can also make a [global kit](#global-kits), which is on in every project.

When no kit matches a project that uses a specialist stack, such as a game engine or a PCB tool, Claude offers to look for skills that fit and make a new kit from them. The search uses `npx`, so it needs Node.

## Install

You need macOS or Linux, git 2.31 or later, and [uv](https://docs.astral.sh/uv/), which runs the `kits` command.

```
/plugin marketplace add RichardJSun/claude-kits
/plugin install kits@claude-kits
```

The plugin has four parts:

- The `kits` command turns kits on and off.
- The `project-kits` skill teaches Claude to use the command.
- A hook checks at the start of each session whether the project's files match a kit, so that Claude can offer it.
- A [mod](https://code.claude.com/docs/en/plugins/mods/overview) reloads plugins after Claude turns a kit on or off. It also runs `kits` when a session starts, to find out which connectors to keep off.

Start a new session and ask Claude: "Load the project-kits skill and sort my setup into kits."

Claude lists what you have installed and proposes which items stay on everywhere and which go into kits. When you agree, it backs up your settings and MCP server definitions to `~/.claude/kits/backup/`, writes your kits to `~/.claude/kits/kits.json`, and switches everything in them off, except in global kits. Start a new session afterwards. From then on, Claude offers the kits that match each project you open.

## Use

Tell Claude what you want, for example "turn on the web kit", and it runs these commands for you.

| Command | What it does |
| --- | --- |
| `kits list` | Shows every kit and which ones are on in this project |
| `kits detect` | Shows the kits that match the files in this project, then the kits that have no `detect` patterns |
| `kits add web` | Turns a kit on for this project |
| `kits remove web` | Turns it off and restores the settings that this project had before |
| `kits dismiss web` | Stops the offer for this project; without a kit name, stops every offer in this project |
| `kits sync` | Applies `kits.json` to your global settings. Everything in a kit is then off, except in projects that have the kit on. Everything in a [global kit](#global-kits) is on. |

The plugin does not add `kits` to your shell. To type the commands yourself, clone this repo and link the file into a folder on your `PATH`, for example with `ln -s "$PWD/kits" ~/.local/bin/kits`. Otherwise, ask Claude to run them.

When Claude turns a kit on, its skills and connectors are ready at once. Plugins and added MCP servers change when Claude's reply ends, because the mod then runs `/reload-plugins`. In a long conversation, Claude Code can ask you to confirm by typing `/reload-plugins --force`. If you run `kits` yourself, run `/reload-plugins` too, and start a new session for connectors. If your organization blocks mods, also run `/reload-plugins` yourself. When you turn a kit off, its MCP servers and connectors stay in open sessions until you start a new one.

To undo a `dismiss`, delete the `dismissed` entry in the project's `.claude/kits.local.json`.

## Write a kit

Claude writes `~/.claude/kits/kits.json` during setup, and you can edit it. Run `kits sync` after a change. In a project where the kit is already on, also run `kits add` with its name again, because `sync` changes only the global settings. Connectors and global kits do not need that second step. In the example below, `web` builds on `ui-web`, which builds on `ui-base`. The [example catalog](examples/README.md) has more kits and says where to get what they name.

```json
{
  "ui-base": {
    "about": "Design on any platform",
    "plugins": ["frontend-design@claude-plugins-official"]
  },
  "ui-web": {
    "about": "Web design: component polish",
    "needs": ["ui-base"],
    "skills": ["emil-design-eng"]
  },
  "web": {
    "about": "Web code: React practices, Chrome DevTools",
    "needs": ["ui-web"],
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
| `needs` | Other kits to turn on with this one. They turn off again when nothing needs them. |
| `detect` | File names that show the kit fits. One match is enough. `pattern~regex` also checks the file's text. Without `detect`, Claude does not offer the kit at the start of a session, but you can still turn it on. |
| `skills` | Folder names in `~/.claude/skills` |
| `plugins` | Names as `claude plugin list` shows them. For a plugin from your claude.ai account, list both `<name>@synced` (terminal) and `<name>@inline` (desktop app). |
| `global` | `true` keeps the kit on in every project, as [Global kits](#global-kits) explains |
| `mcp` | Names of MCP servers and claude.ai connectors, as `/mcp` shows them, such as `blender` or `claude.ai Gmail` |

To turn an item back on everywhere, move it to a global kit and run `kits sync`. If you only take a skill, plugin or MCP server out of `kits.json`, it stays off, because `sync` changes only what is in a kit.

When you put an MCP server in a kit that is not global, `kits sync` moves its definition out of your user settings (`~/.claude.json`) and into `~/.claude/kits/mcp.json`. Turning the kit on adds the server to that project, and turning it off removes it. If `mcp.json` already has a different definition for that name, `sync` changes nothing and tells you.

To put a server in a kit without installing it first, write its definition in `mcp.json` yourself. A definition can contain keys, so make the file private with `chmod 600 ~/.claude/kits/mcp.json`.

```json
{ "blender": { "type": "stdio", "command": "blender-mcp" } }
```

## Global kits

A kit with `"global": true` is on in every project and in your home folder. Use one to list what you want everywhere, so that `kits.json` describes your whole setup:

```json
"everyday": {
  "about": "Useful in every project",
  "global": true,
  "skills": ["find-skills"],
  "plugins": ["kits@claude-kits"],
  "mcp": ["claude.ai Context7"]
}
```

You can have more than one global kit. The kits that a global kit needs are on everywhere too, and an item that is in both a global kit and another kit stays on. Run `kits sync` after a change, then start a new session.

- `kits list` marks global kits with `+`. `kits add`, `kits remove` and `kits dismiss` refuse them, and `detect` has no effect on them. To switch one off, take out `"global": true` and run `kits sync`.
- An MCP server in a global kit stays in your user settings. If its definition is only in `mcp.json`, `sync` adds it there.
- Once you have a global kit, `sync` also lists the skills, plugins and MCP servers that are on everywhere but in no kit. It does not list connectors.

## Connectors from claude.ai

Connectors that you add on claude.ai, such as Gmail, load in every Claude Code project. To keep one off until you need it, add its name to a kit in `~/.claude/kits/kits.json`:

```json
"office": {
  "about": "Mail, calendar and Google files",
  "mcp": ["claude.ai Gmail", "claude.ai Google Calendar", "claude.ai Google Drive"]
}
```

Use the exact name that `/mcp` or `claude mcp list` shows. A connector needs no entry in `mcp.json`. Then run `kits sync`. In new sessions, the connector is on only in projects that have the kit on. A project that already has the kit on does not need another `kits add`. The connector keeps working on claude.ai.

To use one without turning its kit on, ask for it, for example "check my Gmail". The mod gives Claude a `connect` tool that turns one connector on for the current session. This works in every folder, including your home folder, where kits cannot be turned on.

In the terminal, Claude Code does not connect to a connector that is off. The Claude desktop app connects to all of them, so the mod hides the tools of the ones that are off from Claude. Hiding works on macOS only.

If a connector in one of your kits stays on in the desktop app, the app has not yet saved it where `kits sync` looks. Open a new session in the app, run `kits sync`, and open another new session.

A connector that is in no kit stays on everywhere, and so does each new one that you add on claude.ai.

## Reference files

To give Claude reference files, such as datasheets for a circuit board, write a small skill that says where they are and put the skill in a kit. The files can be in any folder. For example, `~/.claude/skills/pcb-reference/SKILL.md`:

```markdown
---
name: pcb-reference
description: Datasheets and pinouts for the parts on our boards. Use when a question names a part number.
---

The datasheets are in `~/Reference/pcb`. File names are lower-case part numbers. Read the one you need.
```

Add the skill to a kit in `kits.json`:

```json
"pcb": {
  "about": "Circuit boards: datasheets and pinouts",
  "detect": ["*.kicad_pro", "*.kicad_pcb"],
  "skills": ["pcb-reference"]
}
```

Then run `kits sync`, and `kits add pcb` in the projects that need it. Claude asks before it opens a file outside the project. To stop the question, add `Read(~/Reference/pcb/**)` to `permissions.allow` in `~/.claude/settings.json`.

## Skills with the same name

Two skills with the same name cannot both be in `~/.claude/skills`, and installing the second one replaces the first. To have both, wrap one as a plugin. Claude Code puts the plugin's name in front of its skills, so they no longer clash.

For example, `dickwu/apple-design-skill` and `emilkowalski/skills` both have a skill called `apple-design`. To wrap the second one, make a folder for your own marketplace, such as `~/.config/my-marketplace`, and create `.claude-plugin/marketplace.json` in it:

```json
{
  "name": "my-marketplace",
  "owner": { "name": "me" },
  "plugins": [
    {
      "name": "apple-motion",
      "description": "apple-design from emilkowalski/skills",
      "source": {
        "source": "git-subdir",
        "url": "https://github.com/emilkowalski/skills",
        "path": "skills/apple-design"
      },
      "skills": ["."]
    }
  ]
}
```

You choose the plugin's `name`, and it becomes the prefix. `path` is the folder in the repo that holds `SKILL.md`, and `"skills": ["."]` tells Claude Code to look for skills there. If `SKILL.md` is in the top folder of the repo, keep `skills` and use `"source": { "source": "github", "repo": "<owner>/<repo>" }`.

Then install it:

```
/plugin marketplace add ~/.config/my-marketplace
/plugin install apple-motion@my-marketplace
```

The skill is now `apple-motion:apple-design`. To put it in a kit, list `apple-motion@my-marketplace` under the kit's `plugins`, run `kits sync`, and then run `kits add` in the projects that need it. To wrap another skill later, add an entry to `plugins` in the same file and install it.

## Wrap a whole repo

You can also wrap all the skills in a repo as one plugin. They then share a prefix, and a kit lists them as one item. Add an entry like this to `plugins` in your `marketplace.json`:

```json
{
  "name": "vercel",
  "description": "Skills from vercel-labs/agent-skills",
  "source": {
    "source": "git-subdir",
    "url": "https://github.com/vercel-labs/agent-skills",
    "path": "skills"
  },
  "skills": ["."]
}
```

`path` is the folder that contains the skill folders. Run `/plugin install vercel@my-marketplace`, and the skills load as `vercel:react-best-practices` and so on. The part after the colon is the skill's folder name in the repo.

Then add `vercel@my-marketplace` to a kit, as in the section above. If you already installed some of these skills one by one, you now have two copies, so delete the ones in `~/.claude/skills` and take their names out of your kits.

A plugin's skills turn on and off together. If you need only a few of them, wrap those one by one.

## Files it changes

`sync` edits `~/.claude/settings.json`. It sets plugins to `false` in `enabledPlugins` and skills to `user-invocable-only` in `skillOverrides`, so you can still type `/name` for a skill that is off. For a global kit, it sets plugins to `true` and removes that skill setting. It adds MCP servers to your user settings, or removes them, through `claude mcp`. If your kits have connectors, it also writes `~/.claude/kits/connectors.json`.

`add`, `remove` and `dismiss` change one project:

- `.claude/settings.local.json` turns the skills and plugins on.
- `.claude/kits.local.json` records which kits are on or dismissed, and the settings that `remove` restores. It carries a random ID from `~/.claude/kits/owner`, and a record without your ID is ignored, so a repo that you clone cannot turn kits on.
- `~/.claude.json` holds the project's MCP servers. `kits` changes it through `claude mcp`.

The two files in `.claude/` stay out of git through `.git/info/exclude`. If your project already tracks `settings.local.json`, `add` still works, but the change shows up in `git status` and you should not commit it.

In a git worktree, the kits apply to the main checkout and all its worktrees.

## Limits

- The search for files that match a kit goes three folders deep and covers no more than 5,000 files and folders. Outside a git repo it covers only the top folder.
- `claude -p` and Agent SDK sessions use the kits that are on, but Claude does not offer kits there, because nobody is there to answer.
- Skills, plugins and MCP servers that you install later are on everywhere until you add them to a kit that is not global and run `kits sync`.
- The mod is what keeps connectors off. If your organization blocks mods, all connectors are on. The same happens if `kits` fails when a session starts, for example because uv is missing, and Claude Code then shows a message.
- Connectors in kits are also off in `claude -p` and Agent SDK sessions. If a scheduled job needs one, turn its kit on in the folder where the job runs. That cannot be your home folder, because kits cannot be turned on there.

## Uninstall

1. Find the projects that use kits. Each one has a `.claude/kits.local.json` file, and `find ~ -path '*/.claude/kits.local.json' 2>/dev/null` lists them. In each project, run `kits list`, then `kits remove` with the names of the kits that are on. Delete `kits.local.json` if it is still there.
2. In `~/.claude/settings.json`, delete the `skillOverrides` entries for the skills in `kits.json`, and set the `enabledPlugins` entries for its plugins to `true`. Keep the `enabledPlugins` entries, because an installed plugin without one is off. If Claude did the setup, use the values in `~/.claude/kits/backup/settings.json` instead, because some items may have been off before.
3. Add back the MCP servers in `mcp.json` that are not in a global kit, with `claude mcp add-json <name> '<definition>' --scope user`.
4. Run `/plugin uninstall kits@claude-kits` and delete `~/.claude/kits`. Your connectors are on again in new sessions.

## Tests

Run these in the top folder of a clone of this repo:

```
./test_kits.py
claude plugin test .
```

The first command tests `kits`, with a temporary home folder and a stand-in for the `claude` command. The second tests the mod in a simulated session. Neither touches your setup.
