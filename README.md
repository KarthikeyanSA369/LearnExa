<img width="100" height="100" alt="LearnExa Education Logo" src="https://github.com/user-attachments/assets/028b3b7a-0e83-44c5-bf99-87c7a0bbcb30" />

# LearnExa – AI-Powered Learning Companion

**Learn smarter. Understand deeper. LearnExa.**

LearnExa is an AI-powered personalized learning platform that helps students understand academic materials through intelligent document-based conversations. Upload your study materials and interact with an AI tutor that retrieves relevant information from your documents to provide contextual explanations and answers.

## Features

- **Document Upload:** Upload academic materials in supported formats such as PDF and TXT.
- **AI-Powered Q&A:** Ask questions and receive contextual answers based on uploaded study materials.
- **Retrieval-Augmented Generation (RAG):** Retrieves relevant document content before generating responses.
- **Source Citations:** Provides source references to help students trace answers back to their study materials.
- **Multiple Explanation Modes:** Supports simple, detailed, exam preparation, and Tanglish explanations.
- **Document Processing:** Extracts text, splits content into chunks, generates embeddings, and builds a searchable vector index.
- **Chat Interface:** Interactive workspace for asking questions and learning from uploaded documents.

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite |
| Styling | Tailwind CSS |
| UI & Animation | Lucide React, Framer Motion |
| Backend | Python, FastAPI |
| AI Model | Groq API – GPT-OSS 20B |
| Embeddings | Sentence Transformers – all-MiniLM-L6-v2 |
| Vector Database | FAISS |
| Document Processing | PyMuPDF, python-docx |
| Database | SQLite, SQLAlchemy |
| Server | Uvicorn |
<img width="600" height="300" alt="LearnExa System Flow Infographic" src="https://github.com/user-attachments/assets/df555cc1-c236-4599-8a61-6e0798154538" />



## How It Works

1. Upload your academic document.
2. LearnExa extracts text from the document.
3. The extracted content is divided into smaller chunks.
4. Sentence Transformers generates vector embeddings.
5. FAISS stores and retrieves relevant document chunks.
6. The retrieved context is sent to the Groq-powered language model.
7. The AI generates an answer with relevant source references.

## Project Structure

```text
LearnExa/
├── backend/
│   ├── app/
│   ├── tests/
│   └── server.py
├── core/
│   ├── embeddings.py
│   ├── llm_engine.py
│   ├── pdf_processor.py
│   ├── rag_engine.py
│   ├── text_chunker.py
│   └── vector_store.py
├── database/
├── frontend/
│   ├── public/
│   └── src/
├── services/
├── tests/
├── .env.example
├── .gitignore
├── Dockerfile
├── docker-compose.yml
└── README.md
```

## Getting Started

### Prerequisites

- Python 3.10+
- Node.js and npm
- Git
- Groq API key

### 1. Clone the Repository

```bash
git clone https://github.com/KarthikeyanSA369/LearnExa.git
cd LearnExa
```

### 2. Configure Environment Variables

Create your environment file using the provided example:

```bash
copy .env.example .env
```

Add your Groq API key and required configuration to `.env`.

**Never commit your `.env` file or expose your API key.**

### 3. Install Backend Dependencies

```bash
pip install -r requirements.txt
```

### 4. Install Frontend Dependencies

```bash
cd frontend
npm install
```

### 5. Run the Application

Start the backend from the project root:

```bash
uvicorn backend.server:app --reload
```

Start the frontend in another terminal:

```bash
cd frontend
npm run dev
```

Open the local URL displayed by Vite in your browser.

## Environment Variables

Configure the required variables in your environment file. For example:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b
```

Refer to `.env.example` for the project's actual configuration requirements.

## Security

- Keep API keys and credentials private.
- Do not upload personal documents or sensitive information to the public repository.
- Keep uploaded documents, generated vector indexes, local databases, and logs out of Git.
- Use environment variables for secrets.

## Project Vision

LearnExa aims to make academic learning more interactive, accessible, and personalized by transforming static study materials into an intelligent learning experience.

## Author

**Karthikeyan S A**

AI & Data Science Student

GitHub: [@KarthikeyanSA369](https://github.com/KarthikeyanSA369)

---

**LearnExa – Your Personal AI Learning Companion.**
