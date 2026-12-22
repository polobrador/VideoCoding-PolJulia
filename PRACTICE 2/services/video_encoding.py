import json
import re
from collections import Counter
from pathlib import Path
from typing import Callable

from fastapi import HTTPException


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


def _first_float(*values) -> float | None:
    return next(
        (parsed for value in values if (parsed := _as_float(value)) is not None),
        None,
    )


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


def package_hls_profile(
    input_path: Path,
    job_dir: Path,
    job_id: str,
    profile: str,
    video_stream: dict,
    has_audio: bool,
    keyframe_interval: int,
    run_ffmpeg_job: Callable[..., dict],
) -> dict:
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
                ["-c:a", "aac", "-b:a", f"{HLS_AUDIO_BITRATE_KBPS}k"]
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

    audio_bitrate = HLS_AUDIO_BITRATE_KBPS if has_audio else 0
    profile_data = {
        "name": profile,
        "max_height": settings["height"],
        "video_bitrate_kbps": bitrate,
        "audio_bitrate_kbps": audio_bitrate,
        "average_bandwidth_bps": (bitrate + audio_bitrate) * 1000,
        "bandwidth_bps": (bitrate + audio_bitrate) * 1100,
        "playlist": f"/hls/{job_id}/{profile}/index.m3u8",
    }
    dimensions = ladder_output_dimensions(video_stream, settings["height"])
    if dimensions:
        profile_data["width"], profile_data["height"] = dimensions
    return profile_data


def validate_multitrack_source(metadata: dict) -> None:
    streams = metadata.get("streams", [])
    video_stream = next(
        (stream for stream in streams if stream.get("codec_type") == "video"),
        None,
    )
    if video_stream is None:
        raise HTTPException(status_code=422, detail="Uploaded file contains no video stream")
    if not any(stream.get("codec_type") == "audio" for stream in streams):
        raise HTTPException(status_code=422, detail="Uploaded video contains no audio stream")
    duration = _first_float(
        video_stream.get("duration"),
        metadata.get("format", {}).get("duration"),
    )
    if duration is None or duration < 20:
        raise HTTPException(
            status_code=422,
            detail="Uploaded video must be at least 20 seconds long",
        )


def validate_multitrack_output(metadata: dict) -> None:
    streams = metadata.get("streams", [])
    stream_types = [stream.get("codec_type") for stream in streams]
    audio_codecs = [
        stream.get("codec_name")
        for stream in streams
        if stream.get("codec_type") == "audio"
    ]
    stream_summary = [
        {
            "type": stream.get("codec_type"),
            "codec": stream.get("codec_name"),
            "channels": stream.get("channels"),
        }
        for stream in streams
    ]
    valid_streams = (
        len(streams) == 4
        and stream_types.count("video") == 1
        and stream_types.count("audio") == 3
        and Counter(audio_codecs) == Counter({"aac": 1, "mp3": 1, "ac3": 1})
    )
    if not valid_streams:
        raise HTTPException(
            status_code=500,
            detail=(
                "FFprobe validation failed: expected one video stream and one each of "
                f"AAC, MP3, and AC3 audio streams; found {json.dumps(stream_summary)}"
            ),
        )
