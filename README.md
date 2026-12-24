# claude-kits

Keep specialist Claude Code skills, plugins, MCP servers, claude.ai connectors and rules installed but switched off, and turn groups of them on per project.

Claude Code loads every enabled skill, plugin and MCP server in every project. It also loads the connectors from your claude.ai account, such as Gmail. The [skill list has a budget](https://code.claude.com/docs/en/skills) of 1% of the context window. When the list is over budget, Claude Code drops the descriptions of the skills you use least, and Claude is then less likely to pick them. A Swift project does not need your React skills in that list. MCP servers and connectors add their tool names and instructions to every session. In one setup, 37 connectors took about 19,000 tokens. Your own rules, the files in `~/.claude/rules`, load in full in every session, unless you limit them to certain files.

A kit is a named group, such as `web` or `ios`. When you start Claude in a project whose files match a kit, Claude offers to turn it on. If you say yes, the kit applies to that project only. You can also make a [global kit](#global-kits), which is on in every project, or [share kits in a repo](#share-kits-in-a-repo) with the people who work in it.

When no kit matches a project that uses a specialist stack, such as a game engine or a PCB tool, Claude offers to look for skills that fit and make a new kit from them. The search uses `npx`, so it needs Node.

## Install

You need macOS or Linux, a current version of Claude Code (this plugin was tested with 2.1.355), git 2.31 or later, and [uv](https://docs.astral.sh/uv/), which runs the `kits` command.

```
/plugin marketplace add RichardJSun/claude-kits
/plugin install kits@claude-kits
```

The plugin has four parts:

- The `kits` command turns kits on and off.
- The `project-kits` skill teaches Claude to use the command.
- A hook checks at the start of each session whether the project's files match a kit, so that Claude can offer it.
- A [mod](https://code.claude.com/docs/en/plugins/mods/overview), which is a plugin part that changes how Claude Code itself works, reloads plugins after Claude turns a kit on or off in the terminal. It also runs `kits` when a session starts, to find out which connectors to keep off and which [rules](#rules) to load.

Start a new session and ask Claude: "Load the project-kits skill and sort my setup into kits."

Claude lists what you have installed and proposes which items stay on everywhere and which go into kits. When you agree, it backs up your settings, MCP server definitions and rules to `~/.claude/kits/backup/`, writes your kits to `~/.claude/kits/kits.json`, and switches everything in them off, except in global kits. Start a new session afterwards. From then on, Claude offers the kits that match each project you open.

## Use

Tell Claude what you want, for example "turn on the web kit", and it runs these commands for you.

| Command | What it does |
| --- | --- |
| `kits list` | Shows your kits, and the [repo kits](#share-kits-in-a-repo) that you turned on in this project. `*` marks the ones that are on in this project, and `+` marks global kits. |
| `kits detect` | Shows the kits that match the files in this project, then the kits that it cannot detect, because they name no files |
| `kits add web` | Turns a kit on for this project |
| `kits remove web` | Turns it off and restores the settings that this project had before |
| `kits dismiss web` | Stops the offer for this project; without a kit name, stops every offer in this project |
| `kits sync` | Applies your changes to `~/.claude/kits/kits.json`. It switches what is in a kit off, except in projects that have the kit on, and switches what is in a [global kit](#global-kits) on. It also switches off what is in a repo kit, except the items that were on everywhere before you turned that kit on. |
| `kits share web` | Offers your kit to everyone who works in this repo, as a repo kit |
| `kits add repo:web` | Turns on a repo kit for this project |

The plugin does not add `kits` to your shell. To type the commands yourself, clone this repo and link the file into a folder on your `PATH`, for example with `ln -s "$PWD/kits" ~/.local/bin/kits`. Otherwise, ask Claude to run them.

When a change takes effect in an open session:

| Part of the kit | Claude runs `kits` | You run `kits` yourself |
| --- | --- | --- |
| Skills | At once | At once |
| Plugins | In the terminal: when Claude's reply ends. In the desktop app: after `/reload-plugins`. | After `/reload-plugins` |
| MCP servers | On: at the same time as plugins. Off: in a new session. | On: after `/reload-plugins`. Off: in a new session. |
| Connectors | On: at once. Off: in a new session. | In a new session |
| Rules | From your next message | In a new session |

In the terminal, the mod runs `/reload-plugins` for you when Claude runs `kits`. In a long conversation, Claude Code can ask you to confirm by typing `/reload-plugins --force`. In the desktop app, Claude Code does not let a mod run this command, so Claude asks you to type it. If your organization blocks mods, plugins and MCP servers change as the last column says, all connectors are always on, and the rules in kits do not load.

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
| `detect` | File names that show the kit fits, with `*` for any text. One match is enough. `pattern~regex` also checks the file's text. Without `detect`, Claude does not offer the kit at the start of a session, but you can still turn it on. |
| `skills` | Folder names in `~/.claude/skills` |
| `plugins` | Names as `claude plugin list` shows them. Some plugins can come from your claude.ai account. For one of those, list both `<name>@synced` (terminal) and `<name>@inline` (desktop app). |
| `global` | `true` keeps the kit on in every project, as [Global kits](#global-kits) explains |
| `mcp` | Names of MCP servers and claude.ai connectors, as `/mcp` shows them, such as `blender` or `claude.ai Gmail` |
| `rules` | Names of rule files, without `.md`, as [Rules](#rules) explains |

Run `kits sync` after a change. It also updates the projects that have the kit on. It finds them in the list of projects that Claude Code keeps, so if you moved a project, open it in Claude Code first. If you changed or deleted something that a kit added to a project, `sync` leaves it that way. To get it back, run `kits add` with the kit's name in that project.

To turn an item back on everywhere, move it to a global kit and run `kits sync`. If you only take a skill, plugin, MCP server or rule out of `kits.json`, it stays off, because `sync` changes only what is in a kit. A connector is different. It is on everywhere when no kit lists it.

When you put an MCP server in a kit that is not global, `kits sync` moves its definition out of your user settings (`~/.claude.json`) and into `~/.claude/kits/mcp.json`. Turning the kit on adds the server to that project, and turning it off removes it, even if you edited it there. In worktrees of a bare repo or a submodule, an edited server stays on. See [Which folders a kit covers](#which-folders-a-kit-covers). If `mcp.json` already has a different definition for that name, `sync` leaves the server where it is and tells you. Delete the definition that you do not want, and run `kits sync` again. If you change a definition in `mcp.json` later, `kits sync` updates the projects that have the kit on.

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
- The file of a rule in a global kit belongs in `~/.claude/rules`. If it is in `~/.claude/kits/rules`, `sync` moves it.
- Once you have a global kit, `sync` also lists the skills, plugins, MCP servers and rules that are on everywhere but in no kit. It does not list connectors.

## Share kits in a repo

A repo can offer kits to the people who work in it. These are repo kits, and their names start with `repo:`. Each person needs this plugin to use them.

### Offer a kit

Run `kits share web` in the project, and commit the file that it writes, `.claude/kits.json`. The file lists what is in `web` and in the kits that it needs, and where to install each item from. If the file already has a kit with that name, `share` adds your items to it. To take something out, edit the file. A connector is listed by its name, and each person adds it on claude.ai.

`kits share` leaves these out:

- Skills and plugins that `kits` finds no source for, such as a skill that you wrote. Other people could not install them. Commit such a skill to `.claude/skills` in the repo.
- MCP servers, because a definition can contain API keys. Put them in the repo's [`.mcp.json`](https://code.claude.com/docs/en/mcp), and write API keys as `${NAME}`, so that each person sets their own.
- Rules, because a repo has its own place for them. To share one, copy its file to `.claude/rules` in the repo. It then loads for everyone who works there, with or without this plugin.
- `detect` and `global`, because a repo kit is only for this repo.

The name of a repo kit can have one to three words of letters and digits, with hyphens between them, and up to 30 characters. If the name of your kit does not fit, `share` changes nothing and tells you.

### Use a repo kit

When you start Claude in the repo and something in a repo kit is off or not installed, Claude offers the kit. Before you say yes, ask Claude what is in it, or read `.claude/kits.json`. A skill can contain scripts, and a plugin can run commands on your computer.

- **Yes:** Claude runs `kits add repo:web`. This turns the kit on in this project only, and prints the commands that install what is missing. Claude runs those too, and then `kits sync`, which keeps the new items off in your other projects. Items that you already had on everywhere stay on. If you already have a skill or plugin with the same name from another source, `kits add` tells you, and the project uses the one that you have.
- **No:** Claude runs `kits dismiss repo:web`, and does not offer the kit in this project again.

To turn the kit off later, run `kits remove repo:web`. What you installed for it stays installed, but is off in this project too.

`repo:web` stays separate from a `web` kit of your own. `kits` saves a copy of the repo kit in `~/.claude/kits/repos.json` and uses only that copy, so a `git pull` turns nothing on or off. If the repo adds something to the kit, Claude offers it again. If the repo takes something out, your copy keeps it. To get the repo's current version, run `kits add repo:web` again. You also need to do that if you move the project to another folder.

## Which folders a kit covers

| Where you turn it on | What it covers |
| --- | --- |
| A git repo | The whole repo, from whichever folder in it you start Claude. The packages of a monorepo cannot have different kits. |
| A git worktree | The main checkout and all its worktrees |
| A git worktree of a bare repo | That worktree only. It shares its MCP servers with the other worktrees, as explained below the table. |
| A git submodule | The submodule only. A kit in the parent repo does not cover its submodules. If you make a git worktree from a submodule, turn the kit on in that worktree too. |
| A folder without git | That folder only, not the folders in it, because without git, Claude Code reads a project's local settings only from the folder that you start it in. To cover the folders in it too, run `git init` in that folder. |

Worktrees of a bare repo, and worktrees made from a submodule, share their MCP servers:

- Claude Code keeps one list of servers for all worktrees of the same bare repo or submodule. A server that a kit turns on in one worktree is on in the others too. For a bare repo, the bare repo's own folder uses that list too. For a submodule, the submodule's own folder has a separate list.
- `kits remove` turns the server off once no kit in any of these worktrees needs it. If one does, `kits remove` names that worktree.
- If you move a worktree with `git worktree move`, it keeps its servers. If you move it in another way, the servers are off there, because Claude Code then gives the worktree a separate, empty list. To turn them on again, run `kits add` in the worktree with a kit that is already on. `kits sync` does it too, once you have opened Claude Code in the worktree.
- After you delete a worktree with `git worktree remove`, run `kits sync` in any folder. It turns off the servers that only that worktree needed.
- If you deleted the folder in another way, `kits` cannot tell whether it is gone, moved or on a disconnected disk, so it leaves the servers on. To tell git that it is gone:
  1. Run `git worktree prune --dry-run --verbose` in the repo. It lists the worktrees that git would drop, which can include ones that you moved or that are on a disconnected disk.
  2. If the list has a worktree that you still use, do not go on. Connect its disk, or run `git worktree repair` in the folder that you moved it to, and check the list again.
  3. Run `git worktree prune`, and then `kits sync`.
- In these worktrees, `kits` leaves a server on if you added or changed it yourself. `kits remove` then prints a `claude mcp remove` command, which turns the server off for all of these worktrees.

### Update from version 0.4.3 or older

This is only for worktrees of a bare repo or a submodule. Up to version 0.4.3, `kits` could record a server that you had added yourself as its own. Newer versions do not trust those records, so they leave these servers on. The first `kits sync` prints the `claude mcp remove` command for each of them.

If you deleted a worktree before that first `kits sync`, or moved it without `git worktree move`, no command is printed for its servers. To find them, run `claude mcp list` in another worktree of the repo. To remove one, run `claude mcp remove <name> --scope local` there.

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

## Rules

A [rule](https://code.claude.com/docs/en/memory#organize-rules-with-claude/rules/) is a Markdown file with instructions for Claude. Claude Code loads each file in `~/.claude/rules` in every project. To load one only where a kit is on, add its file name, without `.md`, to the kit:

```json
"reversing": {
  "about": "Reverse engineering",
  "detect": ["*.i64"],
  "rules": ["check-findings"]
}
```

Then run `kits sync`, and `kits add reversing` in the projects that need it. `sync` moves `~/.claude/rules/check-findings.md` to `~/.claude/kits/rules/check-findings.md`, where Claude Code does not load it by itself. You can also write a new rule in `~/.claude/kits/rules`. In a project where the kit is on, the plugin's mod gives the rule to Claude together with your other rules. Subagents get it too, except the ones that Claude Code starts without your instruction files, such as Explore and Plan. An edit to the file reaches every project in new sessions. To check that a rule loads, ask Claude which rule files it has.

- For a rule in a subfolder, include the folder in the name, such as `writing/reports`.
- Two things do not work in a rule in `~/.claude/kits/rules`: the `paths` field, which limits a rule to certain files, and importing another file with `@`. If a rule needs one of these, keep it in `~/.claude/rules`, or put it in the project's `.claude/rules`.
- `sync` does not move a rule if the file or its subfolder is a symbolic link, if the file is not UTF-8 text, or if `~/.claude/rules` and `~/.claude/kits/rules` have different files with that name. It tells you why. Fix that, or delete the file that you do not want, and run `kits sync` again. Until then, a rule in `~/.claude/rules` stays on everywhere.
- If your whole `~/.claude/rules` folder is a link, for example to a dotfiles repo, `sync` moves the rule out of the folder that it leads to.
- A rule in a [global kit](#global-kits) stays in `~/.claude/rules`, and works like any other rule there.

Use a rule for something that Claude must always know in that kind of project. If Claude needs it only for some tasks, write a skill, because Claude reads a skill only when a task needs it.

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

`sync` edits `~/.claude/settings.json`. It sets plugins to `false` in `enabledPlugins` and skills to `user-invocable-only` in `skillOverrides`, so you can still type `/name` for a skill that is off. For a global kit, it sets plugins to `true` and removes that skill setting. It adds MCP servers to `~/.claude.json`, or removes them, through `claude mcp`, and it saves the definitions that it removes in `~/.claude/kits/mcp.json`. If your kits have connectors, it writes `~/.claude/kits/connectors.json`, which tells the mod which tools to hide in the desktop app. It moves the rules in your kits between `~/.claude/rules` and `~/.claude/kits/rules`. When a kit has changed, it also changes the files below in the projects that have the kit on.

`add`, `remove` and `dismiss` change one project:

- `.claude/settings.local.json` turns the skills and plugins on.
- `.claude/kits.local.json` records which kits are on or dismissed, what `kits` added, and the settings that `remove` restores. It carries a random ID from `~/.claude/kits/owner`, and a record without your ID is ignored, so a repo that you clone cannot turn kits on.
- `~/.claude.json` holds the project's MCP servers. `kits` changes it through `claude mcp`.
- `~/.claude/kits/repos.json` holds the copies of the repo kits that you turned on.
- `~/.claude/kits/shared.json` records the MCP servers that `kits` added in worktrees of a bare repo or a submodule, and which worktrees need them. `sync` changes it too.
- An empty file named `kits` in the git folder marks each of those worktrees, for example `site.git/worktrees/main/kits`. Git deletes the file together with the worktree. When it is missing, `kits` knows that the worktree is gone.
- After the last worktree of a submodule is gone, `sync` makes an empty worktree, turns the servers off in it, and deletes it again. Claude Code can turn them off only from a worktree. If `kits` is stopped at that moment, a worktree whose name starts with `kits-tmp-` can stay in `git worktree list`. To delete it, run `git worktree remove --force` with its path.

`settings.local.json` and `kits.local.json` stay out of git through `.git/info/exclude`. If your project already tracks `settings.local.json`, `add` still works, but the change shows up in `git status` and you should not commit it.

`kits share` writes `.claude/kits.json`, which is meant to be committed.

`kits` does not use a symbolic link that leads from these project files to a place outside the project. If `.claude` is such a link, you cannot turn kits on there.

## Limits

- To find the kits that match a project, `kits` searches three folders deep, and no more than 5,000 files and folders. Outside a git repo, it searches only the top folder. If a matching file is further away, Claude does not offer the kit, but you can turn it on yourself. The search includes submodules, so a file in a submodule can make Claude offer a kit for the parent repo. For a [`detect` entry](#write-a-kit) with a regex, `kits` reads the first million characters of a file.
- `claude -p` and Agent SDK sessions use the kits that are on, but Claude does not offer kits there, because nobody is there to answer. If a scheduled job needs a skill, plugin or connector that is in a kit, turn the kit on in the folder where the job runs. If the job runs in your home folder, put the item in a [global kit](#global-kits), because no other kit can be on there.
- Skills, plugins, MCP servers and rules that you add later are on everywhere until you add them to a kit that is not global and run `kits sync`.
- The plugin's [mod](#install) keeps the connectors in your kits off and loads the rules in kits. If your organization blocks mods, all connectors are on and the rules in kits do not load. The same happens if `kits` fails when a session starts, for example because uv is missing, and Claude Code then shows a message.
- In the desktop app, keeping connectors off works on macOS only.

## Uninstall

1. Turn your skills and plugins on again. In `~/.claude/settings.json`, delete the `skillOverrides` entries for the skills in `~/.claude/kits/kits.json` and `~/.claude/kits/repos.json`, and set the `enabledPlugins` entries for their plugins to `true`. Keep the `enabledPlugins` entries, because an installed plugin without one is off. If something was off before you used kits, leave it off. If Claude did the setup, `~/.claude/kits/backup/settings.json` has the old values.
2. Add your MCP servers again. `kits sync` moved the ones in your kits out of `~/.claude.json`. For each server in `~/.claude/kits/mcp.json` that is not in a global kit, run `claude mcp add-json <name> '<definition>' --scope user`.
3. Move the files in `~/.claude/kits/rules` back to `~/.claude/rules`.
4. Ask Claude to turn the kits off in your projects, or do it yourself. `find ~ -path '*/.claude/kits.local.json' 2>/dev/null` lists the projects. In each one, run `kits list`, then `kits remove` with the names of the kits marked `*`. If `.claude/kits.local.json` is still there, it holds only your dismissed offers, so delete it.
5. Run `/plugin uninstall kits@claude-kits`. Check that steps 1 to 3 are done, because `~/.claude/kits` holds your backup, your MCP server definitions and your rules. Then delete that folder, and the link to `kits` if you made one. Your connectors are on again in new sessions.

## Tests

Run these in the top folder of a clone of this repo:

```
./test_kits.py
claude plugin test .
```

The first command tests `kits`, with a temporary home folder and a stand-in for the `claude` command. The second tests the mod in a simulated session. Neither touches your setup.
