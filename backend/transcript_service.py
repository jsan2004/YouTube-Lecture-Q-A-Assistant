import re
from importlib import import_module
from typing import Dict, List, Optional


def extract_video_id(youtube_url: str) -> str:
    """
    Extracts the 11-character YouTube video ID from a URL or raw ID.

    Supports formats like:
    - https://www.youtube.com/watch?v=dQw4w9WgXcQ
    - https://youtu.be/dQw4w9WgXcQ?t=42
    - https://www.youtube.com/embed/dQw4w9WgXcQ
    - https://www.youtube.com/shorts/dQw4w9WgXcQ
    - https://www.youtube.com/live/dQw4w9WgXcQ
    - dQw4w9WgXcQ (raw 11-character ID)
    """
    if not youtube_url or not isinstance(youtube_url, str):
        raise ValueError("Please provide a valid YouTube URL.")

    cleaned_url = youtube_url.strip()

    # If the user already passed a plain 11-character YouTube ID
    if re.fullmatch(r"[a-zA-Z0-9_-]{11}", cleaned_url):
        return cleaned_url

    # Common regex patterns for different YouTube URL formats
    patterns = [
        r"(?:v=)([a-zA-Z0-9_-]{11})",                 # Standard watch?v=...
        r"(?:youtu\.be/)([a-zA-Z0-9_-]{11})",         # Shortened youtu.be/...
        r"(?:youtube\.com/embed/)([a-zA-Z0-9_-]{11})",# Embedded /embed/...
        r"(?:youtube\.com/shorts/)([a-zA-Z0-9_-]{11})",# Shorts /shorts/...
        r"(?:youtube\.com/live/)([a-zA-Z0-9_-]{11})", # Live streams /live/...
    ]

    for pattern in patterns:
        match = re.search(pattern, cleaned_url)
        if match:
            return match.group(1)

    raise ValueError(
        "Could not find a valid YouTube video ID in that URL. "
        "Please paste a link like https://www.youtube.com/watch?v=VIDEO_ID"
    )


def format_timestamp(seconds: float) -> str:
    """
    Converts a number of seconds into a clean MM:SS or HH:MM:SS timestamp.
    Example: 255.4 -> "04:15", 3725 -> "01:02:05"
    """
    total_seconds = int(seconds)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, secs = divmod(remainder, 60)

    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _fetch_raw_transcript(video_id: str, languages: List[str]) -> List[Dict]:
    """
    Internal helper that works with BOTH newer (v1.x) and older (v0.6.x)
    versions of `youtube-transcript-api` so you don't run into version errors.
    """
    try:
        transcript_api = import_module("youtube_transcript_api")
    except ModuleNotFoundError as exc:
        if exc.name == "youtube_transcript_api":
            raise RuntimeError(
                "youtube-transcript-api is not installed. Run: "
                "python -m pip install youtube-transcript-api"
            ) from exc
        raise

    api = transcript_api.YouTubeTranscriptApi()

    # Newer versions (v1.0+) use api.fetch(video_id, languages=...)
    if hasattr(api, "fetch"):
        fetched = api.fetch(video_id, languages=languages)
        # Convert FetchedTranscript object into a standard list of dicts
        if hasattr(fetched, "to_raw_data"):
            return fetched.to_raw_data()
        return [
            {
                "text": item.text,
                "start": item.start,
                "duration": item.duration,
            }
            for item in fetched
        ]

    # Older versions (v0.6.x) use the static method get_transcript(...)
    return transcript_api.YouTubeTranscriptApi.get_transcript(
        video_id, languages=languages
    )


def fetch_transcript(
    youtube_url: str, languages: Optional[List[str]] = None
) -> Dict:
    """
    Main Phase 1 function:
    Takes a YouTube URL, fetches the transcript, cleans each line, and
    attaches human-readable timestamps.

    Returns a dictionary containing:
    - video_id: The 11-character YouTube ID
    - segments: List of dicts with `text`, `start`, `duration`, and `timestamp`
    - full_text_with_timestamps: One readable string of the whole transcript
    """
    if languages is None:
        languages = ["en", "en-US", "en-GB"]

    # Step 1: Get the 11-character video ID
    video_id = extract_video_id(youtube_url)

    # Step 2: Fetch raw transcript data from YouTube with clear error handling
    try:
        raw_transcript = _fetch_raw_transcript(video_id, languages=languages)
    except Exception as exc:
        error_name = type(exc).__name__
        if error_name == "TranscriptsDisabled":
            raise RuntimeError(
                "Captions/transcripts are disabled for this video. Please try another video."
            ) from exc
        if error_name == "NoTranscriptFound":
            raise RuntimeError(
                f"No transcript was found in languages {languages} for this video."
            ) from exc
        if error_name == "VideoUnavailable":
            raise RuntimeError(
                "This YouTube video is unavailable, private, or removed."
            ) from exc
        if isinstance(exc, RuntimeError) and str(exc).startswith(
            "youtube-transcript-api is not installed."
        ):
            raise
        raise RuntimeError(f"Failed to fetch transcript: {exc}") from exc

    # Step 3: Clean and format every transcript line
    segments = []
    formatted_lines = []

    for entry in raw_transcript:
        # Remove extra line breaks and whitespace inside a caption line
        clean_text = " ".join(str(entry.get("text", "")).split())
        if not clean_text:
            continue

        start_seconds = float(entry.get("start", 0.0))
        duration_seconds = float(entry.get("duration", 0.0))
        timestamp_str = format_timestamp(start_seconds)

        segments.append(
            {
                "text": clean_text,
                "start": start_seconds,
                "duration": duration_seconds,
                "timestamp": timestamp_str,
            }
        )
        formatted_lines.append(f"[{timestamp_str}] {clean_text}")

    if not segments:
        raise RuntimeError("The transcript was empty for this video.")

    return {
        "video_id": video_id,
        "segments": segments,
        "full_text_with_timestamps": "\n".join(formatted_lines),
    }



# Quick Terminal Test (Run this file directly to verify Phase 1 works!)

if __name__ == "__main__":
    print("=== Phase 1 Test: YouTube Transcript Fetcher ===")
    test_url = input("Paste a YouTube video URL: ").strip()

    try:
        result = fetch_transcript(test_url)
        print(f"\nSuccess! Video ID: {result['video_id']}")
        print(f"Total caption lines fetched: {len(result['segments'])}\n")
        print("--- First 10 Timestamped Lines ---")
        for seg in result["segments"][:10]:
            print(f"[{seg['timestamp']}] {seg['text']}")
    except Exception as error:
        print(f"\nError: {error}")