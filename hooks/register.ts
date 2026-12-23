import type { EngineInterface, Register } from 'claude-code'

// The lines that kits.py prints when a change needs a reload. A reload also starts MCP servers that were added to the
// project, but it does not stop the removed ones.
const NEEDS_RELOAD = /^(Plugins|MCP servers \(.+\)): run \/reload-plugins/m
const CONNECTORS_ON = /^Connectors \(.+\): on\./m

const RELOAD_NOTE =
  'The kits plugin runs /reload-plugins by itself when this reply ends. Do not ask the user to run it. ' +
  'Tell them that plugin changes and added MCP servers take effect from their next message.'

const PREFIX = 'claude.ai '

// The claude.ai connectors that are in a kit but off here: name -> the ID that the desktop app uses as the server's
// name. The terminal asks before it connects one, so it is held back there. The desktop app connects them itself, so
// their tools are hidden from Claude instead.
type Held = Map<string, string | null>
let held: Promise<Held> | undefined
const hidden = new Set<string>()
const shown = new Set<string>()

async function readHeld($: EngineInterface): Promise<Held> {
  const ran = await $.process.run([`${$.plugin.root}/kits`, 'held'])
  if (ran.exitCode !== 0) throw new Error(ran.stderr)
  return new Map(Object.entries(JSON.parse(ran.stdout) as Record<string, string | null>))
}

function getHeld($: EngineInterface): Promise<Held> {
  held ??= readHeld($).catch(error => {
    $.ui.toast(`kits could not read which connectors are off, so all of them are on: ${error}`)
    return new Map()
  })
  return held
}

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
      isPending = true
      context.push(RELOAD_NOTE)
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
