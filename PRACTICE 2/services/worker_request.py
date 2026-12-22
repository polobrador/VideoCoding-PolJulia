from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class WorkerRequest:
    input_path: Path
    output_path: Path | None
    args: list[str]
    input_args: list[str]
    include_motion_vectors: bool
    include_frames: bool
    is_probe: bool
    is_visualize: bool


def _request_args(data: dict, is_probe: bool) -> tuple[list[str], list[str]]:
    args = data.get("args", [])
    input_args = data.get("input_args", [])
    if not is_probe and (
        not isinstance(args, list) or not all(isinstance(arg, str) for arg in args)
    ):
        raise ValueError("'args' must be a list of strings")
    if not is_probe and (
        not isinstance(input_args, list)
        or not all(isinstance(arg, str) for arg in input_args)
    ):
        raise ValueError("'input_args' must be a list of strings")
    return args, input_args


def _probe_options(data: dict, is_probe: bool) -> tuple[bool, bool]:
    include_motion_vectors = data.get("include_motion_vectors", False)
    include_frames = data.get("include_frames", False)
    if is_probe and (
        not isinstance(include_motion_vectors, bool)
        or not isinstance(include_frames, bool)
    ):
        raise ValueError("Probe options must be booleans")
    if is_probe and include_motion_vectors and include_frames:
        raise ValueError(
            "'include_motion_vectors' and 'include_frames' cannot be combined"
        )
    return include_motion_vectors, include_frames


def parse_worker_request(
    data: dict,
    path: str,
    resolve_path: Callable[[str], Path],
) -> WorkerRequest:
    if not isinstance(data, dict):
        raise ValueError("JSON request must be an object")
    input_path_str = data.get("input_path")
    output_path_str = data.get("output_path")
    is_probe = path == "/probe"
    args, input_args = _request_args(data, is_probe)
    include_motion_vectors, include_frames = _probe_options(data, is_probe)
    if not input_path_str:
        raise ValueError("'input_path' is required")
    if not is_probe and not output_path_str:
        raise ValueError("'output_path' is required")

    input_path = resolve_path(input_path_str)
    output_path = None if is_probe else resolve_path(output_path_str)
    return WorkerRequest(
        input_path=input_path,
        output_path=output_path,
        args=args,
        input_args=input_args,
        include_motion_vectors=include_motion_vectors,
        include_frames=include_frames,
        is_probe=is_probe,
        is_visualize=path == "/visualize",
    )


def build_probe_command(request: WorkerRequest) -> list[str]:
    command = ["ffprobe", "-v", "error"]
    if request.include_motion_vectors:
        command.extend(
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
                str(request.input_path),
            ]
        )
    elif request.include_frames:
        command.extend(
            [
                "-select_streams",
                "v:0",
                "-show_frames",
                "-show_entries",
                "stream=codec_type,codec_name:frame=pict_type,pkt_size,best_effort_timestamp_time",
                "-of",
                "json",
                str(request.input_path),
            ]
        )
    else:
        command.extend(
            [
                "-show_entries",
                "stream=index,codec_type,codec_name,codec_tag_string,profile,level,bit_rate,avg_frame_rate,pix_fmt,width,height,duration,sample_rate,channels,channel_layout:format=format_name,duration,size,bit_rate",
                "-of",
                "json",
                str(request.input_path),
            ]
        )
    return command


def build_ffmpeg_command(request: WorkerRequest) -> list[str]:
    if request.output_path is None:
        raise ValueError("'output_path' is required")
    return [
        "ffmpeg",
        "-y",
        *request.input_args,
        "-i",
        str(request.input_path),
        *request.args,
        str(request.output_path),
    ]
