import cv2
import numpy as np

from services.codec_battle import decode_encoded_image, evaluate_codec_sweep


def jpeg_bytes(image: np.ndarray) -> bytes:
    success, encoded = cv2.imencode(".jpg", image)
    assert success
    return encoded.tobytes()


def test_evaluate_codec_sweep_selects_best_candidate_and_cleans_up(tmp_path):
    original = np.zeros((8, 8, 3), dtype=np.uint8)
    encoded = jpeg_bytes(original)
    scores = iter((20.0, 30.0))

    def fake_run_ffmpeg_job(input_path, output_path, args):
        output_path.write_bytes(encoded)

    result = evaluate_codec_sweep(
        input_path=tmp_path / "input.png",
        original_img=original,
        codec="mjpeg",
        ext=".jpeg",
        option_flag="-q:v",
        candidates=["2", "4"],
        target_size=1000,
        job_id="test",
        shared_data_dir=tmp_path,
        run_ffmpeg_job=fake_run_ffmpeg_job,
        calculate_psnr=lambda *_: next(scores),
        calculate_ssim=lambda *_: 0.9,
    )

    assert result["setting"] == "4"
    assert result["psnr"] == 30.0
    assert result["ssim"] == 0.9
    assert result["smallest_observed_bytes"] == len(encoded)
    assert list(tmp_path.iterdir()) == []


def test_decode_encoded_image_uses_raw_ffmpeg_fallback(tmp_path):
    original = np.zeros((2, 2, 3), dtype=np.uint8)
    encoded_path = tmp_path / "encoded.jpeg"
    encoded_path.write_bytes(b"not-a-jpeg")
    raw_bytes = bytes(range(12))

    def fake_run_ffmpeg_job(input_path, output_path, args):
        output_path.write_bytes(raw_bytes)

    decoded = decode_encoded_image(encoded_path, original, fake_run_ffmpeg_job)

    assert decoded is not None
    assert decoded.shape == original.shape
    assert decoded.tobytes() == raw_bytes
    assert not encoded_path.with_suffix(".bgr").exists()


def test_evaluate_codec_sweep_reports_missing_candidates(tmp_path):
    result = evaluate_codec_sweep(
        input_path=tmp_path / "input.png",
        original_img=np.zeros((2, 2, 3), dtype=np.uint8),
        codec="jpeg2000",
        ext=".jp2",
        option_flag="-q:v",
        candidates=["10"],
        target_size=1000,
        job_id="missing",
        shared_data_dir=tmp_path,
        run_ffmpeg_job=lambda *_: None,
        calculate_psnr=lambda *_: 0.0,
        calculate_ssim=lambda *_: 0.0,
    )

    assert result["within_target"] is False
    assert result["observed"] == []
    assert result["smallest_observed_bytes"] is None
