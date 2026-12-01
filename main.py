
import os
import json
import math
import random
import subprocess
import urllib.request
import urllib.parse
from datetime import date
from pathlib import Path

import edge_tts

# =========================
# HOLLOW SIGNAL PRODUCTION
# =========================

BASE = Path(__file__).parent
OUT = BASE / "output"
OUT.mkdir(exist_ok=True)

VOICE = "en-US-GuyNeural"
PEXELS_KEY = os.getenv("PEXELS_API_KEY", "")
WIDTH, HEIGHT = 1080, 1920
FPS = 30

def run(cmd):
    subprocess.run(cmd, check=True)

def get_duration(audio):
    result = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio)
    ])
    return float(result.decode().strip())

def select_story():
    stories = json.loads((BASE / "stories.json").read_text())
    index = date.today().toordinal() % len(stories)
    return stories[index]

def search_pexels(query):
    if not PEXELS_KEY:
        return None

    url = "https://api.pexels.com/videos/search?" + urllib.parse.urlencode({
        "query": query,
        "orientation": "portrait",
        "per_page": 15
    })

    req = urllib.request.Request(
        url,
        headers={"Authorization": PEXELS_KEY}
    )

    with urllib.request.urlopen(req, timeout=30) as response:
        data = json.loads(response.read())

    videos = data.get("videos", [])
    if not videos:
        return None

    video = random.choice(videos)
    files = sorted(
        video.get("video_files", []),
        key=lambda x: x.get("width", 0)
    )

    suitable = [
        f for f in files
        if f.get("width", 0) >= 720
        and f.get("file_type") == "video/mp4"
    ]

    if not suitable:
        return None

    return suitable[-1]["link"]

def download(url, destination):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "HOLLOW-SIGNAL/1.0"}
    )
    with urllib.request.urlopen(req, timeout=60) as response:
        destination.write_bytes(response.read())

def timestamp(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours:02}:{minutes:02}:{secs:06.3f}".replace(".", ",")

def create_captions(text, duration, path):
    words = text.split()
    chunk_size = 7
    chunks = [
        " ".join(words[i:i + chunk_size])
        for i in range(0, len(words), chunk_size)
    ]

    chunk_duration = duration / len(chunks)
    lines = []

    for i, chunk in enumerate(chunks):
        start = i * chunk_duration
        end = min((i + 1) * chunk_duration, duration)

        lines.append(
            f"{i+1}\n"
            f"{timestamp(start)} --> {timestamp(end)}\n"
            f"{chunk.upper()}\n"
        )

    path.write_text("\n".join(lines), encoding="utf-8")

async def generate_voice(text, output):
    communicate = edge_tts.Communicate(
        text=text,
        voice=VOICE,
        rate="-5%",
        pitch="-2Hz"
    )
    await communicate.save(str(output))

def render(story):
    import asyncio

    title = story["title"]
    narration = story["narration"]

    audio = OUT / "narration.mp3"
    video = OUT / "background.mp4"
    captions = OUT / "captions.srt"
    final = OUT / "hollow_signal.mp4"

    print("Generating narration...")
    asyncio.run(generate_voice(narration, audio))

    duration = get_duration(audio)
    print(f"Narration length: {duration:.1f} seconds")

    print("Searching for cinematic footage...")
    footage_url = search_pexels("dark cinematic horror night fog")

    if footage_url:
        download(footage_url, video)
    else:
        print("No footage API key/results. Using cinematic fallback background.")

    create_captions(narration, duration, captions)

    if video.exists():
        input_video = [
            "-stream_loop", "-1",
            "-i", str(video)
        ]
        video_filter = (
            "scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,"
            "eq=contrast=1.15:brightness=-0.08:saturation=0.75,"
            "vignette,"
            "subtitles=captions.srt:"
            "force_style='FontName=Arial,FontSize=16,"
            "Bold=1,Outline=2,Shadow=1,"
            "Alignment=2,MarginV=180'"
        )
    else:
        input_video = [
            "-f", "lavfi",
            "-i", "color=c=0x101018:s=1080x1920:r=30"
        ]
        video_filter = (
            "subtitles=captions.srt:"
            "force_style='FontName=Arial,FontSize=16,"
            "Bold=1,Outline=2,Shadow=1,"
            "Alignment=2,MarginV=180'"
        )

    command = [
        "ffmpeg", "-y",
        *input_video,
        "-i", str(audio),
        "-t", str(duration),
        "-vf", video_filter,
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "22",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        "-shortest",
        str(final)
    ]

    print("Rendering final video...")
    run(command)

    print(f"\nVIDEO COMPLETE: {final}")
    print(f"TITLE: {title}")
    return final

if __name__ == "__main__":
    story = select_story()
    print(f"Selected story: {story['title']}")
    render(story)
