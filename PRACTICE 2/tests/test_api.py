import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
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


def test_frontend_home_and_assets_are_served(client):
    home = client.get("/")
    script = client.get("/assets/app.js")
    styles = client.get("/assets/styles.css")

    assert home.status_code == 200
    assert "Codec Lab | Practice 2" in home.text
    assert script.status_code == 200
    assert "async function handleSubmit" in script.text
    assert styles.status_code == 200
    assert ".app-shell" in styles.text


def test_frontend_catalog_covers_practice2_api_workflows(client):
    script = client.get("/assets/app.js").text

    for endpoint in [
        "/color/rgb_to_yuv",
        "/image/resize",
        "/image/chroma",
        "/jpeg/encode",
        "/battle",
        "/video/resize",
        "/video/chroma",
        "/video/convert",
        "/video/ladder",
        "/video/ladder/hls",
        "/video/contact-sheet",
        "/video/yuv-histogram",
        "/video/GOP-explorer",
        "/video/info",
        "/video/track-counter",
        "/video/codec-visualization",
        "/video/multitrack",
    ]:
        assert endpoint in script
    assert "player_url" in script
    assert "delete_url" in script


def jpeg_bytes():
    image = np.random.default_rng(42).integers(0, 256, (32, 32, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    return encoded.tobytes()


def test_video_job_normalizes_unknown_suffix_and_cleans_up(tmp_path):
    upload = main.UploadFile(filename="source.bin", file=BytesIO(b"video-data"))

    with main.UploadedVideoJob(upload, tmp_path, "video-test-") as job:
        assert job.input_path.name == "input.mp4"
        assert job.input_path.read_bytes() == b"video-data"

    assert list(tmp_path.iterdir()) == []


def test_video_job_paths_require_an_active_context(tmp_path):
    upload = main.UploadFile(filename="source.mp4", file=BytesIO(b"video-data"))
    job = main.UploadedVideoJob(upload, tmp_path, "video-test-")

    with pytest.raises(RuntimeError, match="not been started"):
        _ = job.job_dir
    with pytest.raises(RuntimeError, match="not been started"):
        _ = job.input_path


def test_video_job_cleanup_preserves_nonempty_parent(tmp_path):
    job_root = tmp_path / "jobs"
    job_root.mkdir()
    sentinel = job_root / "keep.txt"
    sentinel.write_text("unrelated", encoding="utf-8")
    upload = main.UploadFile(filename="source.mp4", file=BytesIO(b"video-data"))

    with main.UploadedVideoJob(
        upload,
        job_root,
        "",
        job_dir=job_root / "job",
        remove_empty_parent=True,
    ):
        pass

    assert sentinel.read_text(encoding="utf-8") == "unrelated"
    assert list(job_root.iterdir()) == [sentinel]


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
    ("codec", "encoder", "encoder_args", "audio_encoder", "extension", "media_type"),
    [
        (
            "vp8",
            "libvpx",
            ["-deadline", "good", "-cpu-used", "4", "-crf", "30", "-b:v", "0"],
            "libopus",
            "webm",
            "video/webm",
        ),
        (
            "vp9",
            "libvpx-vp9",
            ["-deadline", "good", "-cpu-used", "4", "-crf", "30", "-b:v", "0"],
            "libopus",
            "webm",
            "video/webm",
        ),
        (
            "h265",
            "libx265",
            ["-preset", "medium", "-crf", "28"],
            "aac",
            "mp4",
            "video/mp4",
        ),
        (
            "av1",
            "libaom-av1",
            ["-cpu-used", "6", "-crf", "30", "-b:v", "0"],
            "aac",
            "mp4",
            "video/mp4",
        ),
    ],
)
def test_video_convert_endpoint_uses_selected_codec(
    client,
    monkeypatch,
    tmp_path,
    codec,
    encoder,
    encoder_args,
    audio_encoder,
    extension,
    media_type,
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)

    def fake_run_ffprobe_job(input_path):
        assert input_path.read_bytes() == b"source-video"
        assert input_path.suffix == ".mov"
        return {"streams": [{"codec_type": "video"}]}

    def fake_run_ffmpeg_job(input_path, output_path, args):
        assert input_path.is_file()
        assert output_path.name == f"converted.{extension}"
        expected_args = [
            "-map",
            "0:v:0",
            "-map",
            "0:a?",
            "-c:v",
            encoder,
            *encoder_args,
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            audio_encoder,
            "-b:a",
            "128k",
            "-map_metadata",
            "0",
        ]
        if extension == "mp4":
            expected_args.extend(["-movflags", "+faststart"])
        assert args == expected_args
        output_path.write_bytes(b"converted-video")

    monkeypatch.setattr(main, "run_ffprobe_job", fake_run_ffprobe_job)
    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)
    response = client.post(
        f"/video/convert?codec={codec}",
        files={"video": ("source.mov", b"source-video", "video/quicktime")},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == media_type
    assert response.headers["content-disposition"].endswith(
        f'filename="converted_{codec}.{extension}"'
    )
    assert response.content == b"converted-video"
    assert list(tmp_path.iterdir()) == []


def test_video_convert_rejects_unsupported_codec(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    response = client.post(
        "/video/convert?codec=h264",
        files={"video": ("source.mp4", b"source-video", "video/mp4")},
    )

    assert response.status_code == 422
    assert list(tmp_path.iterdir()) == []


def test_video_convert_rejects_empty_upload(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    response = client.post(
        "/video/convert?codec=vp8",
        files={"video": ("source.mp4", b"", "video/mp4")},
    )

    assert response.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_video_convert_rejects_upload_without_video_stream(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {"streams": [{"codec_type": "audio"}]},
    )

    response = client.post(
        "/video/convert?codec=av1",
        files={"video": ("audio-only.mp4", b"audio-file", "video/mp4")},
    )

    assert response.status_code == 422
    assert list(tmp_path.iterdir()) == []


def test_video_ladder_generates_all_profiles_and_returns_archive(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    encoded_profiles = []

    def fake_run_ffprobe_job(input_path):
        assert input_path.read_bytes() == b"source-video"
        return {"streams": [{"codec_type": "video"}]}

    def fake_run_ffmpeg_job(input_path, output_path, args):
        profile, bitrate = output_path.stem.split("_")
        settings = main.VIDEO_LADDER_PROFILES[profile]
        assert input_path.is_file()
        assert args == [
            "-map",
            "0:v:0",
            "-map",
            "0:a?",
            "-vf",
            (
                "scale=w='min(iw,1920)':h='min(ih,"
                f"{settings['height']})':force_original_aspect_ratio=decrease"
                ":force_divisible_by=2"
            ),
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-b:v",
            f"{settings['bitrate_kbps']}k",
            "-maxrate",
            f"{settings['bitrate_kbps']}k",
            "-bufsize",
            f"{settings['bitrate_kbps'] * 2}k",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-map_metadata",
            "0",
            "-movflags",
            "+faststart",
        ]
        assert bitrate == f"{settings['bitrate_kbps']}k"
        encoded_profiles.append(profile)
        output_path.write_bytes(f"encoded-{profile}".encode())

    monkeypatch.setattr(main, "run_ffprobe_job", fake_run_ffprobe_job)
    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)
    response = client.post(
        "/video/ladder",
        files={"video": ("source.mp4", b"source-video", "video/mp4")},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["content-disposition"].endswith(
        'filename="encoding-ladder.zip"'
    )
    with zipfile.ZipFile(BytesIO(response.content)) as archive:
        expected_files = {
            f"{profile}_{settings['bitrate_kbps']}k.mp4"
            for profile, settings in main.VIDEO_LADDER_PROFILES.items()
        }
        assert set(archive.namelist()) == expected_files | {"manifest.json"}
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["video_codec"] == "h264"
        assert manifest["audio_codec"] == "aac"
        assert {
            (profile["name"], profile["video_bitrate_kbps"])
            for profile in manifest["profiles"]
        } == {
            (profile, settings["bitrate_kbps"])
            for profile, settings in main.VIDEO_LADDER_PROFILES.items()
        }
        for profile in main.VIDEO_LADDER_PROFILES:
            assert archive.read(
                f"{profile}_{main.VIDEO_LADDER_PROFILES[profile]['bitrate_kbps']}k.mp4"
            ) == f"encoded-{profile}".encode()
    assert set(encoded_profiles) == set(main.VIDEO_LADDER_PROFILES)
    assert list(tmp_path.iterdir()) == []


def test_video_ladder_generates_only_selected_profiles(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    encoded_profiles = []
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {"streams": [{"codec_type": "video"}]},
    )

    def fake_run_ffmpeg_job(input_path, output_path, args):
        encoded_profiles.append(output_path.name)
        output_path.write_bytes(b"encoded")

    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)
    response = client.post(
        "/video/ladder?profiles=720p&profiles=360p",
        files={"video": ("source.mp4", b"video", "video/mp4")},
    )

    assert response.status_code == 200
    assert encoded_profiles == ["720p_2800k.mp4", "360p_800k.mp4"]
    with zipfile.ZipFile(BytesIO(response.content)) as archive:
        assert set(archive.namelist()) == {
            "720p_2800k.mp4",
            "360p_800k.mp4",
            "manifest.json",
        }
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "query",
    [
        "?profiles=2160p",
        "?profiles=720p&profiles=720p",
        "?profiles=1080p&profiles=720p&profiles=480p&profiles=360p&profiles=720p",
    ],
)
def test_video_ladder_rejects_invalid_profiles(client, tmp_path, query):
    response = client.post(
        f"/video/ladder{query}",
        files={"video": ("source.mp4", b"video", "video/mp4")},
    )

    assert response.status_code == 422
    assert list(tmp_path.iterdir()) == []


def test_video_ladder_rejects_empty_upload(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    response = client.post(
        "/video/ladder",
        files={"video": ("empty.mp4", b"", "video/mp4")},
    )

    assert response.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_video_ladder_rejects_upload_without_video_stream(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {"streams": [{"codec_type": "audio"}]},
    )
    response = client.post(
        "/video/ladder",
        files={"video": ("audio-only.mp4", b"audio-file", "video/mp4")},
    )

    assert response.status_code == 422
    assert list(tmp_path.iterdir()) == []


def test_video_ladder_cleans_up_after_worker_failure(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {"streams": [{"codec_type": "video"}]},
    )

    def fail_ffmpeg_job(input_path, output_path, args):
        raise main.HTTPException(status_code=502, detail="worker unavailable")

    monkeypatch.setattr(main, "run_ffmpeg_job", fail_ffmpeg_job)
    response = client.post(
        "/video/ladder?profiles=360p",
        files={"video": ("source.mp4", b"video", "video/mp4")},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == "worker unavailable"
    assert list(tmp_path.iterdir()) == []


def test_hls_ladder_packages_renditions_and_serves_player_assets(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    encoded_profiles = []
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {
            "streams": [
                {
                    "codec_type": "video",
                    "width": 1920,
                    "height": 1080,
                    "avg_frame_rate": "24/1",
                },
                {"codec_type": "audio"},
            ]
        },
    )

    def fake_run_ffmpeg_job(input_path, output_path, args):
        assert input_path.read_bytes() == b"hls-source"
        assert args[args.index("-g") + 1] == "96"
        assert args[args.index("-keyint_min") + 1] == "96"
        assert args[args.index("-sc_threshold") + 1] == "0"
        assert args[args.index("-force_key_frames") + 1] == "expr:gte(t,n_forced*4)"
        assert args[args.index("-hls_time") + 1] == "4"
        assert args[args.index("-hls_segment_filename") + 1] == str(
            output_path.parent / "segment_%03d.ts"
        )
        encoded_profiles.append(output_path.parent.name)
        output_path.write_text(
            "#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4.0,\nsegment_000.ts\n"
            "#EXT-X-ENDLIST\n"
        )
        (output_path.parent / "segment_000.ts").write_bytes(b"segment")

    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)
    response = client.post(
        "/video/ladder/hls",
        files={"video": ("source.mp4", b"hls-source", "video/mp4")},
    )

    assert response.status_code == 200
    data = response.json()
    job_id = data["job_id"]
    assert len(job_id) == 32
    assert data["player_url"] == f"/player/{job_id}"
    assert data["playlist_url"] == f"/hls/{job_id}/master.m3u8"
    assert data["manifest_url"] == f"/hls/{job_id}/manifest.json"
    assert data["delete_url"] == f"/video/ladder/hls/{job_id}"
    assert encoded_profiles == list(main.VIDEO_LADDER_PROFILES)
    assert data["manifest"]["format"] == "HLS"
    assert data["manifest"]["video_codec"] == "h264"
    assert data["manifest"]["audio_codec"] == "aac"
    assert [
        profile["video_bitrate_kbps"] for profile in data["manifest"]["profiles"]
    ] == [5000, 2800, 1400, 800]
    assert data["manifest"]["profiles"][0]["width"] == 1920
    assert data["manifest"]["profiles"][0]["height"] == 1080
    manifest_response = client.get(data["manifest_url"])
    assert manifest_response.status_code == 200
    assert manifest_response.json() == data["manifest"]

    master = client.get(data["playlist_url"])
    assert master.status_code == 200
    assert master.headers["content-type"].startswith("application/vnd.apple.mpegurl")
    assert "#EXT-X-INDEPENDENT-SEGMENTS" in master.text
    assert (
        'BANDWIDTH=5640800,AVERAGE-BANDWIDTH=5128000,NAME="1080p",'
        "RESOLUTION=1920x1080"
    ) in master.text
    assert "1080p/index.m3u8" in master.text
    assert client.get(f"/hls/{job_id}/720p/index.m3u8").status_code == 200
    segment = client.get(f"/hls/{job_id}/720p/segment_000.ts")
    assert segment.status_code == 200
    assert segment.content == b"segment"
    assert segment.headers["content-type"].startswith("video/mp2t")
    assert client.get(f"/hls/{job_id}/input.mp4").status_code == 404

    player = client.get(data["player_url"])
    assert player.status_code == 200
    assert "cdn.jsdelivr.net/npm/hls.js" in player.text
    assert "Adaptive quality selected." in player.text
    assert list((tmp_path / "hls" / job_id).glob("input.*")) == []

    deleted = client.delete(data["delete_url"])
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True, "job_id": job_id}
    assert client.get(data["playlist_url"]).status_code == 404
    assert not (tmp_path / "hls").exists()


def test_hls_ladder_generates_only_selected_profiles(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    encoded_profiles = []
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {"streams": [{"codec_type": "video"}]},
    )

    def fake_run_ffmpeg_job(input_path, output_path, args):
        encoded_profiles.append(output_path.parent.name)
        output_path.write_text(
            "#EXTM3U\n#EXTINF:4.0,\nsegment_000.ts\n#EXT-X-ENDLIST\n"
        )
        (output_path.parent / "segment_000.ts").write_bytes(b"segment")

    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)
    response = client.post(
        "/video/ladder/hls?profiles=720p&profiles=360p",
        files={"video": ("source.mp4", b"video", "video/mp4")},
    )

    assert response.status_code == 200
    assert encoded_profiles == ["720p", "360p"]
    assert [profile["name"] for profile in response.json()["manifest"]["profiles"]] == [
        "720p",
        "360p",
    ]
    master = client.get(response.json()["playlist_url"]).text
    assert "720p/index.m3u8" in master
    assert "360p/index.m3u8" in master
    assert "1080p/index.m3u8" not in master
    assert client.delete(response.json()["delete_url"]).status_code == 200
    assert not (tmp_path / "hls").exists()


@pytest.mark.parametrize(
    "query",
    [
        "?profiles=2160p",
        "?profiles=720p&profiles=720p",
        "?profiles=1080p&profiles=720p&profiles=480p&profiles=360p&profiles=720p",
    ],
)
def test_hls_ladder_rejects_invalid_profiles(client, tmp_path, query):
    response = client.post(
        f"/video/ladder/hls{query}",
        files={"video": ("source.mp4", b"video", "video/mp4")},
    )

    assert response.status_code == 422
    assert list(tmp_path.iterdir()) == []


def test_hls_ladder_rejects_empty_or_non_video_upload(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    empty_response = client.post(
        "/video/ladder/hls",
        files={"video": ("empty.mp4", b"", "video/mp4")},
    )
    assert empty_response.status_code == 400
    assert list(tmp_path.iterdir()) == []

    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {"streams": [{"codec_type": "audio"}]},
    )
    audio_response = client.post(
        "/video/ladder/hls",
        files={"video": ("audio.mp4", b"audio", "video/mp4")},
    )
    assert audio_response.status_code == 422
    assert list(tmp_path.iterdir()) == []


def test_hls_ladder_cleans_up_after_worker_failure(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {"streams": [{"codec_type": "video"}]},
    )
    monkeypatch.setattr(
        main,
        "run_ffmpeg_job",
        lambda input_path, output_path, args: (_ for _ in ()).throw(
            main.HTTPException(status_code=502, detail="worker unavailable")
        ),
    )

    response = client.post(
        "/video/ladder/hls?profiles=360p",
        files={"video": ("source.mp4", b"video", "video/mp4")},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == "worker unavailable"
    assert list(tmp_path.iterdir()) == []


def test_hls_ladder_rejects_missing_segments_and_cleans_up(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {"streams": [{"codec_type": "video"}]},
    )
    monkeypatch.setattr(
        main,
        "run_ffmpeg_job",
        lambda input_path, output_path, args: output_path.write_text(
            "#EXTM3U\n#EXTINF:4.0,\nsegment_000.ts\n#EXT-X-ENDLIST\n"
        ),
    )

    response = client.post(
        "/video/ladder/hls?profiles=360p",
        files={"video": ("source.mp4", b"video", "video/mp4")},
    )

    assert response.status_code == 500
    assert "segments for 360p are incomplete" in response.json()["detail"]
    assert list(tmp_path.iterdir()) == []


def test_hls_routes_reject_invalid_or_missing_package(client, tmp_path):
    assert client.get("/player/not-a-uuid").status_code == 404
    assert client.get("/hls/not-a-uuid/master.m3u8").status_code == 404
    assert client.get(f"/hls/{'a' * 32}/input.mp4").status_code == 404
    assert client.delete("/video/ladder/hls/not-a-uuid").status_code == 404
    assert client.delete(f"/video/ladder/hls/{'a' * 32}").status_code == 404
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


@pytest.mark.parametrize(
    ("query", "expected_count", "expected_tile"),
    [
        ("", 6, "tile=3x2:nb_frames=6"),
        ("?count=9", 9, "tile=3x3:nb_frames=9"),
    ],
)
def test_video_contact_sheet_generates_requested_thumbnail_count(
    client, monkeypatch, tmp_path, query, expected_count, expected_tile
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {
            "streams": [
                {"codec_type": "video", "duration": "12.0"},
            ],
            "format": {"duration": "12.0"},
        },
    )
    args_seen = []

    def fake_run_ffmpeg_job(input_path, output_path, args):
        assert input_path.read_bytes() == b"contact-sheet-source"
        assert input_path.suffix == ".mov"
        assert args[:3] == ["-map", "0:v:0", "-an"]
        assert args[args.index("-frames:v") + 1] == "1"
        filter_graph = args[args.index("-vf") + 1]
        assert f"fps={expected_count / 12:g}" in filter_graph
        assert expected_tile in filter_graph
        assert "scale=320:180:force_original_aspect_ratio=decrease" in filter_graph
        args_seen.extend(args)
        output_path.write_bytes(jpeg_bytes())

    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)
    response = client.post(
        f"/video/contact-sheet{query}",
        files={
            "video": (
                "source.mov",
                b"contact-sheet-source",
                "video/quicktime",
            )
        },
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["content-disposition"].endswith(
        'filename="video_contact_sheet.jpg"'
    )
    assert response.content.startswith(b"\xff\xd8")
    assert args_seen
    assert list(tmp_path.iterdir()) == []


def test_video_contact_sheet_falls_back_to_format_duration(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {
            "streams": [{"codec_type": "video", "duration": "N/A"}],
            "format": {"duration": "8.0"},
        },
    )

    def fake_run_ffmpeg_job(input_path, output_path, args):
        filter_graph = args[args.index("-vf") + 1]
        assert "fps=0.75" in filter_graph
        output_path.write_bytes(jpeg_bytes())

    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)
    response = client.post(
        "/video/contact-sheet",
        files={"video": ("source.mp4", b"video-data", "video/mp4")},
    )

    assert response.status_code == 200
    assert response.content.startswith(b"\xff\xd8")
    assert list(tmp_path.iterdir()) == []


def test_video_contact_sheet_is_documented_in_openapi(client):
    schema = client.get("/openapi.json").json()
    operation = schema["paths"]["/video/contact-sheet"]["post"]
    count_parameter = next(
        parameter
        for parameter in operation["parameters"]
        if parameter["name"] == "count"
    )

    assert count_parameter["schema"]["default"] == 6
    assert count_parameter["schema"]["minimum"] == 2
    assert count_parameter["schema"]["maximum"] == 20


@pytest.mark.parametrize("count", [1, 21, 0, -1])
def test_video_contact_sheet_rejects_out_of_range_count(client, tmp_path, count):
    response = client.post(
        f"/video/contact-sheet?count={count}",
        files={"video": ("source.mp4", b"video-data", "video/mp4")},
    )

    assert response.status_code == 422
    assert list(tmp_path.iterdir()) == []


def test_video_contact_sheet_rejects_empty_upload(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)

    response = client.post(
        "/video/contact-sheet",
        files={"video": ("empty.mp4", b"", "video/mp4")},
    )

    assert response.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_video_contact_sheet_rejects_audio_only_input(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {"streams": [{"codec_type": "audio"}]},
    )

    response = client.post(
        "/video/contact-sheet",
        files={"video": ("audio.mp4", b"audio-data", "video/mp4")},
    )

    assert response.status_code == 422
    assert list(tmp_path.iterdir()) == []


def test_video_contact_sheet_reports_missing_duration(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {"streams": [{"codec_type": "video"}], "format": {}},
    )

    response = client.post(
        "/video/contact-sheet",
        files={"video": ("source.mp4", b"video-data", "video/mp4")},
    )

    assert response.status_code == 422
    assert "positive video duration" in response.json()["detail"]
    assert list(tmp_path.iterdir()) == []


def test_video_contact_sheet_reports_extraction_failure_and_cleans_up(
    client, monkeypatch, tmp_path
):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {
            "streams": [{"codec_type": "video", "duration": "3.5"}],
            "format": {},
        },
    )

    def fake_run_ffmpeg_job(input_path, output_path, args):
        return None

    monkeypatch.setattr(main, "run_ffmpeg_job", fake_run_ffmpeg_job)
    response = client.post(
        "/video/contact-sheet?count=2",
        files={"video": ("no-frames.mp4", b"unreadable-video", "video/mp4")},
    )

    assert response.status_code == 422
    assert "could not extract decodable frames" in response.json()["detail"]
    assert list(tmp_path.iterdir()) == []


def test_video_contact_sheet_cleans_up_after_worker_error(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SHARED_DATA_DIR", tmp_path)
    monkeypatch.setattr(
        main,
        "run_ffprobe_job",
        lambda input_path: {
            "streams": [{"codec_type": "video", "duration": "3.5"}],
            "format": {},
        },
    )
    monkeypatch.setattr(
        main,
        "run_ffmpeg_job",
        lambda input_path, output_path, args: (_ for _ in ()).throw(
            main.HTTPException(status_code=500, detail="FFmpeg extraction failed")
        ),
    )

    response = client.post(
        "/video/contact-sheet",
        files={"video": ("broken.mp4", b"bad-video", "video/mp4")},
    )

    assert response.status_code == 500
    assert response.json()["detail"] == "FFmpeg extraction failed"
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
