import type { Chat } from './ChatPanel'

export const extensions = ['pdf', 'txt', 'md', 'markdown', 'csv', 'docx', 'xlsx', 'pptx', 'jpg', 'jpeg', 'png']

export function locationLabel(name: string, number: number, plural = false) {
  const ext = name.split('.').pop()?.toLowerCase()
  const unit = ext === 'pptx' ? 'Slide' : ext === 'xlsx' ? 'Sheet' : ext === 'pdf' ? 'Page' : 'Section'
  return plural ? number + ' ' + unit.toLowerCase() + (number === 1 ? '' : 's') : unit + ' ' + number
}

export async function streamChat(body: object, update: (text: string) => void): Promise<Chat> {
  const response = await fetch('/api/chats/stream', {
    method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body),
  })
  if (!response.ok || !response.body) throw new Error('Unable to start the answer. Check your connection and question.')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    for (;;) {
      const {value, done} = await reader.read()
      if (done) break
      buffer += value
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      for (const line of lines) {
        if (!line) continue
        const event = JSON.parse(line)
        if (event.error) throw new Error(event.error)
        if (event.draft) update(event.draft)
        if (event.chat) return event.chat
      }
    }
  } finally { reader.releaseLock() }
  throw new Error('Answer interrupted. Reopen the conversation before retrying.')
}

export function exportChat(chat: Chat) {
  const text = [chat.title, ...chat.turns.flatMap(turn => [
    'You\n' + turn.question, 'Petal\n' + turn.answer,
    ...turn.sources.map((s,i) => '[' + (i+1) + '] ' + (s.name ?
      s.name + ' — ' + locationLabel(s.name, s.page) + '\n' + s.passage : 'Source removed')),
  ])].join('\n\n')
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([text], {type:'text/plain;charset=utf-8'}))
  link.download = 'Petal-' + chat.id.slice(0, 8) + '.txt'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 10000)
}
