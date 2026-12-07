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
    monkeypatch.chdir(tmp_path)
    sentinel = tmp_path / "sentinel.jpeg"
    sentinel.write_bytes(b"keep this file unchanged")

    def fake_resize(input_path, output_dir, ratio):
        assert Path(input_path).read_bytes() == b"source-image"
        assert Path(input_path).parent == Path(output_dir).resolve()
        assert ratio == 0.5
        (Path(output_dir) / f"resized_{ratio}.jpeg").write_bytes(b"resized-image")

    monkeypatch.setattr(main, "resize", fake_resize)
    response = client.post(
        "/image/resize?ratio=0.5",
        files={"image": (str(sentinel), b"source-image", "image/jpeg")},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content == b"resized-image"
    assert sentinel.read_bytes() == b"keep this file unchanged"


def test_concurrent_resize_requests_use_isolated_output_dirs(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    writes_complete = Barrier(2)

    def fake_resize(input_path, output_dir, ratio):
        image_bytes = Path(input_path).read_bytes()
        output_path = Path(output_dir) / f"resized_{ratio}.jpeg"
        output_path.write_bytes(image_bytes)
        writes_complete.wait(timeout=5)

    monkeypatch.setattr(main, "resize", fake_resize)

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
    assert list((tmp_path / "output").iterdir()) == []


def test_resize_rejects_nonpositive_ratio(client):
    response = client.post(
        "/image/resize?ratio=0",
        files={"image": ("source.jpeg", b"source-image", "image/jpeg")},
    )

    assert response.status_code == 422


def test_chroma_endpoint(client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    sentinel = tmp_path / "sentinel.jpeg"
    sentinel.write_bytes(b"keep this file unchanged")
    output_path = tmp_path / "output" / "chroma_4_2_0.jpeg"

    def fake_chroma_subsample(input_path, output_dir, ratio):
        assert Path(input_path).read_bytes() == b"source-image"
        assert Path(input_path).parent == Path(output_dir).resolve()
        assert ratio == "4:2:0"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"chroma-image")
        return output_path

    monkeypatch.setattr(main, "chroma_subsample", fake_chroma_subsample)
    response = client.post(
        "/image/chroma?ratio=4:2:0",
        files={"image": (str(sentinel), b"source-image", "image/jpeg")},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content == b"chroma-image"
    assert sentinel.read_bytes() == b"keep this file unchanged"


def test_concurrent_chroma_requests_use_isolated_output_dirs(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    writes_complete = Barrier(2)

    def fake_chroma_subsample(input_path, output_dir, ratio):
        image_bytes = Path(input_path).read_bytes()
        output_path = Path(output_dir) / f"chroma_{ratio.replace(':', '_')}.jpeg"
        output_path.write_bytes(image_bytes)
        writes_complete.wait(timeout=5)
        return output_path

    monkeypatch.setattr(main, "chroma_subsample", fake_chroma_subsample)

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
    assert list((tmp_path / "output").iterdir()) == []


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
