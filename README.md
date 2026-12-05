YouTube Lecture Q&A — RAG Study Assistant

An AI-powered Retrieval-Augmented Generation (RAG) web application that lets you chat with any YouTube lecture, coding tutorial, or podcast. Instead of scrubbing through a 2-hour video to find one specific explanation, paste a YouTube link, ask your question, and get a grounded answer with clickable timestamps that jump straight to the exact moment in the embedded video player.

Features

Automatic Transcript Extraction: Fetches video captions directly via youtube-transcript-api (no audio downloading or transcription needed).

Timestamped Chunking & Local Caching: Splits transcripts into overlapping chunks with start/end timestamps and stores them locally in ChromaDB so previously processed videos load instantly.

Grounded AI Answers: Uses Google Gemini (gemini-3.5-flash-lite) to answer strictly based on the retrieved transcript excerpts—reducing hallucinations.

Interactive Video Player & Clickable Timestamps: Click any ▶ MM:SS badge inside an answer or source chip to jump the embedded YouTube player directly to that moment.

Quick Starter Prompts: One-click buttons to summarize key takeaways, extract main concepts, or list tools/examples mentioned.

How It Works (RAG Pipeline)

YouTube URL
   │
   ▼
[1. Transcript Service] ──► Fetches timestamped captions (youtube-transcript-api)
   │
   ▼
[2. Chunking & Storage] ──► Splits into overlapping chunks & saves embeddings in ChromaDB
   │
   ▼
User Question ────────────► Searches ChromaDB for top-k most relevant transcript chunks
   │
   ▼
[3. Answer Generation]  ──► Sends retrieved chunks + question to Gemini API
   │
   ▼
Grounded Answer + Clickable Timestamp Sources


Tech Stack

Backend: Python, Flask, Flask-CORS, python-dotenv

RAG & AI: youtube-transcript-api, ChromaDB (Local Vector Database), Google Gemini API (google-genai)

Frontend: HTML5, Tailwind CSS, Custom CSS, Vanilla JavaScript

Project Structure

youtube-lecture-qa-rag/
├── frontend/
│   ├── index.html              # Main UI layout & embedded YouTube player
│   ├── style.css               # Custom scrollbar & typing animations
│   └── script.js               # API calls, chat rendering & timestamp seeking
├── backend/
│   ├── app.py                  # Flask REST API server & routes
│   ├── transcript_service.py   # Video ID extraction & transcript fetching
│   ├── rag_service.py          # Chunking, ChromaDB indexing & Gemini Q&A
│   ├── requirements.txt        # Python dependencies
│   └── .env                    # Secret API key (not committed to Git)
├── .gitignore
└── README.md


Getting Started

Prerequisites

Python 3.9+ installed on your machine

A free Gemini API Key from Google AI Studio

1. Set Up the Backend

cd backend

# Create a virtual environment
python -m venv venv

# Activate it (Windows)
venv\Scripts\activate

# Activate it (Mac / Linux)
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt


2. Configure Environment Variables

Create a .env file inside the backend/ folder and add your Gemini API key:

GEMINI_API_KEY=your_actual_gemini_api_key_here


3. Start the Flask Server

python app.py


The backend API will start at http://127.0.0.1:5000.

4. Launch the Frontend

Open frontend/index.html directly in your browser (or use the Live Server extension in VS Code). Check that the status indicator in the top-right corner says Flask API Online, paste any YouTube lecture URL with captions enabled, and start asking questions!

API Endpoints

Endpoint

Method

Description

/health

GET

Verifies that the Flask API server is running.

/process-video

POST

Accepts {"url": "..."}, fetches the transcript, and indexes chunks in ChromaDB.

/ask

POST

Accepts {"video_id": "...", "question": "..."} and returns the AI answer with timestamped sources.

Future Improvements

Sidebar history to quickly switch between previously indexed lectures

Support for multi-language transcripts and translation

Export Q&A notes and video summaries to Markdown or PDF