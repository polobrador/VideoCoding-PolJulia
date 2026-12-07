# API Attack-Surface Review

## Scope and safety

This review examined the Practice 1 API and its Docker/Compose configuration. It did not send requests to an externally reachable service.

One harmless runtime check used a 9-byte non-image upload against `/jpeg/encode` in a disposable API container. It returned HTTP 500. No large files or path-traversal requests were sent to a running API, and no concurrent requests were sent. The remediation regression test uses an absolute sentinel path only as an in-process `TestClient` filename under `tmp_path`; it verifies that the sentinel remains unchanged. The original findings were identified by code inspection, not by successful exploitation.

## Findings

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟠 HIGH | `main.py` | 69-72, 92-95 | Client-supplied upload filenames are used to write files without restricting the destination to the output directory. | 9/10 |
| 2 | 🟡 MEDIUM | `main.py`; `services/image/resize.py`; `services/image/subsample.py` | 64-105; 11; 19-20 | Predictable output filenames can collide between concurrent requests, potentially causing a caller to receive another request's processed image. | 8/10 |

### 1. Upload filename can escape the output directory

Both image upload handlers form a destination by joining `output` with the client-supplied filename and open it for writing. There is no server-generated filename or path-containment check. A reachable API client could attempt to make the API process overwrite a file outside `output`. The API container runs as root by default, increasing the impact within that container. This was identified by static review; no path traversal request was sent.

**Mitigations:** generate an opaque server-side name; resolve the destination and enforce that it remains under a dedicated upload directory; run the API as a non-root user and restrict writable paths.

**Status: Fixed.** Both upload routes now use `_save_uploaded_image` in `main.py`. It generates a UUID filename, accepts only a short allowlist of extensions, resolves and checks that the destination stays under the output directory, and creates the file exclusively. The handlers remove the temporary uploaded input after processing. Regression tests use an absolute sentinel path as the client filename in an in-process `tmp_path` test and verify the sentinel outside `output` remains unchanged. No path-write request was sent to a running API.

### 2. Concurrent requests share output paths

Resize output names are based on the ratio, and chroma output names are based on the chroma ratio. Requests using the same setting write to the same path, then stream that path as the response. Overlapping requests can race, so one caller may get another caller's result. This was identified by static review; no concurrent requests were sent.

**Mitigations:** use a unique per-request directory and output name, and clean up each request's files only after its response has finished.

## Other robustness concerns

- **Corrupt images:** the safe 9-byte JPEG upload returned HTTP 500. `cv2.imdecode` can return `None` for invalid data, but the JPEG and battle handlers continue into image processing. Validate the decode result and return a clear 4xx response. The battle route was not tested with malformed data.
- **Unbounded uploads:** the application code has no visible upload-byte or decoded-pixel limit. Huge uploads could consume memory, disk, or CPU, but actual exposure depends on proxy, server, and container limits that were not checked. Do not test this by sending huge files to a running service; set explicit limits and test with small requests just above the configured limit.
- **FFmpeg worker:** it checks that input/output paths stay under `/data`, builds a subprocess argument list without `shell=True`, and applies a 60-second subprocess timeout. No shell-injection issue was identified in this review.

## Safe follow-up tests

1. Add unit tests for traversal-like filenames using a temporary directory, asserting that writes outside the upload directory are rejected; do not target real application or host files.
2. Test request-specific output names and cleanup with isolated temporary directories and controlled concurrency.
3. Configure upload-byte, decoded-dimension, and request time limits, then test only just-over-limit inputs.
4. Assert a tiny corrupt image receives a deliberate 4xx response instead of HTTP 500.

The full Docker test suite passed after the fix: 84 passed, 73.95% total coverage. The medium-severity shared-output race finding remains open.
