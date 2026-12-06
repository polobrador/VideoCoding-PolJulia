# Practice 1 Architecture

```mermaid
flowchart LR
    Client["Browser / API client"]

    subgraph compose["Docker Compose stack"]
        subgraph api_container["API container"]
            API["FastAPI app<br/>main.py"]
            Resize["/image/resize"]
            Chroma["/image/chroma"]
            RGB["/color/rgb_to_yuv"]
            JPEG["/jpeg/encode"]
            Battle["/battle"]
            LocalFFmpeg["Local ffmpeg subprocess"]
            OpenCV["OpenCV image decode"]
            Codec["JPEG codec<br/>services/jpeg/codec.py"]
            DCT["DCT / quantization"]
            RLE["Run-length encoding"]
            Metrics["PSNR / SSIM"]
            ColorService["ColorTranslator"]
            ResizeService["Image resize service"]
            ChromaService["Chroma subsampling service"]
        end

        subgraph worker_container["FFmpeg worker container"]
            Worker["HTTP worker<br/>ffmpeg.py"]
            Validate["Validate paths under /data"]
            Runner["FFmpeg subprocess"]
        end

        SharedData[("Named volume<br/>shared_data mounted at /data")]
    end

    Client -->|"HTTP port 8000"| API
    API --> RGB --> ColorService
    API --> Resize --> ResizeService
    API --> Chroma --> ChromaService
    ResizeService -->|"subprocess.run"| LocalFFmpeg
    ChromaService -->|"subprocess.run"| LocalFFmpeg
    API --> JPEG
    JPEG --> OpenCV
    JPEG --> Codec
    Codec --> DCT
    Codec --> RLE
    JPEG --> Metrics
    API --> Battle
    Battle --> OpenCV
    Battle -->|"PSNR / SSIM"| Metrics
    Battle -->|"JSON POST /run<br/>FFMPEG_SERVICE_URL"| Worker
    Worker --> Validate --> Runner
    Battle <--> SharedData
    Runner <--> SharedData
    Worker -->|"JSON result"| Battle
```

## Runtime notes

- The API is published on host port `8000`; the FFmpeg worker listens on port `9000` inside the Compose network.
- `/battle` writes its input and candidate files to `/data`, asks the worker to run FFmpeg over HTTP, then evaluates the generated files.
- The resize and chroma services call a local `ffmpeg` executable with `subprocess.run`; the API image installs FFmpeg for these routes. The separate worker also has FFmpeg installed and is called by `/battle`.
- `services/dwt.py` is not shown because the current FastAPI routes in `main.py` do not call it.
