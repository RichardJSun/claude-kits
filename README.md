# claude-kits

Keep specialist Claude Code skills, plugins and MCP servers installed but switched off, and turn groups of them on per project.

Claude Code loads every enabled skill, plugin and MCP server in every project. The [skill list has a budget](https://code.claude.com/docs/en/skills) of 1% of the context window. When the list is over budget, Claude Code drops the descriptions of the skills you use least, and Claude is then less likely to pick them. A Swift project does not need your React skills in that list.

A kit is a named group, such as `web` or `ios`. When you start Claude in a project whose files match a kit, Claude offers to turn it on. If you say yes, the kit applies to that project only.

When no kit matches a project that uses a specialist stack, such as a game engine or a PCB tool, Claude offers to look for skills that fit and make a new kit from them. The search uses `npx`, so it needs Node.

## Install

You need macOS or Linux, git 2.31 or later, and [uv](https://docs.astral.sh/uv/), which runs the `kits` command.

```
/plugin marketplace add RichardJSun/claude-kits
/plugin install kits@claude-kits
```

The plugin has four parts: a `kits` command, a `project-kits` skill that teaches Claude to use it, a hook that checks at the start of each session whether the project's files match a kit, so that Claude can offer it, and a [mod](https://code.claude.com/docs/en/plugins/mods/overview) that reloads plugins after Claude turns a kit on or off.

Start a new session and ask Claude: "Load the project-kits skill and sort my setup into kits."

Claude lists what you have installed and proposes which items stay on everywhere and which go into kits. When you agree, it backs up your settings and MCP server definitions to `~/.claude/kits/backup/`, writes your kits to `~/.claude/kits/kits.json`, and switches everything in them off. Start a new session afterwards. From then on, Claude offers the kits that match each project you open.

## Use

Tell Claude what you want, for example "turn on the web kit", and it runs these commands for you.

| Command | What it does |
| --- | --- |
| `kits list` | Shows every kit and which ones are on in this project |
| `kits detect` | Shows the kits that match the files in this project, then the kits that have no `detect` patterns |
| `kits add web` | Turns a kit on for this project |
| `kits remove web` | Turns it off and restores the settings that this project had before |
| `kits dismiss web` | Stops the offer for this project; without a kit name, stops every offer in this project |
| `kits sync` | Switches the skills and plugins in `kits.json` off globally; projects that have a kit on keep it. MCP servers work differently, as "Write a kit" explains. |

The plugin does not add `kits` to your shell. To type the commands yourself, clone this repo and link the file into a folder on your `PATH`, for example with `ln -s "$PWD/kits" ~/.local/bin/kits`. Otherwise, ask Claude to run them.

When Claude turns a kit on or off, its skills change at once. Plugins and added MCP servers change when Claude's reply ends, because the mod then runs `/reload-plugins`. In a long conversation, Claude Code can ask you to confirm by typing `/reload-plugins --force`. If you run `kits` yourself, or your organization blocks mods, run `/reload-plugins` yourself. An MCP server that you turn off keeps running in open sessions until you start a new one.

To undo a `dismiss`, delete the `dismissed` entry in the project's `.claude/kits.local.json`.

## Write a kit

Claude writes `~/.claude/kits/kits.json` during setup, and you can edit it. Run `kits sync` after a change. In a project where the kit is already on, also run `kits add` with its name again, because `sync` changes only the global settings. In the example below, `web` builds on `ui-web`, which builds on `ui-base`. The [example catalog](examples/README.md) has more kits and says where to get what they name.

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
| `mcp` | Names of servers in `~/.claude/kits/mcp.json` |

For an MCP server, the definition moves out of Claude Code's own settings and into `~/.claude/kits/mcp.json`. Turning the kit on adds the server to that project, and turning it off removes it. This is because Claude Code has no setting that switches a server off everywhere and still lets one project turn it on.

The setup does this for the servers that you put in kits. To move one later, add its name to a kit's `mcp` list and its definition to `mcp.json`:

```json
{ "blender": { "type": "stdio", "command": "blender-mcp" } }
```

Then remove the original with `claude mcp remove blender --scope user`. A definition can contain keys, so make the file private with `chmod 600 ~/.claude/kits/mcp.json`.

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

`sync` edits `~/.claude/settings.json`. It sets plugins to `false` in `enabledPlugins` and skills to `user-invocable-only` in `skillOverrides`, so you can still type `/name` for a skill that is off.

`add`, `remove` and `dismiss` change one project:

- `.claude/settings.local.json` turns the skills and plugins on.
- `.claude/kits.local.json` records which kits are on or dismissed, and the settings that `remove` restores. It carries a random ID from `~/.claude/kits/owner`, and a record without your ID is ignored, so a repo that you clone cannot turn kits on.
- `~/.claude.json` holds the project's MCP servers. `kits` changes it through `claude mcp`.

The two files in `.claude/` stay out of git through `.git/info/exclude`. If your project already tracks `settings.local.json`, `add` still works, but the change shows up in `git status` and you should not commit it.

In a git worktree, the kits apply to the main checkout and all its worktrees.

## Limits

- The search for files that match a kit goes three folders deep and covers no more than 5,000 files and folders. Outside a git repo it covers only the top folder.
- `claude -p` and Agent SDK sessions use the kits that are on, but Claude does not offer kits there, because nobody is there to answer.
- Skills and plugins that you install later are on everywhere until you add them to a kit and run `kits sync`. For an MCP server, follow the steps in "Write a kit".
- Kits do not cover the connectors from your claude.ai account, such as Gmail. They load in every project. To block one in every project, add `{ "serverName": "claude.ai Gmail" }` to `deniedMcpServers` in `~/.claude/settings.json`, with the name that `/mcp` shows. A project cannot turn it on again. To turn one off in a single project, use `/mcp`.

## Uninstall

1. Find the projects that use kits. Each one has a `.claude/kits.local.json` file, and `find ~ -path '*/.claude/kits.local.json' 2>/dev/null` lists them. In each project, run `kits list`, then `kits remove` with the names of the kits that are on. Delete `kits.local.json` if it is still there.
2. In `~/.claude/settings.json`, delete the `skillOverrides` entries for the skills in `kits.json`, and set the `enabledPlugins` entries for its plugins to `true`. A plugin without an entry is off. If Claude did the setup, `~/.claude/kits/backup/` shows the values from before.
3. Add back the MCP servers in `mcp.json` with `claude mcp add-json <name> '<definition>' --scope user`.
4. Run `/plugin uninstall kits@claude-kits` and delete `~/.claude/kits`.

## Tests

Run these in the top folder of a clone of this repo:

```
./test_kits.py
claude plugin test .
```

The first command tests `kits`, with a temporary home folder and a stand-in for the `claude` command. The second tests the mod in a simulated session. Neither touches your setup.
