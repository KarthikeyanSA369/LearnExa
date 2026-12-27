import { useState } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'
import type { SourceCitation } from '@/types'

interface SourceCitationsProps {
  sources: SourceCitation[]
}

export function SourceCitations({ sources }: SourceCitationsProps) {
  const [expanded, setExpanded] = useState<Record<number, boolean>>({})

  if (!sources || sources.length === 0) return null

  return (
    <div className="mt-4 border-t border-[#DFE3D5] pt-3">
      <p className="mb-2 text-[11px] font-bold uppercase tracking-wider text-[#788276]">
        Sources
      </p>
      <div className="grid gap-2 sm:grid-cols-2">
        {sources.map((src, idx) => {
          const isOpen = !!expanded[idx]
          return (
            <div
              key={`${src.book_id}-${src.page_number}-${idx}`}
              className="rounded-[12px] border border-[#DFE3D5] bg-white px-3 py-2.5"
            >
              <p className="break-words text-xs font-semibold text-[#243D28]">
                📕 {src.book_title}
              </p>
              <p className="mt-0.5 text-[11px] text-[#788276]">
                Page {src.page_number}
              </p>

              {src.excerpt && (
                <div className="mt-1.5">
                  <button
                    type="button"
                    onClick={() =>
                      setExpanded((prev) => ({ ...prev, [idx]: !prev[idx] }))
                    }
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-[#355E3B] hover:underline cursor-pointer"
                  >
                    {isOpen ? (
                      <ChevronDown className="h-3 w-3" />
                    ) : (
                      <ChevronRight className="h-3 w-3" />
                    )}
                    <span>{isOpen ? 'Hide excerpt' : 'View excerpt'}</span>
                  </button>
                  {isOpen && (
                    <p className="mt-1.5 rounded-[10px] bg-[#F5F5DC]/75 p-2.5 text-[11px] leading-relaxed text-[#243D28]">
                      {src.excerpt}...
                    </p>
                  )}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
