# Run this through the `kits` launcher beside it.
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""Turn groups of Claude Code skills, plugins, MCP servers and rules on per project.

kits list              every kit, and which are on here
kits detect            kits whose detect patterns match a file in this project
kits add <kit>...      turn kits on for this project
kits remove <kit>...   turn kits off for this project
kits dismiss [<kit>...]  stop suggesting these kits for this project, or any kit if you name none
kits sync              apply kits.json: its items are off globally, except global kits, and projects with kits on are updated
kits share <kit>...    write kits to this project's .claude/kits.json, for the people you share the repo with
kits add repo:<kit>    turn on a kit from this project's .claude/kits.json, for this project only
kits held              claude.ai connectors that are in a kit but off here, as JSON for the mod
kits rules             the rules of the kits that are on here, as JSON for the mod
kits hook              SessionStart hook: suggest kits that match and are not on, or a new kit if none match
"""
import contextlib, errno, fcntl, fnmatch, hashlib, json, os, re, secrets, shlex, shutil, stat, subprocess, sys, tempfile, unicodedata
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("kits")
HOME = Path.home()
CONFIG_PATH = Path(os.environ.get("CLAUDE_CONFIG_DIR") or HOME / ".claude")  # as Claude Code writes it, links included
CONFIG = CONFIG_PATH.resolve()
CLAUDE_JSON = (CONFIG if os.environ.get("CLAUDE_CONFIG_DIR") else HOME) / ".claude.json"
# The user's own files. They stay outside the plugin folder, which every plugin update replaces.
CATALOG = CONFIG / "kits/kits.json"
MCP = CONFIG / "kits/mcp.json"
# A rule in a kit is a file here, and the mod loads it where the kit is on. Claude Code itself loads the files in the
# second folder, in every project. `sync` moves a rule to the folder that fits its kit.
RULES, GLOBAL_RULES = CONFIG / "kits/rules", CONFIG / "rules"
# A random ID that marks the records we wrote, so that a record shipped inside someone else's repo is ignored.
OWNER = CONFIG / "kits/owner"
# {connector name: the ID that the Claude desktop app uses as its server name}
CONNECTOR_IDS = CONFIG / "kits/connectors.json"
DESKTOP_SESSIONS = HOME / "Library/Application Support/Claude/claude-code-sessions"
# Where `npx skills` and Claude Code note the source of each skill and marketplace.
SKILL_LOCK = HOME / ".agents/.skill-lock.json"
MARKETPLACES = CONFIG / "plugins/known_marketplaces.json"
CONNECTOR = "claude.ai "  # how Claude Code starts the name of a connector from the user's claude.ai account
SETTINGS = ".claude/settings.local.json"
# What kits did in this project: {"on": [kit], "dismissed": [kit], "servers": {MCP server we added: hash of its definition},
# "previous": {settings block: {item: the value before we turned it on, or null}}, "applied_to": this folder}.
# "applied_to" is null while a change is not finished. Another folder there means that the project was moved.
RECORD = ".claude/kits.local.json"
# The kits that a repo offers to everyone who works in it:
# {"kits": {name: kit}, "skills": {skill: its source}, "marketplaces": {marketplace: its source}}
TEAM = ".claude/kits.json"
# The repo kits that the user turned on, by project: {project: {"kits": {name: kit}, "on_everywhere": [item]}}. This copy
# counts, not the repo's file, so that a pull cannot turn anything on. `on_everywhere` lists the items that were on in
# every project before.
REPOS = CONFIG / "kits/repos.json"
# The MCP servers that worktrees share, by the git folder that they share them through. No other record counts for these:
# {git folder: {"servers": {server that kits added: hash of its definition}, "unfinished": {server that kits was adding when
# it stopped: [hash of each definition that is ours]}, "users": {worktree: [server that its kits need]}}}
# A worktree is named after its folder in <git folder>/worktrees, which stays the same when it moves. "" is the bare folder.
SHARED = CONFIG / "kits/shared.json"
# A file in that folder of a worktree that has kits on. It goes when git deletes the worktree, and not when the worktree is
# only out of reach. A new worktree with the same name does not have it.
USER_MARK = "kits"
TEMPORARY = "kits-tmp-"  # how the name of a worktree starts that kits makes for a moment. See folder_that_shares.
REPO = "repo:"  # how the names of repo kits start, so that they never mix with the user's own kits
# What the names and sources in that file may look like. Claude reads kit names before the user agrees to anything, so
# those are too short for a sentence. It runs commands made from the other names and the sources.
KIT_NAME = r"(?=.{1,30}$)[A-Za-z0-9]+(-[A-Za-z0-9]+){0,2}"
NAME = r"[A-Za-z0-9][\w.-]{0,63}"
SOURCE = r"(?=.{1,200}$)(https://|git@)?[A-Za-z0-9][\w.-]*([:/][\w.-]+)+"
CONNECTOR_NAME = r"claude\.ai [\w .&'()-]{1,60}"
UNKNOWN = "unknown source"  # does not fit SOURCE, so it never gets into a repo's file or a command
# settings block: (key in kits.json, value that turns an item on)
BLOCKS = {"skillOverrides": ("skills", "on"), "enabledPlugins": ("plugins", True)}
# How the names of plugins end that nobody installs: they come from the claude.ai account or from Claude Code itself.
SUPPLIED = ("@synced", "@inline", "@builtin")
SKIP = {"node_modules", "Pods", "DerivedData", "build", "dist", "target", "vendor", "venv", "Carthage"}
MAX_DEPTH, MAX_ENTRIES = 3, 5000
MAX_SHIPPED = 100_000  # bytes. `kits` ignores a larger file from a repo.
MAX_PATH = 5000  # letters


class BadFile(Exception):
    """A file that someone wrote by hand has a mistake. The message names the file."""


class NoObject(BadFile):
    """The file is JSON, but not an object."""


def load(path):
    try:  # Path.exists would be false for a file that we may not read, from Python 3.14 on
        data = json.loads(path.read_text())
    except (FileNotFoundError, NotADirectoryError):
        return {}
    except (ValueError, RecursionError) as error:
        raise BadFile(f"{path} is not valid JSON: {error}") from None
    if not isinstance(data, dict):
        raise NoObject(f"{path} must have its content between {{ and }}")
    return data


def load_objects(path, names=None):
    """A file in which these entries, or all of them, are objects too."""
    data = load(path)
    for name in data if names is None else names:
        if not isinstance(data.get(name, {}), dict):
            raise BadFile(f'{path} must have the content of "{name}" between {{ and }}')
    return data


def check_catalog(kits, cmd):
    """`sync` follows an edit of the file, so it refuses every mistake. Another command refuses only what it cannot do
    without, so that a mistake in one kit does not block the others."""
    for name, kit in kits.items():
        def refuse(problem):
            raise BadFile(f'{CATALOG} has a mistake in the kit "{name}": {problem}')

        if cmd in ("list", "share", "sync") and not isinstance(kit.get("about"), str):
            refuse('it needs an "about" text')
        if not isinstance(kit.get("global"), (bool, type(None))):
            refuse('"global" must be true or false')
        for key in ("needs", "detect", "skills", "plugins", "mcp", "rules"):
            if not isinstance(kit.get(key, []), list) or not all(isinstance(item, str) for item in kit.get(key, [])):
                refuse(f'"{key}" must be a list of names, such as ["one", "two"]')
        for rule in kit.get("detect", []) if cmd in ("detect", "hook", "sync") else []:
            try:
                re.compile(rule.partition("~")[2])
            except re.error as error:
                refuse(f"the regex in {json.dumps(rule)} does not work: {error}")


def as_text(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def save(path, data, private=False):
    """Replaces a link with a file. In a project that is right, because a cloned repo chose where the link leads."""
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o777 if path.exists() and not private else 0o600
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name)
    with os.fdopen(fd, "w") as f:
        f.write(as_text(data))
    os.chmod(tmp, mode)
    try:
        os.replace(tmp, path)
    except OSError:  # the sandbox can protect this file but not its folder
        os.unlink(tmp)
        raise


def save_own(path, data, private=False):
    """For the user's own files. If one is a link, for example into a dotfiles repo, the file that it leads to changes."""
    save(path.resolve(), data, private)


def load_shipped(root, name):
    """A file that a cloned repo can contain. Ours are small, and no link leads from them to another project."""
    path = root / name
    is_ours = path.is_file() and path.resolve().is_relative_to(root) and path.stat().st_size <= MAX_SHIPPED
    return load(path) if is_ours else {}


def refuse_links(root, *names):
    outside = [name for name in names if not (root / name).resolve().is_relative_to(root)]
    if outside:
        sys.exit(f"In {root}, a link leads from {' and '.join(outside)} to a place outside the project, so this would change "
                 "files there. Nothing was changed. Use a real .claude folder with real files.")


@contextlib.contextmanager
def locked():
    """One change at a time, across sessions."""
    CATALOG.parent.mkdir(parents=True, exist_ok=True)
    folder = os.open(CATALOG.parent, os.O_RDONLY)
    try:
        fcntl.flock(folder, fcntl.LOCK_EX)
        yield
    finally:
        os.close(folder)


def load_record(root):
    try:
        record = load_shipped(root, RECORD)
    except NoObject:  # from someone else's repo, because we never write this
        record = {}
    if not OWNER.exists() or record.get("owner") != OWNER.read_text():
        record = {}
    record = {"on": [], "dismissed": [], "servers": {}, "previous": {}, "applied_to": str(root), **record}
    if isinstance(record["servers"], list):  # written by version 0.2, without the hashes
        record["servers"] = dict.fromkeys(record["servers"])
    return record


def save_record(root, record):
    if any(record[k] for k in ("on", "dismissed", "servers", "previous")):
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


def leading(kits, names):
    """These kits without the ones that come along with another of them."""
    comes_with = {name: with_needs(kits, [name]) for name in names}
    return [n for n in names if not any(n in comes_with[m] and m not in comes_with[n] for m in names)]


def listed(kits, names, key):
    return {item for name in names for item in kits[name].get(key, [])}


def rule_file(folder, rule):
    return folder / f"{rule}.md"


def is_global_rule(rule):
    return rule_file(GLOBAL_RULES, rule).exists()


def read_rule(rule):
    """The text without the frontmatter, or None if there is no file in the kits folder or it is not UTF-8 text."""
    try:
        text = rule_file(RULES, rule).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    return re.sub(r"\A---[ \t]*\n(?:.*?\n)??---[ \t]*(?:\n|\Z)", "", text, flags=re.S)


def unreadable(rules):
    return sorted(r for r in rules if not is_global_rule(r) and read_rule(r) is None)


def is_personal(skill):
    return (CONFIG / "skills" / skill / "SKILL.md").exists()


def on_everywhere(kits, key, items):
    """Which of these skills or plugins are on in every project, apart from those that the next `sync` switches off."""
    settings = load_objects(CONFIG / "settings.json", BLOCKS)
    if key == "skills":
        overrides = settings.get("skillOverrides", {})
        on = {s for s in items if is_personal(s) and overrides.get(s, "on") in ("on", "name-only")}
    else:
        on = {p for p in items if settings.get("enabledPlugins", {}).get(p, p.endswith(SUPPLIED))}
    return on - (listed(kits, kits, key) - listed(kits, everywhere(kits), key))


def in_no_kit(kits):
    """What is installed and on everywhere without being in a kit. Connectors are not included."""
    found = {"skills": {p.parent.name for p in (CONFIG / "skills").glob("*/SKILL.md")},
             "plugins": set(load_objects(CONFIG / "settings.json", BLOCKS).get("enabledPlugins", {}))}
    on = {key: on_everywhere(kits, key, items) for key, items in found.items()}
    on["mcp"] = set(load(CLAUDE_JSON).get("mcpServers") or {})
    on["rules"] = {p.relative_to(GLOBAL_RULES).with_suffix("").as_posix() for p in GLOBAL_RULES.rglob("*.md")}
    return {key: items - listed(kits, kits, key) for key, items in on.items()}


def desktop_connector_ids():
    """Read from the app's session records, the only place that has both the names and the IDs. The newest list wins."""
    for path in sorted(DESKTOP_SESSIONS.glob("*/*/local_*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        with contextlib.suppress(BadFile, OSError):  # the app may be writing this one. An older one does too.
            servers = load(path).get("remoteMcpServersConfig")
            if servers:
                return {CONNECTOR + s["name"]: s["uuid"] for s in servers}
    return {}


def git(root, *args):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return r.stdout.removesuffix("\n") if r.returncode == 0 else None  # a folder name can end in a space


def find_roots(cwd):
    """The folder to scan, and the folder whose settings apply. They differ in a git worktree:
    Claude Code reads the main checkout's local settings and MCP servers there."""
    checkout = Path(git(cwd, "rev-parse", "--show-toplevel") or cwd).resolve()
    common = git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    main = Path(common).resolve().parent if common and Path(common).name == ".git" else checkout
    return composed(checkout), composed(main)


def composed(path):
    """macOS finds a folder whether an accent in its name is one character or two. Claude Code writes it as one, so we do
    too. On Linux, that can be another folder."""
    one = Path(unicodedata.normalize("NFC", str(path)))
    # os.path.exists is false in a folder that we may not read. Path.exists stops there.
    return one if os.path.exists(one) and os.path.exists(path) and one.samefile(path) else path


def read_path(file):
    """The line in a file in which git notes a path. The file can come from someone else's repo or archive, so it can also be
    a link to a device that never ends, or a text for Claude."""
    problem = "Not a file in which git notes a path"
    if not stat.S_ISREG(os.stat(file).st_mode):
        raise OSError(errno.EINVAL, problem, str(file))
    with open(file, errors="replace") as f:
        line = f.read(MAX_PATH).strip()
    if len(line) > MAX_PATH - 100 or re.search(r"[\x00-\x1f\x7f]", line):
        raise OSError(errno.EINVAL, problem, str(file))
    return line


def git_files(tree):
    """For a git worktree: its folder in the git folder, the git folder, and the place that git has noted for the worktree's
    .git file. git would follow links in these paths, and Claude Code does not. None for any other folder."""
    link = tree / ".git"
    if not os.path.isfile(link):
        return None
    own = Path(os.path.normpath(tree / read_path(link)[len("gitdir: "):]))
    if not os.path.isfile(own / "commondir"):
        return None
    common, noted = (Path(os.path.normpath(own / read_path(own / name))) for name in ("commondir", "gitdir"))
    if own.parent != common / "worktrees":  # git never does this
        return None
    refuse_linked_worktrees(common, own)
    return own, common, noted


def refuse_linked_worktrees(folder, *entries):
    """git makes real folders here. A link in someone else's archive would make us change files in another place."""
    for path in (folder / "worktrees", *entries):
        if path.is_symlink():
            raise BadFile(f"{path} is a symbolic link, so this would change files in another place. Use a real folder.")


def shared_entry(root):
    """Claude Code keeps one list of MCP servers for all worktrees of a bare repo or of a submodule. Returns the git folder
    that it is kept under, and the name of this worktree in SHARED. None for a project with a list of its own. That can be a
    copy of a worktree, or one that was moved without git, because git has noted another place for those."""
    found = git_files(root)
    if found:
        own, common, noted = found
        with contextlib.suppress(FileNotFoundError, NotADirectoryError):
            return (common, own.name) if noted.samefile(root / ".git") else None
        return None
    out = git(root, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir", "--is-bare-repository")
    own, common, is_bare = (out or "\n\n").split("\n")
    return (Path(common).resolve(), "") if own == common and is_bare == "true" and Path(common).samefile(root) else None


def entry_before_move(root):
    """What shared_entry gave before this worktree was moved without git. Claude Code has given it a list of its own since
    then. None if it was not moved, or if this is a copy."""
    found = git_files(root)
    if found:
        try:
            found[2].stat()
        except (FileNotFoundError, NotADirectoryError):
            return found[1], found[0].name
    return None


def servers_in(folder):
    return load(CLAUDE_JSON).get("projects", {}).get(unicodedata.normalize("NFC", str(folder)), {}).get("mcpServers") or {}


def worktrees(folder):
    """The folder of each worktree of this git folder, by its name in there. This reads git's files, because git refuses to
    list them in some places, such as the git folder of a deleted submodule."""
    out = {}
    with contextlib.suppress(OSError):
        for own in sorted((folder / "worktrees").iterdir()):
            with contextlib.suppress(OSError):
                out[own.name] = Path(os.path.normpath(own / read_path(own / "gitdir"))).parent
    return out


def load_shared():
    data = load(SHARED)
    for entry in data.values():
        parts = [entry.get(key, {}) for key in ("servers", "unfinished", "users")] if isinstance(entry, dict) else [None]
        if not all(isinstance(part, dict) for part in parts) or not all(
                isinstance(value, list) and all(isinstance(v, str) for v in value) for part in parts[1:] for value in part.values()):
            raise BadFile(f"{SHARED} does not have the structure that kits writes. Restore the file. If you cannot, delete it. "
                          "Then the MCP servers in worktrees that share them stay on until you remove them with `claude mcp remove`.")
    return data


def from_shared_list(tree, record):
    """The servers in this worktree's own record that were on in the shared list. Before git learned where the worktree is,
    it can have had a list of its own, and then its record is about that one."""
    return set(record["servers"]) - set(servers_in(tree))


def is_deleted(folder, user):
    """Whether git deleted this worktree. A worktree or repo that we cannot reach still exists."""
    try:
        return bool(user) and not (folder / "worktrees" / user / USER_MARK).lstat()
    except FileNotFoundError:
        return os.path.isfile(folder / "HEAD")
    except OSError:
        return False


class SharedServers:
    """What SHARED says about one git folder, compared with the MCP servers that are on there now. Call `use` for the
    project that changes, then `apply`. A server that is on and not in `ours` belongs to the user."""
    def __init__(self, folder, definitions):
        self.folder, self.definitions = folder, definitions
        data, self.present = load_shared(), servers_in(folder)
        entry = {"servers": {}, "unfinished": {}, "users": {}, **data.get(str(folder), {})}
        self.users = {user: set(names) for user, names in entry["users"].items() if not is_deleted(folder, user)}
        if str(folder) not in data:
            self.users.update(self.users_before_shared())
        self.added = set()
        self.ours = self.still_ours({**{s: [h] for s, h in entry["servers"].items()}, **entry["unfinished"]})
        self.unfinished = set(entry["unfinished"]) - set(self.present)

    def users_before_shared(self):
        """Version 0.4.3 noted in each worktree what its kits need. Whether kits added the server is not certain there."""
        users = {}
        for tree in [self.folder, *worktrees(self.folder).values()]:
            with contextlib.suppress(Exception):  # any content can be in a repo, and must not stop this project
                entry, record = shared_entry(tree), load_record(composed(tree.resolve()))
                if entry and entry[0] == self.folder and record["on"] and record["servers"]:
                    users[entry[1]] = from_shared_list(tree, record)
        return users

    def still_ours(self, hashes):
        """Those of these servers that are on with a definition from kits. The user can have changed or removed one."""
        on = {s: server_hash(d) for s, d in servers_in(self.folder).items() if s in hashes}
        return {s: h for s, h in on.items() if h in hashes[s]}

    def use(self, user, needed, asked_for, is_repair):
        """This worktree now needs these servers. One that it needed before and that is off was turned off by the user, so
        it stays off, unless the user asks for it or the last change stopped halfway."""
        before = self.users.get(user, set())
        self.added = {s for s in needed - set(self.present) if s in asked_for or is_repair or s not in before}
        self.users[user] = needed

    def places(self, server):
        """Where the kits are that need this server."""
        folders = {"": self.folder, **worktrees(self.folder)}
        return " and ".join(str(folders.get(user, user)) for user, names in sorted(self.users.items()) if server in names)

    @property
    def needed(self):
        return set().union(*self.users.values())

    @property
    def outdated(self):
        return {s for s in set(self.ours) & self.needed & set(self.definitions) if self.ours[s] != server_hash(self.definitions[s])}

    @property
    def to_add(self):
        return self.added | self.outdated | self.unfinished & self.needed & set(self.definitions)

    @property
    def to_remove(self):
        return set(self.ours) - self.needed

    def apply(self, root):
        """Runs `claude mcp` in this folder, which has to share the servers. SHARED is written first, so that a run that
        stops halfway can be repeated from any worktree."""
        to_add, outdated, to_remove = self.to_add, self.outdated, self.to_remove
        hashes = {s: [h] for s, h in self.ours.items()}
        hashes.update({s: [*hashes.get(s, []), server_hash(self.definitions[s])] for s in to_add})
        waiting = {s: [] for s in self.unfinished & self.needed}
        self.save({s: h[0] for s, h in hashes.items() if s not in to_add}, {**waiting, **{s: hashes[s] for s in to_add}})
        try:
            for server in sorted(to_remove | outdated):
                mcp(root, "remove", server)
            for server in sorted(to_add):
                mcp(root, "add-json", server, json.dumps(self.definitions[server]))
        finally:
            self.ours = self.still_ours(hashes)
            off = (set(waiting) | to_add) - set(servers_in(self.folder))
            self.save(self.ours, {s: [] for s in off})

    def save(self, servers, unfinished):
        before = load_shared()
        users = {user: sorted(names) for user, names in self.users.items() if names}
        for user in self.users:
            if user:
                mark = self.folder / "worktrees" / user / USER_MARK
                if user in users and not is_marked(mark):
                    mark.touch()
                elif user not in users:
                    mark.unlink(missing_ok=True)
        after = {}
        for folder, entry in before.items():
            is_same = folder != str(self.folder) and os.path.exists(folder) and self.folder.samefile(folder)
            if is_same:  # the folder's name has other upper and lower case now, and so has Claude Code's name for the list
                entry = {**entry, "users": {u: names for u, names in entry.get("users", {}).items() if u not in users}}
            after[folder] = entry
        after[str(self.folder)] = {"servers": servers, "unfinished": unfinished, "users": users}
        if not (servers or unfinished or users):
            del after[str(self.folder)]
        if after != before:
            save_own(SHARED, after)


def is_marked(mark):
    try:
        return bool(mark.lstat())  # `touch` would follow a link
    except FileNotFoundError:
        return False


@contextlib.contextmanager
def folder_that_shares(folder):
    """A folder in which `claude mcp` changes the servers kept under this git folder. If no worktree is left that can be
    used, that is an empty one that is deleted right after. It is made by hand, because `git worktree add` runs hooks, and
    fails in a repo without commits and in the git folder of a deleted submodule."""
    for tree in [folder, *worktrees(folder).values()]:
        with contextlib.suppress(OSError, BadFile):
            entry = shared_entry(tree)
            if entry and entry[0] == folder and os.access(tree, os.R_OK | os.X_OK):
                break
    else:
        tree = None
    if tree:
        yield tree
        return
    with tempfile.TemporaryDirectory(prefix=TEMPORARY) as path:
        tree = Path(path).resolve()
        own = folder / "worktrees" / tree.name
        try:
            own.mkdir(parents=True)
            (own / "commondir").write_text("../..\n")
            (own / "gitdir").write_text(f"{tree / '.git'}\n")
            (own / "HEAD").write_text((folder / "HEAD").read_text())
            (tree / ".git").write_text(f"gitdir: {own}\n")
            yield tree
        finally:
            delete_temporary(folder)


def delete_temporary(folder):
    """A run that was killed can also have left it."""
    for own in sorted((folder / "worktrees").glob(f"{TEMPORARY}*")):
        shutil.rmtree(own)
        with contextlib.suppress(OSError):  # the user's worktrees are in there too
            own.parent.rmdir()


def clean_folder(folder, definitions, gone=None):
    """Turns off the shared servers that only deleted worktrees needed, or the worktree `gone`."""
    refuse_linked_worktrees(folder)
    delete_temporary(folder)
    shared = SharedServers(folder, definitions)
    if gone in shared.users:
        shared.users[gone] = set()
    to_remove = shared.to_remove
    if to_remove | shared.to_add:
        with folder_that_shares(folder) as root:
            shared.apply(root)
    else:
        shared.save(shared.ours, {s: [] for s in shared.unfinished & shared.needed})
    if to_remove:
        print(f"{folder}: {turned_off(to_remove)}")


def clean_shared(kits):
    """Cleans up in every shared git folder that we can reach. Returns what failed."""
    definitions, failed = {s: d for s, d in load_definitions(kits).items() if isinstance(d, dict)}, []
    try:
        folders = [Path(folder) for folder in load_shared()]
    except (BadFile, OSError) as error:
        return [str(error)]
    for folder in folders:
        if os.path.isfile(folder / "HEAD"):  # else it was moved or deleted, or it is out of reach
            try:
                clean_folder(folder, definitions)
            except (OSError, SystemExit, BadFile) as error:
                failed.append(f"{folder}: {error}")
    return failed


def turned_off(servers):
    return f"MCP servers turned off ({', '.join(sorted(servers))}): they keep running in open sessions. Start a new session."


def how_to_remove(root, servers):
    commands = " and ".join(f"`claude mcp remove {shlex.quote(s)} --scope local`" for s in sorted(servers))
    return f"run {commands} in {root}"


def known_folders():
    """The projects that Claude Code was opened in. For a bare repo or a submodule's git folder, that is each worktree."""
    for folder in map(Path, load(CLAUDE_JSON).get("projects", {})):
        yield folder
        if os.path.isfile(folder / "HEAD"):  # false for a folder that we may not read. Path.is_file stops there.
            yield from readable_worktrees(folder)


def readable_worktrees(folder):
    """The worktrees that name this git folder too. A cloned repo can look like a git folder and name any path as its
    worktree, but it cannot contain a .git file. Claude reads what we print, so that never has such a path in it."""
    closed = 0
    for tree in worktrees(folder).values():
        try:
            (tree / ".git").stat()
            found = git_files(tree)
            if found and found[1].samefile(folder):
                yield tree
        except PermissionError:
            closed += 1
        except (OSError, BadFile):  # it was deleted or moved, or git did not make it
            pass
    if closed:
        print(f"Skipped worktrees that kits may not read: {closed}. `git worktree list` in {folder} shows all worktrees.")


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


MAX_TEXT = 1_000_000  # letters. A cloned repo can hold a huge file, or a link to a device that never ends.


def matches(path, pattern, text):
    if not fnmatch.fnmatch(path.name, pattern):
        return False
    if not text:
        return True
    try:
        if not path.is_file():  # a folder, or a link to a device
            return False
        with path.open(errors="ignore") as f:
            return bool(re.search(text, f.read(MAX_TEXT)))
    except OSError:  # a file we may not read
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
    """Returns a warning for each file that git tracks, because no ignore rule can hide those."""
    if git(root, "rev-parse", "--git-dir") is None:
        return []
    warnings = []
    for rel in (SETTINGS, RECORD):
        if git(root, "ls-files", rel):
            warnings.append(f"Warning: git tracks {root / rel}, so this change shows up in git status.")
        elif not git(root, "check-ignore", rel):
            exclude = Path(root, git(root, "rev-parse", "--git-path", "info/exclude"))
            exclude.parent.mkdir(parents=True, exist_ok=True)
            with exclude.open("a") as f:
                f.write(f"\n{rel}\n")
    return warnings


def mcp(root, *args, scope="local"):
    r = subprocess.run(["claude", "mcp", *args, "--scope", scope], cwd=root, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"claude mcp {args[0]} {args[1]} failed: {(r.stderr or r.stdout).strip()}\n"
                 "The change is only partly made. Fix the problem and run the same command again.")


def load_definitions(kits):
    """The content of MCP. The user can have a text in it that is no server, such as a comment."""
    return load_objects(MCP, listed(kits, kits, "mcp"))


def server_hash(definition):
    """`claude mcp` adds the default type and empty fields to a definition, so those do not count."""
    fields = {k: v for k, v in definition.items() if v not in ([], {}, "stdio")}
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


def record_to_change(root):
    """The project's record, if a change to the project would lose nothing."""
    refuse_links(root, SETTINGS, RECORD)
    record = load_record(root)
    own = [name for name in record["on"] if not name.startswith(REPO)]
    if own and not CATALOG.exists():
        sys.exit(f"{CATALOG} is missing, and {root} has kits from it on: {', '.join(own)}. Nothing was changed there. "
                 "Restore the file and run this again. If you deleted your kits on purpose, create the file with only {} in it.")
    return record


def change(root, kits, names, turn_on, repos=None):
    """Turns kits on or off in a project. Without names, it brings the kits that are on in line with kits.json, and keeps
    what the user changed or deleted by hand. `repos` is the new content of REPOS, saved once nothing can be refused."""
    record, settings = record_to_change(root), load_objects(root / SETTINGS, BLOCKS)
    servers = {s: d for s, d in load_definitions(kits).items() if isinstance(d, dict)}
    original = json.dumps(settings)
    before = set(record["on"])
    on = (before | set(names) if turn_on else before - set(names)) & set(kits)

    def items(kit_names, key):
        return {i for k in with_needs(kits, kit_names) for i in kits[k].get(key, [])}

    def servers_of(kit_names):  # the mod connects the connectors, so `claude mcp` never sees them
        return items(kit_names, "mcp") - connectors(kits, kit_names)

    # A change that was not finished, or a move to another folder, can also be why an item is missing. Then it comes back.
    is_repair = composed(Path(record["applied_to"] or "")) != root  # version 0.4.3 could write an accent as two characters
    known = {} if is_repair else record["previous"]
    known = {key: set(known.get(block, {})) for block, (key, _) in BLOCKS.items()}

    entry, needed = shared_entry(root), servers_of(on)
    if entry:
        shared, from_before = SharedServers(entry[0], servers), set(record["servers"])  # version 0.4.3 kept them there
        known_before = from_shared_list(root, record)
        present, record["servers"] = shared.present, {}
        needed_before = servers_of(before & set(kits)) | shared.users.get(entry[1], set()) | from_before
        if not is_repair:
            shared.users[entry[1]] = shared.users.get(entry[1], set()) | known_before
        # A moved worktree still has its name in SHARED. A record from another folder that is not in there says nothing here.
        shared.use(entry[1], needed, servers_of(set(names) & on), record["applied_to"] is None or is_repair and bool(from_before))
        to_add, outdated, to_remove = shared.to_add, shared.outdated, shared.to_remove
        in_use = (needed_before - needed) & set(present) & shared.needed
        not_ours = (needed_before - shared.needed) & set(present) - set(shared.ours)
        never_ours = from_before & needed & set(present) - set(shared.ours)
    else:
        present, in_use, not_ours, never_ours = servers_in(root), set(), set(), set()
        ours = set(record["servers"]) & set(present)
        outdated = {s for s in ours & needed & set(servers)
                    if record["servers"][s] == server_hash(present[s]) != server_hash(servers[s])}
        deleted = set() if is_repair else set(record["servers"]) - set(present) - servers_of(set(names) & on)
        to_add = needed - set(present) - deleted | outdated
        to_remove = ours - needed
    if to_add - set(servers):
        sys.exit(f"No definition in {MCP} for: {', '.join(sorted(to_add - set(servers)))}. Nothing was changed.")
    no_text = unreadable(items(set(names) & on, "rules"))
    if no_text:
        sys.exit(f"No readable text file in {RULES} for these rules: {', '.join(no_text)}. Nothing was changed.")

    # Record first, so that a run that stops halfway can be repeated or undone.
    record["on"], record["applied_to"] = sorted(before | on), None
    if not entry:
        unchanged = {s for s in ours & set(servers) if server_hash(present[s]) == server_hash(servers[s])}
        record["servers"].update({s: server_hash(servers[s]) for s in to_add | unchanged})
    for block, (key, _) in BLOCKS.items():
        previous = record["previous"].setdefault(block, {})
        for item in sorted(items(on, key) - set(previous)):
            previous[item] = settings.get(block, {}).get(item)
    warnings = keep_out_of_git(root)
    if repos is not None:
        save_own(REPOS, repos)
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
            if item in asked_for or item not in values and item not in known[key]:
                values[item] = value
        if not values:
            del settings[block]
    if settings != load(root / SETTINGS):
        save(root / SETTINGS, settings)
    if entry:
        shared.apply(root)
    else:
        for server in sorted(to_remove | outdated):
            mcp(root, "remove", server)
        for server in sorted(to_add):
            mcp(root, "add-json", server, json.dumps(servers[server]))
        moved = entry_before_move(root)
        if moved and str(moved[0]) in load_shared():
            clean_folder(moved[0], servers, gone=moved[1])

    record["on"], record["applied_to"] = sorted(on), str(root)
    record["dismissed"] = sorted(set(record["dismissed"]) - (set(names) & on))
    record["servers"] = {s: h for s, h in sorted(record["servers"].items()) if s in needed}
    record["previous"] = {b: p for b, p in record["previous"].items() if p}
    save_record(root, record)
    if never_ours:
        print(f"{root}: You or version 0.4.3 of kits added these MCP servers, so kits does not update them or turn them off: "
              f"{', '.join(sorted(never_ours))}. To hand them over to kits, {how_to_remove(root, never_ours)}. "
              "Then run `kits add` with the kit that needs them.")
    if not names and not to_add | to_remove | not_ours and before == on and json.dumps(settings) == original:
        return

    active = with_needs(kits, on)
    for warning in warnings:
        print(warning)
    print(f"{root}: kits on: {', '.join(sorted(active)) or 'none'}")
    if not turn_on and active & set(names):
        print(f"Still on, because another kit needs it: {', '.join(sorted(active & set(names)))}")
    if before - set(kits):
        print(f"No longer exists, so turned off: {', '.join(sorted(before - set(kits)))}")
    changed = set(names) & set(kits)
    if items(changed, "plugins") or settings.get("enabledPlugins") != json.loads(original).get("enabledPlugins"):
        print("Plugins: run /reload-plugins. If a plugin's MCP server is still missing, start a new session.")
    if to_add:
        print(f"MCP servers ({', '.join(sorted(to_add))}): run /reload-plugins. If one is still missing, start a new session.")
    to_remove -= servers_of(everywhere(kits))
    if to_remove:
        print(turned_off(to_remove))
    if not_ours:
        print("MCP servers still on, because you added or changed them, or version 0.4.3 of kits added them: "
              f"{', '.join(sorted(not_ours))}. "
              f"To turn them off, {how_to_remove(root, not_ours)}.")
    if in_use:
        print(f"MCP servers still on, because a kit in another worktree uses them: "
              f"{', '.join(f'{s} (in {shared.places(s)})' for s in sorted(in_use))}")
    held = connectors(kits, [k for k in kits if not k.startswith(REPO)])  # only the user's own kits keep connectors off
    if turn_on and held & connectors(kits, changed):
        print(f"Connectors ({', '.join(sorted(held & connectors(kits, changed)))}): on. "
              "If no note says that they are connected, start a new session.")
    connectors_off = held & connectors(kits, changed) - connectors(kits, on | everywhere(kits))
    if connectors_off:
        print(f"Connectors turned off ({', '.join(sorted(connectors_off))}): they stay in open sessions. Start a new session.")
    rules_on = sorted(r for r in items(changed & on, "rules") if not is_global_rule(r))
    if rules_on:
        print(f"Rules ({', '.join(rules_on)}): on. If no note says when they load, start a new session.")
    rules_off = items(before & set(kits), "rules") - items(on | everywhere(kits), "rules")
    rules_off = sorted(r for r in rules_off if not is_global_rule(r))
    if rules_off:
        print(f"Rules turned off ({', '.join(rules_off)}): if no note says when they go, start a new session.")
    if items(changed, "skills"):
        print("Personal skills: no reload needed.")


def refresh(kits):
    """Gives each project that has kits on what was added to those kits, and takes away what was removed."""
    done, failed = {HOME, CONFIG}, []
    for folder in known_folders():
        try:
            root = find_roots(folder)[1] if (folder / ".git").is_file() else folder  # a worktree has a .git file
            is_on = root not in done and load_record(root)["on"]
        except Exception as error:  # a pull can bring any content, and must not stop the other projects
            print(f"Skipped {folder}, because its {RECORD} cannot be read: {type(error).__name__}")
            continue
        done.add(root)
        if is_on:
            try:
                change(root, project_kits(kits, root), [], True)
            except (OSError, SystemExit, BadFile) as error:
                failed.append(f"{root}: {error}")
            except Exception as error:
                failed.append(f"{root}: its {SETTINGS} or {RECORD} cannot be used ({type(error).__name__})")
    failed += clean_shared(kits)
    if failed:
        sys.exit("\n".join(["Some projects did not get the change to their kits:", *failed]))


def move_rules(rules, source, target):
    """Returns the rules that moved, and why the others have to stay. A link below either folder, or folders that lead to
    the same place, can make two paths one file, so nothing is moved or deleted there."""
    moved, stuck = [], []
    is_shared = source.resolve().is_relative_to(target.resolve()) or target.resolve().is_relative_to(source.resolve())
    for rule in sorted(rules):
        old, new = rule_file(source, rule), rule_file(target, rule)
        if not old.exists():
            continue
        if is_shared or any(rule_file(f, rule).resolve() != rule_file(f.resolve(), rule) for f in (source, target)):
            stuck.append(f"{rule} (symbolic link)")
            continue
        try:
            old.read_text(encoding="utf-8")
            if not new.exists():
                new.parent.mkdir(parents=True, exist_ok=True)
                old.rename(new)
            elif new.read_bytes() == old.read_bytes():
                old.unlink()
            else:
                stuck.append(f"{rule} (different text in the two folders)")
                continue
            moved.append(rule)
        except UnicodeDecodeError:
            stuck.append(f"{rule} (not UTF-8 text)")
        except OSError as error:
            stuck.append(f"{rule} ({error.strerror})")
    return moved, stuck


def sync(kits):
    path = CONFIG / "settings.json"
    settings = load_objects(path, BLOCKS)
    installed = load(CONFIG / "plugins/installed_plugins.json").get("plugins", {})
    definitions, user_servers = load_definitions(kits), load(CLAUDE_JSON).get("mcpServers") or {}  # Claude Code can write null
    stay_on = everywhere(kits)

    overrides, plugins = settings.setdefault("skillOverrides", {}), settings.setdefault("enabledPlugins", {})
    missing = [n for kit in kits.values() for n in kit.get("needs", []) if n not in kits]
    for skill in sorted(listed(kits, kits, "skills")):
        if skill not in listed(kits, stay_on, "skills"):
            overrides[skill] = "user-invocable-only"
        elif overrides.get(skill) == "user-invocable-only":
            del overrides[skill]
        if not is_personal(skill):
            missing.append(skill)
    for plugin in sorted(listed(kits, kits, "plugins")):
        is_installed = plugin in installed or plugin.endswith(SUPPLIED)
        is_on = plugin in listed(kits, stay_on, "plugins")
        if is_installed or not is_on:
            plugins[plugin] = is_on
        else:  # on a new computer, the settings can be there before the plugins
            plugins.setdefault(plugin, False)
        if not is_installed:
            missing.append(plugin)

    servers = listed(kits, kits, "mcp") - connectors(kits, kits)
    servers_on = servers & listed(kits, stay_on, "mcp")
    missing += sorted(servers - set(definitions) - set(user_servers)) + unreadable(listed(kits, kits, "rules"))
    to_add = (servers_on - set(user_servers)) & set(definitions)
    extra = (servers - servers_on) & set(user_servers)
    to_save = extra - set(definitions)
    definitions.update({s: user_servers[s] for s in to_save})
    to_remove = {s for s in extra if server_hash(user_servers[s]) == server_hash(definitions[s])}

    for block in BLOCKS:
        if not settings[block]:
            del settings[block]
    save_own(path, settings)
    if connectors(kits, kits):
        save_own(CONNECTOR_IDS, {**load(CONNECTOR_IDS), **desktop_connector_ids()})
    if to_save:
        # Before the servers leave the user settings below. Private, because definitions can hold keys.
        save_own(MCP, definitions, private=True)
    for server in sorted(to_add):
        mcp(HOME, "add-json", server, json.dumps(definitions[server]), scope="user")
    for server in sorted(to_remove):
        mcp(HOME, "remove", server, scope="user")
    rules, rules_on = listed(kits, kits, "rules"), listed(kits, stay_on, "rules")
    now_on, stuck_off = move_rules(rules_on, RULES, GLOBAL_RULES)
    now_off, stuck_on = move_rules(rules - rules_on, GLOBAL_RULES, RULES)

    print("Global settings updated. They apply to new sessions.")
    if to_add:
        print(f"MCP servers turned on everywhere: {', '.join(sorted(to_add))}")
    if to_remove:
        print(f"MCP servers turned off everywhere: {', '.join(sorted(to_remove))}")
    if extra - to_remove:
        print(f"Still on everywhere, because the definition in user scope is not the one in {MCP}: "
              f"{', '.join(sorted(extra - to_remove))}")
    if now_on:
        print(f"Rules turned on everywhere, and moved to {GLOBAL_RULES}: {', '.join(now_on)}")
    if now_off:
        print(f"Rules turned off everywhere, and moved to {RULES}: {', '.join(now_off)}")
    if stuck_on or stuck_off:
        print(f"Rules not moved between {GLOBAL_RULES} and {RULES}: {', '.join(stuck_on + stuck_off)}")
    if missing:
        print(f"In a kit but not installed (renamed or removed?): {', '.join(missing)}")
    if stay_on:  # someone who has a global kit wants kits.json to describe the whole setup
        for key, names in in_no_kit(kits).items():
            if names:
                print(f"On everywhere but in no kit, {'MCP servers' if key == 'mcp' else key}: {', '.join(sorted(names))}")


def check_team(shipped, is_own=False):
    """The repo's kits, and the sources of their skills and marketplaces. Anyone can have written the file, so only names
    and sources that are safe to print and to use in a command get through, and `about` becomes one short line. Fields
    that affect other projects are left out. An error quotes the file only if the text is the user's own."""
    def check(value, pattern):
        if not isinstance(value, str) or not re.fullmatch(pattern, value, re.ASCII):
            what = "kit name" if pattern == KIT_NAME else "source" if pattern == SOURCE else "name"
            sys.exit(f"{TEAM} cannot have this {what}: {value}" if is_own else f"It has a {what} that is not allowed.")
        return value

    kits = {}
    for name, kit in shipped.get("kits", {}).items():
        about = "".join(c for c in " ".join(str(kit.get("about", "")).split()) if c.isprintable() and c != "`")
        kits[check(name, KIT_NAME)] = {
            "about": about[:200],
            "needs": [check(n, KIT_NAME) for n in kit.get("needs", [])],
            "skills": [check(s, NAME) for s in kit.get("skills", [])],
            "plugins": [check(p, f"{NAME}@{NAME}") for p in kit.get("plugins", [])],
            "mcp": [check(m, CONNECTOR_NAME) for m in kit.get("mcp", [])],
        }
    sources = [{check(n, NAME): check(source, SOURCE) for n, source in shipped.get(key, {}).items()}
               for key in ("skills", "marketplaces")]
    return kits, *sources


def load_team(checkout):
    try:
        return check_team(load_shipped(checkout, TEAM))
    except (AttributeError, TypeError):
        raise BadFile(f"{checkout / TEAM} does not have the structure that `kits share` writes") from None


def short_source(source):
    """`owner/repo` for a repo on GitHub. Any other address stays whole, because `owner/repo` always means GitHub."""
    on_github = re.fullmatch(r"(?:https://github\.com/|git@github\.com:)([\w.-]+/[\w.-]+?)(?:\.git)?/?", source)
    return on_github[1] if on_github else source


def is_same_source(a, b):
    a, b = (re.sub(r"\.git$", "", short_source(s).lower()) for s in (a, b))
    return a == b


def own_sources():
    """Where the user's skills and marketplaces come from. That can be a local folder, or not be known."""
    def address(skill):  # for a repo that is not on GitHub, `source` has only the path, without the host
        return skill.get({"github": "source", "gitlab": "sourceUrl", "git": "sourceUrl"}.get(skill.get("sourceType")))

    skills = {name: address(skill) for name, skill in load(SKILL_LOCK).get("skills", {}).items()}
    markets = {name: next(filter(None, map(m["source"].get, ("repo", "url", "path"))), None)
               for name, m in load(MARKETPLACES).items()}
    # A URL can hold a password or token, before the host or after a `?`, and `kits` prints these sources.
    return ({name: short_source(re.sub(r"(?<=://)[^/@]*@|[?#].*", "", source or UNKNOWN)) for name, source in found.items()}
            for found in (skills, markets))


def share(checkout, kits, names):
    refuse_links(checkout, TEAM)
    if (checkout / TEAM).is_file() and (checkout / TEAM).stat().st_size > MAX_SHIPPED:
        sys.exit(f"{checkout / TEAM} is larger than {MAX_SHIPPED:,} bytes, so `kits` does not read it. Nothing was changed. "
                 "Take some kits out of it first.")
    team, *sources = load_team(checkout)
    own_skills, own_markets = ({name: source for name, source in own.items() if re.fullmatch(SOURCE, source, re.ASCII)}
                               for own in own_sources())  # only sources that other people can install from
    not_shared, servers = set(), set()
    for name in sorted(with_needs(kits, names)):
        kit = kits[name]
        theirs = team.setdefault(name, {"about": kit["about"], "needs": [], "skills": [], "plugins": [], "mcp": []})
        theirs["needs"] += [n for n in kit.get("needs", []) if n not in theirs["needs"]]
        for key, team_sources, own in zip(("skills", "plugins"), sources, (own_skills, own_markets)):
            for item in kit.get(key, []):
                origin = item.rpartition("@")[2]  # a plugin's marketplace, or the skill itself
                if origin not in team_sources and origin not in own:
                    not_shared.add(item)
                    continue
                team_sources.setdefault(origin, own.get(origin))
                if item not in theirs[key]:
                    theirs[key].append(item)
        for item in kit.get("mcp", []):
            if not item.startswith(CONNECTOR):
                servers.add(item)
            elif item not in theirs["mcp"]:
                theirs["mcp"].append(item)
    skills, markets = (dict(sorted(s.items())) for s in sources)
    data = {"kits": {n: {k: v for k, v in kit.items() if v} for n, kit in team.items()},
            "skills": skills, "marketplaces": markets}
    check_team(data, is_own=True)  # so that a name that `add` would refuse fails here. The repo's own names passed above.
    if len(as_text(data).encode()) > MAX_SHIPPED:
        sys.exit(f"With these kits, {checkout / TEAM} would be larger than {MAX_SHIPPED:,} bytes, and `kits` would not read "
                 "it. Nothing was changed. Share fewer kits.")
    save(checkout / TEAM, data)
    print(f"{checkout / TEAM} now has: {', '.join(team)}. Commit it to share it.")
    if not_shared:
        print(f"Left out, because other people have no source to install them from: {', '.join(sorted(not_shared))}")
    if servers:
        print(f"MCP servers left out, because a definition can hold keys: {', '.join(sorted(servers))}. "
              "Put them in the project's .mcp.json, without keys.")
    rules = listed(kits, with_needs(kits, names), "rules")
    if rules:
        print(f"Rules left out, because a repo has its own place for them: {', '.join(sorted(rules))}. "
              "To share one, copy its file to the project's .claude/rules folder.")
    if git(checkout, "check-ignore", TEAM):
        print(f"Warning: git ignores {TEAM} in this project, so a commit will not include it.")


def load_repos():
    """Version 0.4.3 wrote an accent in a folder's name as macOS stores it, which can be two characters."""
    return {str(composed(Path(folder))): repo for folder, repo in load(REPOS).items()}


def project_kits(kits, root, repos=None):
    """The user's kits, and the repo kits that they turned on in this project."""
    repo = (load_repos() if repos is None else repos).get(str(root), {}).get("kits", {})
    return {**kits, **{REPO + name: {**kit, "needs": [REPO + n for n in kit["needs"]]} for name, kit in repo.items()}}


def all_kits(kits):
    """The user's kits, and the repo kits of every project without the items that were on everywhere before. This is what
    `sync` keeps off in other projects. It leaves out the connectors of repo kits, because only the user's own kits hold
    those, and skills that are not in the user's skills folder, because Claude Code can have one with the same name."""
    out = dict(kits)
    for root, repo in load_repos().items():
        for name, kit in repo["kits"].items():
            out[f"{root} {name}"] = {"skills": [s for s in kit["skills"] if s not in repo["on_everywhere"] and is_personal(s)],
                                     "plugins": [p for p in kit["plugins"] if p not in repo["on_everywhere"]]}
    return out


def team_offers(kits, root, team, record):
    """The repo's kits that have something that is off here. A kit that another one needs comes along with it, so it is
    not named."""
    if not team:
        return []
    here, everything = project_kits(kits, root), all_kits(kits)
    active = with_needs(here, record["on"]) | everywhere(kits)
    on = {key: listed(here, active, key) | on_everywhere(everything, key, listed(team, team, key))
          for key in ("skills", "plugins")}
    connectors_off = connectors(kits, kits) - connectors(here, active)

    def is_off(kit):
        return any(set(kit[key]) - on[key] for key in on) or connectors_off & set(kit["mcp"])

    return [REPO + name for name in leading(team, sorted(team)) if REPO + name not in record["dismissed"]
            and any(is_off(team[n]) for n in with_needs(team, [name]))]


def some(offers):
    return ", ".join(offers[:5]) + (f" and {len(offers) - 5} more" if len(offers) > 5 else "")


def accept(root, kits, team, names):
    """The new content of REPOS, with a copy of these repo kits as they are in the repo at this moment."""
    repos, everything = load_repos(), all_kits(kits)
    chosen = {**repos.get(str(root), {}).get("kits", {}), **{name: team[name] for name in with_needs(team, names)}}
    stays_on = sorted(i for key in ("skills", "plugins") for i in on_everywhere(everything, key, listed(chosen, chosen, key)))
    return {**repos, str(root): {"kits": chosen, "on_everywhere": stays_on}}


def forget(root):
    """Drops the copies of repo kits that are no longer on."""
    repos = load_repos()
    if str(root) in repos:
        repo, on = repos.pop(str(root)), with_needs(project_kits({}, root), load_record(root)["on"])
        kits = {name: kit for name, kit in repo["kits"].items() if REPO + name in on}
        save_own(REPOS, {**repos, str(root): {**repo, "kits": kits}} if kits else repos)


def print_installs(kits, team, skill_sources, market_sources, names):
    installed = load(CONFIG / "plugins/installed_plugins.json").get("plugins", {})
    commands, unknown, differ = [], [], []
    own_skills, own_markets = own_sources()
    names = with_needs(team, names)
    for skill in sorted(listed(team, names, "skills")):
        source, is_here, own = skill_sources.get(skill), is_personal(skill), own_skills.get(skill, UNKNOWN)
        if is_here and source and not is_same_source(own, source):
            differ.append(f"{skill} (yours: {own}, repo: {source})")
        elif not is_here and source:
            commands.append(f"npx skills@latest add {source} --skill {skill} -g")
        elif not is_here:
            unknown.append(skill)
    for plugin in sorted(listed(team, names, "plugins")):
        market = plugin.rpartition("@")[2]
        source, own = market_sources.get(market), own_markets.get(market)
        if source and own and not is_same_source(own, source):
            differ.append(f"{plugin} (yours: {own}, repo: {source})")
        elif plugin not in installed and (source or own):
            if not own and f"claude plugin marketplace add {source}" not in commands:
                commands.append(f"claude plugin marketplace add {source}")
            commands.append(f"claude plugin install {plugin}")
        elif plugin not in installed:
            unknown.append(plugin)
    if commands:
        print("Not installed yet. Read each one at its source first. Then run these, and `kits sync` last, which keeps them "
              "off in your other projects:", *commands, f"{SCRIPT} sync", sep="\n  ")
    if unknown:
        print(f"Not installed, and {TEAM} gives no source: {', '.join(unknown)}")
    if differ:
        print(f"Same name, but from another source than the repo's: {', '.join(differ)}")
    new_connectors = listed(team, names, "mcp") - connectors(kits, kits)
    if new_connectors:
        print(f"These kits also list {len(new_connectors)} claude.ai connector(s) that are in none of your own kits. See the "
              f"`mcp` fields in {TEAM}. To use one that you do not have, add it on claude.ai.")


def main():
    cmd, names = (sys.argv[1] if len(sys.argv) > 1 else "help"), sys.argv[2:]
    if cmd in ("help", "--help", "-h"):
        return print(__doc__)
    if cmd in ("list", "detect", "sync", "held", "rules", "hook"):
        if names:
            sys.exit(f"`kits {cmd}` takes no names, so nothing was done with: {' '.join(names)}")
    elif cmd not in ("add", "remove", "share", "dismiss"):
        sys.exit(f"unknown command: {cmd}. `kits help` lists the commands.")
    elif not names and cmd != "dismiss":
        sys.exit(f"`kits {cmd}` needs the name of a kit. `kits list` shows them.")
    kits = load_objects(CATALOG)
    if cmd not in ("held", "rules"):  # the mod runs these two, and a mistake that they can do without must not stop them
        check_catalog(kits, cmd)
    if not kits and not load(REPOS) and (cmd in ("list", "detect", "remove", "sync", "share")
                                         or cmd == "add" and not all(n.startswith(REPO) for n in names)):
        sys.exit(f"No kits yet. Create {CATALOG} (example: {SCRIPT.parent / 'examples/kits.json'}), "
                 "or ask Claude to load the project-kits skill and sort your setup into kits.")
    bad_names = sorted(r for r in listed(kits, kits, "rules") if Path(r).is_absolute() or ".." in Path(r).parts)
    if bad_names and cmd in ("add", "remove", "sync", "rules"):
        sys.exit(f"{CATALOG} cannot have these rule names: {', '.join(bad_names)}. Nothing was changed. "
                 f"Use the name of a file in {RULES}, without .md.")
    if cmd == "sync":
        with locked():
            sync(all_kits(kits))
            return refresh(kits)
    folder = Path(os.environ.get("KITS_PROJECT") or Path.cwd())
    if cmd in ("add", "remove", "share", "dismiss") and not folder.is_dir():
        sys.exit(f"{folder} does not exist. Nothing was changed.")
    checkout, root = find_roots(folder)
    try:
        record = load_record(root)
    except Exception:
        if cmd == "rules":  # the mod shows this message
            sys.exit(f"{root / RECORD} cannot be read")
        if cmd != "held":
            raise
        record = {"on": []}  # a broken record can come with a cloned repo, and must not turn connectors on
    try:
        team, *sources = load_team(checkout) if cmd in ("list", "add", "dismiss", "hook") else ({}, {}, {})
    except (Exception, SystemExit) as error:
        if cmd == "list" or cmd == "add" and any(n.startswith(REPO) for n in names):
            print(f"Cannot use {TEAM}: {error}", file=sys.stderr)
        team, sources = {}, ({}, {})  # the user's own kits work without it
    here = project_kits(kits, root)
    always = everywhere(kits)
    active = with_needs(here, record["on"]) | always
    offered = [REPO + name for name in team]
    known = {"add": [*kits, *offered], "dismiss": [*here, *offered], "remove": [*here, *record["on"]]}.get(cmd, kits)
    unknown = [n for n in names if n not in known]
    if unknown:
        sys.exit(f"unknown kit: {', '.join(unknown)}. Known: {', '.join(known)}")
    fixed = [n for n in names if n in always and cmd != "share" and not (cmd == "remove" and n in record["on"])]
    if fixed:
        sys.exit(f"On in every project, because of a global kit: {', '.join(fixed)}. Nothing was changed. "
                 f"To change that, edit {CATALOG} and run `{SCRIPT} sync`.")
    if cmd == "list":
        for name, kit in here.items():
            needs = f" (also turns on {', '.join(kit['needs'])})" if kit.get("needs") else ""
            print(f"{'+' if name in always else '*' if name in active else ' '} {name:13} {kit['about']}{needs}")
        print("\n* = on in", root)
        if always:
            print("+ = on in every project")
        offers = team_offers(kits, root, team, record)
        if offers:
            print(f"In this repo's {TEAM}, and not fully on here: {some(offers)}")
    elif cmd == "detect":
        for name, why in detect(checkout, kits).items():
            print(f"{name:13} {why}{'  (on)' if name in active else ''}")
        print("Never detected, choose by task:", ", ".join(k for k, v in kits.items() if not v.get("detect") and k not in always))
    elif cmd in ("add", "remove", "share", "dismiss"):
        if root in (HOME, CONFIG):
            sys.exit(f"{root} is your global setup, not a project. Run this inside a project.")
        with locked():
            if cmd == "share":
                share(checkout, kits, names)
            elif cmd == "dismiss":
                refuse_links(root, RECORD)
                record = load_record(root)
                record["dismissed"] = sorted(set(record["dismissed"]) | set(names or ["*"]))
                for warning in keep_out_of_git(root):
                    print(warning)
                save_record(root, record)
                print(f"{root}: will not suggest {', '.join(names) or 'any kit'}")
            else:
                repo_names = [n[len(REPO):] for n in names if n.startswith(REPO)]
                repos = accept(root, kits, team, repo_names) if cmd == "add" and repo_names else None
                change(root, project_kits(kits, root, repos), names, cmd == "add", repos)
                if cmd == "add":
                    print_installs(kits, team, *sources, repo_names)
                else:
                    forget(root)
    elif cmd == "held":
        ids = load(CONNECTOR_IDS)
        print(json.dumps({name: ids.get(name) for name in sorted(connectors(kits, kits) - connectors(here, active))}))
    elif cmd == "rules":
        # Claude Code loads the rules in the other folder. `replaces` is where a rule was when an open session loaded it.
        rules = sorted(r for r in listed(here, active, "rules") if not is_global_rule(r))
        print(json.dumps({"unreadable": unreadable(rules), "files": [
            {"path": str(rule_file(RULES, r)), "replaces": str(rule_file(CONFIG_PATH / "rules", r)), "content": text}
            for r in rules if (text := read_rule(r)) is not None]}))
    elif cmd == "hook":
        # Headless runs (claude -p, Agent SDK) have nobody to answer the offer.
        if root in (HOME, CONFIG) or os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk"):
            return
        if "*" in record["dismissed"]:
            return
        offers = team_offers(kits, root, team, record)
        if offers:
            print(f"This repo's {TEAM} has kits for the people who work in it: {some(offers)}. A kit is a group of "
                  "skills and plugins. Some of what is in these is off here. In your first reply, offer in one line to turn "
                  "them on for this project only. If the user agrees, load the project-kits skill and follow \"Use or "
                  f"share a repo's kits\". If they say no, run `{SCRIPT} dismiss <kit>`. No answer is not a no.")
        skip = always | {name[len(REPO):] for name in offers}  # one offer is enough if the user has a kit with the same name
        detected = {k: v for k, v in detect(checkout, kits).items() if k not in skip}
        if kits and not offers and not detected and active == always and git(checkout, "rev-parse", "HEAD"):
            print("No kit matches this project. A kit is a group of skills, plugins and MCP servers that the user keeps off "
                  "globally. If this project uses a specialist stack, tool or file format (a game engine, a CAD or PCB tool, "
                  "a data pipeline), end the reply that finishes your first task with one line: name it, and offer to look "
                  "for skills that fit and make a kit from them. If the user agrees, load the project-kits skill. If they "
                  f"say no, run `{SCRIPT} dismiss`. For a general-purpose project, do not mention kits.")
        hits = {k: v for k, v in detected.items() if k not in active and k not in record["dismissed"]}
        hits = {k: hits[k] for k in leading(kits, list(hits))}
        if hits:
            found = ", ".join(f"{k} (found {v})" for k, v in hits.items())
            print(f"Kits that match this project but are off: {found}. A kit is a group of skills, plugins and MCP servers "
                  "that the user keeps off globally. In your first reply, offer in one line to turn them on. If the user "
                  f"agrees, load the project-kits skill. If they say no, run `{SCRIPT} dismiss <kit>`. "
                  "No answer is not a no.")


try:
    main()
except BadFile as error:
    sys.exit(f"{error}")
except OSError as error:
    sys.exit(f"{error}. If this was a change, it can be partly made. Fix the problem and run the same command again.")
