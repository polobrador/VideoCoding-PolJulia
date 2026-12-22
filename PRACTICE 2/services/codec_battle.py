from pathlib import Path
from typing import Callable

import cv2
import numpy as np


def decode_encoded_image(
    encoded_path: Path,
    original_img: np.ndarray,
    run_ffmpeg_job: Callable[..., dict],
) -> np.ndarray | None:
    decoded = cv2.imread(str(encoded_path), cv2.IMREAD_COLOR)
    if decoded is not None:
        return decoded

    raw_path = encoded_path.with_suffix(".bgr")
    height, width, channels = original_img.shape
    try:
        run_ffmpeg_job(
            encoded_path,
            raw_path,
            ["-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "bgr24"],
        )
        if not raw_path.exists():
            return None
        raw_bytes = raw_path.read_bytes()
        expected_bytes = height * width * channels
        if len(raw_bytes) != expected_bytes:
            print(
                f"[battle] raw decode size mismatch: got {len(raw_bytes)}, "
                f"expected {expected_bytes}"
            )
            return None
        return np.frombuffer(raw_bytes, dtype=np.uint8).reshape(
            (height, width, channels)
        )
    except Exception as exc:
        print(
            f"[battle] ffmpeg fallback decode failed for {encoded_path.name}: {exc}"
        )
        return None
    finally:
        if raw_path.exists():
            raw_path.unlink(missing_ok=True)


def evaluate_codec_sweep(
    input_path: Path,
    original_img: np.ndarray,
    codec: str,
    ext: str,
    option_flag: str,
    candidates: list[str],
    target_size: int,
    job_id: str,
    shared_data_dir: Path,
    run_ffmpeg_job: Callable[..., dict],
    calculate_psnr: Callable[[np.ndarray, np.ndarray], float],
    calculate_ssim: Callable[[np.ndarray, np.ndarray], float],
) -> dict:
    best: dict | None = None
    observed_sizes: list[dict] = []

    for index, value in enumerate(candidates):
        candidate_path = shared_data_dir / f"{job_id}_{codec}_{index}{ext}"
        try:
            args = ["-frames:v", "1", "-c:v", codec, option_flag, value]
            run_ffmpeg_job(input_path, candidate_path, args)
            if not candidate_path.exists():
                print(f"[battle] {codec} {option_flag}={value}: output file missing")
                continue

            size_bytes = candidate_path.stat().st_size
            observed_sizes.append({"setting": value, "size_bytes": size_bytes})
            print(
                f"[battle] {codec} {option_flag}={value} -> {size_bytes} bytes "
                f"(target={target_size})"
            )
            if size_bytes > target_size:
                continue

            decoded = decode_encoded_image(
                candidate_path,
                original_img,
                run_ffmpeg_job,
            )
            if decoded is None:
                print(
                    f"[battle] {codec} {option_flag}={value}: failed to decode "
                    f"{candidate_path.name}"
                )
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
                    "setting": value,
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

    best["smallest_observed_bytes"] = min(
        (item["size_bytes"] for item in observed_sizes),
        default=None,
    )
    return best
