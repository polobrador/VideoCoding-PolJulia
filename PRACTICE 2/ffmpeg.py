from fractions import Fraction
import importlib
import json
import math
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
from typing import Any, Protocol

import numpy as np
from PIL import Image, ImageDraw

DATA_DIR = Path(os.environ.get("SHARED_DATA_DIR", "/data")).resolve()
HOST = "0.0.0.0"
PORT = int(os.environ.get("FFMPEG_WORKER_PORT", "9000"))


class MotionVector(Protocol):
    dst_x: int
    dst_y: int
    h: int
    src_x: int
    src_y: int
    w: int


class CodecVisualizationError(Exception):
    pass


class NoMotionVectorDataError(CodecVisualizationError):
    pass


def draw_codec_overlay(image: np.ndarray, motion_vectors: list[MotionVector]) -> None:
    """Draw decoded block partitions and motion vectors onto one frame."""
    height, width = image.shape[:2]
    blocks: set[tuple[int, int, int, int]] = set()

    for vector in motion_vectors:
        block_width = int(vector.w)
        block_height = int(vector.h)
        if block_width <= 0 or block_height <= 0:
            continue

        left = int(vector.dst_x) - block_width // 2
        top = int(vector.dst_y) - block_height // 2
        right = left + block_width - 1
        bottom = top + block_height - 1
        if right < 0 or bottom < 0 or left >= width or top >= height:
            continue

        blocks.add(
            (
                max(0, left),
                max(0, top),
                min(width - 1, right),
                min(height - 1, bottom),
            )
        )

    overlay = Image.fromarray(image)
    draw = ImageDraw.Draw(overlay)

    for block in blocks:
        draw.rectangle(block, outline=(0, 255, 0), width=1)

    for vector in motion_vectors:
        start = (int(vector.dst_x), int(vector.dst_y))
        end = (int(vector.src_x), int(vector.src_y))
        if start == end:
            draw.ellipse(
                (start[0] - 1, start[1] - 1, start[0] + 1, start[1] + 1),
                fill=(255, 0, 0),
            )
        else:
            draw.line((start, end), fill=(255, 0, 0), width=1)
            length = min(
                6.0,
                math.hypot(end[0] - start[0], end[1] - start[1]) / 2,
            )
            angle = math.atan2(end[1] - start[1], end[0] - start[0])
            for wing_angle in (angle + math.pi * 5 / 6, angle - math.pi * 5 / 6):
                wing = (
                    round(end[0] + length * math.cos(wing_angle)),
                    round(end[1] + length * math.sin(wing_angle)),
                )
                draw.line((end, wing), fill=(255, 0, 0), width=1)

    legend = "Green: block partitions  Red: motion vectors"
    text_box = draw.textbbox((0, 0), legend)
    draw.rectangle((4, 4, min(width - 1, text_box[2] + 8), 20), fill=(0, 0, 0))
    draw.text((8, 6), legend, fill=(255, 255, 255))
    image[:] = np.asarray(overlay)


def render_codec_video_only(input_path: Path, output_path: Path) -> None:
    """Decode genuine motion-vector side data, draw it, and encode the video."""
    av: Any = importlib.import_module("av")
    side_data_module = importlib.import_module("av.sidedata.sidedata")
    motion_vector_type = side_data_module.Type.MOTION_VECTORS
    input_container = av.open(str(input_path))
    output_container: Any | None = None

    try:
        video_stream = next(
            (stream for stream in input_container.streams if stream.type == "video"),
            None,
        )
        if video_stream is None:
            raise CodecVisualizationError("Uploaded file contains no video stream")

        video_stream.codec_context.flags2 |= int(
            av.codec.context.Flags2.export_mvs
        )
        frame_rate = video_stream.average_rate or Fraction(30, 1)
        output_stream: Any | None = None
        motion_vector_count = 0

        for frame_index, frame in enumerate(input_container.decode(video_stream)):
            image = frame.to_ndarray(format="rgb24")
            side_data = frame.side_data.get(motion_vector_type)
            motion_vectors = list(side_data) if side_data is not None else []
            motion_vector_count += len(motion_vectors)
            draw_codec_overlay(image, motion_vectors)

            pad_right = image.shape[1] % 2
            pad_bottom = image.shape[0] % 2
            if pad_right or pad_bottom:
                image = np.pad(
                    image,
                    ((0, pad_bottom), (0, pad_right), (0, 0)),
                    mode="edge",
                )

            if output_container is None:
                output_container = av.open(str(output_path), mode="w")
                output_stream = output_container.add_stream("libx264", rate=frame_rate)
                output_stream.width = image.shape[1]
                output_stream.height = image.shape[0]
                output_stream.pix_fmt = "yuv420p"
                output_stream.options = {"preset": "veryfast", "crf": "18"}
                if video_stream.time_base is not None:
                    output_stream.time_base = video_stream.time_base

            if output_stream is None:
                raise CodecVisualizationError("Could not initialize the video encoder")

            output_frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            if frame.pts is not None:
                output_frame.pts = frame.pts
                output_frame.time_base = (
                    frame.time_base
                    or video_stream.time_base
                    or Fraction(1, 1) / frame_rate
                )
            else:
                output_frame.pts = frame_index
                output_frame.time_base = Fraction(1, 1) / frame_rate
            for packet in output_stream.encode(output_frame):
                output_container.mux(packet)

        if output_stream is None or output_container is None:
            raise CodecVisualizationError("The uploaded video contains no decodable frames")

        for packet in output_stream.encode():
            output_container.mux(packet)

        if motion_vector_count == 0:
            raise NoMotionVectorDataError(
                "The decoder did not expose motion-vector block data for this video"
            )
    except av.error.FFmpegError as exc:
        raise CodecVisualizationError(f"Could not decode or encode the video: {exc}") from exc
    finally:
        if output_container is not None:
            output_container.close()
        input_container.close()


def create_codec_visualization(input_path: Path, output_path: Path) -> dict:
    """Render block/vector overlays and mux the original audio tracks."""
    video_only_path = output_path.with_name(f"{output_path.stem}.video-only.mp4")
    try:
        render_codec_video_only(input_path, video_only_path)
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(input_path),
                "-i",
                str(video_only_path),
                "-map",
                "1:v:0",
                "-map",
                "0:a?",
                "-c",
                "copy",
                "-map_metadata",
                "-1",
                "-map_chapters",
                "-1",
                "-write_tmcd",
                "0",
                "-movflags",
                "+faststart",
                str(output_path),
            ],
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
    finally:
        video_only_path.unlink(missing_ok=True)

    return {
        "returncode": proc.returncode,
        "output_path": str(output_path),
        "stdout": proc.stdout[-2000:],
        "stderr": proc.stderr[-2000:],
    }


def resolve_in_data_dir(rel_or_abs_path: str) -> Path:
    """Resolve a path and ensure it stays strictly inside DATA_DIR."""
    candidate = Path(rel_or_abs_path)
    # Allow either a filename/relative path under DATA_DIR or a /data/... path
    if candidate.is_absolute():
        resolved = candidate.resolve()
    else:
        resolved = (DATA_DIR / candidate).resolve()

    if resolved == DATA_DIR or DATA_DIR not in resolved.parents:
        raise ValueError(f"Path must stay inside {DATA_DIR}: {rel_or_abs_path}")
    return resolved


class FFmpegHandler(BaseHTTPRequestHandler):
    def _send_json(self, status_code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {"status": "ok"})
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        if self.path not in {"/run", "/probe", "/visualize"}:
            self._send_json(404, {"error": "Not found"})
            return

        content_length = int(self.headers.get("Content-Length", "0"))
        if content_length <= 0:
            self._send_json(400, {"error": "Empty request body"})
            return

        try:
            raw_body = self.rfile.read(content_length)
            data = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._send_json(400, {"error": f"Invalid JSON: {exc}"})
            return

        input_path_str = data.get("input_path")
        output_path_str = data.get("output_path")
        args = data.get("args", [])
        input_args = data.get("input_args", [])
        is_probe = self.path == "/probe"
        is_visualize = self.path == "/visualize"
        include_motion_vectors = data.get("include_motion_vectors", False)
        include_frames = data.get("include_frames", False)

        if not input_path_str:
            self._send_json(400, {"error": "'input_path' is required"})
            return

        if not is_probe and not output_path_str:
            self._send_json(400, {"error": "'output_path' is required"})
            return

        if not is_probe and (
            not isinstance(args, list) or not all(isinstance(a, str) for a in args)
        ):
            self._send_json(400, {"error": "'args' must be a list of strings"})
            return
        if not is_probe and (
            not isinstance(input_args, list) or not all(isinstance(a, str) for a in input_args)
        ):
            self._send_json(400, {"error": "'input_args' must be a list of strings"})
            return
        if is_probe and (
            not isinstance(include_motion_vectors, bool)
            or not isinstance(include_frames, bool)
        ):
            self._send_json(400, {"error": "Probe options must be booleans"})
            return
        if is_probe and include_motion_vectors and include_frames:
            self._send_json(
                400,
                {"error": "'include_motion_vectors' and 'include_frames' cannot be combined"},
            )
            return

        try:
            input_path = resolve_in_data_dir(input_path_str)
            output_path = None if is_probe else resolve_in_data_dir(output_path_str)
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return

        if not input_path.is_file():
            self._send_json(404, {"error": f"Input file not found: {input_path}"})
            return

        if is_probe:
            cmd = ["ffprobe", "-v", "error"]
            if include_motion_vectors:
                cmd.extend(
                    [
                        "-flags2",
                        "+export_mvs",
                        "-select_streams",
                        "v:0",
                        "-read_intervals",
                        "%+10",
                        "-show_frames",
                        "-show_entries",
                        "frame=best_effort_timestamp_time:frame_side_data=side_data_type",
                        "-of",
                        "json",
                        str(input_path),
                    ]
                )
            elif include_frames:
                cmd.extend(
                    [
                        "-select_streams",
                        "v:0",
                        "-show_frames",
                        "-show_entries",
                        "stream=codec_type,codec_name:frame=pict_type,pkt_size,best_effort_timestamp_time",
                        "-of",
                        "json",
                        str(input_path),
                    ]
                )
            else:
                cmd.extend(
                    [
                        "-show_entries",
                        "stream=index,codec_type,codec_name,codec_tag_string,profile,level,bit_rate,avg_frame_rate,pix_fmt,width,height,duration,sample_rate,channels,channel_layout:format=format_name,duration,size,bit_rate",
                        "-of",
                        "json",
                        str(input_path),
                    ]
                )
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=600 if include_frames else 60,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                self._send_json(504, {"error": "FFprobe command timed out"})
                return

            if proc.returncode != 0:
                self._send_json(
                    200,
                    {"returncode": proc.returncode, "stderr": proc.stderr[-2000:]},
                )
                return

            try:
                metadata = json.loads(proc.stdout)
            except json.JSONDecodeError as exc:
                self._send_json(500, {"error": f"Invalid FFprobe JSON output: {exc}"})
                return

            self._send_json(200, {"returncode": 0, "metadata": metadata})
            return

        if output_path is None:
            self._send_json(400, {"error": "'output_path' is required"})
            return

        output_path.parent.mkdir(parents=True, exist_ok=True)

        if is_visualize:
            try:
                result = create_codec_visualization(input_path, output_path)
            except CodecVisualizationError as exc:
                self._send_json(422, {"error": str(exc)})
                return
            except subprocess.TimeoutExpired:
                self._send_json(504, {"error": "FFmpeg command timed out"})
                return
            self._send_json(200 if result["returncode"] == 0 else 500, result)
            return

        # Build ffmpeg command safely without shell=True
        cmd = [
            "ffmpeg",
            "-y",
            *input_args,
            "-i",
            str(input_path),
            *args,
            str(output_path),
        ]

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600,
                check=False,
            )
        except subprocess.TimeoutExpired:
            self._send_json(504, {"error": "FFmpeg command timed out"})
            return

        self._send_json(
            200 if proc.returncode == 0 else 500,
            {
                "returncode": proc.returncode,
                "output_path": str(output_path),
                "stdout": proc.stdout[-2000:],
                "stderr": proc.stderr[-2000:],
            },
        )

    def log_message(self, format: str, *args) -> None:
        # Keep container logs clean; adjust if you want HTTP access logs
        return


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((HOST, PORT), FFmpegHandler)
    print(f"FFmpeg worker listening on {HOST}:{PORT} with data dir {DATA_DIR}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()