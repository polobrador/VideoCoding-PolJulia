#!/usr/bin/env python3
"""Benchmark the four Practice 2 codecs against the local Big Buck Bunny clip."""

import csv
import json
import os
from pathlib import Path
import subprocess
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


PROJECT_DIR = Path(__file__).resolve().parents[1]
SOURCE_VIDEO = PROJECT_DIR / "BigBuckBunny_320x180.mp4"
RESULTS_DIR = PROJECT_DIR / "codec_wars"
COMPOSE = ["docker", "compose"]
CODECS = [
    {
        "name": "VP8",
        "encoder": "libvpx",
        "expected_codec": "vp8",
        "extension": "webm",
        "options": ["-deadline", "good", "-cpu-used", "4"],
    },
    {
        "name": "VP9",
        "encoder": "libvpx-vp9",
        "expected_codec": "vp9",
        "extension": "webm",
        "options": ["-deadline", "good", "-cpu-used", "4"],
    },
    {
        "name": "H.265",
        "encoder": "libx265",
        "expected_codec": "hevc",
        "extension": "mp4",
        "options": ["-preset", "medium", "-x265-params", "log-level=error"],
    },
    {
        "name": "AV1",
        "encoder": "libaom-av1",
        "expected_codec": "av1",
        "extension": "mp4",
        "options": ["-cpu-used", "6"],
    },
]


def run(command: list[str], *, timeout: int = 1800) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        cwd=PROJECT_DIR,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(
            f"Command failed ({result.returncode}): {' '.join(command)}\n"
            f"{result.stderr[-5000:]}"
        )
    return result


def compose_exec(*args: str, timeout: int = 1800) -> str:
    return run([*COMPOSE, "exec", "-T", "ffmpeg", *args], timeout=timeout).stdout


def probe(path: str) -> dict:
    output = compose_exec(
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration,size:stream=codec_type,codec_name,bit_rate",
        "-of",
        "json",
        path,
    )
    return json.loads(output)


def write_chart(rows: list[dict]) -> None:
    codecs = [row["codec"] for row in rows]
    colors = ["#4C78A8", "#F58518", "#54A24B", "#E45756"]
    figure, axes = plt.subplots(1, 3, figsize=(15, 5))
    metrics = [
        ("elapsed_seconds", "Encoding time (seconds)", "{:.2f}"),
        ("file_size_bytes", "Output size (MiB)", "{:.2f}"),
        ("vmaf_mean", "Mean VMAF", "{:.2f}"),
    ]

    for axis, (key, title, label_format) in zip(axes, metrics):
        values = [row[key] for row in rows]
        if key == "file_size_bytes":
            values = [value / (1024 * 1024) for value in values]
        bars = axis.bar(codecs, values, color=colors)
        axis.set_title(title)
        axis.grid(axis="y", alpha=0.25)
        axis.set_axisbelow(True)
        axis.bar_label(bars, labels=[label_format.format(value) for value in values], padding=3)

    figure.suptitle("Big Buck Bunny 20-second codec comparison")
    figure.tight_layout()
    figure.savefig(RESULTS_DIR / "codec_wars_performance.png", dpi=180)
    plt.close(figure)


def write_results(rows: list[dict], target_bitrate: int) -> None:
    csv_path = RESULTS_DIR / "codec_wars_results.csv"
    fields = [
        "codec",
        "ffmpeg_encoder",
        "target_video_bitrate_bps",
        "elapsed_seconds",
        "file_size_bytes",
        "output_duration_seconds",
        "actual_total_bitrate_bps",
        "vmaf_mean",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    table_rows = "\n".join(
        "| {codec} | {target_video_bitrate_kbps:.1f} | {elapsed_seconds:.2f} | "
        "{file_size_mib:.2f} | {actual_total_bitrate_kbps:.1f} | {vmaf_mean:.2f} |".format(
            **row,
            target_video_bitrate_kbps=row["target_video_bitrate_bps"] / 1000,
            file_size_mib=row["file_size_bytes"] / (1024 * 1024),
            actual_total_bitrate_kbps=row["actual_total_bitrate_bps"] / 1000,
        )
        for row in rows
    )
    report = f"""# Codec Wars benchmark results

## Results

| Codec | Target video bitrate (kb/s) | Encode time (s) | File size (MiB) | Measured total bitrate (kb/s) | Mean VMAF |
|---|---:|---:|---:|---:|---:|
{table_rows}

![Bar charts comparing encoding time, file size, and mean VMAF](codec_wars_performance.png)

## Method

- Source: `{SOURCE_VIDEO.name}` ({SOURCE_VIDEO.stat().st_size:,} bytes).
- Segment: first 20 seconds at the source frame rate and resolution.
- Target video bitrate: {target_bitrate:,} bit/s, taken from the source video's FFprobe stream metadata and applied identically to all four encoders with matching minimum and maximum rates.
- Rate-control buffer: twice the target bitrate for each encoder.
- Audio was excluded from every encode and quality measurement.
- Encoder speed settings: libvpx/libvpx-vp9 `deadline=good, cpu-used=4`; libx265 `preset=medium`; libaom-av1 `cpu-used=6`.
- Encode time is the wall-clock time for the FFmpeg encode command, including Docker Compose command overhead.
- VMAF was calculated by FFmpeg's `libvmaf` filter against the matching 20-second source segment using the default `vmaf_v0.6.1` model. Higher VMAF indicates closer perceptual similarity to this source.
- Output size is the complete encoded file size; actual total bitrate is calculated from file size and output duration. Encoder rate control can still produce different measured rates over a short clip.
- The Exercise 3 trade-off analysis is intentionally not included; the assignment requires the student to write that analysis without AI.
"""
    (RESULTS_DIR / "README.md").write_text(report, encoding="utf-8")
    write_chart(rows)


def main() -> None:
    if not SOURCE_VIDEO.is_file():
        raise FileNotFoundError(f"Big Buck Bunny video not found: {SOURCE_VIDEO}")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    was_running = bool(
        run([*COMPOSE, "ps", "--status", "running", "-q", "ffmpeg"]).stdout.strip()
    )
    run([*COMPOSE, "up", "--build", "-d", "ffmpeg"])
    job_id = f"{os.getpid()}"
    input_path = f"/data/codec_wars_input_{job_id}.mp4"
    artifacts: list[str] = [input_path]
    copied_source = False

    try:
        run(
            [
                *COMPOSE,
                "cp",
                str(SOURCE_VIDEO),
                f"ffmpeg:{input_path}",
            ]
        )
        copied_source = True
        source_metadata = probe(input_path)
        source_video = next(
            stream
            for stream in source_metadata["streams"]
            if stream["codec_type"] == "video"
        )
        target_bitrate = int(source_video["bit_rate"])
        rows = []

        for index, codec in enumerate(CODECS):
            output_path = (
                f"/data/codec_wars_{job_id}_{codec['name'].lower().replace('.', '')}."
                f"{codec['extension']}"
            )
            vmaf_path = (
                f"/data/codec_wars_{job_id}_{codec['name'].lower().replace('.', '')}_vmaf.json"
            )
            artifacts.extend([output_path, vmaf_path])
            command = [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                input_path,
                "-t",
                "20",
                "-map",
                "0:v:0",
                "-an",
                "-c:v",
                codec["encoder"],
                *codec["options"],
                "-b:v",
                str(target_bitrate),
                "-minrate",
                str(target_bitrate),
                "-maxrate",
                str(target_bitrate),
                "-bufsize",
                str(target_bitrate * 2),
                "-pix_fmt",
                "yuv420p",
                output_path,
            ]
            started = time.perf_counter()
            compose_exec(*command, timeout=1800)
            elapsed = time.perf_counter() - started

            output_metadata = probe(output_path)
            output_video = next(
                stream
                for stream in output_metadata["streams"]
                if stream["codec_type"] == "video"
            )
            if output_video["codec_name"] != codec["expected_codec"]:
                raise RuntimeError(
                    f"{codec['name']} output has unexpected codec "
                    f"{output_video['codec_name']!r}"
                )

            vmaf_filter = (
                f"[0:v]setpts=PTS-STARTPTS[dist];"
                f"[1:v]trim=duration=20,setpts=PTS-STARTPTS[ref];"
                f"[dist][ref]libvmaf=log_fmt=json:log_path={vmaf_path}:n_threads=4"
            )
            compose_exec(
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                output_path,
                "-i",
                input_path,
                "-filter_complex",
                vmaf_filter,
                "-t",
                "20",
                "-f",
                "null",
                "-",
                timeout=1800,
            )
            vmaf_data = json.loads(compose_exec("cat", vmaf_path))
            vmaf_mean = vmaf_data["pooled_metrics"]["vmaf"]["mean"]
            duration = float(output_metadata["format"]["duration"])
            file_size = int(output_metadata["format"]["size"])
            rows.append(
                {
                    "codec": codec["name"],
                    "ffmpeg_encoder": codec["encoder"],
                    "target_video_bitrate_bps": target_bitrate,
                    "elapsed_seconds": elapsed,
                    "file_size_bytes": file_size,
                    "output_duration_seconds": duration,
                    "actual_total_bitrate_bps": round(file_size * 8 / duration),
                    "vmaf_mean": float(vmaf_mean),
                }
            )
            print(
                f"{codec['name']}: {elapsed:.2f}s, {file_size:,} bytes, "
                f"VMAF {vmaf_mean:.2f}"
            )

        write_results(rows, target_bitrate)
        print(f"Results written to {RESULTS_DIR}")
    finally:
        if copied_source:
            compose_exec("rm", "-f", *artifacts)
        if not was_running:
            run([*COMPOSE, "stop", "ffmpeg"])


if __name__ == "__main__":
    main()
