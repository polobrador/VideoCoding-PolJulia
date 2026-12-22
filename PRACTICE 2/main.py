import json
import math
import os
import re
import shutil
import tempfile
import uuid
import urllib.request
import zipfile
from collections import Counter
from fractions import Fraction
from typing import Literal
import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pathlib import Path
from starlette.background import BackgroundTask

from services.color import ColorTranslator
from services.jpeg.codec import jpeg_decode, jpeg_encode
from services.metrics import calculate_psnr, calculate_ssim


app = FastAPI()
FFMPEG_SERVICE_URL = os.environ.get("FFMPEG_SERVICE_URL", "http://ffmpeg:9000")
SHARED_DATA_DIR = Path(os.environ.get("SHARED_DATA_DIR", "/data"))
CHROMA_PIXEL_FORMATS = {
    "4:4:4": "yuvj444p",
    "4:2:2": "yuvj422p",
    "4:2:0": "yuvj420p",
}
VIDEO_CHROMA_PIXEL_FORMATS = {
    "4:4:4": "yuv444p",
    "4:2:2": "yuv422p",
    "4:2:0": "yuv420p",
}
VIDEO_CODEC_OPTIONS = {
    "vp8": {
        "encoder": "libvpx",
        "extension": "webm",
        "audio_encoder": "libopus",
        "args": ["-deadline", "good", "-cpu-used", "4", "-crf", "30", "-b:v", "0"],
    },
    "vp9": {
        "encoder": "libvpx-vp9",
        "extension": "webm",
        "audio_encoder": "libopus",
        "args": ["-deadline", "good", "-cpu-used", "4", "-crf", "30", "-b:v", "0"],
    },
    "h265": {
        "encoder": "libx265",
        "extension": "mp4",
        "audio_encoder": "aac",
        "args": ["-preset", "medium", "-crf", "28"],
    },
    "av1": {
        "encoder": "libaom-av1",
        "extension": "mp4",
        "audio_encoder": "aac",
        "args": ["-cpu-used", "6", "-crf", "30", "-b:v", "0"],
    },
}
VIDEO_LADDER_PROFILES = {
    "1080p": {"height": 1080, "bitrate_kbps": 5000},
    "720p": {"height": 720, "bitrate_kbps": 2800},
    "480p": {"height": 480, "bitrate_kbps": 1400},
    "360p": {"height": 360, "bitrate_kbps": 800},
}
HLS_SEGMENT_DURATION_SECONDS = 4
HLS_AUDIO_BITRATE_KBPS = 128


def select_video_ladder_profiles(profiles: list[str] | None) -> list[str]:
    selected_profiles = profiles or list(VIDEO_LADDER_PROFILES)
    if (
        len(selected_profiles) > len(VIDEO_LADDER_PROFILES)
        or len(set(selected_profiles)) != len(selected_profiles)
        or any(profile not in VIDEO_LADDER_PROFILES for profile in selected_profiles)
    ):
        raise HTTPException(
            status_code=422,
            detail="Profiles must be unique values from 1080p, 720p, 480p, and 360p",
        )
    return selected_profiles


def ladder_video_encode_args(profile_settings: dict) -> list[str]:
    bitrate = profile_settings["bitrate_kbps"]
    scale_filter = (
        f"scale=w='min(iw,1920)':h='min(ih,{profile_settings['height']})'"
        ":force_original_aspect_ratio=decrease:force_divisible_by=2"
    )
    return [
        "-vf",
        scale_filter,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-b:v",
        f"{bitrate}k",
        "-maxrate",
        f"{bitrate}k",
        "-bufsize",
        f"{bitrate * 2}k",
        "-pix_fmt",
        "yuv420p",
    ]


def ladder_output_dimensions(
    video_stream: dict, max_height: int
) -> tuple[int, int] | None:
    width = _as_int(video_stream.get("width"))
    height = _as_int(video_stream.get("height"))
    if not width or not height or width < 1 or height < 1:
        return None

    scale = min(1920 / width, max_height / height, 1)
    return (max(2, int(width * scale) // 2 * 2), max(2, int(height * scale) // 2 * 2))


def hls_master_playlist(profiles: list[dict]) -> str:
    lines = ["#EXTM3U", "#EXT-X-VERSION:3", "#EXT-X-INDEPENDENT-SEGMENTS"]
    for profile in profiles:
        stream_info = [
            f"BANDWIDTH={profile['bandwidth_bps']}",
            f"AVERAGE-BANDWIDTH={profile['average_bandwidth_bps']}",
            f'NAME="{profile["name"]}"',
        ]
        if profile.get("width") and profile.get("height"):
            stream_info.append(f"RESOLUTION={profile['width']}x{profile['height']}")
        lines.extend(
            [
                f"#EXT-X-STREAM-INF:{','.join(stream_info)}",
                f"{profile['name']}/index.m3u8",
            ]
        )
    return "\n".join(lines) + "\n"


def remove_hls_package(job_dir: Path, hls_root: Path) -> None:
    shutil.rmtree(job_dir)
    try:
        hls_root.rmdir()
    except OSError:
        pass


def run_ffmpeg_job(
    input_path: Path,
    output_path: Path,
    args: list[str],
    input_args: list[str] | None = None,
    endpoint: Literal["run", "visualize"] = "run",
) -> dict:
    """Ask the media worker to process files inside SHARED_DATA_DIR."""
    SHARED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "input_path": str(input_path),
        "output_path": str(output_path),
        "args": args,
    }
    if input_args:
        payload["input_args"] = input_args
    req = urllib.request.Request(
        f"{FFMPEG_SERVICE_URL}/{endpoint}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=610) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        status_code = exc.code if exc.code in {400, 422, 504} else 502
        raise HTTPException(status_code=status_code, detail=f"FFmpeg worker error: {detail}")
    except urllib.error.URLError as exc:
        raise HTTPException(status_code=503, detail=f"Cannot reach FFmpeg container: {exc.reason}")

    if result.get("returncode") != 0:
        raise HTTPException(
            status_code=500,
            detail=f"FFmpeg failed: {result.get('stderr', 'unknown error')}",
        )
    return result


def run_ffprobe_job(
    input_path: Path,
    include_motion_vectors: bool = False,
    include_frames: bool = False,
) -> dict:
    payload = {"input_path": str(input_path)}
    if include_motion_vectors:
        payload["include_motion_vectors"] = True
    if include_frames:
        payload["include_frames"] = True
    req = urllib.request.Request(
        f"{FFMPEG_SERVICE_URL}/probe",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        timeout = 610 if include_frames else 65
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise HTTPException(status_code=502, detail=f"FFprobe worker error: {detail}")
    except urllib.error.URLError as exc:
        raise HTTPException(status_code=503, detail=f"Cannot reach FFmpeg container: {exc.reason}")
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail=f"Invalid FFprobe worker response: {exc}")

    if result.get("returncode") != 0:
        raise HTTPException(
            status_code=422,
            detail=f"FFprobe could not read the uploaded video: {result.get('stderr', 'unknown error')}",
        )

    metadata = result.get("metadata")
    if not isinstance(metadata, dict):
        raise HTTPException(status_code=502, detail="FFprobe worker returned invalid metadata")
    return metadata


def _has_motion_vector_data(metadata: dict) -> bool:
    return any(
        side_data.get("side_data_type") == "Motion vectors"
        for frame in metadata.get("frames", [])
        for side_data in frame.get("side_data_list", [])
    )


def _as_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_float(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_fps(value) -> float | None:
    if not value or value == "N/A":
        return None
    try:
        return float(Fraction(value))
    except (ValueError, ZeroDivisionError):
        return None


class RGB(BaseModel):
    r: int = Field(ge=0, le=255)
    g: int = Field(ge=0, le=255)
    b: int = Field(ge=0, le=255)

@app.post("/color/rgb_to_yuv")
def rgb_to_yuv(color: RGB):
    yuv = ColorTranslator.rgb_to_yuv((color.r, color.g, color.b))
    return {"y": yuv[0], "u": yuv[1], "v": yuv[2]}


def _save_uploaded_image(image: UploadFile, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    output_root = output_dir.resolve()

    suffix = Path(image.filename or "").suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
        suffix = ".img"

    input_path = (output_root / f"{uuid.uuid4().hex}{suffix}").resolve()
    if not input_path.is_relative_to(output_root):
        raise HTTPException(status_code=500, detail="Upload path escaped output directory")

    with input_path.open("xb") as f:
        f.write(image.file.read())

    return input_path


def _create_request_output_dir(output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="request-", dir=output_dir))


@app.post("/image/resize")
def resize_image(image: UploadFile = File(...), ratio: float = Query(default=1.0, gt=0)):
    output_dir = _create_request_output_dir(SHARED_DATA_DIR)
    response_ready = False
    try:
        input_path = _save_uploaded_image(image, output_dir)
        resized_image_path = output_dir / f"resized_{ratio}.jpeg"
        run_ffmpeg_job(
            input_path,
            resized_image_path,
            ["-vf", f"scale=iw*{ratio}:ih*{ratio}"],
        )
        if not resized_image_path.exists():
            raise HTTPException(status_code=500, detail="Resized image not found")

        response = FileResponse(
            resized_image_path,
            media_type="image/jpeg",
            background=BackgroundTask(shutil.rmtree, output_dir),
        )
        response_ready = True
        return response
    finally:
        if not response_ready:
            shutil.rmtree(output_dir)

@app.post("/image/chroma")
def chroma_subsampling(image: UploadFile = File(...), ratio: str = Query(default="4:4:4")):
    if ratio not in CHROMA_PIXEL_FORMATS:
        raise HTTPException(status_code=422, detail="Invalid chroma ratio")

    output_dir = _create_request_output_dir(SHARED_DATA_DIR)
    response_ready = False
    try:
        input_path = _save_uploaded_image(image, output_dir)
        output_path = output_dir / f"chroma_{ratio.replace(':', '_')}.jpeg"
        run_ffmpeg_job(
            input_path,
            output_path,
            ["-pix_fmt", CHROMA_PIXEL_FORMATS[ratio]],
        )
        if not output_path.exists():
            raise HTTPException(status_code=500, detail="Chroma-subsampled image not found")

        response = FileResponse(
            output_path,
            media_type="image/jpeg",
            background=BackgroundTask(shutil.rmtree, output_dir),
        )
        response_ready = True
        return response
    finally:
        if not response_ready:
            shutil.rmtree(output_dir)


@app.post("/video/resize")
def resize_video(
    video: UploadFile = File(...),
    width: int = Query(..., ge=2),
    height: int = Query(..., ge=2),
):
    if width % 2 or height % 2:
        raise HTTPException(status_code=422, detail="Width and height must be even numbers")

    video_bytes = video.file.read()
    if not video_bytes:
        raise HTTPException(status_code=400, detail="Uploaded video is empty")

    SHARED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(prefix="video-resize-", dir=SHARED_DATA_DIR))
    suffix = Path(video.filename or "").suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}:
        suffix = ".mp4"

    input_path = job_dir / f"input{suffix}"
    output_path = job_dir / "resized.mp4"
    response_ready = False
    try:
        input_path.write_bytes(video_bytes)
        run_ffmpeg_job(
            input_path,
            output_path,
            [
                "-vf",
                f"scale={width}:{height}:flags=lanczos",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
            ],
        )
        if not output_path.is_file():
            raise HTTPException(status_code=500, detail="FFmpeg output video not found")

        response = FileResponse(
            output_path,
            media_type="video/mp4",
            filename="big_buck_bunny_resized.mp4",
            background=BackgroundTask(shutil.rmtree, job_dir),
        )
        response_ready = True
        return response
    finally:
        if not response_ready:
            shutil.rmtree(job_dir)


@app.post("/video/chroma")
def video_chroma_subsampling(
    video: UploadFile = File(...),
    ratio: str = Query(default="4:2:0"),
):
    if ratio not in VIDEO_CHROMA_PIXEL_FORMATS:
        raise HTTPException(
            status_code=422,
            detail="Invalid chroma ratio. Choose 4:4:4, 4:2:2, or 4:2:0",
        )

    video_bytes = video.file.read()
    if not video_bytes:
        raise HTTPException(status_code=400, detail="Uploaded video is empty")

    SHARED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(prefix="video-chroma-", dir=SHARED_DATA_DIR))
    suffix = Path(video.filename or "").suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}:
        suffix = ".mp4"

    input_path = job_dir / f"input{suffix}"
    output_path = job_dir / "chroma_subsampled.mp4"
    response_ready = False
    try:
        input_path.write_bytes(video_bytes)
        run_ffmpeg_job(
            input_path,
            output_path,
            [
                "-vf",
                "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                "-c:v",
                "libx264",
                "-pix_fmt",
                VIDEO_CHROMA_PIXEL_FORMATS[ratio],
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
            ],
        )
        if not output_path.is_file():
            raise HTTPException(status_code=500, detail="FFmpeg output video not found")

        response = FileResponse(
            output_path,
            media_type="video/mp4",
            filename=f"big_buck_bunny_chroma_{ratio.replace(':', '_')}.mp4",
            background=BackgroundTask(shutil.rmtree, job_dir),
        )
        response_ready = True
        return response
    finally:
        if not response_ready:
            shutil.rmtree(job_dir)


@app.post("/video/convert")
def convert_video(
    video: UploadFile = File(...),
    codec: Literal["vp8", "vp9", "h265", "av1"] = Query(
        ...,
        description="Target video codec: vp8, vp9, h265, or av1",
    ),
):
    """Transcode an uploaded video to the selected codec and return the result."""
    SHARED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(prefix="video-convert-", dir=SHARED_DATA_DIR))
    suffix = Path(video.filename or "").suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}:
        suffix = ".mp4"

    input_path = job_dir / f"input{suffix}"
    codec_options = VIDEO_CODEC_OPTIONS[codec]
    output_path = job_dir / f"converted.{codec_options['extension']}"
    response_ready = False
    try:
        with input_path.open("wb") as input_file:
            shutil.copyfileobj(video.file, input_file)
        if input_path.stat().st_size == 0:
            raise HTTPException(status_code=400, detail="Uploaded video is empty")

        metadata = run_ffprobe_job(input_path)
        if not any(
            stream.get("codec_type") == "video"
            for stream in metadata.get("streams", [])
        ):
            raise HTTPException(
                status_code=422,
                detail="Uploaded file contains no video stream",
            )

        args = [
            "-map",
            "0:v:0",
            "-map",
            "0:a?",
            "-c:v",
            codec_options["encoder"],
            *codec_options["args"],
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            codec_options["audio_encoder"],
            "-b:a",
            "128k",
            "-map_metadata",
            "0",
        ]
        if codec_options["extension"] == "mp4":
            args.extend(["-movflags", "+faststart"])

        run_ffmpeg_job(input_path, output_path, args)
        if not output_path.is_file():
            raise HTTPException(status_code=500, detail="Converted video not found")

        media_type = (
            "video/webm"
            if codec_options["extension"] == "webm"
            else "video/mp4"
        )
        response = FileResponse(
            output_path,
            media_type=media_type,
            filename=f"converted_{codec}.{codec_options['extension']}",
            background=BackgroundTask(shutil.rmtree, job_dir),
        )
        response_ready = True
        return response
    finally:
        if not response_ready:
            shutil.rmtree(job_dir)


@app.post("/video/ladder")
def create_video_ladder(
    video: UploadFile = File(...),
    profiles: list[str] | None = Query(
        default=None,
        description="Profiles to generate; repeat the parameter to select multiple",
    ),
):
    """Create a bitrate ladder and return its MP4 renditions in a ZIP archive."""
    selected_profiles = select_video_ladder_profiles(profiles)

    SHARED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(prefix="video-ladder-", dir=SHARED_DATA_DIR))
    suffix = Path(video.filename or "").suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}:
        suffix = ".mp4"

    input_path = job_dir / f"input{suffix}"
    archive_path = job_dir / "encoding-ladder.zip"
    response_ready = False
    try:
        with input_path.open("wb") as input_file:
            shutil.copyfileobj(video.file, input_file)
        if input_path.stat().st_size == 0:
            raise HTTPException(status_code=400, detail="Uploaded video is empty")

        metadata = run_ffprobe_job(input_path)
        if not any(
            stream.get("codec_type") == "video"
            for stream in metadata.get("streams", [])
        ):
            raise HTTPException(
                status_code=422,
                detail="Uploaded file contains no video stream",
            )

        outputs = []
        manifest = {"video_codec": "h264", "audio_codec": "aac", "profiles": []}
        for profile in selected_profiles:
            profile_settings = VIDEO_LADDER_PROFILES[profile]
            bitrate = profile_settings["bitrate_kbps"]
            output_path = job_dir / f"{profile}_{bitrate}k.mp4"
            run_ffmpeg_job(
                input_path,
                output_path,
                [
                    "-map",
                    "0:v:0",
                    "-map",
                    "0:a?",
                    *ladder_video_encode_args(profile_settings),
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                    "-map_metadata",
                    "0",
                    "-movflags",
                    "+faststart",
                ],
            )
            if not output_path.is_file():
                raise HTTPException(
                    status_code=500,
                    detail=f"FFmpeg output for {profile} not found",
                )
            outputs.append(output_path)
            manifest["profiles"].append(
                {
                    "name": profile,
                    "max_height": profile_settings["height"],
                    "video_bitrate_kbps": bitrate,
                    "file": output_path.name,
                }
            )

        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_STORED) as archive:
            for output_path in outputs:
                archive.write(output_path, arcname=output_path.name)
            archive.writestr(
                "manifest.json",
                json.dumps(manifest, indent=2),
            )

        response = FileResponse(
            archive_path,
            media_type="application/zip",
            filename="encoding-ladder.zip",
            background=BackgroundTask(shutil.rmtree, job_dir),
        )
        response_ready = True
        return response
    finally:
        if not response_ready:
            shutil.rmtree(job_dir)


@app.post("/video/ladder/hls")
def create_hls_video_ladder(
    video: UploadFile = File(...),
    profiles: list[str] | None = Query(
        default=None,
        description="Profiles to generate; repeat the parameter to select multiple",
    ),
):
    """Package the selected H.264 ladder as playable HLS and return player URLs."""
    selected_profiles = select_video_ladder_profiles(profiles)
    hls_root = SHARED_DATA_DIR / "hls"
    hls_root.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex
    job_dir = hls_root / job_id
    job_dir.mkdir()
    suffix = Path(video.filename or "").suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}:
        suffix = ".mp4"

    input_path = job_dir / f"input{suffix}"
    response_ready = False
    try:
        with input_path.open("wb") as input_file:
            shutil.copyfileobj(video.file, input_file)
        if input_path.stat().st_size == 0:
            raise HTTPException(status_code=400, detail="Uploaded video is empty")

        metadata = run_ffprobe_job(input_path)
        video_stream = next(
            (
                stream
                for stream in metadata.get("streams", [])
                if stream.get("codec_type") == "video"
            ),
            None,
        )
        if video_stream is None:
            raise HTTPException(
                status_code=422,
                detail="Uploaded file contains no video stream",
            )

        has_audio = any(
            stream.get("codec_type") == "audio"
            for stream in metadata.get("streams", [])
        )
        audio_bitrate = HLS_AUDIO_BITRATE_KBPS if has_audio else 0
        fps = _as_fps(video_stream.get("avg_frame_rate")) or 30.0
        keyframe_interval = max(
            1, round(fps * HLS_SEGMENT_DURATION_SECONDS)
        )
        profile_manifest = []
        for profile in selected_profiles:
            settings = VIDEO_LADDER_PROFILES[profile]
            profile_dir = job_dir / profile
            profile_dir.mkdir()
            playlist_path = profile_dir / "index.m3u8"
            bitrate = settings["bitrate_kbps"]
            run_ffmpeg_job(
                input_path,
                playlist_path,
                [
                    "-map",
                    "0:v:0",
                    "-map",
                    "0:a?",
                    *ladder_video_encode_args(settings),
                    "-g",
                    str(keyframe_interval),
                    "-keyint_min",
                    str(keyframe_interval),
                    "-sc_threshold",
                    "0",
                    "-force_key_frames",
                    f"expr:gte(t,n_forced*{HLS_SEGMENT_DURATION_SECONDS})",
                    *(
                        [
                            "-c:a",
                            "aac",
                            "-b:a",
                            f"{HLS_AUDIO_BITRATE_KBPS}k",
                        ]
                        if has_audio
                        else []
                    ),
                    "-f",
                    "hls",
                    "-hls_time",
                    str(HLS_SEGMENT_DURATION_SECONDS),
                    "-hls_playlist_type",
                    "vod",
                    "-hls_flags",
                    "independent_segments",
                    "-hls_segment_filename",
                    str(profile_dir / "segment_%03d.ts"),
                ],
            )
            if not playlist_path.is_file():
                raise HTTPException(
                    status_code=500,
                    detail=f"FFmpeg HLS playlist for {profile} not found",
                )
            segment_names = [
                line.strip()
                for line in playlist_path.read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.startswith("#")
            ]
            if not segment_names or any(
                not re.fullmatch(r"segment_[0-9]{3,}\.ts", name)
                or not (profile_dir / name).is_file()
                for name in segment_names
            ):
                raise HTTPException(
                    status_code=500,
                    detail=f"FFmpeg HLS segments for {profile} are incomplete",
                )

            dimensions = ladder_output_dimensions(video_stream, settings["height"])
            profile_data = {
                "name": profile,
                "max_height": settings["height"],
                "video_bitrate_kbps": bitrate,
                "audio_bitrate_kbps": audio_bitrate,
                "average_bandwidth_bps": (bitrate + audio_bitrate) * 1000,
                "bandwidth_bps": (bitrate + audio_bitrate) * 1100,
                "playlist": f"/hls/{job_id}/{profile}/index.m3u8",
            }
            if dimensions:
                profile_data["width"], profile_data["height"] = dimensions
            profile_manifest.append(profile_data)

        playlist_path = job_dir / "master.m3u8"
        playlist_path.write_text(
            hls_master_playlist(profile_manifest),
            encoding="utf-8",
        )
        manifest = {
            "format": "HLS",
            "video_codec": "h264",
            "audio_codec": "aac" if has_audio else None,
            "segment_duration_seconds": HLS_SEGMENT_DURATION_SECONDS,
            "profiles": profile_manifest,
        }
        (job_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2),
            encoding="utf-8",
        )
        input_path.unlink()

        response_ready = True
        return {
            "job_id": job_id,
            "player_url": f"/player/{job_id}",
            "playlist_url": f"/hls/{job_id}/master.m3u8",
            "manifest_url": f"/hls/{job_id}/manifest.json",
            "delete_url": f"/video/ladder/hls/{job_id}",
            "manifest": manifest,
        }
    finally:
        if not response_ready:
            remove_hls_package(job_dir, hls_root)


@app.get("/player/{job_id}", response_class=HTMLResponse)
def hls_player(job_id: str):
    try:
        normalized_id = uuid.UUID(hex=job_id).hex
    except ValueError:
        raise HTTPException(status_code=404, detail="HLS package not found")
    if normalized_id != job_id:
        raise HTTPException(status_code=404, detail="HLS package not found")

    job_dir = (SHARED_DATA_DIR / "hls" / normalized_id).resolve()
    hls_root = (SHARED_DATA_DIR / "hls").resolve()
    playlist_path = job_dir / "master.m3u8"
    if hls_root not in job_dir.parents or not playlist_path.is_file():
        raise HTTPException(status_code=404, detail="HLS package not found")

    playlist_url = f"/hls/{normalized_id}/master.m3u8"
    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>HLS quality-switching player</title>
  <style>
    body {{ margin: 2rem auto; padding: 0 1rem; max-width: 900px; background: #111827; color: #f9fafb; font: 16px system-ui, sans-serif; }}
    video {{ width: 100%; background: #000; }}
    label {{ display: inline-flex; gap: .5rem; align-items: center; margin: 1rem 1rem 0 0; }}
    select {{ padding: .45rem; }}
    #status {{ color: #a7f3d0; }}
  </style>
</head>
<body>
  <h1>HLS quality-switching player</h1>
  <video id="video" controls playsinline></video>
  <label for="quality">Quality</label>
  <select id="quality" aria-label="Video quality"><option value="-1">Auto (adaptive)</option></select>
  <p id="status" role="status">Loading stream…</p>
  <script src="https://cdn.jsdelivr.net/npm/hls.js@1/dist/hls.min.js"></script>
  <script>
    const playlistUrl = {json.dumps(playlist_url)};
    const video = document.getElementById("video");
    const quality = document.getElementById("quality");
    const status = document.getElementById("status");
    if (window.Hls && Hls.isSupported()) {{
      const hls = new Hls();
      hls.loadSource(playlistUrl);
      hls.attachMedia(video);
      hls.on(Hls.Events.MANIFEST_PARSED, (_event, data) => {{
        data.levels.forEach((level, index) => {{
          const option = document.createElement("option");
          option.value = String(index);
          option.textContent = level.name || `${{level.height}}p`;
          quality.appendChild(option);
        }});
        status.textContent = "Ready — choose a rendition or leave Auto enabled.";
      }});
      quality.addEventListener("change", () => {{
        hls.currentLevel = Number(quality.value);
        status.textContent = quality.value === "-1"
          ? "Adaptive quality selected."
          : `Switching to ${{quality.selectedOptions[0].textContent}}…`;
      }});
      hls.on(Hls.Events.LEVEL_SWITCHED, (_event, data) => {{
        const level = hls.levels[data.level];
        status.textContent = `Playing ${{level.name || `${{level.height}}p`}}`;
      }});
      hls.on(Hls.Events.ERROR, (_event, data) => {{
        if (data.fatal) status.textContent = `Playback error: ${{data.type}}`;
      }});
    }} else if (video.canPlayType("application/vnd.apple.mpegurl")) {{
      video.src = playlistUrl;
      status.textContent = "Native HLS playback is available; manual rendition selection requires hls.js.";
    }} else {{
      status.textContent = "This browser cannot play HLS. Use a current browser with hls.js support.";
    }}
  </script>
</body>
</html>"""
    return HTMLResponse(page)


@app.get("/hls/{job_id}/{asset_path:path}")
def hls_asset(job_id: str, asset_path: str):
    try:
        normalized_id = uuid.UUID(hex=job_id).hex
    except ValueError:
        raise HTTPException(status_code=404, detail="HLS asset not found")
    if normalized_id != job_id:
        raise HTTPException(status_code=404, detail="HLS asset not found")

    is_master = asset_path == "master.m3u8"
    is_manifest = asset_path == "manifest.json"
    is_profile_playlist = re.fullmatch(
        r"(?:1080p|720p|480p|360p)/index\.m3u8", asset_path
    )
    is_segment = re.fullmatch(
        r"(?:1080p|720p|480p|360p)/segment_[0-9]{3,}\.ts", asset_path
    )
    if not (is_master or is_manifest or is_profile_playlist or is_segment):
        raise HTTPException(status_code=404, detail="HLS asset not found")

    hls_root = (SHARED_DATA_DIR / "hls").resolve()
    asset_path_on_disk = (hls_root / normalized_id / asset_path).resolve()
    if hls_root not in asset_path_on_disk.parents or not asset_path_on_disk.is_file():
        raise HTTPException(status_code=404, detail="HLS asset not found")
    if asset_path_on_disk.suffix == ".m3u8":
        media_type = "application/vnd.apple.mpegurl"
    elif asset_path_on_disk.suffix == ".json":
        media_type = "application/json"
    else:
        media_type = "video/mp2t"
    return FileResponse(asset_path_on_disk, media_type=media_type)


@app.delete("/video/ladder/hls/{job_id}")
def delete_hls_video_ladder(job_id: str):
    try:
        normalized_id = uuid.UUID(hex=job_id).hex
    except ValueError:
        raise HTTPException(status_code=404, detail="HLS package not found")
    if normalized_id != job_id:
        raise HTTPException(status_code=404, detail="HLS package not found")

    hls_root = (SHARED_DATA_DIR / "hls").resolve()
    job_dir = (hls_root / normalized_id).resolve()
    if hls_root not in job_dir.parents or not (job_dir / "master.m3u8").is_file():
        raise HTTPException(status_code=404, detail="HLS package not found")
    remove_hls_package(job_dir, hls_root)
    return {"deleted": True, "job_id": normalized_id}


@app.post("/video/yuv-histogram")
def yuv_histogram_video(video: UploadFile = File(...)):
    SHARED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(prefix="video-yuv-histogram-", dir=SHARED_DATA_DIR))
    suffix = Path(video.filename or "").suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}:
        suffix = ".mp4"

    input_path = job_dir / f"input{suffix}"
    output_path = job_dir / "yuv_histogram.mp4"
    response_ready = False
    try:
        with input_path.open("wb") as input_file:
            shutil.copyfileobj(video.file, input_file)
        if input_path.stat().st_size == 0:
            raise HTTPException(status_code=400, detail="Uploaded video is empty")

        run_ffmpeg_job(
            input_path,
            output_path,
            [
                "-map",
                "0:v:0",
                "-map",
                "0:a?",
                "-vf",
                (
                    "histogram=display_mode=parade:levels_mode=linear:components=7:"
                    "level_height=240:scale_height=24:colors_mode=coloronblack"
                ),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
            ],
        )
        if not output_path.is_file():
            raise HTTPException(status_code=500, detail="YUV histogram video not found")

        response = FileResponse(
            output_path,
            media_type="video/mp4",
            filename="yuv_histogram.mp4",
            background=BackgroundTask(shutil.rmtree, job_dir),
        )
        response_ready = True
        return response
    finally:
        if not response_ready:
            shutil.rmtree(job_dir)


@app.post("/video/GOP-explorer")
def gop_explorer(video: UploadFile = File(...)):
    SHARED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(prefix="video-gop-explorer-", dir=SHARED_DATA_DIR))
    suffix = Path(video.filename or "").suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}:
        suffix = ".mp4"

    input_path = job_dir / f"input{suffix}"
    try:
        with input_path.open("wb") as input_file:
            shutil.copyfileobj(video.file, input_file)
        if input_path.stat().st_size == 0:
            raise HTTPException(status_code=400, detail="Uploaded video is empty")

        metadata = run_ffprobe_job(input_path, include_frames=True)
        streams = metadata.get("streams", [])
        video_stream = next(
            (stream for stream in streams if stream.get("codec_type") == "video"),
            None,
        )
        if video_stream is None:
            raise HTTPException(status_code=422, detail="Uploaded file contains no video stream")

        probe_frames = metadata.get("frames", [])
        if not probe_frames:
            raise HTTPException(status_code=422, detail="FFprobe found no video frames")

        frames = []
        for index, frame in enumerate(probe_frames):
            frame_type = frame.get("pict_type")
            size_bytes = _as_int(frame.get("pkt_size"))
            if frame_type not in {"I", "P", "B"} or size_bytes is None:
                raise HTTPException(
                    status_code=422,
                    detail=f"FFprobe could not determine type and size for frame {index}",
                )
            frames.append(
                {
                    "index": index,
                    "type": frame_type,
                    "size_bytes": size_bytes,
                    "timestamp_seconds": _as_float(
                        frame.get("best_effort_timestamp_time")
                    ),
                }
            )

        return {
            "codec": video_stream.get("codec_name"),
            "frame_count": len(frames),
            "frame_type_sequence": "".join(frame["type"] for frame in frames),
            "size_basis": "FFprobe compressed packet size (pkt_size), in bytes",
            "frames": frames,
        }
    finally:
        shutil.rmtree(job_dir)


@app.post("/video/info")
def probe_video(video: UploadFile = File(...)):
    video_bytes = video.file.read()
    if not video_bytes:
        raise HTTPException(status_code=400, detail="Uploaded video is empty")

    SHARED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(prefix="video-probe-", dir=SHARED_DATA_DIR))
    suffix = Path(video.filename or "").suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}:
        suffix = ".mp4"

    input_path = job_dir / f"input{suffix}"
    try:
        input_path.write_bytes(video_bytes)
        metadata = run_ffprobe_job(input_path)
        streams = metadata.get("streams", [])
        video_stream = next(
            (stream for stream in streams if stream.get("codec_type") == "video"),
            None,
        )
        if video_stream is None:
            raise HTTPException(status_code=422, detail="Uploaded file contains no video stream")

        format_info = metadata.get("format", {})
        audio_streams = [
            {
                "codec": stream.get("codec_name"),
                "profile": stream.get("profile"),
                "bitrate_bps": _as_int(stream.get("bit_rate")),
                "sample_rate_hz": _as_int(stream.get("sample_rate")),
                "channels": stream.get("channels"),
                "channel_layout": stream.get("channel_layout"),
            }
            for stream in streams
            if stream.get("codec_type") == "audio"
        ]
        return {
            "video": {
                "codec": video_stream.get("codec_name"),
                "profile": video_stream.get("profile"),
                "level": video_stream.get("level"),
                "bitrate_bps": _as_int(video_stream.get("bit_rate")),
                "fps": _as_fps(video_stream.get("avg_frame_rate")),
                "pixel_format": video_stream.get("pix_fmt"),
                "duration_seconds": _as_float(
                    video_stream.get("duration") or format_info.get("duration")
                ),
                "width": video_stream.get("width"),
                "height": video_stream.get("height"),
            },
            "audio": audio_streams,
            "container": {
                "format": format_info.get("format_name"),
                "duration_seconds": _as_float(format_info.get("duration")),
                "size_bytes": _as_int(format_info.get("size")),
                "bitrate_bps": _as_int(format_info.get("bit_rate")),
            },
        }
    finally:
        shutil.rmtree(job_dir)


@app.post("/video/contact-sheet")
def create_video_contact_sheet(
    video: UploadFile = File(...),
    count: int = Query(
        default=6,
        ge=2,
        le=20,
        description="Number of evenly spaced thumbnails (2–20)",
    ),
):
    """Extract evenly spaced video frames and combine them into a JPEG contact sheet."""
    SHARED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(prefix="video-contact-sheet-", dir=SHARED_DATA_DIR))
    suffix = Path(video.filename or "").suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}:
        suffix = ".mp4"

    input_path = job_dir / f"input{suffix}"
    output_path = job_dir / "contact_sheet.jpg"
    response_ready = False
    try:
        with input_path.open("wb") as input_file:
            shutil.copyfileobj(video.file, input_file)
        if input_path.stat().st_size == 0:
            raise HTTPException(status_code=400, detail="Uploaded video is empty")

        metadata = run_ffprobe_job(input_path)
        video_stream = next(
            (
                stream
                for stream in metadata.get("streams", [])
                if stream.get("codec_type") == "video"
            ),
            None,
        )
        if video_stream is None:
            raise HTTPException(
                status_code=422,
                detail="Uploaded file contains no video stream",
            )

        duration = _as_float(
            video_stream.get("duration") or metadata.get("format", {}).get("duration")
        )
        if duration is None or duration <= 0:
            raise HTTPException(
                status_code=422,
                detail="FFprobe could not determine a positive video duration",
            )

        columns = math.ceil(math.sqrt(count))
        rows = math.ceil(count / columns)
        sampling_rate = count / duration
        filter_graph = (
            "setpts=PTS-STARTPTS,"
            f"fps={sampling_rate:.12g},"
            "scale=320:180:force_original_aspect_ratio=decrease,"
            "pad=320:180:(ow-iw)/2:(oh-ih)/2:color=black,"
            "setsar=1,"
            f"tile={columns}x{rows}:nb_frames={count}:padding=8:margin=8"
        )
        run_ffmpeg_job(
            input_path,
            output_path,
            [
                "-map",
                "0:v:0",
                "-an",
                "-vf",
                filter_graph,
                "-frames:v",
                "1",
                "-q:v",
                "2",
            ],
        )
        if not output_path.is_file() or output_path.stat().st_size == 0:
            raise HTTPException(
                status_code=422,
                detail="FFmpeg could not extract decodable frames from the uploaded video",
            )

        response = FileResponse(
            output_path,
            media_type="image/jpeg",
            filename="video_contact_sheet.jpg",
            background=BackgroundTask(shutil.rmtree, job_dir),
        )
        response_ready = True
        return response
    finally:
        if not response_ready:
            shutil.rmtree(job_dir)


@app.post("/video/track-counter")
def video_tracks(video: UploadFile = File(...)):
    SHARED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(prefix="video-tracks-", dir=SHARED_DATA_DIR))
    suffix = Path(video.filename or "").suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}:
        suffix = ".mp4"

    input_path = job_dir / f"input{suffix}"
    try:
        with input_path.open("wb") as input_file:
            shutil.copyfileobj(video.file, input_file)
        if input_path.stat().st_size == 0:
            raise HTTPException(status_code=400, detail="Uploaded video is empty")

        metadata = run_ffprobe_job(input_path)
        streams = metadata.get("streams", [])
        if not streams:
            raise HTTPException(status_code=422, detail="No tracks found in uploaded video")

        tracks = [
            {
                "index": stream.get("index"),
                "type": stream.get("codec_type") or "unknown",
                "codec": (
                    stream.get("codec_name")
                    or stream.get("codec_tag_string")
                    or "unknown"
                ),
            }
            for stream in streams
        ]
        return {
            "track_count": len(tracks),
            "tracks": tracks,
            "container": metadata.get("format", {}).get("format_name"),
        }
    finally:
        shutil.rmtree(job_dir)


@app.post("/video/codec-visualization")
def visualize_codec_data(video: UploadFile = File(...)):
    SHARED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(prefix="video-codec-visualization-", dir=SHARED_DATA_DIR))
    suffix = Path(video.filename or "").suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}:
        suffix = ".mp4"

    input_path = job_dir / f"input{suffix}"
    output_path = job_dir / "codec_visualization.mp4"
    response_ready = False
    try:
        with input_path.open("wb") as input_file:
            shutil.copyfileobj(video.file, input_file)
        if input_path.stat().st_size == 0:
            raise HTTPException(status_code=400, detail="Uploaded video is empty")

        input_metadata = run_ffprobe_job(input_path)
        input_streams = input_metadata.get("streams", [])
        if not any(stream.get("codec_type") == "video" for stream in input_streams):
            raise HTTPException(status_code=422, detail="Uploaded file contains no video stream")

        motion_metadata = run_ffprobe_job(input_path, include_motion_vectors=True)
        if not _has_motion_vector_data(motion_metadata):
            raise HTTPException(
                status_code=422,
                detail=(
                    "The input decoder did not expose genuine motion-vector data; "
                    "codec visualization cannot be generated for this video"
                ),
            )

        run_ffmpeg_job(
            input_path,
            output_path,
            [],
            endpoint="visualize",
        )
        if not output_path.is_file():
            raise HTTPException(status_code=500, detail="FFmpeg output video not found")

        response = FileResponse(
            output_path,
            media_type="video/mp4",
            filename="codec_motion_visualization.mp4",
            background=BackgroundTask(shutil.rmtree, job_dir),
        )
        response_ready = True
        return response
    finally:
        if not response_ready:
            shutil.rmtree(job_dir)


@app.post("/video/multitrack")
def create_multitrack_video(video: UploadFile = File(...)):
    SHARED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(prefix="video-multitrack-", dir=SHARED_DATA_DIR))
    suffix = Path(video.filename or "").suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}:
        suffix = ".mp4"

    input_path = job_dir / f"input{suffix}"
    output_path = job_dir / "multitrack.mp4"
    response_ready = False
    try:
        with input_path.open("wb") as input_file:
            shutil.copyfileobj(video.file, input_file)
        if input_path.stat().st_size == 0:
            raise HTTPException(status_code=400, detail="Uploaded video is empty")

        source_metadata = run_ffprobe_job(input_path)
        source_streams = source_metadata.get("streams", [])
        source_video = next(
            (stream for stream in source_streams if stream.get("codec_type") == "video"),
            None,
        )
        if source_video is None:
            raise HTTPException(status_code=422, detail="Uploaded file contains no video stream")
        if not any(stream.get("codec_type") == "audio" for stream in source_streams):
            raise HTTPException(status_code=422, detail="Uploaded video contains no audio stream")

        source_duration = _as_float(
            source_video.get("duration")
            or source_metadata.get("format", {}).get("duration")
        )
        if source_duration is None or source_duration < 20:
            raise HTTPException(
                status_code=422,
                detail="Uploaded video must be at least 20 seconds long",
            )

        run_ffmpeg_job(
            input_path,
            output_path,
            [
                "-t",
                "20",
                "-map",
                "0:v:0",
                "-map",
                "0:a:0",
                "-map",
                "0:a:0",
                "-map",
                "0:a:0",
                "-vf",
                "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a:0",
                "aac",
                "-ac:a:0",
                "1",
                "-b:a:0",
                "96k",
                "-c:a:1",
                "libmp3lame",
                "-ac:a:1",
                "2",
                "-b:a:1",
                "64k",
                "-c:a:2",
                "ac3",
                "-b:a:2",
                "192k",
                "-map_chapters",
                "-1",
                "-write_tmcd",
                "0",
                "-movflags",
                "+faststart",
            ],
        )
        if not output_path.is_file():
            raise HTTPException(status_code=500, detail="FFmpeg output video not found")

        output_metadata = run_ffprobe_job(output_path)
        output_streams = output_metadata.get("streams", [])
        stream_types = [stream.get("codec_type") for stream in output_streams]
        audio_codecs = [
            stream.get("codec_name")
            for stream in output_streams
            if stream.get("codec_type") == "audio"
        ]
        stream_summary = [
            {
                "type": stream.get("codec_type"),
                "codec": stream.get("codec_name"),
                "channels": stream.get("channels"),
            }
            for stream in output_streams
        ]
        if (
            len(output_streams) != 4
            or stream_types.count("video") != 1
            or stream_types.count("audio") != 3
            or Counter(audio_codecs) != Counter({"aac": 1, "mp3": 1, "ac3": 1})
        ):
            raise HTTPException(
                status_code=500,
                detail=(
                    "FFprobe validation failed: expected one video stream and one each of "
                    f"AAC, MP3, and AC3 audio streams; found {json.dumps(stream_summary)}"
                ),
            )

        response = FileResponse(
            output_path,
            media_type="video/mp4",
            filename="big_buck_bunny_20s_multitrack.mp4",
            background=BackgroundTask(shutil.rmtree, job_dir),
        )
        response_ready = True
        return response
    finally:
        if not response_ready:
            shutil.rmtree(job_dir)


@app.post("/jpeg/encode")
def encode_image(file: UploadFile = File(...), quality: int = Query(default=50, ge=1, le=100)):
    image = cv2.imdecode(np.frombuffer(file.file.read(), np.uint8), cv2.IMREAD_COLOR)
    jpeg_encoded, u, v = jpeg_encode(image, quality)
    symbol_count = sum(len(block) for block in jpeg_encoded)     #Changed in ex.10
    decoded = jpeg_decode(jpeg_encoded, u, v, quality , image.shape)

    psnr = calculate_psnr(image, decoded)

    return {"encoded_size (RLE-symbols)": symbol_count, "psnr": psnr}

def _decode_encoded_image(encoded_path: Path, original_img: np.ndarray) -> np.ndarray | None:
    """Decode encoded image via OpenCV first, falling back to FFmpeg raw BGR if needed."""
    decoded = cv2.imread(str(encoded_path), cv2.IMREAD_COLOR)
    if decoded is not None:
        return decoded

    # Fallback: decode via FFmpeg container into raw bgr24 bytes
    raw_path = encoded_path.with_suffix(".bgr")
    h, w, c = original_img.shape
    try:
        run_ffmpeg_job(
            encoded_path,
            raw_path,
            ["-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "bgr24"],
        )
        if not raw_path.exists():
            return None
        raw_bytes = raw_path.read_bytes()
        expected_bytes = h * w * c
        if len(raw_bytes) != expected_bytes:
            print(f"[battle] raw decode size mismatch: got {len(raw_bytes)}, expected {expected_bytes}")
            return None
        return np.frombuffer(raw_bytes, dtype=np.uint8).reshape((h, w, c))
    except Exception as exc:
        print(f"[battle] ffmpeg fallback decode failed for {encoded_path.name}: {exc}")
        return None
    finally:
        if raw_path.exists():
            raw_path.unlink(missing_ok=True)

def _evaluate_codec_sweep(
    input_path: Path,
    original_img: np.ndarray,
    codec: str,
    ext: str,
    option_flag: str,
    candidates: list[str],
    target_size: int,
    job_id: str,
) -> dict:
    best: dict | None = None
    observed_sizes: list[dict] = []

    for idx, val in enumerate(candidates):
        candidate_path = SHARED_DATA_DIR / f"{job_id}_{codec}_{idx}{ext}"
        try:
            args = ["-frames:v", "1", "-c:v", codec, option_flag, val]
            run_ffmpeg_job(input_path, candidate_path, args)

            if not candidate_path.exists():
                print(f"[battle] {codec} {option_flag}={val}: output file missing")
                continue

            size_bytes = candidate_path.stat().st_size
            observed_sizes.append({"setting": val, "size_bytes": size_bytes})
            print(f"[battle] {codec} {option_flag}={val} -> {size_bytes} bytes (target={target_size})")

            if size_bytes > target_size:
                continue

            decoded = _decode_encoded_image(candidate_path, original_img)
            if decoded is None:
                print(f"[battle] {codec} {option_flag}={val}: failed to decode {candidate_path.name}")
                continue

            if decoded.shape != original_img.shape:
                decoded = cv2.resize(
                    decoded,
                    (original_img.shape[1], original_img.shape[0]),
                    interpolation=cv2.INTER_LINEAR,
                )

            psnr = float(calculate_psnr(original_img, decoded))
            ssim = float(calculate_ssim(original_img, decoded))

            if best is None or psnr > best["psnr"]:
                best = {
                    "within_target": True,
                    "setting": val,
                    "size_bytes": size_bytes,
                    "psnr": psnr,
                    "ssim": ssim,
                }
        finally:
            if candidate_path.exists():
                candidate_path.unlink(missing_ok=True)

    if best is None:
        smallest = min((item["size_bytes"] for item in observed_sizes), default=None)
        return {
            "within_target": False,
            "setting": None,
            "size_bytes": None,
            "psnr": None,
            "ssim": None,
            "smallest_observed_bytes": smallest,
            "observed": observed_sizes,
            "message": f"No {codec} setting produced a file <= {target_size} bytes.",
        }

    best["smallest_observed_bytes"] = min((item["size_bytes"] for item in observed_sizes), default=None)
    return best


@app.post("/battle")
def battle(file: UploadFile = File(...), target_size: int = Query(default=10000, ge=5000)):
    upload_bytes = file.file.read()
    original_img = cv2.imdecode(np.frombuffer(upload_bytes, np.uint8), cv2.IMREAD_COLOR)
    
    job_id = uuid.uuid4().hex
    suffix = Path(file.filename or "upload").suffix or ".img"
    input_path = SHARED_DATA_DIR / f"{job_id}{suffix}"

    # Sweep from higher quality (lower q) to lower quality (higher q)
    mjpeg_candidates = [str(q) for q in range(2, 32, 2)]

    # Verify `ffmpeg -h encoder=jpeg2000` in your container; adjust flag/range if needed
    jp2_candidates = [str(q) for q in range(10, 50, 5)]

    try:
        input_path.write_bytes(upload_bytes)

        mjpeg_result = _evaluate_codec_sweep(input_path=input_path, original_img=original_img, codec="mjpeg", ext=".jpeg", option_flag="-q:v", candidates=mjpeg_candidates, target_size=target_size, job_id=job_id)

        jp2_result = _evaluate_codec_sweep(input_path=input_path, original_img=original_img, codec="jpeg2000", ext=".jp2", option_flag="-q:v", candidates=jp2_candidates, target_size=target_size, job_id=job_id)
    
    finally:
        if input_path.exists():
            input_path.unlink(missing_ok=True)

    return {
        "target_size": target_size,
        "psnr_jpeg": mjpeg_result["psnr"] if mjpeg_result["psnr"] is not None else 0,
        "psnr_jpeg2000": jp2_result["psnr"] if jp2_result["psnr"] is not None else 0,
        "ssim_jpeg": mjpeg_result["ssim"] if mjpeg_result["ssim"] is not None else 0,
        "ssim_jpeg2000": jp2_result["ssim"] if jp2_result["ssim"] is not None else 0,
    }


FRONTEND_DIR = Path(__file__).parent / "frontend"


@app.get("/", include_in_schema=False)
def frontend_home():
    return FileResponse(FRONTEND_DIR / "index.html")


app.mount(
    "/assets",
    StaticFiles(directory=FRONTEND_DIR, html=False),
    name="frontend-assets",
)
