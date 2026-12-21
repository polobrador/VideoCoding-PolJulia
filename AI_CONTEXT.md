# AI_CONTEXT.md

# AI Context — VideoCoding-PolJulia

## 1. Project Overview

This repository contains practical exercises and seminar work related to video and image coding, implemented primarily in Python and Julia.

The repository currently contains:

- `PRACTICE 1/` — Image and video coding API.
- `SEMINAR 1/` — Seminar-related work.
- `README.md` — Repository-level documentation.
- `.gitignore` — Ignores generated image assets under `images/`.

The first practice implements a FastAPI application for experimenting with image processing, color conversion, JPEG encoding, and compression comparisons.

**Important:** Treat each practice and seminar directory as a potentially independent project. Inspect its own dependencies, Docker configuration, and entry points before making changes.

## 2. Architecture

### Practice 1

The documented architecture consists of:

1. **API layer**
   - FastAPI application.
   - Exposes HTTP endpoints.
   - Validates incoming parameters and uploaded images.
   - Returns JSON responses or generated image files.

2. **Image-processing layer**
   - RGB-to-YUV color conversion.
   - Image resizing.
   - Chroma subsampling.
   - Custom JPEG encoding.
   - Compression quality evaluation.

3. **FFmpeg worker**
   - Separate service/container.
   - Performs codec experiments for the `/battle` endpoint.
   - Evaluates JPEG and JPEG 2000 compression settings against a target output size.

4. **Container orchestration**
   - Docker Compose starts the API and FFmpeg worker.
   - The API communicates with the worker for compression experiments.

Conceptually:

```text
Client
  |
  v
FastAPI application
  |
  +---- Color conversion
  |
  +---- Image processing
  |
  +---- Custom JPEG encoder
  |
  +---- /battle
          |
          v
      FFmpeg worker
          |
          +---- JPEG encoding
          |
          +---- JPEG 2000 encoding
          |
          +---- Quality/size evaluation
          |
          v
      Results returned to API
```

This diagram represents the documented logical architecture, not a verified source-level module diagram.

## 3. API Endpoints (Practice 1)

The documented API includes:

| Endpoint | Method | Purpose |
|---|---|---|
| `/color/rgb_to_yuv` | POST | Convert RGB values to YUV |
| `/image/resize` | POST | Resize an uploaded image |
| `/image/chroma` | POST | Apply chroma subsampling |
| `/jpeg/encode` | POST | Encode using the custom JPEG codec |
| `/battle` | POST | Compare JPEG and JPEG 2000 |

### Endpoint conventions

- Image uploads use multipart form data.
- Numeric and configuration parameters are supplied through query parameters where documented.
- Color conversion accepts JSON.
- Image-processing operations return generated results.
- Compression evaluation returns JSON metrics.

### Input constraints

- RGB components: integers from 0 to 255.
- Resize ratio: greater than zero.
- Chroma ratios: `4:4:4`, `4:2:2`, and `4:2:0`.
- JPEG quality: integer from 1 to 100; default 50.
- Battle target size: bytes, minimum 5000; default 10000.

## 4. FFmpeg Integration

FFmpeg is used through a separate worker for the `/battle` operation.

The purpose of this integration is to experiment with JPEG and JPEG 2000 compression and compare their quality at a specified output size.

### Documented workflow

1. The client uploads an image to `/battle`.
2. The API receives the image and target size.
3. The API requests compression experiments from the FFmpeg worker.
4. The worker tries codec settings.
5. The resulting compression metrics are evaluated.
6. The API returns PSNR and SSIM results for both codecs.

### Important considerations

- FFmpeg processing belongs to the worker, not the custom JPEG encoder.
- Keep the API/worker separation intact unless there is a specific architectural reason to change it.
- Do not assume FFmpeg is installed in the API container.
- Preserve the existing Docker Compose service communication.
- Handle unsuccessful encoding attempts explicitly.
- Respect the requested target size.

If no codec setting meets the target size, the documented API behavior is to return zero for that codec's metric values.

### When modifying FFmpeg integration

Before changing commands or codec parameters:

1. Inspect the worker implementation.
2. Identify how the API communicates with the worker.
3. Understand how input images and output files are transferred.
4. Check how FFmpeg exit codes and stderr are handled.
5. Preserve the existing metric calculation behavior.
6. Check temporary-file cleanup and container filesystem boundaries.

The precise FFmpeg executable arguments, codecs, presets, and inter-container communication protocol have not been verified from the accessible repository documentation. Inspect the worker source before relying on any assumptions.

## 5. Image and Video Coding Concepts

The Practice 1 implementation covers several fundamental concepts.

### Color conversion

RGB-to-YUV conversion separates luminance from chrominance information.

Keep color conversion logic independent from HTTP request handling where possible.

### Chroma subsampling

Supported formats:

- 4:4:4 — Full chroma resolution.
- 4:2:2 — Horizontal chroma subsampling.
- 4:2:0 — Horizontal and vertical chroma subsampling.

Pay attention to image dimensions, chroma plane sizes, and edge cases involving odd dimensions.

### JPEG encoding

The project implements a custom JPEG encoder.

Do not automatically replace this implementation with an FFmpeg or Pillow JPEG encoder. The custom implementation is part of the exercise.

### Compression evaluation

The `/battle` endpoint compares JPEG and JPEG 2000.

The documented quality metrics are:

- PSNR — Peak Signal-to-Noise Ratio.
- SSIM — Structural Similarity Index.

Keep metric calculations consistent when comparing codec configurations.

## 6. Development Environment

Docker Desktop must be running.

From the repository root:

```bash
cd "PRACTICE 1"
docker compose up --build
```

The API documentation is available at:

```text
http://localhost:8000/docs
```

The Compose terminal should remain running while making API requests.

The documented examples use Windows PowerShell and `curl.exe`.

## 7. Testing

The documented test command for Practice 1 is:

```bash
docker compose run --build --rm api \
  pytest --cov=main --cov=services \
  --cov-report=term-missing \
  --cov-fail-under=70
```

### Testing requirements

- Tests run inside the API Docker container.
- Pytest is used.
- Coverage is measured for `main` and `services`.
- The minimum required coverage is 70%.
- The command builds the container before executing tests.
- The temporary test container is removed afterward.

### When adding tests

Prioritize:

1. Valid input handling.
2. Invalid RGB values and parameter boundaries.
3. Image upload validation.
4. Resize behavior.
5. Chroma subsampling dimensions.
6. JPEG encoding and quality behavior.
7. FFmpeg worker failures.
8. Compression target-size handling.
9. PSNR and SSIM results.
10. API response contracts.

For changes involving FFmpeg, verify that the worker is available in the test environment.

Do not assume the documented test command covers the seminar directory or every project in the repository.

## 8. Coding Conventions

Follow the existing conventions in each directory rather than imposing a new project-wide architecture.

General guidelines:

- Keep image-processing algorithms separate from HTTP handlers.
- Keep FFmpeg execution separate from API business logic.
- Validate external inputs before processing.
- Use clear function and variable names.
- Avoid duplicating image-processing logic.
- Handle file and subprocess errors explicitly.
- Avoid hardcoded filesystem paths.
- Clean up temporary files.
- Preserve existing endpoint contracts.
- Add tests when changing algorithmic behavior.

For Python code, follow the formatting and dependency conventions already present in the relevant project.

For Julia code, follow the conventions and dependency management of the relevant seminar or practice.

## 9. Guidance for AI Coding Agents

Before modifying this repository:

1. Read the root README.
2. Identify which practice or seminar is relevant.
3. Inspect the directory structure.
4. Read its dependency files.
5. Inspect Dockerfiles and Compose configuration.
6. Locate the application entry points.
7. Trace the relevant code path before modifying it.
8. Inspect existing tests.
9. Run the existing test suite when possible.

### Avoid these mistakes

- Do not assume all directories share one application.
- Do not replace educational implementations with library shortcuts.
- Do not move FFmpeg processing into the API without understanding the architecture.
- Do not silently change API response formats.
- Do not change compression metrics without updating tests.
- Do not introduce dependencies without checking existing configuration.
- Do not assume that a successful API response means the target compression size was achieved.

### Preferred change workflow

```text
Understand
    |
Inspect existing implementation
    |
Identify affected components
    |
Implement the smallest coherent change
    |
Add/update tests
    |
Run tests and inspect coverage
    |
Update documentation
```

## 10. Repository Documentation and Verification Notes

The following information is confirmed by the public README:

- Practice 1 uses FastAPI.
- Docker Compose runs the application and FFmpeg worker.
- `/battle` delegates codec experiments to the FFmpeg worker.
- JPEG and JPEG 2000 are compared.
- PSNR and SSIM are returned.
- Pytest and pytest-cov are used.
- The documented coverage threshold is 70%.

The following details should be verified against source code before being treated as project-wide conventions:

- Exact Python module structure.
- Worker communication protocol.
- FFmpeg command-line arguments.
- Codec configuration and presets.
- Temporary-file management.
- Error-handling implementation.
- Actual test organization and fixtures.
- Julia project dependencies and execution commands.
- Seminar 1 architecture and testing strategy.

**AI agents should prefer inspecting the implementation over assuming undocumented behavior.**