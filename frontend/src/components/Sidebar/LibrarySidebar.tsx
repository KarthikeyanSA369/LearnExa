import { useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  BookOpen,
  Check,
  Circle,
  Loader2,
  Plus,
  RotateCcw,
  Trash2,
  X,
} from 'lucide-react'
import type { BookRecord } from '@/types'

const ALL_STAGES = [
  'Uploaded',
  'Queued',
  'Extracting Text',
  'Chunking',
  'Generating Embeddings',
  'Building FAISS Index',
  'Saving Metadata',
]

const ACTIVE_STATUSES = new Set(ALL_STAGES)

interface LibrarySidebarProps {
  books: BookRecord[]
  uploadError: string | null
  mobileOpen: boolean
  onCloseMobile: () => void
  onUploadFiles: (files: FileList) => void
  onDeleteBook: (bookId: string) => void
  onRetryBook: (bookId: string) => void
}

export function LibrarySidebar({
  books,
  uploadError,
  mobileOpen,
  onCloseMobile,
  onUploadFiles,
  onDeleteBook,
  onRetryBook,
}: LibrarySidebarProps) {
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null)

  // Deduplicate by stable book ID
  const uniqueBooks = useMemo(() => {
    const seen = new Set<string>()
    return books.filter((b) => {
      if (seen.has(b.id)) return false
      seen.add(b.id)
      return true
    })
  }, [books])

  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-[#243D28]/35 lg:hidden"
          onClick={onCloseMobile}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-[285px] shrink-0 flex-col border-r border-[#DFE3D5] bg-white transition-transform duration-200 lg:static lg:translate-x-0 ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {/* Top Fixed Header */}
        <div className="shrink-0 space-y-3 border-b border-[#DFE3D5] p-4">
          <div className="flex items-center justify-between">
            <img
              src="/learnexa-logo.png"
              alt="LearnExa — AI Powered Learning Companion"
              className="h-9 w-auto object-contain"
            />
            <button
              type="button"
              onClick={onCloseMobile}
              className="rounded-lg p-1.5 text-[#788276] hover:bg-[#F0EFD9] lg:hidden cursor-pointer"
              aria-label="Close library"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-[#243D28]">Your Library</h2>
            <span className="text-xs text-[#788276]">
              {uniqueBooks.length} {uniqueBooks.length === 1 ? 'book' : 'books'}
            </span>
          </div>

          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.txt,.docx"
            multiple
            className="hidden"
            onChange={(e) => {
              if (e.target.files && e.target.files.length > 0) {
                onUploadFiles(e.target.files)
                e.target.value = ''
              }
            }}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="flex w-full items-center justify-center gap-2 rounded-[12px] bg-[#355E3B] px-3.5 py-2.5 text-xs font-semibold text-[#F5F5DC] shadow-sm transition-colors hover:bg-[#243D28] cursor-pointer"
          >
            <Plus className="h-4 w-4" />
            <span>Add Books</span>
          </button>

          {uploadError && (
            <div className="flex items-start gap-2 rounded-[10px] border border-[#E2B8B6] bg-[#FDF2F2] px-3 py-2 text-[11px] text-[#8C2F2B]">
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{uploadError}</span>
            </div>
          )}
        </div>

        {/* Independent Scrollable Unified Book Cards */}
        <div className="flex-1 space-y-2.5 overflow-y-auto p-3">
          {uniqueBooks.length === 0 ? (
            <div className="rounded-[16px] border border-dashed border-[#DFE3D5] bg-[#F5F5DC]/50 p-5 text-center">
              <BookOpen className="mx-auto mb-2 h-6 w-6 text-[#788276]" />
              <p className="text-xs leading-relaxed text-[#788276]">
                No books added yet. Upload a textbook to start learning.
              </p>
            </div>
          ) : (
            uniqueBooks.map((book) => {
              const isProcessing = ACTIVE_STATUSES.has(book.status)
              const isFailed = book.status === 'Failed'
              const isReady = book.status === 'Ready'
              const isConfirming = confirmDeleteId === book.id
              const currentIdx = ALL_STAGES.indexOf(book.current_stage)

              return (
                <div
                  key={book.id}
                  title={book.filename || book.title}
                  className={`rounded-[16px] border p-3.5 transition-colors ${
                    isFailed
                      ? 'border-[#E2B8B6] bg-[#FDF2F2]'
                      : 'border-[#DFE3D5] bg-[#F5F5DC]/55'
                  }`}
                >
                  {/* Card Title & Remove Button */}
                  <div className="flex items-start justify-between gap-2">
                    <p className="min-w-0 flex-1 break-words text-xs font-semibold leading-snug text-[#243D28]">
                      📕 {book.filename || book.title}
                    </p>
                    <button
                      type="button"
                      onClick={() =>
                        setConfirmDeleteId(isConfirming ? null : book.id)
                      }
                      className="shrink-0 rounded-lg p-1 text-[#788276] transition-colors hover:bg-white hover:text-[#8C2F2B] cursor-pointer"
                      aria-label={`Remove ${book.filename}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>

                  {/* Unified Stage Checklist (shown while processing, on completion, and on failure) */}
                  <div className="mt-2.5 space-y-1">
                    {ALL_STAGES.map((stageName, idx) => {
                      const isDone =
                        isReady || (currentIdx >= 0 && idx < currentIdx)
                      const isActive =
                        isProcessing && idx === currentIdx
                      const isFailedAt =
                        isFailed && idx === currentIdx

                      return (
                        <div
                          key={stageName}
                          className={`flex items-center gap-2 text-[11px] ${
                            isDone
                              ? 'font-medium text-[#355E3B]'
                              : isActive
                                ? 'font-semibold text-[#243D28]'
                                : isFailedAt
                                  ? 'font-semibold text-[#8C2F2B]'
                                  : 'text-[#788276]'
                          }`}
                        >
                          {isDone ? (
                            <Check className="h-3.5 w-3.5 shrink-0 text-[#355E3B]" />
                          ) : isActive ? (
                            <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-[#355E3B]" />
                          ) : isFailedAt ? (
                            <X className="h-3.5 w-3.5 shrink-0 text-[#8C2F2B]" />
                          ) : (
                            <Circle className="h-3 w-3 shrink-0 opacity-45" />
                          )}
                          <span>{stageName}</span>
                        </div>
                      )
                    })}
                  </div>

                  {/* Footer: Processing / Completed / Failed */}
                  {isProcessing && (
                    <div className="mt-2.5 space-y-1.5 border-t border-[#DFE3D5] pt-2">
                      {book.progress_pct !== null && (
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#DFE3D5]">
                          <div
                            className="h-full rounded-full bg-[#355E3B] transition-all duration-300"
                            style={{ width: `${book.progress_pct}%` }}
                          />
                        </div>
                      )}
                      <div className="flex items-center justify-between text-[10px] text-[#788276]">
                        <span className="font-semibold text-[#355E3B]">
                          Processing...
                        </span>
                        {book.progress_detail && (
                          <span className="truncate pl-2">
                            {book.progress_detail}
                          </span>
                        )}
                      </div>
                    </div>
                  )}

                  {isReady && (
                    <div className="mt-2.5 space-y-1.5 border-t border-[#DFE3D5] pt-2">
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#DFE3D5]">
                        <div className="h-full w-full rounded-full bg-[#355E3B]" />
                      </div>
                      <div className="flex items-center justify-between text-[11px] font-semibold text-[#355E3B]">
                        <span className="inline-flex items-center gap-1">
                          <Check className="h-3.5 w-3.5" />
                          Completed
                        </span>
                        <span>100%</span>
                      </div>
                    </div>
                  )}

                  {isFailed && (
                    <div className="mt-2.5 space-y-1.5 border-t border-[#E2B8B6] pt-2">
                      <p className="text-[11px] font-semibold text-[#8C2F2B]">
                        Failed at {book.current_stage}
                      </p>
                      {book.error_message && (
                        <p className="text-[10px] leading-snug text-[#8C2F2B]">
                          {book.error_message}
                        </p>
                      )}
                      <button
                        type="button"
                        onClick={() => onRetryBook(book.id)}
                        className="inline-flex items-center gap-1 rounded-[8px] border border-[#E2B8B6] bg-white px-2.5 py-1 text-[10px] font-semibold text-[#8C2F2B] hover:bg-[#FDF2F2] cursor-pointer"
                      >
                        <RotateCcw className="h-3 w-3" />
                        Retry
                      </button>
                    </div>
                  )}

                  {/* Inline Delete Confirmation */}
                  {isConfirming && (
                    <div className="mt-2.5 flex items-center gap-1.5 border-t border-[#DFE3D5] pt-2">
                      <button
                        type="button"
                        onClick={() => {
                          setConfirmDeleteId(null)
                          onDeleteBook(book.id)
                        }}
                        className="flex-1 rounded-[8px] bg-[#8C2F2B] px-2 py-1 text-[11px] font-semibold text-white hover:bg-[#732522] cursor-pointer"
                      >
                        Confirm Remove
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(null)}
                        className="rounded-[8px] border border-[#DFE3D5] bg-white px-2 py-1 text-[11px] text-[#243D28] hover:bg-[#F0EFD9] cursor-pointer"
                      >
                        Cancel
                      </button>
                    </div>
                  )}
                </div>
              )
            })
          )}
        </div>
      </aside>
    </>
  )
}
