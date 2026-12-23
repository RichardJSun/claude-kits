# Example catalog

[`kits.json`](kits.json) shows how kits can build on each other. The design kits are layers: `ui-web` and `ui-mobile` need `ui-base`, and `ui-ios` needs `ui-mobile`. The code kits sit on top, so turning on `web` also turns on `ui-web` and `ui-base`.

A kit does not install anything. Add the kits you want to your `~/.claude/kits/kits.json`, together with the kits in their `needs`. Then install the skills and plugins that they name, and run `kits sync`. It lists the names that are not installed. Install those too, or take them out of the kit.

## Skills

Install a skill with `npx skills@latest add <source> --skill <name> -g`. The source is a GitHub repo, as `owner/repo`. The `-g` installs it for all projects. When the skill is in a kit in your `kits.json`, run `kits sync` to switch it off until the kit is on.

Before you install a skill, look in `~/.claude/skills`. If you already have a different skill with the same name, the install command replaces it. To keep both, see ["Skills with the same name"](../README.md#skills-with-the-same-name).

| Skill | Source |
| --- | --- |
| `ui-ux-pro-max` | `nextlevelbuilder/ui-ux-pro-max-skill` |
| `ui-research`, `break-ui`, `emil-design-eng` | `emilkowalski/skills` |
| `apple-design` | `dickwu/apple-design-skill` |
| `swiftui-expert-skill` | `AvdLee/SwiftUI-Agent-Skill` |
| `vercel-react-best-practices`, `vercel-composition-patterns`, `vercel-react-native-skills` | `vercel-labs/agent-skills` |

## Plugins

Install a plugin with `/plugin install <name>@<marketplace>`. Add its marketplace first with `/plugin marketplace add <source>`.

| Marketplace | Source |
| --- | --- |
| `claude-plugins-official` | `anthropics/claude-plugins-official` |
| `impeccable` | `pbakaus/impeccable` |
| `taste-skill` | `Leonxlnx/taste-skill` |
| `liquid-glass-skills` | `haider-nawaz/liquid-glass-skill` |

The `blender` kit names an MCP server, such as [the one from Blender's developers](https://projects.blender.org/lab/blender_mcp). Its definition goes in `~/.claude/kits/mcp.json`, as "Write a kit" in the [main README](../README.md#write-a-kit) explains.
