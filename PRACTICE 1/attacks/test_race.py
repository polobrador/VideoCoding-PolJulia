from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import io
import struct
import urllib.request
import zlib

URL = "http://localhost:8000/image/resize?ratio=1.0"
TOTAL_REQUESTS = 20
MAX_WORKERS = 8


def make_tiny_png(rgb: tuple[int, int, int]) -> bytes:
    """Create a valid 16x16 solid-color PNG without external dependencies."""
    width, height = 16, 16
    r, g, b = rgb
    raw_rows = bytearray()
    row = bytes([r, g, b]) * width
    for _ in range(height):
        raw_rows.append(0)  # filter type 0 (None)
        raw_rows.extend(row)

    def chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack("!I", len(data)) + chunk_type + data + struct.pack("!I", crc)

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", idat)
        + chunk(b"IEND", b"")
    )


def build_multipart_body(field_name: str, filename: str, content: bytes, boundary: str) -> bytes:
    return (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'
        f"Content-Type: image/png\r\n\r\n"
    ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")


def send_request(req_id: int, label: str, image_bytes: bytes) -> dict:
    boundary = f"----RaceBoundary{req_id}"
    body = build_multipart_body("image", f"{label}.png", image_bytes, boundary)
    req = urllib.request.Request(
        URL,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp_bytes = resp.read()
            return {
                "id": req_id,
                "sent": label,
                "status": resp.status,
                "resp_sha256": hashlib.sha256(resp_bytes).hexdigest()[:12],
                "bytes": len(resp_bytes),
                "error": None,
            }
    except Exception as exc:
        return {
            "id": req_id,
            "sent": label,
            "status": getattr(exc, "code", None),
            "resp_sha256": None,
            "bytes": 0,
            "error": str(exc),
        }


def main() -> None:
    variants = {
        "red": make_tiny_png((255, 0, 0)),
        "blue": make_tiny_png((0, 0, 255)),
    }

    # First check what each image normally produces on its own so we have a baseline hash
    expected_hashes: dict[str, str] = {}
    for label, img in variants.items():
        base = send_request(-1, label, img)
        if base["error"] or base["status"] != 200:
            print(f"Baseline request for '{label}' failed: {base}")
            return
        expected_hashes[label] = base["resp_sha256"]
        print(f"Baseline '{label}' -> status={base['status']} sha256={base['resp_sha256']} bytes={base['bytes']}")

    mismatches = 0
    errors = 0

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = []
        for i in range(TOTAL_REQUESTS):
            label = "red" if i % 2 == 0 else "blue"
            futures.append(pool.submit(send_request, i, label, variants[label]))

        for fut in as_completed(futures):
            res = fut.result()
            if res["error"] or res["status"] != 200:
                errors += 1
                print(f"[ERROR] req={res['id']} sent={res['sent']} status={res['status']} err={res['error']}")
                continue

            matched_labels = [k for k, h in expected_hashes.items() if h == res["resp_sha256"]]
            if res["sent"] not in matched_labels:
                mismatches += 1
                got_as = matched_labels[0] if matched_labels else f"other({res['resp_sha256']})"
                print(f"[MISMATCH] req={res['id']} sent={res['sent']} but got response matching '{got_as}'")
            else:
                print(f"[OK]       req={res['id']} sent={res['sent']} got matching response ({res['resp_sha256']})")

    print(f"\nSummary: total={TOTAL_REQUESTS}, mismatches={mismatches}, errors={errors}")


if __name__ == "__main__":
    main()