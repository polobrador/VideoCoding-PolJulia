import json
import os
import shutil
import tempfile
import uuid
import urllib.request
import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from pathlib import Path
from starlette.background import BackgroundTask

from services.color import ColorTranslator
from services.jpeg.codec import jpeg_decode, jpeg_encode
from services.metrics import calculate_psnr, calculate_ssim


app = FastAPI()
FFMPEG_SERVICE_URL = os.environ.get("FFMPEG_SERVICE_URL", "http://ffmpeg:9000")
SHARED_DATA_DIR = Path(os.environ.get("SHARED_DATA_DIR", "/data"))
CHROMA_PIXEL_FORMATS = {
    "4:4:4": "yuvj444p",
    "4:2:2": "yuvj422p",
    "4:2:0": "yuvj420p",
}
VIDEO_CHROMA_PIXEL_FORMATS = {
    "4:4:4": "yuv444p",
    "4:2:2": "yuv422p",
    "4:2:0": "yuv420p",
}

def run_ffmpeg_job(input_path: Path, output_path: Path, args: list[str]) -> dict:
    """Ask the FFmpeg container to run ffmpeg on files inside SHARED_DATA_DIR."""
    SHARED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "input_path": str(input_path),
        "output_path": str(output_path),
        "args": args,
    }
    req = urllib.request.Request(
        f"{FFMPEG_SERVICE_URL}/run",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=65) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise HTTPException(status_code=502, detail=f"FFmpeg worker error: {detail}")
    except urllib.error.URLError as exc:
        raise HTTPException(status_code=503, detail=f"Cannot reach FFmpeg container: {exc.reason}")

    if result.get("returncode") != 0:
        raise HTTPException(
            status_code=500,
            detail=f"FFmpeg failed: {result.get('stderr', 'unknown error')}",
        )
    return result

class RGB(BaseModel):
    r: int = Field(ge=0, le=255)
    g: int = Field(ge=0, le=255)
    b: int = Field(ge=0, le=255)

@app.post("/color/rgb_to_yuv")
def rgb_to_yuv(color: RGB):
    yuv = ColorTranslator.rgb_to_yuv((color.r, color.g, color.b))
    return {"y": yuv[0], "u": yuv[1], "v": yuv[2]}


def _save_uploaded_image(image: UploadFile, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    output_root = output_dir.resolve()

    suffix = Path(image.filename or "").suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
        suffix = ".img"

    input_path = (output_root / f"{uuid.uuid4().hex}{suffix}").resolve()
    if not input_path.is_relative_to(output_root):
        raise HTTPException(status_code=500, detail="Upload path escaped output directory")

    with input_path.open("xb") as f:
        f.write(image.file.read())

    return input_path


def _create_request_output_dir(output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="request-", dir=output_dir))


@app.post("/image/resize")
def resize_image(image: UploadFile = File(...), ratio: float = Query(default=1.0, gt=0)):
    output_dir = _create_request_output_dir(SHARED_DATA_DIR)
    response_ready = False
    try:
        input_path = _save_uploaded_image(image, output_dir)
        resized_image_path = output_dir / f"resized_{ratio}.jpeg"
        run_ffmpeg_job(
            input_path,
            resized_image_path,
            ["-vf", f"scale=iw*{ratio}:ih*{ratio}"],
        )
        if not resized_image_path.exists():
            raise HTTPException(status_code=500, detail="Resized image not found")

        response = FileResponse(
            resized_image_path,
            media_type="image/jpeg",
            background=BackgroundTask(shutil.rmtree, output_dir),
        )
        response_ready = True
        return response
    finally:
        if not response_ready:
            shutil.rmtree(output_dir)

@app.post("/image/chroma")
def chroma_subsampling(image: UploadFile = File(...), ratio: str = Query(default="4:4:4")):
    if ratio not in CHROMA_PIXEL_FORMATS:
        raise HTTPException(status_code=422, detail="Invalid chroma ratio")

    output_dir = _create_request_output_dir(SHARED_DATA_DIR)
    response_ready = False
    try:
        input_path = _save_uploaded_image(image, output_dir)
        output_path = output_dir / f"chroma_{ratio.replace(':', '_')}.jpeg"
        run_ffmpeg_job(
            input_path,
            output_path,
            ["-pix_fmt", CHROMA_PIXEL_FORMATS[ratio]],
        )
        if not output_path.exists():
            raise HTTPException(status_code=500, detail="Chroma-subsampled image not found")

        response = FileResponse(
            output_path,
            media_type="image/jpeg",
            background=BackgroundTask(shutil.rmtree, output_dir),
        )
        response_ready = True
        return response
    finally:
        if not response_ready:
            shutil.rmtree(output_dir)


@app.post("/video/resize")
def resize_video(
    video: UploadFile = File(...),
    width: int = Query(..., ge=2),
    height: int = Query(..., ge=2),
):
    if width % 2 or height % 2:
        raise HTTPException(status_code=422, detail="Width and height must be even numbers")

    video_bytes = video.file.read()
    if not video_bytes:
        raise HTTPException(status_code=400, detail="Uploaded video is empty")

    SHARED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(prefix="video-resize-", dir=SHARED_DATA_DIR))
    suffix = Path(video.filename or "").suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}:
        suffix = ".mp4"

    input_path = job_dir / f"input{suffix}"
    output_path = job_dir / "resized.mp4"
    response_ready = False
    try:
        input_path.write_bytes(video_bytes)
        run_ffmpeg_job(
            input_path,
            output_path,
            [
                "-vf",
                f"scale={width}:{height}:flags=lanczos",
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
            ],
        )
        if not output_path.is_file():
            raise HTTPException(status_code=500, detail="FFmpeg output video not found")

        response = FileResponse(
            output_path,
            media_type="video/mp4",
            filename="big_buck_bunny_resized.mp4",
            background=BackgroundTask(shutil.rmtree, job_dir),
        )
        response_ready = True
        return response
    finally:
        if not response_ready:
            shutil.rmtree(job_dir)


@app.post("/video/chroma")
def video_chroma_subsampling(
    video: UploadFile = File(...),
    ratio: str = Query(default="4:2:0"),
):
    if ratio not in VIDEO_CHROMA_PIXEL_FORMATS:
        raise HTTPException(
            status_code=422,
            detail="Invalid chroma ratio. Choose 4:4:4, 4:2:2, or 4:2:0",
        )

    video_bytes = video.file.read()
    if not video_bytes:
        raise HTTPException(status_code=400, detail="Uploaded video is empty")

    SHARED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(prefix="video-chroma-", dir=SHARED_DATA_DIR))
    suffix = Path(video.filename or "").suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}:
        suffix = ".mp4"

    input_path = job_dir / f"input{suffix}"
    output_path = job_dir / "chroma_subsampled.mp4"
    response_ready = False
    try:
        input_path.write_bytes(video_bytes)
        run_ffmpeg_job(
            input_path,
            output_path,
            [
                "-c:v",
                "libx264",
                "-pix_fmt",
                VIDEO_CHROMA_PIXEL_FORMATS[ratio],
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
            ],
        )
        if not output_path.is_file():
            raise HTTPException(status_code=500, detail="FFmpeg output video not found")

        response = FileResponse(
            output_path,
            media_type="video/mp4",
            filename=f"big_buck_bunny_chroma_{ratio.replace(':', '_')}.mp4",
            background=BackgroundTask(shutil.rmtree, job_dir),
        )
        response_ready = True
        return response
    finally:
        if not response_ready:
            shutil.rmtree(job_dir)


@app.post("/jpeg/encode")
def encode_image(file: UploadFile = File(...), quality: int = Query(default=50, ge=1, le=100)):
    image = cv2.imdecode(np.frombuffer(file.file.read(), np.uint8), cv2.IMREAD_COLOR)
    jpeg_encoded, u, v = jpeg_encode(image, quality)
    symbol_count = sum(len(block) for block in jpeg_encoded)     #Changed in ex.10
    decoded = jpeg_decode(jpeg_encoded, u, v, quality , image.shape)

    psnr = calculate_psnr(image, decoded)

    return {"encoded_size (RLE-symbols)": symbol_count, "psnr": psnr}

def _decode_encoded_image(encoded_path: Path, original_img: np.ndarray) -> np.ndarray | None:
    """Decode encoded image via OpenCV first, falling back to FFmpeg raw BGR if needed."""
    decoded = cv2.imread(str(encoded_path), cv2.IMREAD_COLOR)
    if decoded is not None:
        return decoded

    # Fallback: decode via FFmpeg container into raw bgr24 bytes
    raw_path = encoded_path.with_suffix(".bgr")
    h, w, c = original_img.shape
    try:
        run_ffmpeg_job(
            encoded_path,
            raw_path,
            ["-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "bgr24"],
        )
        if not raw_path.exists():
            return None
        raw_bytes = raw_path.read_bytes()
        expected_bytes = h * w * c
        if len(raw_bytes) != expected_bytes:
            print(f"[battle] raw decode size mismatch: got {len(raw_bytes)}, expected {expected_bytes}")
            return None
        return np.frombuffer(raw_bytes, dtype=np.uint8).reshape((h, w, c))
    except Exception as exc:
        print(f"[battle] ffmpeg fallback decode failed for {encoded_path.name}: {exc}")
        return None
    finally:
        if raw_path.exists():
            raw_path.unlink(missing_ok=True)

def _evaluate_codec_sweep(
    input_path: Path,
    original_img: np.ndarray,
    codec: str,
    ext: str,
    option_flag: str,
    candidates: list[str],
    target_size: int,
    job_id: str,
) -> dict:
    best: dict | None = None
    observed_sizes: list[dict] = []

    for idx, val in enumerate(candidates):
        candidate_path = SHARED_DATA_DIR / f"{job_id}_{codec}_{idx}{ext}"
        try:
            args = ["-frames:v", "1", "-c:v", codec, option_flag, val]
            run_ffmpeg_job(input_path, candidate_path, args)

            if not candidate_path.exists():
                print(f"[battle] {codec} {option_flag}={val}: output file missing")
                continue

            size_bytes = candidate_path.stat().st_size
            observed_sizes.append({"setting": val, "size_bytes": size_bytes})
            print(f"[battle] {codec} {option_flag}={val} -> {size_bytes} bytes (target={target_size})")

            if size_bytes > target_size:
                continue

            decoded = _decode_encoded_image(candidate_path, original_img)
            if decoded is None:
                print(f"[battle] {codec} {option_flag}={val}: failed to decode {candidate_path.name}")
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
                    "setting": val,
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

    best["smallest_observed_bytes"] = min((item["size_bytes"] for item in observed_sizes), default=None)
    return best


@app.post("/battle")
def battle(file: UploadFile = File(...), target_size: int = Query(default=10000, ge=5000)):
    upload_bytes = file.file.read()
    original_img = cv2.imdecode(np.frombuffer(upload_bytes, np.uint8), cv2.IMREAD_COLOR)
    
    job_id = uuid.uuid4().hex
    suffix = Path(file.filename or "upload").suffix or ".img"
    input_path = SHARED_DATA_DIR / f"{job_id}{suffix}"

    # Sweep from higher quality (lower q) to lower quality (higher q)
    mjpeg_candidates = [str(q) for q in range(2, 32, 2)]

    # Verify `ffmpeg -h encoder=jpeg2000` in your container; adjust flag/range if needed
    jp2_candidates = [str(q) for q in range(10, 50, 5)]

    try:
        input_path.write_bytes(upload_bytes)

        mjpeg_result = _evaluate_codec_sweep(input_path=input_path, original_img=original_img, codec="mjpeg", ext=".jpeg", option_flag="-q:v", candidates=mjpeg_candidates, target_size=target_size, job_id=job_id)

        jp2_result = _evaluate_codec_sweep(input_path=input_path, original_img=original_img, codec="jpeg2000", ext=".jp2", option_flag="-q:v", candidates=jp2_candidates, target_size=target_size, job_id=job_id)
    
    finally:
        if input_path.exists():
            input_path.unlink(missing_ok=True)

    return {
        "target_size": target_size,
        "psnr_jpeg": mjpeg_result["psnr"] if mjpeg_result["psnr"] is not None else 0,
        "psnr_jpeg2000": jp2_result["psnr"] if jp2_result["psnr"] is not None else 0,
        "ssim_jpeg": mjpeg_result["ssim"] if mjpeg_result["ssim"] is not None else 0,
        "ssim_jpeg2000": jp2_result["ssim"] if jp2_result["ssim"] is not None else 0,
    }
