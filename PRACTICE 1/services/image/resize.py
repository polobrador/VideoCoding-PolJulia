import subprocess
from pathlib import Path

def resize(image, output_dir, ratio):     #Changes applied in ex.10
  if ratio <= 0:
    raise ValueError("Ratio must be positive")
  
  output_dir = Path(output_dir)
  output_dir.mkdir(parents=True, exist_ok=True)

  subprocess.run(["ffmpeg", "-y", "-i", image, "-vf", f"scale=iw*{ratio}:ih*{ratio}", str(output_dir / f"resized_{ratio}.jpeg")], check=True)


def resize_sws(image, output_dir, ratio): #Changes applied in ex.10
    if ratio <= 0:
        raise ValueError("Ratio must be positive")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    subprocess.run(["ffmpeg", "-y", "-i", str(image), "-vf", f"scale=iw*{ratio}:ih*{ratio}:flags=lanczos", str(output_dir / f"resized_{ratio}_sws.jpeg")], check=True)
