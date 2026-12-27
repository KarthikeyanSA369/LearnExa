import { motion } from 'framer-motion'
import { BookText, HelpCircle, Lightbulb, ListChecks } from 'lucide-react'

const SUGGESTED_PROMPTS = [
  { label: 'Summarize this chapter.', icon: BookText },
  { label: 'Explain an important concept.', icon: Lightbulb },
  { label: 'Generate exam preparation questions.', icon: ListChecks },
  { label: 'Find the important topics in this book.', icon: HelpCircle },
]

interface WelcomeScreenProps {
  onSelectPrompt: (prompt: string) => void
}

export function WelcomeScreen({ onSelectPrompt }: WelcomeScreenProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25 }}
      className="mx-auto flex h-full max-w-2xl flex-col items-center justify-center px-4 py-10 text-center"
    >
      <img
        src="/learnexa-logo.png"
        alt="LearnExa — AI Powered Learning Companion"
        className="mb-4 h-16 w-auto object-contain"
      />
      <h2 className="font-display text-2xl font-bold text-[#243D28] sm:text-3xl">
        Welcome to LearnExa!
      </h2>
      <p className="mt-2 text-sm text-[#788276]">
        Your personal AI-powered textbook learning companion.
      </p>
      <p className="mt-1 text-xs text-[#788276]">
        Select a book and ask anything to get started.
      </p>

      <div className="mt-7 grid w-full gap-3 sm:grid-cols-2">
        {SUGGESTED_PROMPTS.map((item) => {
          const Icon = item.icon
          return (
            <button
              key={item.label}
              type="button"
              onClick={() => onSelectPrompt(item.label)}
              className="group flex items-center gap-3 rounded-[16px] border border-[#DFE3D5] bg-white p-4 text-left shadow-[0_2px_8px_rgba(36,61,40,0.03)] transition-all hover:border-[#355E3B]/50 hover:bg-[#F0EFD9]/50 cursor-pointer"
            >
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-[#F0EFD9] text-[#355E3B] transition-colors group-hover:bg-[#355E3B] group-hover:text-[#F5F5DC]">
                <Icon className="h-4 w-4" />
              </div>
              <span className="text-xs font-semibold text-[#243D28]">
                {item.label}
              </span>
            </button>
          )
        })}
      </div>
    </motion.div>
  )
}
