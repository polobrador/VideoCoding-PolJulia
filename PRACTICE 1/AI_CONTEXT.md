# AI Context — FastAPI, Docker and Jupyter Notebook (First conversation)

## Prompt 1

> How can I create an API with FastAPI for a python use

## Answer 1

**FastAPI** is a Python framework that allows you to expose Python functions through an HTTP API. This means other Python scripts, web applications or external services can execute your functions by sending HTTP requests.

The basic architecture is:

```text
Client application (Python, browser, frontend...)
        | HTTP request / response
      FastAPI (endpoints and data validation)
        | function call / result
Python functions (your existing code and logic)
```

### 1. Install FastAPI

In your terminal, preferably inside a virtual environment, run:

```bash
pip install "fastapi[standard]"
```

This installs FastAPI and the dependencies needed to run your API, including Uvicorn.

### 2. Create your first API

Create a Python file called `main.py`:

```python
from fastapi import FastAPI

app = FastAPI()

@app.get("/")
def home():
    return {"message": "Hello World"}

@app.get("/add")
def add(a: int, b: int):
    return {"result": a + b}
```

Here:
- `app = FastAPI()` creates your API application.
- `@app.get("/")` defines an HTTP GET endpoint.
- `a: int` and `b: int` define the expected parameter types.
- The returned dictionary is automatically converted into JSON.

### 3. Run the API

From the terminal, in the same directory as `main.py`, execute:

```bash
uvicorn main:app --reload
```

Alternatively:

```bash
fastapi dev main.py
```

Your API will now be running locally at `http://127.0.0.1:8000`.

You can test the addition endpoint by opening this URL in your browser:

[http://127.0.0.1:8000/add?a=5&b=3](http://127.0.0.1:8000/add?a=5&b=3)

You should receive:

```json
{
    "result": 8
}
```

### 4. Use the automatically generated documentation

One of the biggest advantages of FastAPI is that it automatically generates interactive API documentation using Swagger UI.

Open [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

The Swagger interface displays the GET `/` and GET `/add` endpoints. For `/add`, enter integer query parameters `a = 5` and `b = 3`, then click Execute. The response is HTTP 200 OK with `{"result": 8}`.

You can test all your endpoints directly from the browser without writing any client code.

### 5. Call your API from another Python script

Install the `requests` library:

```bash
pip install requests
```

Create a file called `client.py`:

```python
import requests

response = requests.get(
    "http://127.0.0.1:8000/add",
    params={"a": 5, "b": 3}
)

response.raise_for_status()

result = response.json()

print(result["result"])
```

Output:

```text
8
```

Keep the API server running in one terminal and execute `client.py` in another.

### 6. Send more complex data using POST

If you want to send arrays, dictionaries or more complex objects, you can use a POST endpoint and a Pydantic model.

Add the following to `main.py`:

```python
from pydantic import BaseModel

class Numbers(BaseModel):
    values: list[float]

@app.post("/calculate")
def calculate(data: Numbers):
    return {
        "sum": sum(data.values),
        "count": len(data.values)
    }
```

From your Python client:

```python
response = requests.post(
    "http://127.0.0.1:8000/calculate",
    json={"values": [10, 20, 30]}
)

print(response.json())
```

Output:

```json
{
    "sum": 60,
    "count": 3
}
```

FastAPI automatically validates the input and returns an HTTP 422 error if the request does not match your data model.

### 7. Connect FastAPI to an existing Python project

If you already have Python functions implemented, you do not need to rewrite them. Simply import them into your API.

For example, your project could look like this:

```text
my_project/
├── main.py
├── processing.py
├── client.py
└── requirements.txt
```

**processing.py**

```python
def process_data(values):
    return [x ** 2 for x in values]
```

**main.py**

```python
from fastapi import FastAPI
from pydantic import BaseModel
from processing import process_data

app = FastAPI()

class InputData(BaseModel):
    values: list[float]

@app.post("/process")
def process(data: InputData):
    result = process_data(data.values)
    return {"result": result}
```

This keeps your API layer separate from your actual processing logic, making your code easier to maintain and test.

### 8. Which HTTP methods should you use?

| Method | Purpose | Example |
|---|---|---|
| `GET` | Retrieve information | `/results/123` |
| `POST` | Submit data or execute processing | `/encode` |
| `PUT` | Replace existing data | `/settings/123` |
| `PATCH` | Partially update data | `/settings/123` |
| `DELETE` | Delete data | `/results/123` |

For a Python project that performs computations, image processing, machine learning or video encoding, you will primarily use **GET and POST**.

I would recommend starting with a local API and separating your existing Python logic from your API endpoints. These examples are intended for local development; a publicly accessible API should additionally implement authentication, HTTPS and appropriate resource limits.

Official documentation: [FastAPI tutorial](https://fastapi.tiangolo.com/tutorial/).

---

## Prompt 2

> I want to run the API in a docker container. I need to write the dockerfile. Can this run in a jupyter notebook?

## Answer 2

Yes. You can develop and test your Python code in a Jupyter Notebook and run your FastAPI application inside a Docker container.

However, I recommend keeping the FastAPI application in a `.py` file rather than directly in the notebook. You can still build, launch and test the Docker container from Jupyter.

### 1. Project structure

```text
my_project/
├── main.py
├── processing.py
├── requirements.txt
├── Dockerfile
└── notebook.ipynb
```

### 2. Create the FastAPI application

**main.py**

```python
from fastapi import FastAPI

app = FastAPI()

@app.get("/")
def home():
    return {"message": "API is running"}

@app.get("/add")
def add(a: int, b: int):
    return {"result": a + b}
```

### 3. Create the requirements file

**requirements.txt**

```text
fastapi
uvicorn
```

Add any other libraries your Python application requires, such as `numpy`, `opencv-python-headless` or `PyWavelets`.

### 4. Write the Dockerfile

**Dockerfile**

```dockerfile
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Each instruction has a specific purpose:

| Instruction | Purpose |
|---|---|
| `FROM` | Defines the base Python image |
| `WORKDIR` | Sets the working directory inside the container |
| `COPY` | Copies local files into the container |
| `RUN` | Installs Python dependencies |
| `EXPOSE` | Documents the API port |
| `CMD` | Starts the FastAPI server |

It is important to use `--host 0.0.0.0` so that your API is accessible from outside the container.

### 5. Build and run the Docker container

Make sure Docker Desktop is installed and running.

From your terminal, execute:

```bash
docker build -t my-api .
```

Then:

```bash
docker run -d --name my-api-container -p 8000:8000 my-api
```

```text
HOST COMPUTER
  Jupyter Notebook (requests.get(...))
        | localhost:8000
  DOCKER CONTAINER
    FastAPI + Uvicorn (0.0.0.0:8000)
        | 
    Your Python functions
```

The `-p 8000:8000` parameter maps port 8000 on your computer to port 8000 inside the container.

### 6. Can you do all this from Jupyter Notebook?

Yes. Jupyter allows you to execute terminal commands using `!` and create files using `%%writefile`.

**Cell 1 — Create the API**

```python
%%writefile main.py
from fastapi import FastAPI

app = FastAPI()

@app.get("/add")
def add(a: int, b: int):
    return {"result": a + b}
```

**Cell 2 — Create the requirements**

```python
%%writefile requirements.txt
fastapi
uvicorn
```

**Cell 3 — Create the Dockerfile**

```dockerfile
%%writefile Dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Cell 4 — Build the Docker image**

```python
!docker build -t my-api .
```

**Cell 5 — Start the container**

```python
!docker run -d --name my-api-container -p 8000:8000 my-api
```

**Cell 6 — Test the API**

```python
import requests

response = requests.get(
    "http://localhost:8000/add",
    params={"a": 5, "b": 3},
    timeout=10
)

response.raise_for_status()
print(response.json())
```

Expected output:

```python
{'result': 8}
```

**Cell 7 — Stop and remove the container**

```python
!docker stop my-api-container
!docker rm my-api-container
```

### 7. Useful Docker commands

| Command | Purpose |
|---|---|
| `docker ps` | List running containers |
| `docker ps -a` | List all containers |
| `docker images` | List Docker images |
| `docker logs my-api-container` | View API logs |
| `docker stop my-api-container` | Stop the API |
| `docker start my-api-container` | Restart the API |
| `docker rm my-api-container` | Remove the stopped container |

### 8. Add a `.dockerignore` file

I also recommend creating this file to avoid copying unnecessary files into your Docker image.

```text
.git
.ipynb_checkpoints
__pycache__
*.ipynb
.venv
.env
```

**My recommendation:** use Jupyter Notebook as your development and testing environment, but use Docker to run the standalone FastAPI application. This way, your API is portable, reproducible and independent of your Jupyter kernel.

The example assumes Python 3.12, a locally running Docker installation and an available port 8000. You do not need to install Jupyter inside the Docker container.


# AI Context — Running FFmpeg in a Docker container (Second conversation)

## 2026-11-30

### User

```text
Error while loading conda entry point: conda-libmamba-solver (dlopen(/opt/anaconda3/lib/python3.12/site-packages/libmambapy/bindings.cpython-312-darwin.so, 0x0002): Library not loaded: @rpath/libarchive.20.dylib
Referenced from: <496442DC-0EDE-3705-A2B5-401A4FC0D733> /opt/anaconda3/lib/libmamba.2.0.0.dylib
Reason: tried: '/opt/anaconda3/lib/libarchive.20.dylib' (no such file), '/opt/anaconda3/lib/python3.12/site-packages/libmambapy/../../../libarchive.20.dylib' (no such file), '/opt/anaconda3/lib/python3.12/site-packages/libmambapy/../../../libarchive.20.dylib' (no such file), '/opt/anaconda3/bin/../lib/libarchive.20.dylib' (no such file), '/opt/anaconda3/bin/../lib/libarchive.20.dylib' (no such file), '/usr/local/lib/libarchive.20.dylib' (no such file), '/usr/lib/libarchive.20.dylib' (no such file, not in dyld cache))
(base) juju@poblenou-133-156 VideoCoding-PolJulia % docker build -t my-api .
[+] Building 0.0s (1/1) FINISHED
ERROR: failed to build: failed to solve: failed to read dockerfile: open Dockerfile: no such file or directory

(base) juju@poblenou-133-156 VideoCoding-PolJulia % cd PRACTICE\ 1
(base) juju@poblenou-133-156 PRACTICE 1 % docker build -t my-api .
[+] Building 89.6s (2/2) FINISHED
```

### Assistant

I’ll inspect the Dockerfile and app dependencies, then run the build from the practice directory to identify what the successful-looking summary omitted.

### Assistant

The Docker build succeeds when run with the practice folder as its build context. From the repository root, use:

```bash
docker build -t my-api "./PRACTICE 1"
```

The Dockerfile is valid. I verified the image builds and the container’s `/health` endpoint returns `{"status":"ok"}`.

The initial failure happened because there’s no `Dockerfile` at the repository root. The Conda `libarchive` warning is a separate local Anaconda issue; it didn’t prevent Docker from building the image.

### User

but hpw do i run it

### Assistant

From the repository folder, run:

```bash
docker build -t my-api "./PRACTICE 1"
docker run --rm -p 8000:8000 my-api
```

Leave that terminal running, then open **http://localhost:8000/health** in your browser. You should see `{"status":"ok"}`. The interactive API docs are at **http://localhost:8000/docs**.

Press **Ctrl+C** in the terminal to stop the container.

### User

- Create a container whose only job is running FFmpeg (official image or your own)

### Assistant

You can use a dedicated FFmpeg container without changing your API’s Dockerfile. From the repository root, run:

```bash
docker run --rm -v "$PWD:/work" -w /work \
  jrottenberg/ffmpeg:latest \
  -i images/input.jpeg -frames:v 1 output.png
```

This uses a commonly used community FFmpeg image, runs FFmpeg to convert the image, saves `output.png` in the repository root, then removes the container. To check FFmpeg is available:

```bash
docker run --rm jrottenberg/ffmpeg:latest -version
```

### User

i want to create a new container of my own

### Assistant

Create a separate `PRACTICE 1/Dockerfile.ffmpeg` so you keep the existing API Dockerfile. Put this in the new file:

```dockerfile
FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

ENTRYPOINT ["ffmpeg"]
```

From the repository root, build your image:

```bash
docker build -f "PRACTICE 1/Dockerfile.ffmpeg" -t my-ffmpeg "PRACTICE 1"
```

Then run FFmpeg in a container, using the repository’s sample image:

```bash
docker run --rm -v "$PWD/images:/media" my-ffmpeg \
  -i /media/input.jpeg -frames:v 1 /media/output.png
```

That creates `images/output.png` on your computer. The container runs FFmpeg for that job and exits; `--rm` removes it afterward.

### User

The selected `PRACTICE 1/Dockerfile.ffmpeg` contents:

```dockerfile
FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

ENTRYPOINT ["ffmpeg"]
```

i want to run … ffmpeg -version, not creating images

### Assistant

Since your Dockerfile has `ENTRYPOINT ["ffmpeg"]`, run this from the repository root:

```bash
docker run --rm my-ffmpeg -version
```

If you haven’t built the image yet, build it first:

```bash
docker build -f "PRACTICE 1/Dockerfile.ffmpeg" -t my-ffmpeg "PRACTICE 1"
```


# Seminar 1 migration conversation (Third conversation)

## Seminar 1 migration structure

The proposed project structure separates the FastAPI layer from the image-processing implementation:

```text
PRACTICE 1/
├── app/
│   ├── __init__.py
│   └── main.py
├── services/
│   ├── __init__.py
│   ├── color.py
│   ├── resize.py
│   ├── dwt.py
│   ├── metrics.py
│   └── jpeg/
│       ├── __init__.py
│       ├── codec.py
│       ├── dct.py
│       └── rle.py
├── tests/
│   └── test_first_seminar.py
├── Dockerfile
└── requirements.txt
```

The migration should keep a single canonical implementation rather than retaining duplicate copies in `first_seminar.py` and `sem1.py`.

## Test imports

If the tests keep the original `seminar` fixture, the compatibility module can be used:

```python
@pytest.fixture(scope="module")
def seminar():
    """Load the compatibility module for the Seminar 1 services."""
    from services import sem1
    return sem1
```

The `sem1.py` compatibility module would re-export public names from the split modules, but if it will be deleted, tests should import service modules directly.

Use direct imports such as:

```python
from services import color, dwt, metrics, resize
from services.jpeg import codec, dct, rle
```

Replace old test references as follows:

| Old reference | Split-module reference |
|---|---|
| `seminar.ColorTranslator` | `color.ColorTranslator` |
| `seminar.resize` | `resize.resize` |
| `seminar.resize_sws` | `resize.resize_sws` |
| `seminar.zigzag` | `dct.zigzag` |
| `seminar.inverse_zigzag` | `dct.inverse_zigzag` |
| `seminar.dct` | `dct.dct` |
| `seminar.rle_encode` | `rle.rle_encode` |
| `seminar.rle_decode` | `rle.rle_decode` |
| `seminar.jpeg_encode` | `codec.jpeg_encode` |
| `seminar.jpeg_decode` | `codec.jpeg_decode` |
| `seminar.calculate_psnr` | `metrics.calculate_psnr` |
| `seminar.dwt` | `dwt.dwt` |

FFmpeg tests should patch `resize.subprocess.run`. The JPEG clipping test should patch `dct.dct.decode`, because that is the module and class that owns the decode method.

## Relative imports

After splitting the code, package-relative imports should be used in `services/jpeg/codec.py`:

```python
from .dct import dct, zigzag, inverse_zigzag
from .rle import rle_encode, rle_decode
```

The API should import from the split services rather than `sem1`:

```python
from services.jpeg.codec import jpeg_decode, jpeg_encode
```

The API entrypoint should become:

```text
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Test command

Run the tests from `PRACTICE 1`:

```bash
cd "PRACTICE 1"
python -m pytest -q tests/test_first_seminar.py
```

The tests may contain `xfail` markers for known missing or optional behavior. An expected failure is not a failing test.


# Conversation Export (4th conversation)

## User

** Four endpoints

- POST /color/rgb-to-yuv → JSON in, JSON out
- POST /image/resize → upload an image, get the resized image back
- POST /image/chroma → upload an image, choose 4:4:4 / 4:2:2 / 4:2:0, get it back
- POST /jpeg/encode → your mini-JPEG: returns the size and the PSNR

** What does JSON in, JSON out mean?

## Assistant

`JSON in, JSON out` means the endpoint receives a JSON request body and responds with a JSON response body.

Example request:

```http
POST /color/rgb-to-yuv
Content-Type: application/json

{
  "r": 255,
  "g": 0,
  "b": 0
}
```

Example response:

```http
HTTP/1.1 200 OK
Content-Type: application/json

{
  "y": 81.535,
  "u": 90.26,
  "v": 239.945
}
```

For FastAPI, this is typically implemented with a Pydantic request model:

```python
class RGB(BaseModel):
    r: int
    g: int
    b: int


@app.post("/color/rgb-to-yuv")
def rgb_to_yuv(color: RGB):
    yuv = ColorTranslator.rgb_to_yuv((color.r, color.g, color.b))
    return {"y": yuv[0], "u": yuv[1], "v": yuv[2]}
```

## User

What is the encoded_size? Is it the number of encoded symbols?

## Assistant

`encoded_size` means the number of entries in the in-memory RLE representation, not a byte or bit size.

In `PRACTICE 1/app/main.py`, it is calculated as:

```python
symbol_count = sum(len(block) for block in jpeg_encoded)
```

- Each 8×8 block starts with 64 coefficients.
- RLE replaces runs of zeros with pairs such as `[0, count]`.
- Each RLE pair counts as 1 entry here.

Therefore, it counts the number of RLE entries, not:

- encoded bits,
- encoded bytes,
- or the number of distinct symbols.

It also excludes the chrominance channels and does not include entropy-coding headers or Huffman tables.

For a real JPEG size, you would serialize or entropy-encode the coefficients and report `len(encoded_bytes)` in bytes or `len(encoded_bytes) * 8` in bits.

## User

but, should it be this?

## Assistant

Yes—use `quality` for decoding:

```python
decoded = jpeg_decode(jpeg_encoded, u, v, quality, image.shape)
```

The same quantization matrix must be used for encoding and decoding.

## User

no, should the encoded size count the number of symbols or should it count bits?

## Assistant

It should count **bits**, if `encoded_size` means the encoded data size.

The mini-JPEG currently provides RLE symbols, not Huffman-coded bits, so it cannot accurately report a bit size. If the API requirement says `"encoded_size"` is the number of symbols, use the RLE entry count. Otherwise, implement entropy coding or, temporarily, report the in-memory RLE representation size—which would be less meaningful.

## User

Perfect! All work except the color rgb_to_yuv. What is happening?

## Assistant

The problem is `RGB`:

```python
from ctypes.wintypes import RGB
```

That is a Windows `ctypes` structure, not a Pydantic/FastAPI JSON request model. It is therefore not the correct way to receive JSON such as:

```json
{"r": 255, "g": 0, "b": 0}
```

Define a Pydantic model instead:

```python
class RGB(BaseModel):
    r: int = Field(ge=0, le=255)
    g: int = Field(ge=0, le=255)
    b: int = Field(ge=0, le=255)
```

Then restart FastAPI. The route should work with this JSON body.

Also update the endpoint path from `/color/rgb_to_yuv` to `/color/rgb-to-yuv` if you want to match the requested API exactly.

# Revisit exercise 2 to understand exercise 5: Understanding an FFmpeg Docker Container

This document summarizes the conversation about creating an FFmpeg Docker image and running containers from it.

## 1. What the original Dockerfile does

```dockerfile
FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

ENTRYPOINT ["ffmpeg"]
```

- `FROM debian:bookworm-slim` starts from a minimal Debian 12 (Bookworm) base image.
- `RUN ...` updates Debian's package index, installs FFmpeg without recommended optional packages, then removes package-index files to reduce image size.
- `ENTRYPOINT ["ffmpeg"]` makes FFmpeg the program Docker starts when a container is launched from this image. Arguments supplied after the image name are passed to FFmpeg.

For example:

```bash
docker run --rm my-ffmpeg -version
```

is effectively equivalent to running `ffmpeg -version` inside the container.

## 2. Build the Docker image

Create a project directory and put the Dockerfile inside it:

```bash
mkdir ffmpeg-docker
cd ffmpeg-docker
```

Build the image:

```bash
docker build -t my-ffmpeg .
```

- `docker build` builds an image.
- `-t my-ffmpeg` names the image `my-ffmpeg`.
- `.` uses the current directory as the build context.

Check that the image exists:

```bash
docker images
```

## 3. Run a container to perform an FFmpeg task

For example:

```bash
docker run --rm my-ffmpeg -version
```

Docker creates a container from the image, starts FFmpeg, passes `-version` to it, and removes the container after it exits because of `--rm`.

To convert a video, make the video directory available inside the container:

```bash
docker run --rm \
  -v "$(pwd)/videos:/videos" \
  my-ffmpeg \
  -i /videos/input.mp4 \
  /videos/output.mp4
```

This mounts the local `videos` directory at `/videos` inside the container. FFmpeg reads `input.mp4` and writes `output.mp4`.

## 4. Image, container, and task: the difference

- **Dockerfile:** instructions used to build an image.
- **Docker image:** the packaged environment—in this example, Debian plus FFmpeg.
- **Docker container:** an instance created from the image.
- **Execute FFmpeg:** launch the FFmpeg program to perform an operation, such as converting or inspecting a video.

You can create multiple containers from the same image. For example, each container could convert a different video. They can also run at the same time.

A container is not inherently limited to one task. It can run multiple processes, but the original Dockerfile is configured to start FFmpeg as its main process. When that process exits, the container normally stops.

## 5. Can a container run without an FFmpeg task?

Yes. A container can stay running even when it is not currently processing media.

However, with this entrypoint:

```dockerfile
ENTRYPOINT ["ffmpeg"]
```

starting the container without FFmpeg arguments causes FFmpeg to print an error and exit. The container therefore stops.

One way to keep it alive is to override the entrypoint:

```bash
docker run -d --name ffmpeg-server \
  --entrypoint tail my-ffmpeg -f /dev/null
```

Another way is to change the Dockerfile so it uses a long-running default command instead of starting FFmpeg automatically.

## 6. Understanding `CMD ["tail", "-f", "/dev/null"]`

A Dockerfile can use:

```dockerfile
CMD ["tail", "-f", "/dev/null"]
```

`CMD` specifies the default command Docker runs when a container starts, provided it has not been overridden.

The command has three parts:

- `tail`: a Linux utility that normally displays the end of a file.
- `-f`: means “follow”; keep running and wait for additional content to appear.
- `/dev/null`: a special device that discards anything written to it and provides no content when read.

Putting them together, `tail -f /dev/null` waits indefinitely for content that will never arrive. The `tail` process keeps running, so Docker considers the container to be running.

This is a common simple technique for keeping a utility container alive while waiting for commands. It is not doing video processing.

## 7. A Dockerfile for a persistent FFmpeg utility container

If the goal is to start a container and run FFmpeg commands inside it later, use:

```dockerfile
FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

CMD ["tail", "-f", "/dev/null"]
```

Build it:

```bash
docker build -t my-ffmpeg .
```

Start it in the background:

```bash
docker run -d --name ffmpeg-server my-ffmpeg
```

Then run FFmpeg inside the already-running container:

```bash
docker exec ffmpeg-server ffmpeg -version
```

For actual video processing, make sure the input and output files are accessible inside the container, usually by mounting a host directory:

```bash
docker run -d --name ffmpeg-server \
  -v "$(pwd)/videos:/videos" \
  my-ffmpeg
```

Then:

```bash
docker exec ffmpeg-server ffmpeg \
  -i /videos/input.mp4 \
  /videos/output.mp4
```

Stop the persistent container when you no longer need it:

```bash
docker stop ffmpeg-server
```

Remove it:

```bash
docker rm ffmpeg-server
```

## 8. Important lifecycle concept

A Docker container stays running while its main process (PID 1) is running.

With the persistent-container Dockerfile above:

- `tail` is the main process.
- `docker exec` starts FFmpeg as an additional process inside the running container.
- When FFmpeg finishes, the container remains running because `tail` is still running.
- When the main process exits or the container is stopped, the container stops.

**In short:** the Docker image provides Debian and FFmpeg. The container provides an isolated runtime environment. `CMD ["tail", "-f", "/dev/null"]` keeps that environment alive so you can run FFmpeg commands in it later.

# JPEG 2000 coedec, since it was not correctly done (5th conversation)

## JPEG 2000 codec

**User:** Create the JPEG 2000 encode and decode functions using the DWT class, similar to `codec.py`.

**Assistant:** Added `jpeg2000_encode` and `jpeg2000_decode`, plus tests for odd-sized and constant images.

**User:** You are missing the symbol encoding, right?

**Assistant:** Correct. Updated the codec to RLE-encode each flattened wavelet subband and decode those symbols before inverse DWT.

## Test setup and import errors

**User:** Is `test_jpeg2000_codec.py` okay?

**Assistant:** The tests cover odd dimensions and a constant-image round trip. Suggested checking that bands are lists to confirm RLE encoding. Also noticed the DWT import should be package-relative.

**User:** How do I run it?

**Assistant:** From `PRACTICE 1`, run:

```bash
python -m pytest tests/test_jpeg2000_codec.py -q
```

**User:** Pytest failed with `ModuleNotFoundError: No module named 'dwt'`.

**Assistant:** Changed the codec import to `from .dwt import dwt`.

**User:** How do I run all tests at once?

**Assistant:** From `PRACTICE 1`, run `python -m pytest -q`.

**User:** The full run failed collecting `test_dwt.py` and `test_resize.py` because their imports didn’t match the current service layout.

**Assistant:** Updated those test imports to use the current DWT and resize module paths.

