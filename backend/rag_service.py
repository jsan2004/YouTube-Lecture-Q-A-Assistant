import os
from typing import Dict, List, Optional
from importlib import import_module

try:
    chromadb = import_module("chromadb")
except ImportError as exc:
    raise ImportError(
        "The 'chromadb' package is required. Install it with: pip install chromadb"
    ) from exc
try:
    load_dotenv = import_module("dotenv").load_dotenv
except ImportError as exc:
    raise ImportError(
        "The 'python-dotenv' package is required. Install it with: pip install python-dotenv"
    ) from exc
from google import genai
from transcript_service import fetch_transcript, format_timestamp

# Load environment variables from backend/.env (including GEMINI_API_KEY)
load_dotenv()


# Configuration

CHROMA_DB_PATH = os.path.join(os.path.dirname(__file__), "chroma_db")
COLLECTION_NAME = "youtube_transcripts"
DEFAULT_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

# Initialize a persistent local ChromaDB client (saves data in backend/chroma_db/)
_chroma_client = chromadb.PersistentClient(path=CHROMA_DB_PATH)
_collection = _chroma_client.get_or_create_collection(name=COLLECTION_NAME)


def _get_gemini_client() -> genai.Client:
    """
    Creates and returns a Gemini API client using GEMINI_API_KEY from .env.
    Raises a helpful error if the key is missing.
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_actual_api_key_here":
        raise RuntimeError(
            "GEMINI_API_KEY is missing or not set. "
            "Please add your real API key to backend/.env."
        )
    return genai.Client(api_key=api_key)



# Phase 2A: Smart Timestamped Chunking

def chunk_transcript(
    segments: List[Dict],
    video_id: str,
    max_chars: int = 800,
    overlap_segments: int = 2,
) -> List[Dict]:
    """
    Combines individual short caption lines into larger, meaningful chunks
    while preserving exact start/end timestamps.

    Why overlap?
    Keeping the last 2 caption lines from the previous chunk ensures that if
    the speaker explains a concept across a chunk boundary, the context stays intact.
    """
    if not segments:
        return []

    chunks: List[Dict] = []
    current_segments: List[Dict] = []
    current_length = 0
    chunk_index = 0

    for seg in segments:
        seg_text = seg["text"]

        # If adding this line exceeds max_chars, finalize the current chunk
        if current_segments and (current_length + len(seg_text) + 1 > max_chars):
            chunks.append(_build_chunk(current_segments, video_id, chunk_index))
            chunk_index += 1

            # Keep the last few segments as overlap for the next chunk
            current_segments = (
                current_segments[-overlap_segments:] if overlap_segments > 0 else []
            )
            current_length = sum(len(s["text"]) + 1 for s in current_segments)

        current_segments.append(seg)
        current_length += len(seg_text) + 1

    # Save any remaining segments as the final chunk
    if current_segments:
        chunks.append(_build_chunk(current_segments, video_id, chunk_index))

    return chunks


def _build_chunk(segments: List[Dict], video_id: str, chunk_index: int) -> Dict:
    """
    Helper to assemble a single chunk dictionary with clean text and metadata.
    """
    start_seconds = int(segments[0]["start"])
    last_seg = segments[-1]
    end_seconds = int(last_seg["start"] + last_seg.get("duration", 0))

    start_ts = format_timestamp(start_seconds)
    end_ts = format_timestamp(end_seconds)
    combined_text = " ".join(s["text"] for s in segments)

    return {
        "id": f"{video_id}_chunk_{chunk_index}",
        "text": f"[{start_ts} - {end_ts}] {combined_text}",
        "metadata": {
            "video_id": video_id,
            "chunk_index": chunk_index,
            "start_seconds": start_seconds,
            "end_seconds": end_seconds,
            "start_timestamp": start_ts,
            "end_timestamp": end_ts,
            "youtube_url": f"https://www.youtube.com/watch?v={video_id}&t={start_seconds}s",
        },
    }



# Phase 2B: Store Chunks in ChromaDB

def is_video_indexed(video_id: str) -> bool:
    """
    Checks if a video's transcript chunks are already stored in ChromaDB.
    """
    existing = _collection.get(where={"video_id": video_id}, limit=1)
    return bool(existing and existing.get("ids"))


def index_video_transcript(
    video_id: str, segments: List[Dict], force_reindex: bool = False
) -> Dict:
    """
    Chunks a video's transcript and stores it in ChromaDB.
    Skips re-indexing if the video is already stored (unless force_reindex=True).
    """
    if is_video_indexed(video_id):
        if not force_reindex:
            existing = _collection.get(where={"video_id": video_id})
            return {
                "video_id": video_id,
                "chunks_stored": len(existing.get("ids", [])),
                "already_indexed": True,
            }
        # Delete old chunks before re-indexing
        _collection.delete(where={"video_id": video_id})

    chunks = chunk_transcript(segments=segments, video_id=video_id)
    if not chunks:
        raise RuntimeError("No chunks could be created from this transcript.")

    # ChromaDB automatically converts `documents` into vector embeddings
    _collection.add(
        ids=[c["id"] for c in chunks],
        documents=[c["text"] for c in chunks],
        metadatas=[c["metadata"] for c in chunks],
    )

    return {
        "video_id": video_id,
        "chunks_stored": len(chunks),
        "already_indexed": False,
    }



# Phase 3: Retrieve Relevant Chunks & Generate Answer with Gemini

def retrieve_relevant_chunks(
    video_id: str, question: str, top_k: int = 4
) -> List[Dict]:
    """
    Searches ChromaDB for the `top_k` transcript chunks whose meaning best
    matches the user's question (filtered strictly to the given video_id).
    """
    if not is_video_indexed(video_id):
        raise ValueError(
            "This video has not been processed yet. Please process the YouTube URL first."
        )

    results = _collection.query(
        query_texts=[question],
        n_results=top_k,
        where={"video_id": video_id},
    )

    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]

    retrieved = []
    for doc, meta in zip(documents, metadatas):
        retrieved.append(
            {
                "text": doc,
                "start_timestamp": meta.get("start_timestamp", "00:00"),
                "end_timestamp": meta.get("end_timestamp", "00:00"),
                "start_seconds": meta.get("start_seconds", 0),
                "youtube_url": meta.get("youtube_url", ""),
            }
        )

    return retrieved


def answer_question(
    video_id: str, question: str, top_k: int = 4
) -> Dict:
    """
    Full RAG flow:
    1. Retrieve the most relevant timestamped chunks from ChromaDB.
    2. Pass those chunks + the user's question to Gemini.
    3. Return the AI answer along with clickable timestamp sources.
    """
    cleaned_question = (question or "").strip()
    if not cleaned_question:
        raise ValueError("Please enter a question.")

    # Step 1: Retrieve relevant transcript chunks
    relevant_chunks = retrieve_relevant_chunks(
        video_id=video_id,
        question=cleaned_question,
        top_k=top_k,
    )

    if not relevant_chunks:
        return {
            "answer": "I couldn't find any relevant sections in this video's transcript.",
            "sources": [],
        }

    # Step 2: Format context for the LLM prompt
    context_block = "\n\n".join(
        f"Excerpt {i + 1}:\n{chunk['text']}"
        for i, chunk in enumerate(relevant_chunks)
    )

    prompt = f"""You are a helpful study assistant for a YouTube Lecture Q&A Tool.
Answer the user's question using ONLY the transcript excerpts provided below.

Rules:
- Be clear, concise, and easy to understand.
- Cite the exact timestamp(s) (like [04:15]) when referring to specific points in the video.
- If the answer is not covered in the provided excerpts, politely say that the video transcript does not mention it.

Transcript Excerpts:
{context_block}

User Question:
{cleaned_question}

Answer:"""

    # Step 3: Ask Gemini to generate the grounded response
    try:
        client = _get_gemini_client()
        response = client.models.generate_content(
            model=DEFAULT_GEMINI_MODEL,
            contents=prompt,
        )
        answer_text = (response.text or "").strip()
    except Exception as exc:
        raise RuntimeError(f"Gemini API error: {exc}") from exc

    # Build clean source list for the UI (deduplicated by timestamp)
    sources = [
        {
            "timestamp": c["start_timestamp"],
            "end_timestamp": c["end_timestamp"],
            "start_seconds": c["start_seconds"],
            "youtube_url": c["youtube_url"],
            "excerpt": c["text"][:220] + ("..." if len(c["text"]) > 220 else ""),
        }
        for c in relevant_chunks
    ]

    return {
        "answer": answer_text,
        "sources": sources,
    }



# Quick Terminal Test (Run this file directly to test Phase 2 & 3!)

if __name__ == "__main__":
    print("=== Phase 2 & 3 Test: YouTube RAG Q&A ===")
    url = input("1. Paste a YouTube video URL: ").strip()

    try:
        print("\nFetching transcript...")
        transcript_data = fetch_transcript(url)
        vid = transcript_data["video_id"]

        print("Chunking and storing in ChromaDB (first run downloads a small local embedding model)...")
        index_info = index_video_transcript(vid, transcript_data["segments"])
        status = "Loaded from cache" if index_info["already_indexed"] else "Newly indexed"
        print(f"Done! ({status}: {index_info['chunks_stored']} chunks saved for video {vid})\n")

        while True:
            user_q = input("Ask a question about the video (or type 'exit'): ").strip()
            if user_q.lower() in {"exit", "quit", "q"}:
                break
            if not user_q:
                continue

            print("\nThinking...")
            result = answer_question(vid, user_q)
            print("\n--- AI Answer ---")
            print(result["answer"])
            print("\n--- Referenced Timestamps ---")
            for src in result["sources"]:
                print(f"• [{src['timestamp']}] {src['youtube_url']}")
            print()

    except Exception as error:
        print(f"\nError: {error}")