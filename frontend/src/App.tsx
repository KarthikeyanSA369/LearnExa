import { useCallback, useEffect, useState } from 'react'
import { AlertCircle } from 'lucide-react'
import { LibrarySidebar } from '@/components/Sidebar/LibrarySidebar'
import { ChatHeader } from '@/components/Chat/ChatHeader'
import { WelcomeScreen } from '@/components/Chat/WelcomeScreen'
import { MessageList } from '@/components/Chat/MessageList'
import { ChatComposer } from '@/components/Composer/ChatComposer'
import { api } from '@/services/api'
import type { BookRecord, ChatMessage, ExplanationMode } from '@/types'

const ACTIVE_STATUSES = new Set([
  'Uploaded',
  'Queued',
  'Extracting Text',
  'Chunking',
  'Generating Embeddings',
  'Building FAISS Index',
  'Saving Metadata',
])

export function App() {
  const [books, setBooks] = useState<BookRecord[]>([])
  const [selectedBookId, setSelectedBookId] = useState<string>('all')
  const [mode, setMode] = useState<ExplanationMode>('Detailed Explanation')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [isStreaming, setIsStreaming] = useState(false)
  const [chatError, setChatError] = useState<string | null>(null)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false)

  const refreshBooks = useCallback(async () => {
    try {
      const list = await api.listBooks()
      setBooks(list)
    } catch {
      // ignore transient poll errors
    }
  }, [])

  useEffect(() => {
    refreshBooks()
  }, [refreshBooks])

  // Real-time read-only polling only while any book is actively processing
  useEffect(() => {
    const hasActive = books.some((b) => ACTIVE_STATUSES.has(b.status))
    if (!hasActive) return
    const timer = setInterval(refreshBooks, 1000)
    return () => clearInterval(timer)
  }, [books, refreshBooks])

  const handleUploadFiles = async (files: FileList) => {
    setUploadError(null)
    try {
      const res = await api.uploadBooks(files)
      const rejected = res.uploads.filter((u) => !u.accepted)
      if (rejected.length > 0) {
        setUploadError(rejected.map((u) => u.message).join(' · '))
      }
      await refreshBooks()
    } catch (err) {
      setUploadError(
        err instanceof Error ? err.message : 'Upload failed.'
      )
    }
  }

  const handleDeleteBook = async (bookId: string) => {
    try {
      await api.deleteBook(bookId)
      if (selectedBookId === bookId) setSelectedBookId('all')
      await refreshBooks()
    } catch (err) {
      setUploadError(
        err instanceof Error ? err.message : 'Delete failed.'
      )
    }
  }

  const handleRetryBook = async (bookId: string) => {
    setUploadError(null)
    try {
      await api.retryBook(bookId)
      await refreshBooks()
    } catch (err) {
      setUploadError(
        err instanceof Error ? err.message : 'Retry failed.'
      )
    }
  }

  const handleSend = async (question: string) => {
    if (isStreaming) return
    setChatError(null)
    setIsStreaming(true)

    setMessages((prev) => [
      ...prev,
      { role: 'user', content: question },
      { role: 'assistant', content: '', answer_mode: mode, sources: [] },
    ])

    await api.streamChat(
      {
        question,
        conversation_id: conversationId,
        book_id: selectedBookId,
        answer_mode: mode,
      },
      {
        onMeta: (cid) => setConversationId(cid),
        onToken: (partial) => {
          setMessages((prev) => {
            const copy = [...prev]
            const last = copy[copy.length - 1]
            if (last?.role === 'assistant') {
              copy[copy.length - 1] = { ...last, content: partial }
            }
            return copy
          })
        },
        onDone: (cid, content, sources) => {
          setConversationId(cid)
          setMessages((prev) => {
            const copy = [...prev]
            const last = copy[copy.length - 1]
            if (last?.role === 'assistant') {
              copy[copy.length - 1] = { ...last, content, sources }
            }
            return copy
          })
          setIsStreaming(false)
        },
        onError: (errMsg) => {
          setChatError(errMsg)
          setMessages((prev) => prev.slice(0, -1))
          setIsStreaming(false)
        },
      }
    )
  }

  const handleNewChat = () => {
    setConversationId(null)
    setMessages([])
    setChatError(null)
  }

  const handleClearChat = async () => {
    if (conversationId) {
      try {
        await api.deleteConversation(conversationId)
      } catch {
        // ignore if already deleted
      }
    }
    handleNewChat()
  }

  return (
    <div className="flex h-screen overflow-hidden bg-[#F5F5DC] text-[#243D28]">
      <LibrarySidebar
        books={books}
        uploadError={uploadError}
        mobileOpen={mobileSidebarOpen}
        onCloseMobile={() => setMobileSidebarOpen(false)}
        onUploadFiles={handleUploadFiles}
        onDeleteBook={handleDeleteBook}
        onRetryBook={handleRetryBook}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <ChatHeader
          books={books}
          selectedBookId={selectedBookId}
          onSelectBook={setSelectedBookId}
          onNewChat={handleNewChat}
          onClearChat={handleClearChat}
          hasMessages={messages.length > 0}
          onOpenMobileSidebar={() => setMobileSidebarOpen(true)}
        />

        <main className="flex-1 overflow-y-auto">
          {messages.length === 0 ? (
            <WelcomeScreen onSelectPrompt={handleSend} />
          ) : (
            <MessageList messages={messages} isStreaming={isStreaming} />
          )}

          {chatError && (
            <div className="mx-auto mb-4 flex max-w-3xl items-start gap-2 rounded-[14px] border border-[#E2B8B6] bg-[#FDF2F2] px-4 py-3 text-xs text-[#8C2F2B]">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{chatError}</span>
            </div>
          )}
        </main>

        <ChatComposer
          mode={mode}
          onChangeMode={setMode}
          onSend={handleSend}
          onUploadFiles={handleUploadFiles}
          isSending={isStreaming}
        />
      </div>
    </div>
  )
}

export default App
