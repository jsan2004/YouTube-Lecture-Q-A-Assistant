import os
from flask import Flask, jsonify, request  # type: ignore[reportMissingImports]
from flask_cors import CORS  # type: ignore[reportMissingImports]
from dotenv import load_dotenv  # type: ignore[reportMissingImports]

from transcript_service import extract_video_id, fetch_transcript
from rag_service import (
    answer_question,
    index_video_transcript,
    is_video_indexed,
)

# Load environment variables from backend/.env
load_dotenv()

# Initialize the Flask app
app = Flask(__name__)

# Enable CORS so your frontend (HTML/JS) can send requests to Flask smoothly
CORS(app)



# Route 1: Health Check (Quick way to test if Flask is running)

@app.route("/", methods=["GET"])
@app.route("/health", methods=["GET"])
def health_check():
    """
    Returns a simple JSON message confirming the API is online.
    Visit http://127.0.0.1:5000/health in your browser to test.
    """
    return jsonify(
        {
            "status": "ok",
            "message": "YouTube Lecture Q&A RAG API is running!",
        }
    ), 200



# Route 2: Process a YouTube Video (Fetch Transcript + Store in ChromaDB)

@app.route("/process-video", methods=["POST"])
def process_video():
    """
    Expects JSON body:
    {
        "url": "https://www.youtube.com/watch?v=...",
        "force_reindex": false   (optional)
    }
    """
    data = request.get_json(silent=True) or {}
    youtube_url = (data.get("url") or "").strip()
    force_reindex = bool(data.get("force_reindex", False))

    if not youtube_url:
        return jsonify({"error": "Please provide a YouTube 'url' in the request body."}), 400

    try:
        # Step 1: Validate and extract the 11-character YouTube Video ID
        video_id = extract_video_id(youtube_url)

        # Optimization: If the video is already in ChromaDB and we don't need
        # to force a refresh, skip downloading the transcript again!
        if is_video_indexed(video_id) and not force_reindex:
            index_info = index_video_transcript(
                video_id=video_id,
                segments=[],
                force_reindex=False,
            )
            return jsonify(
                {
                    "status": "success",
                    "video_id": video_id,
                    "chunks_stored": index_info["chunks_stored"],
                    "already_indexed": True,
                    "message": "Video was already processed and loaded from local memory!",
                }
            ), 200

        # Step 2: Fetch the timestamped transcript from YouTube
        transcript_data = fetch_transcript(youtube_url)

        # Step 3: Split into overlapping chunks and store in ChromaDB
        index_info = index_video_transcript(
            video_id=transcript_data["video_id"],
            segments=transcript_data["segments"],
            force_reindex=force_reindex,
        )

        return jsonify(
            {
                "status": "success",
                "video_id": index_info["video_id"],
                "chunks_stored": index_info["chunks_stored"],
                "already_indexed": index_info["already_indexed"],
                "message": "Transcript processed and ready for Q&A!",
            }
        ), 200

    except ValueError as err:
        # Invalid URL or missing parameters
        return jsonify({"error": str(err)}), 400
    except RuntimeError as err:
        # Transcript disabled, video unavailable, or chunking error
        return jsonify({"error": str(err)}), 422
    except Exception as err:
        # Catch-all for unexpected server issues
        return jsonify({"error": f"Unexpected server error: {err}"}), 500



# Route 3: Ask a Question About a Processed Video

@app.route("/ask", methods=["POST"])
def ask_question():
    """
    Expects JSON body:
    {
        "video_id": "1bUy-1hGZpI",        (or "url": "https://youtube.com/...")
        "question": "How did the speaker fix the error?",
        "top_k": 4                         (optional, default 4)
    }
    """
    data = request.get_json(silent=True) or {}
    video_id = (data.get("video_id") or "").strip()
    youtube_url = (data.get("url") or "").strip()
    question = (data.get("question") or "").strip()

    # Validate top_k safely (keep between 1 and 8)
    try:
        top_k = int(data.get("top_k", 4))
        top_k = max(1, min(top_k, 8))
    except (TypeError, ValueError):
        top_k = 4

    if not question:
        return jsonify({"error": "Please provide a 'question' in the request body."}), 400

    try:
        # Allow callers to pass either `video_id` or full `url`
        if not video_id and youtube_url:
            video_id = extract_video_id(youtube_url)
        elif video_id:
            video_id = extract_video_id(video_id)
        else:
            return jsonify(
                {"error": "Please provide either 'video_id' or 'url' in the request body."}
            ), 400

        # Run the RAG pipeline (ChromaDB retrieval + Gemini answer generation)
        result = answer_question(
            video_id=video_id,
            question=question,
            top_k=top_k,
        )

        return jsonify(
            {
                "status": "success",
                "video_id": video_id,
                "question": question,
                "answer": result["answer"],
                "sources": result["sources"],
            }
        ), 200

    except ValueError as err:
        return jsonify({"error": str(err)}), 400
    except RuntimeError as err:
        return jsonify({"error": str(err)}), 502
    except Exception as err:
        return jsonify({"error": f"Unexpected server error: {err}"}), 500



# Run the Flask Development Server

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    print(f"Starting YouTube Lecture Q&A Flask Server on http://127.0.0.1:{port}")
    # debug=True automatically reloads the server when you edit code
    app.run(host="127.0.0.1", port=port, debug=True)