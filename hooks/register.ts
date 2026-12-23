import type { Register } from 'claude-code'

// The lines that kits.py prints when a change needs a reload. A reload also starts MCP servers that were added to the
// project, but it does not stop the removed ones.
const NEEDS_RELOAD = /^(Plugins|MCP servers \(.+\)): run \/reload-plugins/m

const NOTE =
  'The kits plugin runs /reload-plugins by itself when this reply ends. Do not ask the user to run it. ' +
  'Tell them that plugin changes and added MCP servers take effect from their next message.'

export const register: Register = on => {
  let isPending = false

  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    const ran = await next(e)
    if (ran.deny !== undefined || !NEEDS_RELOAD.test(ran.text ?? '')) return ran

    isPending = true
    return { ...ran, context: [...(ran.context ?? []), NOTE] }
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
