# Run this through the `kits` launcher beside it.
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""Turn groups of Claude Code skills, plugins and MCP servers on per project.

kits list              every kit, and which are on here
kits detect            kits whose detect patterns match a file in this project
kits add <kit>...      turn kits on for this project
kits remove <kit>...   turn kits off for this project
kits dismiss [<kit>...]  stop suggesting these kits for this project, or any kit if you name none
kits sync              switch everything in kits.json off globally, except global kits, and report names that are not installed
kits held              claude.ai connectors that are in a kit but off here, as JSON for the mod
kits hook              SessionStart hook: suggest kits that match and are not on, or a new kit if none match
"""
import fcntl, fnmatch, json, os, re, secrets, subprocess, sys, tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("kits")
HOME = Path.home()
CONFIG = Path(os.environ.get("CLAUDE_CONFIG_DIR") or HOME / ".claude").resolve()
CLAUDE_JSON = (CONFIG if os.environ.get("CLAUDE_CONFIG_DIR") else HOME) / ".claude.json"
# The user's own files. They stay outside the plugin folder, which every plugin update replaces.
CATALOG = CONFIG / "kits/kits.json"
MCP = CONFIG / "kits/mcp.json"
# A random ID that marks the records we wrote, so that a record shipped inside someone else's repo is ignored.
OWNER = CONFIG / "kits/owner"
# {connector name: the ID that the Claude desktop app uses as its server name}
CONNECTOR_IDS = CONFIG / "kits/connectors.json"
DESKTOP_SESSIONS = HOME / "Library/Application Support/Claude/claude-code-sessions"
CONNECTOR = "claude.ai "  # how Claude Code starts the name of a connector from the user's claude.ai account
SETTINGS = ".claude/settings.local.json"
# What kits did in this project: {"on": [kit], "dismissed": [kit], "servers": [MCP server we added],
# "previous": {settings block: {item: the value before we turned it on, or null}}}
RECORD = ".claude/kits.local.json"
# settings block: (key in kits.json, value that turns an item on)
BLOCKS = {"skillOverrides": ("skills", "on"), "enabledPlugins": ("plugins", True)}
SKIP = {"node_modules", "Pods", "DerivedData", "build", "dist", "target", "vendor", "venv", "Carthage"}
MAX_DEPTH, MAX_ENTRIES = 3, 5000


def load(path):
    return json.loads(path.read_text()) if path.exists() else {}


def save(path, data, private=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o777 if path.exists() and not private else 0o600
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name)
    with os.fdopen(fd, "w") as f:
        f.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    os.chmod(tmp, mode)
    try:
        os.replace(tmp, path)
    except OSError:  # the sandbox can protect this file but not its folder
        os.unlink(tmp)
        raise


def load_record(root):
    path = root / RECORD
    # A cloned repo can ship this file. One that we wrote is small, and is not a link to another project's record.
    record = {} if path.is_symlink() or path.exists() and path.stat().st_size > 100_000 else load(path)
    if not isinstance(record, dict) or not OWNER.exists() or record.get("owner") != OWNER.read_text():
        record = {}
    return {"on": [], "dismissed": [], "servers": [], "previous": {}, **record}


def save_record(root, record):
    if any(v for k, v in record.items() if k != "owner"):
        if not OWNER.exists():
            OWNER.write_text(secrets.token_hex(16))
            OWNER.chmod(0o600)
        save(root / RECORD, {**record, "owner": OWNER.read_text()})
    else:
        (root / RECORD).unlink(missing_ok=True)


def with_needs(kits, names):
    """These kits, plus every kit they need, directly or through another kit."""
    out, queue = set(), list(names)
    while queue:
        name = queue.pop()
        if name in kits and name not in out:
            out.add(name)
            queue += kits[name].get("needs", [])
    return out


def everywhere(kits):
    return with_needs(kits, [name for name, kit in kits.items() if kit.get("global")])


def connectors(kits, names):
    return {m for k in with_needs(kits, names) for m in kits[k].get("mcp", []) if m.startswith(CONNECTOR)}


def desktop_connector_ids():
    """Read from the app's session records, the only place that has both the names and the IDs. The newest list wins."""
    for path in sorted(DESKTOP_SESSIONS.glob("*/*/local_*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        servers = load(path).get("remoteMcpServersConfig")
        if servers:
            return {CONNECTOR + s["name"]: s["uuid"] for s in servers}
    return {}


def git(root, *args):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def find_roots():
    """The folder to scan, and the folder whose settings apply. They differ in a git worktree:
    Claude Code reads the main checkout's local settings and MCP servers there."""
    cwd = Path(os.environ.get("KITS_PROJECT") or Path.cwd())
    checkout = Path(git(cwd, "rev-parse", "--show-toplevel") or cwd).resolve()
    common = git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    main = Path(common).resolve().parent if common and Path(common).name == ".git" else checkout
    return checkout, main


def files(root):
    # Outside a git repo the folder may just hold other projects, so look at its top level only.
    max_depth = MAX_DEPTH if git(root, "rev-parse", "--git-dir") else 0
    out, queue = [], [(root, 0)]
    while queue and len(out) < MAX_ENTRIES:
        folder, depth = queue.pop(0)
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name)
        except OSError:
            continue
        for e in entries:
            out.append(Path(e.path))
            if e.is_dir(follow_symlinks=False) and depth < max_depth and e.name not in SKIP and not e.name.startswith("."):
                queue.append((Path(e.path), depth + 1))
    return out


def matches(path, pattern, text):
    if not fnmatch.fnmatch(path.name, pattern):
        return False
    try:
        return not text or bool(re.search(text, path.read_text(errors="ignore")))
    except OSError:  # a folder, or a file we may not read
        return False


def detect(root, kits):
    found = files(root)
    hits = {}
    for name, kit in kits.items():
        for rule in kit.get("detect", []):
            pattern, _, text = rule.partition("~")
            match = next((p for p in found if matches(p, pattern, text)), None)
            if match:
                hits[name] = pattern  # not the file's name: Claude reads this, and the project chose that name
                break
    return hits


def keep_out_of_git(root):
    if git(root, "rev-parse", "--git-dir") is None:
        return
    for rel in (SETTINGS, RECORD):
        if git(root, "ls-files", rel):
            print(f"Warning: {rel} is tracked by git here, so this change shows up in git status.")
        elif not git(root, "check-ignore", rel):
            exclude = Path(root, git(root, "rev-parse", "--git-path", "info/exclude"))
            exclude.parent.mkdir(parents=True, exist_ok=True)
            with exclude.open("a") as f:
                f.write(f"\n{rel}\n")


def mcp(root, *args, scope="local"):
    r = subprocess.run(["claude", "mcp", *args, "--scope", scope], cwd=root, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"claude mcp {args[0]} {args[1]} failed: {(r.stderr or r.stdout).strip()}\n"
                 "The change is only partly made. Fix the problem and run the same command again.")


def same_server(a, b):
    """`claude mcp` adds the default type and empty fields to a definition, so those do not count."""
    a, b = ({k: v for k, v in d.items() if v not in ([], {}, "stdio")} for d in (a, b))
    return a == b


def change(root, kits, names, turn_on):
    record, settings, servers = load_record(root), load(root / SETTINGS), load(MCP)
    before = set(record["on"])
    on = (before | set(names) if turn_on else before - set(names)) & set(kits)

    def items(kit_names, key):
        return {i for k in with_needs(kits, kit_names) for i in kits[k].get(key, [])}

    def servers_of(kit_names):  # the mod connects the connectors, so `claude mcp` never sees them
        return items(kit_names, "mcp") - connectors(kits, kit_names)

    present = set(load(CLAUDE_JSON).get("projects", {}).get(str(root), {}).get("mcpServers", {}))
    to_add = servers_of(on) - present
    to_remove = (set(record["servers"]) - servers_of(on)) & present
    if to_add - set(servers):
        sys.exit(f"No definition in {MCP} for: {', '.join(sorted(to_add - set(servers)))}. Nothing was changed.")

    # Record first, so that a run that stops halfway can be repeated or undone.
    record["on"] = sorted(before | on)
    record["servers"] = sorted(set(record["servers"]) | to_add)
    for block, (key, _) in BLOCKS.items():
        previous = record["previous"].setdefault(block, {})
        for item in sorted(items(on, key) - set(previous)):
            previous[item] = settings.get(block, {}).get(item)
    keep_out_of_git(root)
    save_record(root, record)

    for block, (key, value) in BLOCKS.items():
        previous, values = record["previous"][block], settings.setdefault(block, {})
        for item in set(previous) - items(on, key):
            old = previous.pop(item)
            if values.get(item) != value:
                continue  # the user changed it after the kit turned it on
            if old is None:
                del values[item]
            else:
                values[item] = old
        asked_for = items(set(names) & on, key)
        for item in sorted(items(on, key)):
            if item in asked_for or item not in values:
                values[item] = value
        if not values:
            del settings[block]
    if settings != load(root / SETTINGS):
        save(root / SETTINGS, settings)
    for server in sorted(to_add):
        mcp(root, "add-json", server, json.dumps(servers[server]))
    for server in sorted(to_remove):
        mcp(root, "remove", server)

    record["on"] = sorted(on)
    record["dismissed"] = sorted(set(record["dismissed"]) - on)
    record["servers"] = sorted(set(record["servers"]) & servers_of(on))
    record["previous"] = {b: p for b, p in record["previous"].items() if p}
    save_record(root, record)

    active = with_needs(kits, on)
    print(f"{root}: kits on: {', '.join(sorted(active)) or 'none'}")
    if not turn_on and active & set(names):
        print(f"Still on, because another kit needs it: {', '.join(sorted(active & set(names)))}")
    if before - set(kits):
        print(f"No longer in kits.json, so turned off: {', '.join(sorted(before - set(kits)))}")
    changed = set(names) & set(kits)
    if items(changed, "plugins"):
        print("Plugins: run /reload-plugins. If a plugin's MCP server is still missing, start a new session.")
    if to_add:
        print(f"MCP servers ({', '.join(sorted(to_add))}): run /reload-plugins. If one is still missing, start a new session.")
    to_remove -= servers_of(everywhere(kits))
    if to_remove:
        print(f"MCP servers turned off ({', '.join(sorted(to_remove))}): they keep running in open sessions. Start a new session.")
    if turn_on and connectors(kits, changed):
        print(f"Connectors ({', '.join(sorted(connectors(kits, changed)))}): on. "
              "If no note says that they are connected, start a new session.")
    connectors_off = connectors(kits, changed) - connectors(kits, on | everywhere(kits))
    if connectors_off:
        print(f"Connectors turned off ({', '.join(sorted(connectors_off))}): they stay in open sessions. Start a new session.")
    if items(changed, "skills"):
        print("Personal skills: no reload needed.")


def sync(kits):
    path = CONFIG / "settings.json"
    settings = load(path)
    installed = load(CONFIG / "plugins/installed_plugins.json").get("plugins", {})
    definitions, user_servers = load(MCP), load(CLAUDE_JSON).get("mcpServers", {})
    stay_on = everywhere(kits)

    def items(kit_names, key):
        return {i for k in kit_names for i in kits[k].get(key, [])}

    overrides, plugins = settings.setdefault("skillOverrides", {}), settings.setdefault("enabledPlugins", {})
    missing = [n for kit in kits.values() for n in kit.get("needs", []) if n not in kits]
    for skill in sorted(items(kits, "skills")):
        if skill not in items(stay_on, "skills"):
            overrides[skill] = "user-invocable-only"
        elif overrides.get(skill) == "user-invocable-only":
            del overrides[skill]
        if not (CONFIG / "skills" / skill / "SKILL.md").exists():
            missing.append(skill)
    for plugin in sorted(items(kits, "plugins")):
        # @synced and @inline plugins come from the claude.ai account, and @builtin ones from Claude Code itself.
        is_installed = plugin in installed or plugin.endswith(("@synced", "@inline", "@builtin"))
        plugins[plugin] = is_installed and plugin in items(stay_on, "plugins")
        if not is_installed:
            missing.append(plugin)

    servers = items(kits, "mcp") - connectors(kits, kits)
    servers_on = servers & items(stay_on, "mcp")
    missing += sorted(servers - set(definitions) - set(user_servers))
    to_add = (servers_on - set(user_servers)) & set(definitions)
    extra = (servers - servers_on) & set(user_servers)
    to_save = extra - set(definitions)
    definitions.update({s: user_servers[s] for s in to_save})
    to_remove = {s for s in extra if same_server(user_servers[s], definitions[s])}

    for block in BLOCKS:
        if not settings[block]:
            del settings[block]
    save(path, settings)
    if connectors(kits, kits):
        save(CONNECTOR_IDS, {**load(CONNECTOR_IDS), **desktop_connector_ids()})
    if to_save:
        # Before the servers leave the user settings below. Private, because definitions can hold keys.
        save(MCP, definitions, private=True)
    for server in sorted(to_add):
        mcp(HOME, "add-json", server, json.dumps(definitions[server]), scope="user")
    for server in sorted(to_remove):
        mcp(HOME, "remove", server, scope="user")

    print("Global settings updated. They apply to new sessions.")
    if to_add:
        print(f"MCP servers turned on everywhere: {', '.join(sorted(to_add))}")
    if to_remove:
        print(f"MCP servers turned off everywhere: {', '.join(sorted(to_remove))}")
    if extra - to_remove:
        print(f"Still on everywhere, because the definition in user scope is not the one in {MCP}: "
              f"{', '.join(sorted(extra - to_remove))}")
    if missing:
        print(f"In kits.json but not installed (renamed or removed?): {', '.join(missing)}")
    if stay_on:  # someone who has a global kit wants kits.json to describe the whole setup
        skills = {p.parent.name for p in (CONFIG / "skills").glob("*/SKILL.md")} - set(overrides)
        unsorted = {"skills": skills - items(kits, "skills"),
                    "plugins": {p for p, is_on in plugins.items() if is_on} - items(kits, "plugins"),
                    "MCP servers": set(user_servers) - servers}
        for kind, names in unsorted.items():
            if names:
                print(f"On everywhere but in no kit, {kind}: {', '.join(sorted(names))}")


def main():
    cmd, names = (sys.argv[1] if len(sys.argv) > 1 else "help"), sys.argv[2:]
    kits = load(CATALOG)
    if not kits and cmd in ("list", "detect", "add", "remove", "dismiss", "sync"):
        sys.exit(f"No kits yet. Create {CATALOG} (example: {SCRIPT.parent / 'examples/kits.json'}), "
                 "or ask Claude to load the project-kits skill and sort your setup into kits.")
    if cmd == "sync":
        return sync(kits)
    checkout, root = find_roots()
    try:
        record = load_record(root)
    except Exception:
        if cmd != "held":
            raise
        record = {"on": []}  # a broken record can come with a cloned repo, and must not turn connectors on
    always = everywhere(kits)
    active = with_needs(kits, record["on"]) | always
    unknown = [n for n in names if n not in kits and not (cmd == "remove" and n in record["on"])]
    if unknown:
        sys.exit(f"unknown kit: {', '.join(unknown)}. Known: {', '.join(kits)}")
    fixed = [n for n in names if n in always and not (cmd == "remove" and n in record["on"])]
    if fixed:
        sys.exit(f"On in every project, because of a global kit: {', '.join(fixed)}. Nothing was changed. "
                 f"To change that, edit {CATALOG} and run `{SCRIPT} sync`.")
    if cmd == "list":
        for name, kit in kits.items():
            needs = f" (also turns on {', '.join(kit['needs'])})" if kit.get("needs") else ""
            print(f"{'+' if name in always else '*' if name in active else ' '} {name:13} {kit['about']}{needs}")
        print("\n* = on in", root)
        if always:
            print("+ = on in every project")
    elif cmd == "detect":
        for name, why in detect(checkout, kits).items():
            print(f"{name:13} {why}{'  (on)' if name in active else ''}")
        print("Never detected, choose by task:", ", ".join(k for k, v in kits.items() if not v.get("detect") and k not in always))
    elif cmd == "dismiss" or cmd in ("add", "remove") and names:
        if root in (HOME, CONFIG):
            sys.exit(f"{root} is your global setup, not a project. Run this inside a project.")
        with CATALOG.open() as lock:  # one change at a time, across sessions
            fcntl.flock(lock, fcntl.LOCK_EX)
            if cmd == "dismiss":
                record = load_record(root)
                record["dismissed"] = sorted(set(record["dismissed"]) | set(names or ["*"]))
                keep_out_of_git(root)
                save_record(root, record)
                print(f"{root}: will not suggest {', '.join(names) or 'any kit'}")
            else:
                change(root, kits, names, cmd == "add")
    elif cmd == "held":
        ids = load(CONNECTOR_IDS)
        print(json.dumps({name: ids.get(name) for name in sorted(connectors(kits, kits) - connectors(kits, active))}))
    elif cmd == "hook":
        # Headless runs (claude -p, Agent SDK) have nobody to answer the offer.
        if root in (HOME, CONFIG) or os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk"):
            return
        if "*" in record["dismissed"]:
            return
        detected = {k: v for k, v in detect(checkout, kits).items() if k not in always}
        if kits and not detected and active == always and git(checkout, "rev-parse", "HEAD"):
            print("No kit matches this project. A kit is a group of skills, plugins and MCP servers that the user keeps off "
                  "globally. If this project uses a specialist stack, tool or file format (a game engine, a CAD or PCB tool, "
                  "a data pipeline), end the reply that finishes your first task with one line: name it, and offer to look "
                  "for skills that fit and make a kit from them. If the user agrees, load the project-kits skill. If they "
                  f"say no, run `{SCRIPT} dismiss`. For a general-purpose project, do not mention kits.")
        hits = {k: v for k, v in detected.items() if k not in active and k not in record["dismissed"]}
        needed = with_needs(kits, [n for k in hits for n in kits[k].get("needs", [])])
        hits = {k: v for k, v in hits.items() if k not in needed}
        if hits:
            found = ", ".join(f"{k} (found {v})" for k, v in hits.items())
            print(f"Kits that match this project but are off: {found}. A kit is a group of skills, plugins and MCP servers "
                  "that the user keeps off globally. In your first reply, offer in one line to turn them on. If the user "
                  f"agrees, load the project-kits skill. If they say no, run `{SCRIPT} dismiss <kit>`. "
                  "No answer is not a no.")
    else:
        print(__doc__)


main()
