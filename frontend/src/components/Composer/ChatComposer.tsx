import { useEffect, useRef, useState } from 'react'
import {
  ArrowUp,
  Check,
  ChevronDown,
  Loader2,
  Plus,
  Sparkles,
} from 'lucide-react'
import type { ExplanationMode } from '@/types'

const EXPLANATION_MODES: { value: ExplanationMode; hint: string }[] = [
  { value: 'Simple Explanation', hint: 'Clear & beginner-friendly' },
  { value: 'Detailed Explanation', hint: 'Thorough step-by-step' },
  { value: 'Exam Preparation', hint: 'Structured key points' },
  { value: 'Tanglish Explanation', hint: 'Tamil + English script' },
]

interface ChatComposerProps {
  mode: ExplanationMode
  onChangeMode: (mode: ExplanationMode) => void
  onSend: (text: string) => void
  onUploadFiles: (files: FileList) => void
  isSending: boolean
}

export function ChatComposer({
  mode,
  onChangeMode,
  onSend,
  onUploadFiles,
  isSending,
}: ChatComposerProps) {
  const [text, setText] = useState('')
  const [modeOpen, setModeOpen] = useState(false)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const attachRef = useRef<HTMLInputElement>(null)
  const modeContainerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!modeOpen) return
    const handleClickOutside = (e: MouseEvent) => {
      if (
        modeContainerRef.current &&
        !modeContainerRef.current.contains(e.target as Node)
      ) {
        setModeOpen(false)
      }
    }
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setModeOpen(false)
    }
    document.addEventListener('mousedown', handleClickOutside)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [modeOpen])

  const handleInput = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setText(e.target.value)
    const el = e.target
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`
  }

  const handleSubmit = () => {
    const trimmed = text.trim()
    if (!trimmed || isSending) return
    setText('')
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
    }
    onSend(trimmed)
  }

  return (
    <div className="shrink-0 bg-[#F5F5DC] px-4 pt-2 pb-3 sm:px-6">
      <div className="mx-auto max-w-3xl">
        <div className="rounded-[26px] border border-[#DFE3D5] bg-white px-4 pt-3 pb-2.5 shadow-[0_6px_24px_rgba(36,61,40,0.08)] transition-shadow focus-within:border-[#355E3B]/55">
          <textarea
            ref={textareaRef}
            rows={1}
            value={text}
            onChange={handleInput}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                handleSubmit()
              }
            }}
            placeholder="Ask anything about your textbooks..."
            className="max-h-[180px] min-h-[38px] w-full resize-none bg-transparent text-sm leading-relaxed text-[#243D28] placeholder:text-[#788276] focus:outline-none"
          />

          <div className="mt-2 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <input
                ref={attachRef}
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
                onClick={() => attachRef.current?.click()}
                title="Upload textbook (PDF, TXT, DOCX)"
                aria-label="Attach textbook"
                className="flex h-8 w-8 items-center justify-center rounded-full border border-[#DFE3D5] bg-[#F5F5DC]/60 text-[#243D28] transition-colors hover:bg-[#F0EFD9] cursor-pointer"
              >
                <Plus className="h-4 w-4" />
              </button>

              {/* Custom Accessible Explanation Mode Dropdown (opens upwards) */}
              <div ref={modeContainerRef} className="relative z-40">
                <button
                  type="button"
                  onClick={() => setModeOpen((v) => !v)}
                  aria-haspopup="listbox"
                  aria-expanded={modeOpen}
                  aria-label="Explanation Mode"
                  className={`inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-xs font-medium transition-colors cursor-pointer ${
                    modeOpen
                      ? 'border-[#355E3B] bg-[#F0EFD9] text-[#243D28]'
                      : 'border-[#DFE3D5] bg-[#F5F5DC]/75 text-[#243D28] hover:bg-[#F0EFD9]'
                  }`}
                >
                  <Sparkles className="h-3.5 w-3.5 shrink-0 text-[#355E3B]" />
                  <span>{mode}</span>
                  <ChevronDown
                    className={`h-3.5 w-3.5 shrink-0 text-[#788276] transition-transform duration-150 ${
                      modeOpen ? 'rotate-180 text-[#355E3B]' : ''
                    }`}
                  />
                </button>

                {modeOpen && (
                  <div
                    role="listbox"
                    aria-label="Select Explanation Mode"
                    className="absolute bottom-full left-0 z-50 mb-2 w-60 rounded-[16px] border border-[#DFE3D5] bg-white p-1.5 shadow-[0_12px_32px_rgba(36,61,40,0.14)]"
                  >
                    {EXPLANATION_MODES.map((item) => {
                      const selected = item.value === mode
                      return (
                        <button
                          key={item.value}
                          type="button"
                          role="option"
                          aria-selected={selected}
                          onClick={() => {
                            onChangeMode(item.value)
                            setModeOpen(false)
                          }}
                          className={`flex w-full items-center justify-between gap-2 rounded-[11px] px-3 py-2 text-left transition-colors cursor-pointer ${
                            selected
                              ? 'bg-[#F0EFD9] text-[#243D28]'
                              : 'text-[#243D28] hover:bg-[#F5F5DC]/80'
                          }`}
                        >
                          <div>
                            <p className="text-xs font-semibold">{item.value}</p>
                            <p className="text-[10px] text-[#788276]">
                              {item.hint}
                            </p>
                          </div>
                          {selected && (
                            <Check className="h-4 w-4 shrink-0 text-[#355E3B]" />
                          )}
                        </button>
                      )
                    })}
                  </div>
                )}
              </div>
            </div>

            <button
              type="button"
              onClick={handleSubmit}
              disabled={!text.trim() || isSending}
              aria-label="Send message"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#355E3B] text-[#F5F5DC] transition-colors hover:bg-[#243D28] disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
            >
              {isSending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <ArrowUp className="h-4 w-4" />
              )}
            </button>
          </div>
        </div>

        <p className="mt-1.5 text-center text-[11px] text-[#788276]">
          LearnExa AI answers using your uploaded textbooks. Verify important details with source pages.
        </p>
      </div>
    </div>
  )
}
