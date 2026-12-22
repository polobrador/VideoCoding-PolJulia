from collections import namedtuple
import json
from http.server import ThreadingHTTPServer
from threading import Thread
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import ffmpeg
import numpy as np
import pytest


def test_codec_overlay_uses_motion_vector_block_geometry():
    vector = namedtuple(
        "MotionVector",
        "dst_x dst_y src_x src_y w h",
    )
    image = np.zeros((80, 80, 3), dtype=np.uint8)
    vectors = [
        vector(dst_x=20, dst_y=40, src_x=30, src_y=40, w=16, h=8),
        vector(dst_x=52, dst_y=40, src_x=48, src_y=34, w=8, h=16),
    ]

    ffmpeg.draw_codec_overlay(image, vectors)

    assert tuple(image[36, 12]) == (0, 255, 0)
    assert tuple(image[43, 27]) == (0, 255, 0)
    assert tuple(image[32, 48]) == (0, 255, 0)
    assert tuple(image[47, 55]) == (0, 255, 0)
    assert tuple(image[40, 20]) == (255, 0, 0)
    assert tuple(image[40, 10]) == (0, 0, 0)


def test_probe_worker_returns_ffprobe_metadata(monkeypatch, tmp_path):
    monkeypatch.setattr(ffmpeg, "DATA_DIR", tmp_path.resolve())
    input_path = tmp_path / "input.mp4"
    input_path.write_bytes(b"video")
    probe_data = {"streams": [{"codec_type": "video", "codec_name": "h264"}]}

    def fake_run(command, **kwargs):
        assert command[0] == "ffprobe"
        assert command[-1] == str(input_path)
        assert kwargs["timeout"] == 60
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps(probe_data),
            stderr="",
        )

    monkeypatch.setattr(ffmpeg.subprocess, "run", fake_run)
    server = ThreadingHTTPServer(("127.0.0.1", 0), ffmpeg.FFmpegHandler)
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        request = Request(
            f"http://127.0.0.1:{server.server_port}/probe",
            data=json.dumps({"input_path": str(input_path)}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=5) as response:
            result = json.loads(response.read().decode("utf-8"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert result == {"returncode": 0, "metadata": probe_data}


def test_probe_worker_can_export_motion_vector_side_data(monkeypatch, tmp_path):
    monkeypatch.setattr(ffmpeg, "DATA_DIR", tmp_path.resolve())
    input_path = tmp_path / "input.mp4"
    input_path.write_bytes(b"video")
    probe_data = {"frames": [{"side_data_list": [{"side_data_type": "Motion vectors"}]}]}

    def fake_run(command, **kwargs):
        assert kwargs["timeout"] == 60
        assert command == [
            "ffprobe",
            "-v",
            "error",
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
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps(probe_data),
            stderr="",
        )

    monkeypatch.setattr(ffmpeg.subprocess, "run", fake_run)
    server = ThreadingHTTPServer(("127.0.0.1", 0), ffmpeg.FFmpegHandler)
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        request = Request(
            f"http://127.0.0.1:{server.server_port}/probe",
            data=json.dumps(
                {"input_path": str(input_path), "include_motion_vectors": True}
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=5) as response:
            result = json.loads(response.read().decode("utf-8"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert result == {"returncode": 0, "metadata": probe_data}


def test_probe_worker_returns_frame_type_and_packet_size(monkeypatch, tmp_path):
    monkeypatch.setattr(ffmpeg, "DATA_DIR", tmp_path.resolve())
    input_path = tmp_path / "input.mp4"
    input_path.write_bytes(b"video")
    probe_data = {
        "streams": [{"codec_type": "video", "codec_name": "h264"}],
        "frames": [{"pict_type": "I", "pkt_size": "1200"}],
    }

    def fake_run(command, **kwargs):
        assert kwargs["timeout"] == 600
        assert command == [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_frames",
            "-show_entries",
            "stream=codec_type,codec_name:frame=pict_type,pkt_size,best_effort_timestamp_time",
            "-of",
            "json",
            str(input_path),
        ]
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps(probe_data),
            stderr="",
        )

    monkeypatch.setattr(ffmpeg.subprocess, "run", fake_run)
    server = ThreadingHTTPServer(("127.0.0.1", 0), ffmpeg.FFmpegHandler)
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        request = Request(
            f"http://127.0.0.1:{server.server_port}/probe",
            data=json.dumps(
                {"input_path": str(input_path), "include_frames": True}
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=5) as response:
            result = json.loads(response.read().decode("utf-8"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert result == {"returncode": 0, "metadata": probe_data}


def test_run_worker_places_input_args_before_input(monkeypatch, tmp_path):
    monkeypatch.setattr(ffmpeg, "DATA_DIR", tmp_path.resolve())
    input_path = tmp_path / "input.mp4"
    output_path = tmp_path / "output.mp4"
    input_path.write_bytes(b"video")

    def fake_run(command, **kwargs):
        assert command == [
            "ffmpeg",
            "-y",
            "-flags2",
            "+export_mvs",
            "-i",
            str(input_path),
            "-vf",
            "codecview=mv=pf+bf+bb:block=1",
            str(output_path),
        ]
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(ffmpeg.subprocess, "run", fake_run)
    server = ThreadingHTTPServer(("127.0.0.1", 0), ffmpeg.FFmpegHandler)
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        request = Request(
            f"http://127.0.0.1:{server.server_port}/run",
            data=json.dumps(
                {
                    "input_path": str(input_path),
                    "output_path": str(output_path),
                    "input_args": ["-flags2", "+export_mvs"],
                    "args": ["-vf", "codecview=mv=pf+bf+bb:block=1"],
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=5) as response:
            result = json.loads(response.read().decode("utf-8"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert result["returncode"] == 0


def test_codec_visualization_muxes_source_audio_and_cleans_intermediate(
    monkeypatch, tmp_path
):
    input_path = tmp_path / "input.mp4"
    output_path = tmp_path / "output.mp4"
    video_only_path = tmp_path / "output.video-only.mp4"
    input_path.write_bytes(b"source")

    def fake_render(source, destination):
        assert source == input_path
        assert destination == video_only_path
        destination.write_bytes(b"video-only")

    def fake_run(command, **kwargs):
        assert command == [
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
        ]
        assert kwargs["timeout"] == 600
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(ffmpeg, "render_codec_video_only", fake_render)
    monkeypatch.setattr(ffmpeg.subprocess, "run", fake_run)

    result = ffmpeg.create_codec_visualization(input_path, output_path)

    assert result["returncode"] == 0
    assert result["output_path"] == str(output_path)
    assert not video_only_path.exists()


def test_visualize_worker_calls_codec_renderer(monkeypatch, tmp_path):
    monkeypatch.setattr(ffmpeg, "DATA_DIR", tmp_path.resolve())
    input_path = tmp_path / "input.mp4"
    output_path = tmp_path / "output.mp4"
    input_path.write_bytes(b"video")

    def fake_create_codec_visualization(source, destination):
        assert source == input_path
        assert destination == output_path
        destination.write_bytes(b"rendered")
        return {
            "returncode": 0,
            "output_path": str(destination),
            "stdout": "",
            "stderr": "",
        }

    monkeypatch.setattr(
        ffmpeg,
        "create_codec_visualization",
        fake_create_codec_visualization,
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), ffmpeg.FFmpegHandler)
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        request = Request(
            f"http://127.0.0.1:{server.server_port}/visualize",
            data=json.dumps(
                {
                    "input_path": str(input_path),
                    "output_path": str(output_path),
                    "args": [],
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=5) as response:
            result = json.loads(response.read().decode("utf-8"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert result["returncode"] == 0
    assert output_path.read_bytes() == b"rendered"


def test_visualize_worker_rejects_missing_motion_vector_data(monkeypatch, tmp_path):
    monkeypatch.setattr(ffmpeg, "DATA_DIR", tmp_path.resolve())
    input_path = tmp_path / "input.mp4"
    output_path = tmp_path / "output.mp4"
    input_path.write_bytes(b"video")

    def fail_without_motion_vectors(source, destination):
        raise ffmpeg.NoMotionVectorDataError("No motion vectors")

    monkeypatch.setattr(
        ffmpeg,
        "create_codec_visualization",
        fail_without_motion_vectors,
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), ffmpeg.FFmpegHandler)
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        request = Request(
            f"http://127.0.0.1:{server.server_port}/visualize",
            data=json.dumps(
                {
                    "input_path": str(input_path),
                    "output_path": str(output_path),
                    "args": [],
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urlopen(request, timeout=5)
        except HTTPError as exc:
            assert exc.code == 422
            result = json.loads(exc.read().decode("utf-8"))
        else:
            raise AssertionError("Expected the worker to reject missing vectors")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert result["error"] == "No motion vectors"
    assert not output_path.exists()


def test_worker_parser_rejects_invalid_request_shapes(monkeypatch, tmp_path):
    monkeypatch.setattr(ffmpeg, "DATA_DIR", tmp_path.resolve())

    with pytest.raises(ValueError, match="JSON request must be an object"):
        ffmpeg.parse_worker_request([], "/run")
    with pytest.raises(ValueError, match="'args' must be a list of strings"):
        ffmpeg.parse_worker_request(
            {"input_path": "input.mp4", "output_path": "output.mp4", "args": "bad"},
            "/run",
        )
    with pytest.raises(ValueError, match="cannot be combined"):
        ffmpeg.parse_worker_request(
            {
                "input_path": "input.mp4",
                "include_motion_vectors": True,
                "include_frames": True,
            },
            "/probe",
        )
