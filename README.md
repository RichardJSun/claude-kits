# claude-kits

Keep specialist Claude Code skills, plugins, MCP servers and claude.ai connectors installed but switched off, and turn groups of them on per project.

Claude Code loads every enabled skill, plugin and MCP server in every project. It also loads the connectors from your claude.ai account, such as Gmail. The [skill list has a budget](https://code.claude.com/docs/en/skills) of 1% of the context window. When the list is over budget, Claude Code drops the descriptions of the skills you use least, and Claude is then less likely to pick them. A Swift project does not need your React skills in that list. MCP servers and connectors add their tool names and instructions to every session. In one setup, 37 connectors took about 19,000 tokens.

A kit is a named group, such as `web` or `ios`. When you start Claude in a project whose files match a kit, Claude offers to turn it on. If you say yes, the kit applies to that project only. You can also make a [global kit](#global-kits), which is on in every project, or [share kits in a repo](#share-kits-in-a-repo) with the people who work in it.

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
- A [mod](https://code.claude.com/docs/en/plugins/mods/overview), which is a plugin part that changes how Claude Code itself works, reloads plugins after Claude turns a kit on or off. It also runs `kits` when a session starts, to find out which connectors to keep off.

Start a new session and ask Claude: "Load the project-kits skill and sort my setup into kits."

Claude lists what you have installed and proposes which items stay on everywhere and which go into kits. When you agree, it backs up your settings and MCP server definitions to `~/.claude/kits/backup/`, writes your kits to `~/.claude/kits/kits.json`, and switches everything in them off, except in global kits. Start a new session afterwards. From then on, Claude offers the kits that match each project you open.

## Use

Tell Claude what you want, for example "turn on the web kit", and it runs these commands for you.

| Command | What it does |
| --- | --- |
| `kits list` | Shows your kits, and the [repo kits](#share-kits-in-a-repo) that you turned on in this project. `*` marks the ones that are on in this project, and `+` marks global kits. |
| `kits detect` | Shows the kits that match the files in this project, then the kits that it cannot detect, because they name no files |
| `kits add web` | Turns a kit on for this project |
| `kits remove web` | Turns it off and restores the settings that this project had before |
| `kits dismiss web` | Stops the offer for this project; without a kit name, stops every offer in this project |
| `kits sync` | Applies your changes to `~/.claude/kits/kits.json`. It switches what is in a kit off, except in projects that have the kit on, and switches what is in a [global kit](#global-kits) on. It does the same for repo kits. |
| `kits share web` | Offers your kit to everyone who works in this repo, as a repo kit |
| `kits add repo:web` | Turns on a repo kit for this project |

The plugin does not add `kits` to your shell. To type the commands yourself, clone this repo and link the file into a folder on your `PATH`, for example with `ln -s "$PWD/kits" ~/.local/bin/kits`. Otherwise, ask Claude to run them.

When a change takes effect:

- **Claude turns a kit on:** its skills and connectors are ready at once. Its plugins and MCP servers are ready when Claude's reply ends, because the mod then runs `/reload-plugins`. In a long conversation, Claude Code can ask you to confirm by typing `/reload-plugins --force`.
- **You run `kits` yourself, or your organization blocks mods:** run `/reload-plugins` for plugins and MCP servers, and start a new session for connectors.
- **You turn a kit off:** its skills go at once, and its plugins go at the next `/reload-plugins`, which the mod runs if Claude turned the kit off. Its MCP servers and connectors stay until you start a new session.

To undo a `dismiss`, delete the `dismissed` entry in the project's `.claude/kits.local.json`.

## Write a kit

Claude writes `~/.claude/kits/kits.json` during setup, and you can edit it. In the example below, `web` builds on `ui-web`, which builds on `ui-base`. The [example catalog](examples/README.md) has more kits and says where to get what they name.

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
| `plugins` | Names as `claude plugin list` shows them. Some plugins can come from your claude.ai account. For one of those, list both `<name>@synced` (terminal) and `<name>@inline` (desktop app). |
| `global` | `true` keeps the kit on in every project, as [Global kits](#global-kits) explains |
| `mcp` | Names of MCP servers and claude.ai connectors, as `/mcp` shows them, such as `blender` or `claude.ai Gmail` |

Run `kits sync` after a change. It also updates the projects that have the kit on. It finds them in the list of projects that Claude Code keeps, so if you moved a project, open it in Claude Code first. If you changed or deleted something that a kit added to a project, `sync` leaves it that way. To get it back, run `kits add` with the kit's name there.

To turn an item back on everywhere, move it to a global kit and run `kits sync`. If you only take a skill, plugin or MCP server out of `kits.json`, it stays off, because `sync` changes only what is in a kit. A connector is different. It is on everywhere when no kit lists it.

When you put an MCP server in a kit that is not global, `kits sync` moves its definition out of your user settings (`~/.claude.json`) and into `~/.claude/kits/mcp.json`. Turning the kit on adds the server to that project, and turning it off removes it, even if you edited it there. If `mcp.json` already has a different definition for that name, `sync` leaves the server where it is and tells you. Delete the definition that you do not want, and run `kits sync` again. If you change a definition in `mcp.json` later, `kits sync` updates the projects that have the kit on.

To put a server in a kit without installing it first, write its definition in `mcp.json` yourself. A definition can contain API keys, so make the file private with `chmod 600 ~/.claude/kits/mcp.json`.

```json
{ "blender": { "type": "stdio", "command": "blender-mcp" } }
```

## Global kits

A kit with `"global": true` is on in every project. It is also the only kind that is on in your home folder, which does not count as a project. Use one to list what you want everywhere, so that `kits.json` describes your whole setup:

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

- `kits add`, `kits remove` and `kits dismiss` refuse them, and `detect` has no effect on them. To switch one off, take out `"global": true` and run `kits sync`.
- An MCP server in a global kit stays in your user settings. If its definition is only in `mcp.json`, `sync` adds it to your user settings.
- Once you have a global kit, `sync` also lists the skills, plugins and MCP servers that are on everywhere but in no kit. It does not list connectors.

## Share kits in a repo

A repo can offer kits to the people who work in it. These are repo kits, and their names start with `repo:`. Each person needs this plugin to use them.

### Offer a kit

Run `kits share web` in the project, and commit the file that it writes, `.claude/kits.json`. The file lists what is in `web` and in the kits that it needs, and where to install each item from. If the file already has a kit with that name, `share` adds your items to it. To take something out, edit the file. A connector is listed by its name, and each person adds it on claude.ai.

`kits share` leaves these out:

- Skills and plugins that `kits` finds no source for, such as a skill that you wrote. Other people could not install them. Commit such a skill to `.claude/skills` in the repo.
- MCP servers, because a definition can contain API keys. Put them in the repo's [`.mcp.json`](https://code.claude.com/docs/en/mcp), and write API keys as `${NAME}`, so that each person sets their own.
- `detect` and `global`, because a repo kit is only for this repo.

The name of a repo kit can have one to three words of letters and digits, with hyphens between them, and up to 30 characters. If the name of your kit does not fit, `share` changes nothing and tells you.

### Use a repo kit

When you start Claude in the repo and something in a repo kit is off or not installed, Claude offers the kit. Before you say yes, ask Claude what is in it, or read `.claude/kits.json`. A skill can contain scripts, and a plugin can run commands on your computer.

- **Yes:** Claude runs `kits add repo:web`. This turns the kit on in this project only, and prints the commands that install what is missing. Claude runs those too, and then `kits sync`, which keeps the new items off in your other projects. Items that you already had on everywhere stay on.
- **No:** Claude runs `kits dismiss repo:web`, and does not offer the kit in this project again.

To turn the kit off later, run `kits remove repo:web`. What you installed for it stays installed, but is off in this project too.

`repo:web` stays separate from a `web` kit of your own. `kits` saves a copy of the repo kit in `~/.claude/kits/repos.json` and uses only that copy, so a `git pull` turns nothing on or off. If the repo adds something to the kit, Claude offers it again. If the repo takes something out, your copy keeps it. To get the repo's current version, run `kits add repo:web` again. You also need to do that if you move the project to another folder.

## Which folders a kit covers

| Where you turn it on | What it covers |
| --- | --- |
| A git repo | The whole repo, from whichever folder in it you start Claude. The packages of a monorepo cannot have different kits. |
| A git worktree | The main checkout and all its worktrees |
| A git submodule | The submodule only. A kit in the parent repo does not cover its submodules. If you make a git worktree from a submodule, turn the kit on there too. |
| A folder without git | That folder only, not the folders in it, because without git, Claude Code reads a project's local settings only from the folder that you start it in. To cover the folders in it too, run `git init`. |

## Update skills and plugins

All projects use the same installed copy of a skill or plugin, so an update reaches every project that has its kit on. Kits do not store versions, so two people who use the same repo kit can have different versions of what is in it.

- `npx skills@latest update -g` updates the skills that you installed with `npx skills`, including the ones that are off.
- `claude plugin update <name>@<marketplace>` updates a plugin. Claude Code can also do this by itself. To see or change that for a marketplace, run `/plugin` and open **Marketplaces**.

## Connectors from claude.ai

Connectors that you add on claude.ai, such as Gmail, load in every Claude Code project. To keep one off until you need it, add its name to a kit in `~/.claude/kits/kits.json`, next to your other kits:

```json
"office": {
  "about": "Mail, calendar and Google files",
  "mcp": ["claude.ai Gmail", "claude.ai Google Calendar", "claude.ai Google Drive"]
}
```

Use the exact name that `/mcp` or `claude mcp list` shows. Then run `kits sync`, and run `kits add office` in the projects that need the kit. In new sessions, the connector is on only in those projects. It keeps working on claude.ai.

To use one without turning its kit on, ask for it, for example "check my Gmail". The plugin's mod gives Claude a `connect` tool that turns one connector on for the current session. This works in every folder, including your home folder.

In the terminal, Claude Code does not connect to a connector that is off. The Claude desktop app connects to all of them, so the mod hides the tools of the ones that are off from Claude. This works on macOS only. On other systems, all connectors stay on in the desktop app.

The app saves the list of your connectors when you open a session, and `kits sync` reads that list. If a connector in one of your kits stays on in the app, open a new session there, run `kits sync`, and open another new session.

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

You choose the plugin's `name`, and it becomes the prefix. `path` is the folder in the repo that holds `SKILL.md`, and `"skills": ["."]` tells Claude Code to look for skills there. If `SKILL.md` is in the top folder of the repo, keep the `"skills": ["."]` line and use `"source": { "source": "github", "repo": "<owner>/<repo>" }`.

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

`sync` edits `~/.claude/settings.json`. It sets plugins to `false` in `enabledPlugins` and skills to `user-invocable-only` in `skillOverrides`, so you can still type `/name` for a skill that is off. For a global kit, it sets plugins to `true` and removes that skill setting. It adds MCP servers to `~/.claude.json`, or removes them, through `claude mcp`, and it saves the definitions that it removes in `~/.claude/kits/mcp.json`. If your kits have connectors, it writes `~/.claude/kits/connectors.json`, which tells the mod which tools to hide in the desktop app. When a kit has changed, it also changes the files below in the projects that have the kit on.

`add`, `remove` and `dismiss` change one project:

- `.claude/settings.local.json` turns the skills and plugins on.
- `.claude/kits.local.json` records which kits are on or dismissed, what `kits` added, and the settings that `remove` restores. It carries a random ID from `~/.claude/kits/owner`, and a record without your ID is ignored, so a repo that you clone cannot turn kits on.
- `~/.claude.json` holds the project's MCP servers. `kits` changes it through `claude mcp`.
- `~/.claude/kits/repos.json` holds the copies of the repo kits that you turned on.

`settings.local.json` and `kits.local.json` stay out of git through `.git/info/exclude`. If your project already tracks `settings.local.json`, `add` still works, but the change shows up in `git status` and you should not commit it.

`kits share` writes `.claude/kits.json`, which is meant to be committed.

`kits` does not use a symbolic link that leads from these project files to a place outside the project. If `.claude` is such a link, you cannot turn kits on there.

## Limits

- The search for files that match a kit goes three folders deep and covers no more than 5,000 files and folders. It includes submodules, so Claude can offer a kit in the parent repo that fits only a submodule. Outside a git repo it covers only the top folder.
- `claude -p` and Agent SDK sessions use the kits that are on, but Claude does not offer kits there, because nobody is there to answer. If a scheduled job needs a skill, plugin or connector that is in a kit, turn the kit on in the folder where the job runs. In your home folder, only global kits are on.
- Skills, plugins and MCP servers that you install later are on everywhere until you add them to a kit that is not global and run `kits sync`.
- The mod keeps connectors off. If your organization blocks mods, all connectors are on. The same happens if `kits` fails when a session starts, for example because uv is missing, and Claude Code then shows a message.
- In the desktop app, keeping connectors off works on macOS only.

## Uninstall

1. Turn your skills and plugins on again. In `~/.claude/settings.json`, delete the `skillOverrides` entries for the skills in `~/.claude/kits/kits.json` and `~/.claude/kits/repos.json`, and set the `enabledPlugins` entries for their plugins to `true`. Keep the `enabledPlugins` entries, because an installed plugin without one is off. If something was off before you used kits, leave it off. If Claude did the setup, `~/.claude/kits/backup/settings.json` has the old values.
2. Add your MCP servers again. `kits sync` moved the ones in your kits out of `~/.claude.json`. For each server in `~/.claude/kits/mcp.json` that is not in a global kit, run `claude mcp add-json <name> '<definition>' --scope user`.
3. Ask Claude to turn the kits off in your projects, or do it yourself. `find ~ -path '*/.claude/kits.local.json' 2>/dev/null` lists the projects. In each one, run `kits list`, then `kits remove` with the names of the kits marked `*`. If `.claude/kits.local.json` is still there, it holds only your dismissed offers, so delete it.
4. Run `/plugin uninstall kits@claude-kits`. Delete `~/.claude/kits`, and the link to `kits` if you made one. Your connectors are on again in new sessions.

## Tests

Run these in the top folder of a clone of this repo:

```
./test_kits.py
claude plugin test .
```

The first command tests `kits`, with a temporary home folder and a stand-in for the `claude` command. The second tests the mod in a simulated session. Neither touches your setup.
