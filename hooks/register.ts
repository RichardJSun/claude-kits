import type { EngineInterface, InstructionFile, Register } from 'claude-code'

// The lines that kits.py prints when a change needs a reload. A reload also starts MCP servers that were added to the
// project, but it does not stop the removed ones.
const NEEDS_RELOAD = /^(Plugins|MCP servers \(.+\)): run \/reload-plugins/m
const CONNECTORS_ON = /^Connectors \(.+\): on\./m
const RULES_CHANGED = /^Rules (\(.+\): on\. If no note|turned off \(.+\): if no note)/m

const RELOAD_NOTE =
  'The kits plugin runs /reload-plugins by itself when this reply ends. Do not ask the user to run it. ' +
  'Tell them that plugin changes and added MCP servers take effect from their next message.'

const ASK_FOR_RELOAD =
  'The kits plugin cannot reload plugins in this app. Ask the user to type /reload-plugins. ' +
  'Tell them that plugin changes and added MCP servers take effect after that, and that an MCP server that is still ' +
  'missing then needs a new session.'

const RULES_NOTE =
  'The kits plugin applies this change to the rules from the next message of the user. ' +
  'Do not ask the user to start a new session for it.'

const PREFIX = 'claude.ai '

// The claude.ai connectors that are in a kit but off here: name -> the ID that the desktop app uses as the server's
// name. The terminal asks before it connects one, so it is held back there. The desktop app connects them itself, so
// their tools are hidden from Claude instead.
type Held = Map<string, string | null>
let held: Promise<Held> | undefined
const hidden = new Set<string>()
const shown = new Set<string>()

// Runs in the session's project, because the current folder changes when Claude uses `cd`.
async function runKits($: EngineInterface, command: string): Promise<unknown> {
  const ran = await $.process.run([`${$.plugin.root}/kits`, command], { cwd: await $.session.root() })
  if (ran.exitCode !== 0) throw new Error(ran.stderr)
  return JSON.parse(ran.stdout)
}

async function readHeld($: EngineInterface): Promise<Held> {
  return new Map(Object.entries((await runKits($, 'held')) as Record<string, string | null>))
}

function getHeld($: EngineInterface): Promise<Held> {
  held ??= readHeld($).catch(error => {
    $.ui.toast(`kits could not read which connectors are off, so all of them are on: ${error}`)
    return new Map()
  })
  return held
}

type KitRules = { files: { path: string; replaces: string; content: string }[]; unreadable: string[] }

async function connect($: EngineInterface, name: string): Promise<string> {
  const off = await getHeld($)
  const id = off.get(name)
  off.delete(name)
  if (id && hidden.has(id)) {
    shown.add(id)
    $.ui.invalidate('tool.offer')
    return `${name}: on. Its tools are available now.`
  }
  const result = await $.mcp.connect(name)
  return result.isConnected ? `${name}: on. Its tools are available now.` : `${name}: not connected. ${result.message}`
}

export const register: Register = on => {
  let isPending = false
  let lastRules: string | undefined

  on('mcp.connect', async ($, e, next) => {
    if (!e.server.startsWith(PREFIX) || !(await getHeld($)).has(e.server)) return next(e)
    return { value: { isConnected: false, reason: 'disabled', message: 'Its kit is off in this project.' } }
  })

  on('tool.offer', async ($, e, next) => {
    const server = e.tool.split('__')[1]
    if (!e.tool.startsWith('mcp__') || !server) return next(e)
    if (shown.has(server)) return { ...(await next(e)), breakPromptCache: true }
    if (![...(await getHeld($)).values()].includes(server)) return next(e)
    hidden.add(server)
    return { isOffered: false }
  })

  on('prompt.context', async ($, e, next) => {
    const context = await next(e)
    try {
      const answer = await runKits($, 'rules')
      lastRules = JSON.stringify(answer)
      const { files: found, unreadable } = answer as KitRules
      if (unreadable.length > 0) $.ui.toast(`kits found no readable text file for these rules: ${unreadable.join(', ')}`)
      if (found.length === 0) return context
      if (!context.instructionFiles) throw new Error('another plugin rewrote the text of the instruction files')
      const files = context.instructionFiles.filter(file => !found.some(rule => rule.replaces === file.path))
      // Claude Code refuses the whole answer if a path is in it twice, for example because a CLAUDE.md imports the rule.
      const paths = new Set(files.map(file => file.path))
      const rules: InstructionFile[] = []
      for (const { path, content } of found) {
        if (!paths.has(path)) rules.push({ path, content, kind: 'user' })
        paths.add(path)
      }
      // Claude Code puts the user's own rules before the project's, so that Claude reads the project's last.
      const end = files.findLastIndex(file => file.kind === 'managed' || file.kind === 'user') + 1
      return { ...context, instructionFiles: [...files.slice(0, end), ...rules, ...files.slice(end)] }
    } catch (error) {
      $.ui.toast(`kits could not load the rules of this project's kits: ${error}`)
      return context
    }
  })

  on('session.start', async ($, e, next) => {
    const started = await next(e)
    const names = [...(await getHeld($)).keys()].map(name => name.slice(PREFIX.length))
    if (names.length > 0) {
      await $.tool.register({
        name: 'connect',
        title: 'Connect a claude.ai connector',
        description:
          'Turns on one of the claude.ai connectors that the user keeps off, for this session only. Use it when the ' +
          'task needs that service. To keep one on in this project, turn on the kit that has it.',
        inputSchema: {
          type: 'object',
          properties: { connector: { type: 'string', enum: names } },
          required: ['connector'],
        },
        isDeferred: false,
      })
    }
    return started
  })

  on('tool.run', { tool: 'mcp__kits__connect' }, async ($, e) => ({
    result: await connect($, PREFIX + String(e.connector)),
  }))

  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    const ran = await next(e)
    if (ran.deny !== undefined) return ran
    const context = [...(ran.context ?? [])]
    if (NEEDS_RELOAD.test(ran.text ?? '')) {
      // An app that runs Claude Code, such as the desktop app, refuses this command from a mod, but the user can type it.
      isPending = (await $.session.surfaces()).includes('terminal')
      context.push(isPending ? RELOAD_NOTE : ASK_FOR_RELOAD)
    }
    // Without a difference, the change was for another project, and what `kits` printed says to start a new session.
    if (RULES_CHANGED.test(ran.text ?? '') && JSON.stringify(await runKits($, 'rules')) !== lastRules) {
      $.ui.invalidate('prompt.context')
      context.push(RULES_NOTE)
    }
    if (CONNECTORS_ON.test(ran.text ?? '')) {
      const stillOff = await readHeld($)
      for (const name of [...(await getHeld($)).keys()]) if (!stillOff.has(name)) context.push(await connect($, name))
    }
    return context.length > (ran.context?.length ?? 0) ? { ...ran, context } : ran
  })

  // Claude Code refuses a slash command from a hook that the turn waits on, so this waits for the turn to end.
  // Without --force, Claude Code asks first when the reload would make it read a long conversation again.
  on('session.state', ($, e, next) => {
    if (isPending && e.status === 'idle') {
      isPending = false
      $.command
        .run({ command: 'reload-plugins' })
        .catch(() => $.ui.toast('Plugins were not reloaded. Run /reload-plugins.'))
    }
    return next(e)
  })
}
