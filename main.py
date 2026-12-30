import os
import subprocess
import uuid
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import yt_dlp

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

PROJECT_DIR = Path(__file__).resolve().parent
DOWNLOAD_DIR = PROJECT_DIR / "downloads"
STATIC_DIR = PROJECT_DIR / "static"
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)


class VideoRequest(BaseModel):
    url: str
    audio_only: bool = False
    quality: str = "1080"


@app.get("/api/status")
def status():
    cookie_file = os.getenv("YOUTUBE_COOKIES_FILE", "").strip()
    configured_cookie = bool(cookie_file and Path(cookie_file).expanduser().is_file())
    browser = os.getenv("YOUTUBE_COOKIES_FROM_BROWSER", "").strip().lower()
    return {
        "authenticated": configured_cookie or bool(browser),
        "cookie_file_configured": configured_cookie,
        "browser_configured": bool(browser),
    }


def make_windows_compatible_mp4(source: Path) -> None:
    if source.suffix.lower() != ".mp4":
        return

    streams = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name,pix_fmt",
            "-of",
            "json",
            str(source),
        ],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    import json

    stream_data = json.loads(streams.stdout).get("streams", [])
    video = next((s for s in stream_data if s.get("codec_type") == "video"), None)
    audio = next((s for s in stream_data if s.get("codec_type") == "audio"), None)
    if (
        video
        and video.get("codec_name") == "h264"
        and video.get("pix_fmt") == "yuv420p"
        and (audio is None or audio.get("codec_name") == "aac")
    ):
        return

    temporary = source.with_name(source.stem + "_windows-compatible.mp4")
    command = [
        "ffmpeg",
        "-y",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-c:v",
        "libx264",
        "-profile:v",
        "high",
        "-level",
        "4.1",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        "-preset",
        "veryfast",
        str(temporary),
    ]
    subprocess.run(
        command,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    os.replace(temporary, source)


def youtube_auth_options() -> dict:
    cookie_file = os.getenv("YOUTUBE_COOKIES_FILE", "").strip()
    if cookie_file:
        cookie_path = Path(cookie_file).expanduser()
        if cookie_path.is_file():
            return {"cookiefile": str(cookie_path)}
        return {}

    browser = os.getenv("YOUTUBE_COOKIES_FROM_BROWSER", "").strip().lower()
    if browser:
        allowed_browsers = {
            "brave",
            "chrome",
            "chromium",
            "edge",
            "firefox",
            "opera",
            "safari",
            "vivaldi",
        }
        if browser in allowed_browsers:
            return {"cookiesfrombrowser": (browser,)}

    return {}


@app.post("/api/download")
def download(req: VideoRequest):
    file_id = str(uuid.uuid4())[:8]
    out_template = str(DOWNLOAD_DIR / f"{file_id}_%(title).80s.%(ext)s")
    common_opts = {
        "noplaylist": True,
        "retries": 5,
        "fragment_retries": 5,
        "extractor_retries": 5,
        "socket_timeout": 30,
        "js_runtimes": {"node": {}},
        **youtube_auth_options(),
    }

    if req.audio_only:
        opts = {
            **common_opts,
            "format": "bestaudio/best",
            "outtmpl": out_template,
            "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}
            ],
        }
    else:
        quality_heights = {
            "40": 40,
            "120": 120,
            "360": 360,
            "480": 480,
            "720": 720,
            "1080": 1080,
            "1440": 1440,
            "2160": 2160,
        }
        if req.quality not in quality_heights:
            raise HTTPException(status_code=400, detail="Invalid quality option")

        height = quality_heights[req.quality]
        opts = {
            **common_opts,
            "format": (
                f"bv*[height<={height}][vcodec^=avc1]+ba[acodec^=mp4a]/"
                f"bv*[height<={height}]+ba/best"
            ),
            "outtmpl": out_template,
            "merge_output_format": "mp4",
        }

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.extract_info(req.url, download=True)
    except Exception as e:
        message = str(e)
        bot_check = "Sign in to confirm" in message or "bot" in message.lower()
        if bot_check:
            fallback_opts = {
                **opts,
                "extractor_args": {
                    "youtube": {
                        "player_client": ["ios", "android", "web"],
                        "player_skip": ["webpage"],
                    }
                },
            }
            try:
                with yt_dlp.YoutubeDL(fallback_opts) as ydl:
                    ydl.extract_info(req.url, download=True)
            except Exception:
                pass
            else:
                message = ""

        if message and bot_check:
            message = (
                "YouTube bot-check protection could not be bypassed. "
                "Set YOUTUBE_COOKIES_FILE to a Netscape cookies.txt export "
                "from a signed-in browser, or set "
                "YOUTUBE_COOKIES_FROM_BROWSER to chrome, edge, or firefox "
                "and close the browser while downloading."
            )
        elif message and "Could not copy" in message:
            message = (
                "Browser cookies could not be read. Close Chrome/Edge and "
                "retry, or set YOUTUBE_COOKIES_FILE to an exported "
                "Netscape cookies.txt file."
            )
        raise HTTPException(status_code=400, detail=message[:300])

    for name in os.listdir(DOWNLOAD_DIR):
        if name.startswith(file_id):
            downloaded_file = DOWNLOAD_DIR / name
            if not req.audio_only:
                try:
                    make_windows_compatible_mp4(downloaded_file)
                except subprocess.CalledProcessError as e:
                    raise HTTPException(
                        status_code=500,
                        detail="MP4 compatibility conversion failed: "
                        + e.stderr[-200:],
                    )
            media_type = (
                "audio/mpeg"
                if req.audio_only
                else "video/mp4"
            )
            return FileResponse(
                downloaded_file,
                media_type=media_type,
                filename=downloaded_file.name,
            )

    raise HTTPException(status_code=500, detail="File not found")


@app.get("/api/file/{name}")
def get_file(name: str):
    path = DOWNLOAD_DIR / os.path.basename(name)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, filename=name)


app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
