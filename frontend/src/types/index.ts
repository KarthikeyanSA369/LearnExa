export type ExplanationMode =
  | 'Simple Explanation'
  | 'Detailed Explanation'
  | 'Exam Preparation'
  | 'Tanglish Explanation'

export interface BookRecord {
  id: string
  job_id: string | null
  title: string
  filename: string
  author: string
  subject: string
  file_format: string
  total_pages: number
  status: string
  current_stage: string
  completed_stages?: string[]
  progress_detail: string | null
  progress_pct: number | null
  error_message: string | null
  created_at: string
  updated_at: string
  completed_at: string
}

export interface SourceCitation {
  book_id: string
  book_title: string
  chapter_title: string
  page_number: number
  excerpt?: string
  score?: number
}

export interface ChatMessage {
  id?: string
  role: 'user' | 'assistant'
  content: string
  answer_mode?: string
  sources?: SourceCitation[]
}

export interface ConversationRecord {
  id: string
  title: string
  book_id: string | null
  updated_at: string
  messages: ChatMessage[]
}
