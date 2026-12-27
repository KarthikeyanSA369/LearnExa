import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism'
import { Check, Copy, Sparkles } from 'lucide-react'
import { SourceCitations } from '@/components/Sources/SourceCitations'
import type { ChatMessage } from '@/types'

interface MessageListProps {
  messages: ChatMessage[]
  isStreaming: boolean
}

export function MessageList({ messages, isStreaming }: MessageListProps) {
  const bottomRef = useRef<HTMLDivElement>(null)
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isStreaming])

  const handleCopy = (content: string, idx: number) => {
    navigator.clipboard.writeText(content)
    setCopiedIdx(idx)
    setTimeout(() => setCopiedIdx(null), 1800)
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6 px-4 py-6 sm:px-6">
      {messages.map((msg, idx) => {
        if (msg.role === 'user') {
          return (
            <div key={idx} className="flex justify-end">
              <div className="max-w-[82%] rounded-[18px] rounded-br-[6px] border border-[#DFE3D5] bg-[#F0EFD9] px-4 py-2.5 text-sm leading-relaxed text-[#243D28] shadow-[0_1px_4px_rgba(36,61,40,0.04)]">
                {msg.content}
              </div>
            </div>
          )
        }

        const isLastStreaming = isStreaming && idx === messages.length - 1

        return (
          <div key={idx} className="space-y-2 text-[#243D28]">
            <div className="flex items-center gap-2">
              <span className="flex h-6 w-6 items-center justify-center rounded-[8px] bg-[#355E3B] text-[#F5F5DC]">
                <Sparkles className="h-3.5 w-3.5" />
              </span>
              <span className="text-xs font-semibold text-[#243D28]">
                LearnExa AI
              </span>
              {msg.answer_mode && (
                <span className="rounded-full border border-[#DFE3D5] bg-white px-2.5 py-0.5 text-[11px] font-medium text-[#788276]">
                  {msg.answer_mode}
                </span>
              )}
            </div>

            <div className="pl-8">
              <div className="prose prose-sm max-w-none text-[15px] leading-7 text-[#243D28] prose-headings:font-display prose-headings:text-[#243D28] prose-strong:text-[#243D28] prose-table:border-collapse prose-th:border prose-th:border-[#DFE3D5] prose-th:bg-[#F0EFD9] prose-th:px-3 prose-th:py-1.5 prose-td:border prose-td:border-[#DFE3D5] prose-td:px-3 prose-td:py-1.5">
                {msg.content ? (
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={{
                      code({ className, children, ...props }) {
                        const match = /language-(\w+)/.exec(className || '')
                        const codeStr = String(children).replace(/\n$/, '')
                        if (match) {
                          return (
                            <SyntaxHighlighter
                              style={oneDark}
                              language={match[1]}
                              PreTag="div"
                              customStyle={{
                                borderRadius: '12px',
                                fontSize: '12px',
                                margin: '12px 0',
                              }}
                            >
                              {codeStr}
                            </SyntaxHighlighter>
                          )
                        }
                        return (
                          <code
                            className="rounded bg-[#F0EFD9] px-1.5 py-0.5 font-mono text-xs text-[#243D28]"
                            {...props}
                          >
                            {children}
                          </code>
                        )
                      },
                    }}
                  >
                    {msg.content}
                  </ReactMarkdown>
                ) : (
                  <span className="inline-flex items-center gap-2 text-xs text-[#788276]">
                    <Sparkles className="h-3.5 w-3.5 animate-pulse text-[#355E3B]" />
                    Retrieving textbook context &amp; generating answer...
                  </span>
                )}
              </div>

              {!isLastStreaming && msg.content && (
                <div className="mt-2 flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleCopy(msg.content, idx)}
                    className="inline-flex items-center gap-1 rounded-[8px] px-2 py-1 text-xs text-[#788276] transition-colors hover:bg-[#F0EFD9] hover:text-[#243D28] cursor-pointer"
                  >
                    {copiedIdx === idx ? (
                      <Check className="h-3.5 w-3.5 text-[#355E3B]" />
                    ) : (
                      <Copy className="h-3.5 w-3.5" />
                    )}
                    <span>{copiedIdx === idx ? 'Copied' : 'Copy'}</span>
                  </button>
                </div>
              )}

              {msg.sources && msg.sources.length > 0 && (
                <SourceCitations sources={msg.sources} />
              )}
            </div>
          </div>
        )
      })}
      <div ref={bottomRef} />
    </div>
  )
}
