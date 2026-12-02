import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from pathlib import Path

from services.color import ColorTranslator
from services.image.resize import resize
from services.image.subsample import chroma_subsample
from services.jpeg.codec import jpeg_decode, jpeg_encode
from services.metrics import calculate_psnr


app = FastAPI()

class RGB(BaseModel):
    r: int = Field(ge=0, le=255)
    g: int = Field(ge=0, le=255)
    b: int = Field(ge=0, le=255)

@app.post("/color/rgb_to_yuv")
def rgb_to_yuv(color: RGB):
    yuv = ColorTranslator.rgb_to_yuv((color.r, color.g, color.b))
    return {"y": yuv[0], "u": yuv[1], "v": yuv[2]}


@app.post("/image/resize")
def resize_image(image: UploadFile = File(...), ratio: float = Query(default=1.0, gt=0)):
    output_dir = Path("output")
    output_dir.mkdir(parents=True, exist_ok=True)

    input_path = output_dir / image.filename     # Creates the full path where the uploaded image will be saved
    
    with open(input_path, "wb") as f:     # Opens the destination file in binary write mode ("wb")
        f.write(image.file.read())      # Reads the uploaded image's binary content
                                        # and writes it to the destination file.

    resize(input_path, output_dir, ratio)   

    resized_image_path = output_dir / f"resized_{ratio}.jpeg"       # Builds the expected path of the resized image.
    
    if not resized_image_path.exists():
        raise HTTPException(status_code=500, detail="Resized image not found")

    return StreamingResponse(
        open(resized_image_path, "rb"),
        media_type="image/jpeg",
    )

@app.post("/image/chroma")
def chroma_subsampling(image: UploadFile = File(...), ratio: str = Query(default="4:4:4")):
    output_dir = Path("output")
    output_dir.mkdir(parents=True, exist_ok=True)

    input_path = output_dir / image.filename
    
    with open(input_path, "wb") as f:
        f.write(image.file.read())


    resized_image_path = chroma_subsample(input_path, output_dir, ratio)
    
    if not resized_image_path.exists():
        raise HTTPException(status_code=500, detail="Resized image not found")

    return StreamingResponse(
        open(resized_image_path, "rb"),
        media_type="image/jpeg",
    )


@app.post("/jpeg/encode")
def encode_image(file: UploadFile = File(...), quality: int = Query(default=50, ge=1, le=100)):
    image = cv2.imdecode(np.frombuffer(file.file.read(), np.uint8), cv2.IMREAD_COLOR)
    jpeg_encoded, u, v = jpeg_encode(image, quality)
    symbol_count = sum(len(block) for block in jpeg_encoded)     #Changed in ex.10
    decoded = jpeg_decode(jpeg_encoded, u, v, quality , image.shape)

    psnr = calculate_psnr(image, decoded)

    return {"encoded_size (RLE-symbols)": symbol_count, "psnr": psnr}

@app.post("/battle")
def battle(file: UploadFile = File(...), target_size_symbols: int = Query(default=10000, ge=1)):

    
    psnr_jpeg = 0
    psnr_jpeg2000 = 0
    ssim_jpeg = 0
    ssim_jpeg2000 = 0

    return {"psnr": psnr_jpeg, "psnr_jpeg2000": psnr_jpeg2000, "ssim_jpeg": ssim_jpeg, "ssim_jpeg2000": ssim_jpeg2000}
