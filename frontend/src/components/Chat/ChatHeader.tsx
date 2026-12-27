import { useState } from 'react'
import { BookOpen, Menu, MessageSquarePlus, Trash2 } from 'lucide-react'
import type { BookRecord } from '@/types'

interface ChatHeaderProps {
  books: BookRecord[]
  selectedBookId: string
  onSelectBook: (id: string) => void
  onNewChat: () => void
  onClearChat: () => void
  hasMessages: boolean
  onOpenMobileSidebar: () => void
}

export function ChatHeader({
  books,
  selectedBookId,
  onSelectBook,
  onNewChat,
  onClearChat,
  hasMessages,
  onOpenMobileSidebar,
}: ChatHeaderProps) {
  const [confirmClear, setConfirmClear] = useState(false)
  const readyBooks = books.filter((b) => b.status === 'Ready')

  return (
    <header className="shrink-0 border-b border-[#DFE3D5] bg-[#F5F5DC]/95 px-4 py-2.5 backdrop-blur-sm sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        {/* Left: Mobile menu + Compact Logo + Title */}
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={onOpenMobileSidebar}
            className="flex h-9 w-9 items-center justify-center rounded-[10px] border border-[#DFE3D5] bg-white text-[#243D28] hover:bg-[#F0EFD9] lg:hidden cursor-pointer"
            aria-label="Open library"
          >
            <Menu className="h-4 w-4" />
          </button>
          <img
            src="/learnexa-logo.png"
            alt="LearnExa"
            className="h-7 w-auto object-contain lg:hidden"
          />
          <div>
            <h1 className="text-base font-bold leading-tight text-[#243D28]">
              AI Tutor
            </h1>
            <p className="text-[11px] text-[#788276]">
              Textbook-grounded Groq RAG assistant
            </p>
          </div>
        </div>

        {/* Center: Select Book Dropdown */}
        <div className="flex items-center gap-2 rounded-[12px] border border-[#DFE3D5] bg-white px-3 py-1.5 shadow-[0_1px_3px_rgba(36,61,40,0.04)]">
          <BookOpen className="h-3.5 w-3.5 shrink-0 text-[#355E3B]" />
          <select
            value={selectedBookId}
            onChange={(e) => onSelectBook(e.target.value)}
            aria-label="Select Book"
            className="max-w-[210px] bg-transparent text-xs font-semibold text-[#243D28] focus:outline-none cursor-pointer sm:max-w-[260px]"
          >
            <option value="all">All Books</option>
            {readyBooks.map((b) => (
              <option key={b.id} value={b.id}>
                {b.filename || b.title} ({b.total_pages}p)
              </option>
            ))}
          </select>
        </div>

        {/* Right: New Chat + Clear Chat */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setConfirmClear(false)
              onNewChat()
            }}
            className="inline-flex items-center gap-1.5 rounded-[10px] border border-[#DFE3D5] bg-[#F0EFD9] px-3 py-1.5 text-xs font-semibold text-[#243D28] transition-colors hover:bg-[#E5E3C8] cursor-pointer"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
            <span>New Chat</span>
          </button>

          {hasMessages && !confirmClear && (
            <button
              type="button"
              onClick={() => setConfirmClear(true)}
              className="inline-flex items-center gap-1.5 rounded-[10px] border border-[#E2B8B6] bg-white px-3 py-1.5 text-xs font-semibold text-[#8C2F2B] transition-colors hover:bg-[#FDF2F2] cursor-pointer"
            >
              <Trash2 className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Clear Chat</span>
            </button>
          )}

          {confirmClear && (
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => {
                  setConfirmClear(false)
                  onClearChat()
                }}
                className="rounded-[9px] bg-[#8C2F2B] px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-[#732522] cursor-pointer"
              >
                Confirm Clear
              </button>
              <button
                type="button"
                onClick={() => setConfirmClear(false)}
                className="rounded-[9px] border border-[#DFE3D5] bg-white px-2.5 py-1.5 text-xs text-[#243D28] hover:bg-[#F0EFD9] cursor-pointer"
              >
                Cancel
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  )
}
