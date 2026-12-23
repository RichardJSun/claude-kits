import { expect, test, type Plugin } from 'claude-code/testing'

const MCP_ONLY = '/repo: kits on: blender\nMCP servers (blender): run /reload-plugins. If one is still missing, start a new session.'
const ADDED = '/repo: kits on: web\nPlugins: run /reload-plugins. If a plugin\'s MCP server is still missing, start a new session.'

test('reloads once, when the turn that changed a kit ends', async ($, on) => {
  const runs: string[] = []
  on('tool.call', () => ({ result: {}, text: ADDED }))
  on('command.run', (_, e) => {
    runs.push(e.command)
    return { text: '' }
  })
  on('session.state', (_, e) => ({ status: e.status }))

  const ran = await $.tool.call({ tool: 'Bash', command: 'kits add web' })
  expect(ran.context?.join()).toContain('by itself')
  await $.session.state({ status: 'busy' })
  expect(runs).toEqual([])
  await $.session.state({ status: 'idle' })
  await $.session.state({ status: 'idle' })
  expect(runs).toEqual(['reload-plugins'])
})

test('reloads for a kit that has only an MCP server', async ($, on) => {
  const runs: string[] = []
  on('tool.call', () => ({ result: {}, text: MCP_ONLY }))
  on('command.run', (_, e) => {
    runs.push(e.command)
    return { text: '' }
  })
  on('session.state', (_, e) => ({ status: e.status }))

  await $.tool.call({ tool: 'Bash', command: 'kits add blender' })
  await $.session.state({ status: 'idle' })
  expect(runs).toEqual(['reload-plugins'])
})

test('leaves other commands alone', async ($, on) => {
  const runs: string[] = []
  on('tool.call', () => ({ result: {}, text: '    print("Plugins: run /reload-plugins.")' }))
  on('command.run', (_, e) => {
    runs.push(e.command)
    return { text: '' }
  })
  on('session.state', (_, e) => ({ status: e.status }))

  const ran = await $.tool.call({ tool: 'Bash', command: 'cat kits.py' })
  expect(ran.context).toBe(undefined)
  await $.session.state({ status: 'idle' })
  expect(runs).toEqual([])
})

const GMAIL = 'claude.ai Gmail'
const GMAIL_ID = '501e72aa-0000'

// Asks for a connection as Claude Code does when a session starts, which a test cannot do itself.
const dialer = {
  name: 'dialer',
  register(on) {
    on('tool.call', { tool: 'mcp__dialer__dial' }, async ($, e) => ({ result: await $.mcp.connect(String(e.server)) }))
  },
} satisfies Plugin

const ran = (exitCode: number, stdout: string, stderr = '') => ({
  value: { exitCode, stdout, stderr, isStdoutTruncated: false, isStderrTruncated: false },
})
const kitsHeld = (held: Record<string, string | null>) => ran(0, JSON.stringify(held))

test('holds a connector back until Claude asks for it', { plugins: [dialer] }, async ($, on) => {
  on('process.run', () => kitsHeld({ [GMAIL]: null }))
  on('mcp.connect', (_, e) => ({ value: { isConnected: true, server: e.server } }))
  const dial = async (server: string) => (await $.tool.call({ tool: 'mcp__dialer__dial', server })).result

  expect(await dial(GMAIL)).toMatchObject({ isConnected: false })
  expect(await dial('claude.ai Context7')).toMatchObject({ isConnected: true })
  const answer = await $.tool.run({ tool: 'mcp__kits__connect', tool_use_id: 't1', connector: 'Gmail' })
  expect(answer.result).toContain('claude.ai Gmail: on')
  expect(await dial(GMAIL)).toMatchObject({ isConnected: true })
})

test('connects the connectors of a kit that was turned on, and no others', async ($, on) => {
  let held: Record<string, null> = { [GMAIL]: null, 'claude.ai PubMed': null }
  const connected: string[] = []
  on('process.run', () => kitsHeld(held))
  on('mcp.connect', (_, e) => {
    connected.push(e.server)
    return { value: { isConnected: true, server: e.server } }
  })
  on('tool.offer', () => ({ isOffered: true }))
  on('tool.call', () => {
    held = { [GMAIL]: null }
    return { result: {}, text: '/repo: kits on: papers\nConnectors (claude.ai PubMed): on. If no note says so.' }
  })

  await $.tool.offer({ tool: 'mcp__a__b', provider: { plugin: 'engine', tier: 'core' }, for: 'list' })
  const answer = await $.tool.call({ tool: 'Bash', command: 'kits add papers' })
  expect(answer.context?.join()).toContain('claude.ai PubMed: on')
  expect(connected).toEqual(['claude.ai PubMed'])
})

test('leaves every connector on, and says so, when the kits command fails', { plugins: [dialer] }, async ($, on) => {
  const toasts: string[] = []
  on('process.run', () => ran(1, '', 'no uv'))
  on('ui.toast', (_, e) => {
    toasts.push(JSON.stringify(e))
    return { value: undefined }
  })
  on('mcp.connect', (_, e) => ({ value: { isConnected: true, server: e.server } }))

  const answer = await $.tool.call({ tool: 'mcp__dialer__dial', server: GMAIL })
  expect(answer.result).toMatchObject({ isConnected: true })
  expect(toasts.join()).toContain('no uv')
})

test('hides the tools of a connector that the desktop app connected', async ($, on) => {
  on('process.run', () => kitsHeld({ [GMAIL]: GMAIL_ID }))
  on('tool.offer', () => ({ isOffered: true }))
  const offer = (tool: string) => $.tool.offer({ tool, provider: { plugin: 'engine', tier: 'core' }, for: 'list' })

  expect(await offer(`mcp__${GMAIL_ID}__send`)).toEqual({ isOffered: false })
  expect(await offer('mcp__other__send')).toEqual({ isOffered: true })
  expect(await offer('Bash')).toEqual({ isOffered: true })
  await $.tool.run({ tool: 'mcp__kits__connect', tool_use_id: 't1', connector: 'Gmail' })
  expect(await offer(`mcp__${GMAIL_ID}__send`)).toEqual({ isOffered: true, breakPromptCache: true })
})
