# VideoCoding-PolJulia

## Practice 1: Image and video coding API

Practice 1 is a FastAPI application for experimenting with image color conversion, resizing, chroma subsampling, a custom JPEG encoder, and JPEG/JPEG 2000 compression comparisons. The API uses a separate FFmpeg worker for the `/battle` endpoint.

### Run the application

Requirements: Docker Desktop running.

From the repository root, build and start both containers:

```powershell
cd "PRACTICE 1"
docker compose up --build
```

Leave that terminal running. Open a second PowerShell terminal in the same `PRACTICE 1` folder to use the API. Interactive API documentation is available at [http://localhost:8000/docs](http://localhost:8000/docs).

The examples below use `curl.exe` and the sample image at `..\images\input.jpeg`. Run them from the `PRACTICE 1` folder.

### API endpoints

#### Convert RGB to YUV

`POST /color/rgb_to_yuv` accepts red, green, and blue integer values from 0 to 255.

```powershell
curl.exe --% -X POST "http://localhost:8000/color/rgb_to_yuv" -H "Content-Type: application/json" -d "{\"r\":255,\"g\":0,\"b\":0}"
```

Returns the converted `y`, `u`, and `v` values as JSON.

#### Resize an image

`POST /image/resize` accepts an image in the `image` form field. The `ratio` query parameter must be greater than zero.

```powershell
curl.exe -X POST "http://localhost:8000/image/resize?ratio=0.5" -F "image=@..\images\input.jpeg" --output resized.jpeg
```

The result is saved as `resized.jpeg`.

#### Chroma subsampling

`POST /image/chroma` accepts an image in the `image` form field. Supported `ratio` values are `4:4:4`, `4:2:2`, and `4:2:0`.

```powershell
curl.exe -X POST "http://localhost:8000/image/chroma?ratio=4:2:0" -F "image=@..\images\input.jpeg" --output chroma.jpeg
```

The result is saved as `chroma.jpeg`.

#### Encode with the custom JPEG codec

`POST /jpeg/encode` accepts an image in the `file` form field. `quality` is an integer from 1 to 100 and defaults to 50.

```powershell
curl.exe -X POST "http://localhost:8000/jpeg/encode?quality=50" -F "file=@..\images\input.jpeg"
```

Returns the encoded RLE-symbol count and PSNR as JSON.

#### Compare JPEG and JPEG 2000

`POST /battle` accepts an image in the `file` form field. `target_size` is measured in bytes and must be at least 5000; it defaults to 10000.

```powershell
curl.exe -X POST "http://localhost:8000/battle?target_size=10000" -F "file=@..\images\input.jpeg"
```

The API asks the FFmpeg worker to try codec settings, then returns PSNR and SSIM results for JPEG and JPEG 2000. If no setting meets the target size, that codec's metric values are returned as `0`.

### Run tests and coverage

From the `PRACTICE 1` folder:

```powershell
docker compose run --build --rm api pytest --cov=main --cov=services --cov-report=term-missing --cov-fail-under=70
```

### Stop the containers

Press `Ctrl+C` in the terminal running Compose, or run this from `PRACTICE 1`:

```powershell
docker compose down
```

## Practice 2: Codec Wars and the Monster API

Practice 2 is a standalone copy of the Seminar 2 FastAPI project, with its API, FFmpeg worker, Docker configuration, dependencies, tests, and seminar materials. It provides the starting point for the Practice 2 transcoding exercises; see the assignment PDF in `PRACTICE 2/`.

From the repository root, build and start both containers:

```bash
cd "PRACTICE 2"
docker compose up --build
```

Keep the terminal running and open [http://localhost:8000/docs](http://localhost:8000/docs) to use the API. Stop it with `Ctrl+C`, then run `docker compose down` from the `PRACTICE 2` folder.
