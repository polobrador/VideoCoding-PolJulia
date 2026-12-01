import subprocess
from pathlib import Path

def chroma_subsample(image, output_dir, chroma_ratio):     #Changes applied in ex.10
    pixel_formats = {
        "4:4:4": "yuvj444p",
        "4:2:2": "yuvj422p",
        "4:2:0": "yuvj420p"
    }

    if chroma_ratio not in pixel_formats:
        raise ValueError("Invalid chroma ratio")

    pixel_format = pixel_formats[chroma_ratio] #select corresponding format

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / f"chroma_{chroma_ratio.replace(':', '_')}.jpeg"
    subprocess.run(["ffmpeg","-y", "-i", str(image), "-pix_fmt", pixel_format, str(output_path)], check=True)

    return output_path