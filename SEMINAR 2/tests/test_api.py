from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture
def client():
    return TestClient(main.app)


def jpeg_bytes():
    image = np.random.default_rng(42).integers(0, 256, (32, 32, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    return encoded.tobytes()


def test_rgb_to_yuv_endpoint(client):
    response = client.post(
        "/color/rgb_to_yuv",
        json={"r": 0, "g": 0, "b": 0},
    )

    assert response.status_code == 200
    assert response.json() == {"y": 16, "u": 128, "v": 128}


def test_rgb_to_yuv_rejects_out_of_range_values(client):
    response = client.post(
        "/color/rgb_to_yuv",
        json={"r": 256, "g": 0, "b": 0},
    )

    assert response.status_code == 422


def test_resize_endpoint(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    sentinel = tmp_path / "sentinel.jpeg"
    sentinel.write_bytes(b"keep this file unchanged")

    def fake_run_ffmpeg_job(input_path, output_path, args):
        assert Path(input_path).read_bytes() == b"source-image"
        assert Path(input_path).parent == Path(output_path).parent
        assert args == ["-vf", "scale=iw*0.5:ih*0.5"]
        Path(output_path).write_bytes(b"resized-image")

    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)
    response = client.post(
        "/image/resize?ratio=0.5",
        files={"image": (str(sentinel), b"source-image", "image/jpeg")},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content == b"resized-image"
    assert sentinel.read_bytes() == b"keep this file unchanged"
    assert list(tmp_path.iterdir()) == [sentinel]


def test_concurrent_resize_requests_use_isolated_output_dirs(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    writes_complete = Barrier(2)

    def fake_run_ffmpeg_job(input_path, output_path, args):
        image_bytes = Path(input_path).read_bytes()
        Path(output_path).write_bytes(image_bytes)
        writes_complete.wait(timeout=5)

    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)

    def send(image_bytes):
        with TestClient(main.app) as concurrent_client:
            return concurrent_client.post(
                "/image/resize?ratio=1.0",
                files={"image": ("image.png", image_bytes, "image/png")},
            )

    images = [b"red-image", b"blue-image"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(send, images))

    assert [response.status_code for response in responses] == [200, 200]
    assert [response.content for response in responses] == images
    assert list(tmp_path.iterdir()) == []


def test_resize_rejects_nonpositive_ratio(client):
    response = client.post(
        "/image/resize?ratio=0",
        files={"image": ("source.jpeg", b"source-image", "image/jpeg")},
    )

    assert response.status_code == 422


def test_chroma_endpoint(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    sentinel = tmp_path / "sentinel.jpeg"
    sentinel.write_bytes(b"keep this file unchanged")

    def fake_run_ffmpeg_job(input_path, output_path, args):
        assert Path(input_path).read_bytes() == b"source-image"
        assert Path(input_path).parent == Path(output_path).parent
        assert args == ["-pix_fmt", "yuvj420p"]
        Path(output_path).write_bytes(b"chroma-image")

    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)
    response = client.post(
        "/image/chroma?ratio=4:2:0",
        files={"image": (str(sentinel), b"source-image", "image/jpeg")},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content == b"chroma-image"
    assert sentinel.read_bytes() == b"keep this file unchanged"
    assert list(tmp_path.iterdir()) == [sentinel]


def test_concurrent_chroma_requests_use_isolated_output_dirs(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    writes_complete = Barrier(2)

    def fake_run_ffmpeg_job(input_path, output_path, args):
        image_bytes = Path(input_path).read_bytes()
        Path(output_path).write_bytes(image_bytes)
        writes_complete.wait(timeout=5)

    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)

    def send(image_bytes):
        with TestClient(main.app) as concurrent_client:
            return concurrent_client.post(
                "/image/chroma?ratio=4:2:0",
                files={"image": ("image.png", image_bytes, "image/png")},
            )

    images = [b"red-image", b"blue-image"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(send, images))

    assert [response.status_code for response in responses] == [200, 200]
    assert [response.content for response in responses] == images
    assert list(tmp_path.iterdir()) == []


def test_video_resize_endpoint_uses_ffmpeg_worker_and_cleans_up(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)

    def fake_run_ffmpeg_job(input_path, output_path, args):
        assert input_path.read_bytes() == b"big-buck-bunny-video"
        assert input_path.suffix == ".mp4"
        assert args == [
            "-vf",
            "scale=640:360:flags=lanczos",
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
        ]
        output_path.write_bytes(b"resized-video")

    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)
    response = client.post(
        "/video/resize?width=640&height=360",
        files={"video": ("big-buck-bunny.mp4", b"big-buck-bunny-video", "video/mp4")},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["content-disposition"].endswith(
        'filename="big_buck_bunny_resized.mp4"'
    )
    assert response.content == b"resized-video"
    assert list(tmp_path.iterdir()) == []


def test_video_resize_rejects_odd_dimensions(client):
    response = client.post(
        "/video/resize?width=641&height=360",
        files={"video": ("big-buck-bunny.mp4", b"video", "video/mp4")},
    )

    assert response.status_code == 422


def test_video_resize_rejects_empty_video(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    response = client.post(
        "/video/resize?width=640&height=360",
        files={"video": ("big-buck-bunny.mp4", b"", "video/mp4")},
    )

    assert response.status_code == 400
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("ratio", "pixel_format"),
    [
        ("4:4:4", "yuv444p"),
        ("4:2:2", "yuv422p"),
        ("4:2:0", "yuv420p"),
    ],
)
def test_video_chroma_endpoint_uses_ffmpeg_worker(
    client, monkeypatch, tmp_path, ratio, pixel_format
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)

    def fake_run_ffmpeg_job(input_path, output_path, args):
        assert input_path.read_bytes() == b"big-buck-bunny-video"
        assert input_path.suffix == ".mp4"
        assert args == [
            "-vf",
            "pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            pixel_format,
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
        ]
        output_path.write_bytes(b"chroma-video")

    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)
    response = client.post(
        f"/video/chroma?ratio={ratio}",
        files={"video": ("big-buck-bunny.mp4", b"big-buck-bunny-video", "video/mp4")},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["content-disposition"].endswith(
        f'filename="big_buck_bunny_chroma_{ratio.replace(":", "_")}.mp4"'
    )
    assert response.content == b"chroma-video"
    assert list(tmp_path.iterdir()) == []


def test_video_chroma_rejects_unsupported_ratio(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    response = client.post(
        "/video/chroma?ratio=4:1:1",
        files={"video": ("big-buck-bunny.mp4", b"video", "video/mp4")},
    )

    assert response.status_code == 422
    assert list(tmp_path.iterdir()) == []


def test_video_chroma_rejects_empty_video(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    response = client.post(
        "/video/chroma?ratio=4:2:0",
        files={"video": ("big-buck-bunny.mp4", b"", "video/mp4")},
    )

    assert response.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_yuv_histogram_endpoint_uses_ffmpeg_worker_and_cleans_up(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)

    def fake_run_ffmpeg_job(input_path, output_path, args):
        assert input_path.read_bytes() == b"big-buck-bunny-video"
        assert input_path.suffix == ".mp4"
        assert args == [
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
        ]
        output_path.write_bytes(b"yuv-histogram-video")

    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)
    response = client.post(
        "/video/yuv-histogram",
        files={"video": ("big-buck-bunny.mp4", b"big-buck-bunny-video", "video/mp4")},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["content-disposition"].endswith(
        'filename="yuv_histogram.mp4"'
    )
    assert response.content == b"yuv-histogram-video"
    assert list(tmp_path.iterdir()) == []


def test_yuv_histogram_endpoint_rejects_empty_video(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    response = client.post(
        "/video/yuv-histogram",
        files={"video": ("big-buck-bunny.mp4", b"", "video/mp4")},
    )

    assert response.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_gop_explorer_returns_frame_types_and_sizes(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    probe_data = {
        "streams": [{"codec_type": "video", "codec_name": "h264"}],
        "frames": [
            {"pict_type": "I", "pkt_size": "1200", "best_effort_timestamp_time": "0.0"},
            {"pict_type": "B", "pkt_size": "320", "best_effort_timestamp_time": "0.04"},
            {"pict_type": "P", "pkt_size": "540", "best_effort_timestamp_time": "0.08"},
        ],
    }

    def fake_run_ffprobe_job(input_path, include_frames=False):
        assert input_path.read_bytes() == b"sample-video"
        assert input_path.suffix == ".mp4"
        assert include_frames is True
        return probe_data

    monkeypatch.setattr(main, "run_ffprobe_job", fake_run_ffprobe_job)
    response = client.post(
        "/video/GOP-explorer",
        files={"video": ("sample.mp4", b"sample-video", "video/mp4")},
    )

    assert response.status_code == 200
    assert response.json() == {
        "codec": "h264",
        "frame_count": 3,
        "frame_type_sequence": "IBP",
        "size_basis": "FFprobe compressed packet size (pkt_size), in bytes",
        "frames": [
            {
                "index": 0,
                "type": "I",
                "size_bytes": 1200,
                "timestamp_seconds": 0.0,
            },
            {
                "index": 1,
                "type": "B",
                "size_bytes": 320,
                "timestamp_seconds": 0.04,
            },
            {
                "index": 2,
                "type": "P",
                "size_bytes": 540,
                "timestamp_seconds": 0.08,
            },
        ],
    }
    assert list(tmp_path.iterdir()) == []


def test_gop_explorer_rejects_missing_frame_data(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path, include_frames=False: {
            "streams": [{"codec_type": "video", "codec_name": "h264"}],
            "frames": [{"pict_type": "I"}],
        },
    )

    response = client.post(
        "/video/GOP-explorer",
        files={"video": ("sample.mp4", b"sample-video", "video/mp4")},
    )

    assert response.status_code == 422
    assert "could not determine type and size for frame 0" in response.json()["detail"]
    assert list(tmp_path.iterdir()) == []


def test_video_probe_returns_ffprobe_metadata(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    ffprobe_data = {
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "h264",
                "profile": "Main",
                "level": 31,
                "bit_rate": "2899000",
                "avg_frame_rate": "24/1",
                "pix_fmt": "yuv420p",
                "duration": "596.46",
                "width": 853,
                "height": 480,
            },
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "profile": "LC",
                "bit_rate": "437000",
                "sample_rate": "48000",
                "channels": 6,
                "channel_layout": "5.1",
            },
        ],
        "format": {
            "format_name": "mov,mp4",
            "duration": "596.46",
            "size": "248881234",
            "bit_rate": "3342000",
        },
    }

    def fake_run_ffprobe_job(input_path):
        assert input_path.read_bytes() == b"big-buck-bunny-video"
        assert input_path.suffix == ".mov"
        return ffprobe_data

    monkeypatch.setattr(main, "run_ffprobe_job", fake_run_ffprobe_job)
    response = client.post(
        "/video/info",
        files={"video": ("big_buck_bunny.mov", b"big-buck-bunny-video", "video/quicktime")},
    )

    assert response.status_code == 200
    assert response.json() == {
        "video": {
            "codec": "h264",
            "profile": "Main",
            "level": 31,
            "bitrate_bps": 2899000,
            "fps": 24.0,
            "pixel_format": "yuv420p",
            "duration_seconds": 596.46,
            "width": 853,
            "height": 480,
        },
        "audio": [
            {
                "codec": "aac",
                "profile": "LC",
                "bitrate_bps": 437000,
                "sample_rate_hz": 48000,
                "channels": 6,
                "channel_layout": "5.1",
            }
        ],
        "container": {
            "format": "mov,mp4",
            "duration_seconds": 596.46,
            "size_bytes": 248881234,
            "bitrate_bps": 3342000,
        },
    }
    assert list(tmp_path.iterdir()) == []


def test_video_probe_rejects_upload_without_video_stream(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {"streams": [{"codec_type": "audio"}], "format": {}},
    )

    response = client.post(
        "/video/info",
        files={"video": ("audio-only.mp4", b"audio-file", "video/mp4")},
    )

    assert response.status_code == 422
    assert list(tmp_path.iterdir()) == []


def test_video_probe_rejects_empty_upload(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    response = client.post(
        "/video/info",
        files={"video": ("empty.mp4", b"", "video/mp4")},
    )

    assert response.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_video_tracks_returns_count_and_codec_for_every_track(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    ffprobe_data = {
        "streams": [
            {"index": 0, "codec_type": "video", "codec_name": "h264"},
            {"index": 1, "codec_type": "audio", "codec_name": "aac"},
            {"index": 2, "codec_type": "audio", "codec_name": "mp3"},
            {"index": 3, "codec_type": "audio", "codec_name": "ac3"},
            {
                "index": 4,
                "codec_type": "data",
                "codec_name": None,
                "codec_tag_string": "tmcd",
            },
        ],
        "format": {"format_name": "mov,mp4,m4a,3gp,3g2,mj2"},
    }

    def fake_run_ffprobe_job(input_path):
        assert input_path.read_bytes() == b"multitrack-video"
        assert input_path.suffix == ".mp4"
        return ffprobe_data

    monkeypatch.setattr(main, "run_ffprobe_job", fake_run_ffprobe_job)
    response = client.post(
        "/video/track-counter",
        files={"video": ("multitrack.mp4", b"multitrack-video", "video/mp4")},
    )

    assert response.status_code == 200
    assert response.json() == {
        "track_count": 5,
        "tracks": [
            {"index": 0, "type": "video", "codec": "h264"},
            {"index": 1, "type": "audio", "codec": "aac"},
            {"index": 2, "type": "audio", "codec": "mp3"},
            {"index": 3, "type": "audio", "codec": "ac3"},
            {"index": 4, "type": "data", "codec": "tmcd"},
        ],
        "container": "mov,mp4,m4a,3gp,3g2,mj2",
    }
    assert list(tmp_path.iterdir()) == []


def test_video_tracks_rejects_empty_upload(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    response = client.post(
        "/video/track-counter",
        files={"video": ("empty.mp4", b"", "video/mp4")},
    )

    assert response.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_codec_visualization_requires_real_motion_vectors(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    ffprobe_calls = []

    def fake_run_ffprobe_job(input_path, include_motion_vectors=False):
        ffprobe_calls.append(include_motion_vectors)
        if include_motion_vectors:
            return {
                "frames": [
                    {"side_data_list": [{"side_data_type": "Motion vectors"}]},
                ]
            }
        return {"streams": [{"codec_type": "video", "codec_name": "h264"}]}

    def fake_run_ffmpeg_job(
        input_path, output_path, args, input_args=None, endpoint="run"
    ):
        assert endpoint == "visualize"
        assert input_args is None
        assert args == []
        output_path.write_bytes(b"codec-visualization")

    monkeypatch.setattr(main, "run_ffprobe_job", fake_run_ffprobe_job)
    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)
    response = client.post(
        "/video/codec-visualization",
        files={"video": ("video.mp4", b"video-data", "video/mp4")},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    assert response.content == b"codec-visualization"
    assert ffprobe_calls == [False, True]
    assert list(tmp_path.iterdir()) == []


def test_codec_visualization_rejects_video_without_motion_vector_data(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path, include_motion_vectors=False: (
            {"frames": []}
            if include_motion_vectors
            else {"streams": [{"codec_type": "video", "codec_name": "rawvideo"}]}
        ),
    )

    response = client.post(
        "/video/codec-visualization",
        files={"video": ("intra-only.mp4", b"video-data", "video/mp4")},
    )

    assert response.status_code == 422
    assert "genuine motion-vector data" in response.json()["detail"]
    assert list(tmp_path.iterdir()) == []


def test_multitrack_endpoint_creates_and_validates_four_stream_output(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    probe_calls = []
    source_metadata = {
        "streams": [
            {"codec_type": "video", "duration": "30"},
            {"codec_type": "audio"},
        ],
        "format": {"duration": "30"},
    }
    output_metadata = {
        "streams": [
            {"codec_type": "video", "codec_name": "h264"},
            {"codec_type": "audio", "codec_name": "ac3"},
            {"codec_type": "audio", "codec_name": "mp3"},
            {"codec_type": "audio", "codec_name": "aac"},
        ]
    }

    def fake_run_ffprobe_job(input_path):
        probe_calls.append(input_path)
        if input_path.name == "input.mp4":
            assert input_path.read_bytes() == b"big-buck-bunny-video"
            return source_metadata
        assert input_path.name == "multitrack.mp4"
        return output_metadata

    def fake_run_ffmpeg_job(input_path, output_path, args):
        assert input_path.is_file()
        assert args == [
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
        ]
        output_path.write_bytes(b"multitrack-video")

    monkeypatch.setattr(main, "run_ffprobe_job", fake_run_ffprobe_job)
    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)
    response = client.post(
        "/video/multitrack",
        files={"video": ("big-buck-bunny.mp4", b"big-buck-bunny-video", "video/mp4")},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    assert response.content == b"multitrack-video"
    assert len(probe_calls) == 2
    assert list(tmp_path.iterdir()) == []


def test_multitrack_endpoint_rejects_output_with_extra_data_stream(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    probe_calls = iter(
        [
            {"streams": [{"codec_type": "video"}, {"codec_type": "audio"}], "format": {"duration": "30"}},
            {
                "streams": [
                    {"codec_type": "video", "codec_name": "h264"},
                    {"codec_type": "audio", "codec_name": "aac"},
                    {"codec_type": "audio", "codec_name": "mp3"},
                    {"codec_type": "audio", "codec_name": "ac3"},
                    {"codec_type": "data"},
                ]
            },
        ]
    )
    monkeypatch.setattr(main, "run_ffprobe_job", lambda input_path: next(probe_calls))
    monkeypatch.setattr(
        main,
        "run_ffmpeg_job",
        lambda input_path, output_path, args: output_path.write_bytes(b"incomplete-video"),
    )

    response = client.post(
        "/video/multitrack",
        files={"video": ("big-buck-bunny.mp4", b"big-buck-bunny-video", "video/mp4")},
    )

    assert response.status_code == 500
    assert '"type": "data"' in response.json()["detail"]
    assert list(tmp_path.iterdir()) == []


def test_jpeg_encode_endpoint(client):
    response = client.post(
        "/jpeg/encode?quality=50",
        files={"file": ("source.jpeg", jpeg_bytes(), "image/jpeg")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["encoded_size (RLE-symbols)"] > 0
    assert np.isfinite(payload["psnr"])


def test_jpeg_encode_rejects_quality_above_range(client):
    response = client.post(
        "/jpeg/encode?quality=101",
        files={"file": ("source.jpeg", jpeg_bytes(), "image/jpeg")},
    )

    assert response.status_code == 422


def test_battle_endpoint(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    sweep_results = {
        "mjpeg": {
            "within_target": True,
            "setting": "10",
            "size_bytes": 1000,
            "psnr": 30.0,
            "ssim": 0.9,
        },
        "jpeg2000": {
            "within_target": True,
            "setting": "20",
            "size_bytes": 900,
            "psnr": 31.0,
            "ssim": 0.91,
        },
    }

    def fake_sweep(input_path, original_img, codec, **kwargs):
        assert input_path.is_file()
        assert original_img.shape == (32, 32, 3)
        return sweep_results[codec]

    monkeypatch.setattr(main, "_evaluate_codec_sweep", fake_sweep)
    response = client.post(
        "/battle?target_size=5000",
        files={"file": ("source.jpeg", jpeg_bytes(), "image/jpeg")},
    )

    assert response.status_code == 200
    assert response.json() == {
        "target_size": 5000,
        "psnr_jpeg": 30.0,
        "psnr_jpeg2000": 31.0,
        "ssim_jpeg": 0.9,
        "ssim_jpeg2000": 0.91,
    }
    assert list(tmp_path.iterdir()) == []


def test_battle_rejects_target_size_below_minimum(client):
    response = client.post(
        "/battle?target_size=4999",
        files={"file": ("source.jpeg", jpeg_bytes(), "image/jpeg")},
    )

    assert response.status_code == 422
