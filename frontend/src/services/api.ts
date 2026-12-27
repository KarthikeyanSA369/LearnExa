import type { BookRecord, ConversationRecord, SourceCitation } from '@/types'

const API_BASE = import.meta.env.VITE_API_URL || ''

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, options)
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const data = await res.json()
      if (data?.detail) detail = String(data.detail)
    } catch {
      // ignore non-JSON errors
    }
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

export const api = {
  listBooks: () => request<BookRecord[]>('/api/books'),

  uploadBooks: async (files: FileList | File[]) => {
    const form = new FormData()
    Array.from(files).forEach((f) => form.append('files', f))
    return request<{
      uploads: Array<{
        filename: string
        book_id: string | null
        accepted: boolean
        message: string
      }>
    }>('/api/books/upload', {
      method: 'POST',
      body: form,
    })
  },

  retryBook: (bookId: string) =>
    request<{ message: string }>(`/api/books/${bookId}/retry`, {
      method: 'POST',
    }),

  deleteBook: (bookId: string) =>
    request<{ message: string }>(`/api/books/${bookId}`, {
      method: 'DELETE',
    }),

  listConversations: () => request<ConversationRecord[]>('/api/conversations'),

  deleteConversation: (convId: string) =>
    request<{ message: string }>(`/api/conversations/${convId}`, {
      method: 'DELETE',
    }),

  streamChat: async (
    payload: {
      question: string
      conversation_id: string | null
      book_id: string
      answer_mode: string
    },
    handlers: {
      onMeta?: (conversationId: string) => void
      onToken: (partialContent: string) => void
      onDone: (
        conversationId: string,
        content: string,
        sources: SourceCitation[]
      ) => void
      onError: (message: string) => void
    }
  ) => {
    const res = await fetch(`${API_BASE}/api/chat/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })

    if (!res.ok || !res.body) {
      let detail = `Chat request failed (${res.status})`
      try {
        const err = await res.json()
        if (err?.detail) detail = String(err.detail)
      } catch {
        // ignore
      }
      handlers.onError(detail)
      return
    }

    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const events = buffer.split('\n\n')
      buffer = events.pop() ?? ''

      for (const rawEvent of events) {
        const line = rawEvent.trim()
        if (!line.startsWith('data:')) continue
        const jsonStr = line.slice(5).trim()
        if (!jsonStr) continue
        try {
          const evt = JSON.parse(jsonStr)
          if (evt.type === 'meta' && evt.conversation_id) {
            handlers.onMeta?.(evt.conversation_id)
          } else if (evt.type === 'token') {
            handlers.onToken(evt.content ?? '')
          } else if (evt.type === 'done') {
            handlers.onDone(
              evt.conversation_id,
              evt.content ?? '',
              evt.sources ?? []
            )
          } else if (evt.type === 'error') {
            handlers.onError(evt.detail ?? 'Generation failed.')
          }
        } catch {
          // ignore malformed partial chunks
        }
      }
    }
  },
}
