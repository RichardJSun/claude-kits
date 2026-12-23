import { expect, test } from 'claude-code/testing'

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
