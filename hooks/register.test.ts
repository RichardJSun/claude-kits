import { expect, test, type Plugin } from 'claude-code/testing'

// Where the session started. Claude can `cd` to another folder, and the kits of that one do not count.
const PROJECT = '/repo'

const MCP_ONLY = '/repo: kits on: blender\nMCP servers (blender): run /reload-plugins. If one is still missing, start a new session.'
const ADDED = '/repo: kits on: web\nPlugins: run /reload-plugins. If a plugin\'s MCP server is still missing, start a new session.'

test('reloads once, when the turn that changed a kit ends', async ($, on) => {
  const runs: string[] = []
  on('session.surfaces', () => ({ value: ['terminal'] }))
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
  on('session.surfaces', () => ({ value: ['terminal'] }))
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

for (const surfaces of [['desktop'], []] as const) {
  test(`asks the user to reload where a mod cannot: ${surfaces.join() || 'no surface'}`, async ($, on) => {
    const runs: string[] = []
    on('session.surfaces', () => ({ value: surfaces }))
    on('tool.call', () => ({ result: {}, text: ADDED }))
    on('command.run', (_, e) => {
      runs.push(e.command)
      return { text: '' }
    })
    on('session.state', (_, e) => ({ status: e.status }))

    const ran = await $.tool.call({ tool: 'Bash', command: 'kits add web' })
    expect(ran.context?.join()).toContain('Ask the user to type /reload-plugins')
    expect(ran.context?.join()).not.toContain('by itself')
    await $.session.state({ status: 'idle' })
    expect(runs).toEqual([])
  })
}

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
  on('session.root', () => ({ value: PROJECT }))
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
  on('session.root', () => ({ value: PROJECT }))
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
  on('session.root', () => ({ value: PROJECT }))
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
  on('session.root', () => ({ value: PROJECT }))
  on('process.run', () => kitsHeld({ [GMAIL]: GMAIL_ID }))
  on('tool.offer', () => ({ isOffered: true }))
  const offer = (tool: string) => $.tool.offer({ tool, provider: { plugin: 'engine', tier: 'core' }, for: 'list' })

  expect(await offer(`mcp__${GMAIL_ID}__send`)).toEqual({ isOffered: false })
  expect(await offer('mcp__other__send')).toEqual({ isOffered: true })
  expect(await offer('Bash')).toEqual({ isOffered: true })
  await $.tool.run({ tool: 'mcp__kits__connect', tool_use_id: 't1', connector: 'Gmail' })
  expect(await offer(`mcp__${GMAIL_ID}__send`)).toEqual({ isOffered: true, breakPromptCache: true })
})

const RULE = { path: '/home/.claude/kits/rules/reversing.md', replaces: '/home/.claude/rules/reversing.md', content: 'Check twice.' }
const kitRules = (files: unknown[], unreadable: string[] = []) => ran(0, JSON.stringify({ files, unreadable }))
const file = (path: string, kind: 'user' | 'project') => ({ path, kind, content: path })

test('puts the rules of a kit after the user\'s own and before the project\'s', async ($, on) => {
  on('session.root', () => ({ value: PROJECT }))
  on('process.run', (_, e) => (e.argv[1] === 'rules' && e.init?.cwd === PROJECT ? kitRules([RULE, RULE]) : kitRules([])))
  on('prompt.context', (_, e) => ({ blocks: e.blocks, instructionFiles: e.instructionFiles }))

  const context = async (...files: ReturnType<typeof file>[]) =>
    (await $.prompt.context({ blocks: [], instructionFiles: files })).instructionFiles?.map(f => [f.kind, f.path])
  const mine = ['user', RULE.path]
  expect(await context(file('/u', 'user'), file('/p', 'project'))).toEqual([['user', '/u'], mine, ['project', '/p']])
  expect(await context(file('/p', 'project'))).toEqual([mine, ['project', '/p']])
  expect(await context()).toEqual([mine])
  // An open session can still have the file that `kits sync` moved.
  expect(await context(file(RULE.replaces, 'user'))).toEqual([mine])
  // A CLAUDE.md can import the rule's file. Claude Code refuses a list that has the same path twice.
  expect(await context(file(RULE.path, 'project'))).toEqual([['project', RULE.path]])
})

test('keeps the other instructions, and says so, when the rules cannot load', async ($, on) => {
  on('session.root', () => ({ value: PROJECT }))
  const toasts: string[] = []
  let answer = ran(1, '', 'no uv')
  on('process.run', () => answer)
  on('ui.toast', (_, e) => {
    toasts.push(JSON.stringify(e))
    return { value: undefined }
  })
  on('prompt.context', (_, e) => ({ blocks: e.blocks, instructionFiles: e.instructionFiles }))
  const context = async () => (await $.prompt.context({ blocks: [], instructionFiles: [file('/u', 'user')] })).instructionFiles

  expect(await context()).toHaveLength(1)
  expect(toasts.join()).toContain('no uv')
  answer = kitRules([RULE], ['lost'])
  expect(await context()).toHaveLength(2)
  expect(toasts.join()).toContain('lost')
})

test('loads the rules again after a kit with rules was turned on or off', async ($, on) => {
  const asked: string[] = []
  let rules = kitRules([])
  on('session.root', () => ({ value: PROJECT }))
  on('process.run', () => rules)
  on('prompt.context', (_, e) => ({ blocks: e.blocks, instructionFiles: e.instructionFiles }))
  let text = '/repo: kits on: reversing\nRules (reversing): on. If no note says when they load, start a new session.'
  on('tool.call', () => ({ result: {}, text }))
  on('ui.invalidate', (_, e) => {
    asked.push(e.event)
    return { value: undefined }
  })
  const call = async () => (await $.tool.call({ tool: 'Bash', command: 'kits' })).context?.join() ?? ''

  const read = () => $.prompt.context({ blocks: [], instructionFiles: [] })
  await read()
  expect(await call()).toBe('') // the kit was turned on in another project, so nothing is different here
  rules = kitRules([RULE])
  expect(await call()).toContain('from the next message')
  await read()
  rules = kitRules([])
  text = '/repo: kits on: none\nRules turned off (reversing): if no note says when they go, start a new session.'
  expect(await call()).toContain('from the next message')
  for (text of ['Rules left out, because a repo has its own place for them: mine.', 'Rules (see the wiki): be nice'])
    expect(await call()).toBe('')
  expect(asked).toEqual(['prompt.context', 'prompt.context'])
})
