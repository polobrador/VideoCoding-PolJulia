import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess

DATA_DIR = Path(os.environ.get("SHARED_DATA_DIR", "/data")).resolve()
HOST = "0.0.0.0"
PORT = int(os.environ.get("FFMPEG_WORKER_PORT", "9000"))


def resolve_in_data_dir(rel_or_abs_path: str) -> Path:
    """Resolve a path and ensure it stays strictly inside DATA_DIR."""
    candidate = Path(rel_or_abs_path)
    # Allow either a filename/relative path under DATA_DIR or a /data/... path
    if candidate.is_absolute():
        resolved = candidate.resolve()
    else:
        resolved = (DATA_DIR / candidate).resolve()

    if resolved == DATA_DIR or DATA_DIR not in resolved.parents:
        raise ValueError(f"Path must stay inside {DATA_DIR}: {rel_or_abs_path}")
    return resolved


class FFmpegHandler(BaseHTTPRequestHandler):
    def _send_json(self, status_code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {"status": "ok"})
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        if self.path not in {"/run", "/probe"}:
            self._send_json(404, {"error": "Not found"})
            return

        content_length = int(self.headers.get("Content-Length", "0"))
        if content_length <= 0:
            self._send_json(400, {"error": "Empty request body"})
            return

        try:
            raw_body = self.rfile.read(content_length)
            data = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._send_json(400, {"error": f"Invalid JSON: {exc}"})
            return

        input_path_str = data.get("input_path")
        output_path_str = data.get("output_path")
        args = data.get("args", [])
        is_probe = self.path == "/probe"

        if not input_path_str:
            self._send_json(400, {"error": "'input_path' is required"})
            return

        if not is_probe and not output_path_str:
            self._send_json(400, {"error": "'output_path' is required"})
            return

        if not is_probe and (
            not isinstance(args, list) or not all(isinstance(a, str) for a in args)
        ):
            self._send_json(400, {"error": "'args' must be a list of strings"})
            return

        try:
            input_path = resolve_in_data_dir(input_path_str)
            output_path = None if is_probe else resolve_in_data_dir(output_path_str)
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return

        if not input_path.is_file():
            self._send_json(404, {"error": f"Input file not found: {input_path}"})
            return

        if is_probe:
            cmd = [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=index,codec_type,codec_name,codec_tag_string,profile,level,bit_rate,avg_frame_rate,pix_fmt,width,height,duration,sample_rate,channels,channel_layout:format=format_name,duration,size,bit_rate",
                "-of",
                "json",
                str(input_path),
            ]
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=60,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                self._send_json(504, {"error": "FFprobe command timed out"})
                return

            if proc.returncode != 0:
                self._send_json(
                    200,
                    {"returncode": proc.returncode, "stderr": proc.stderr[-2000:]},
                )
                return

            try:
                metadata = json.loads(proc.stdout)
            except json.JSONDecodeError as exc:
                self._send_json(500, {"error": f"Invalid FFprobe JSON output: {exc}"})
                return

            self._send_json(200, {"returncode": 0, "metadata": metadata})
            return

        if output_path is None:
            self._send_json(400, {"error": "'output_path' is required"})
            return

        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Build ffmpeg command safely without shell=True
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(input_path),
            *args,
            str(output_path),
        ]

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600,
                check=False,
            )
        except subprocess.TimeoutExpired:
            self._send_json(504, {"error": "FFmpeg command timed out"})
            return

        self._send_json(
            200 if proc.returncode == 0 else 500,
            {
                "returncode": proc.returncode,
                "output_path": str(output_path),
                "stdout": proc.stdout[-2000:],
                "stderr": proc.stderr[-2000:],
            },
        )

    def log_message(self, format: str, *args) -> None:
        # Keep container logs clean; adjust if you want HTTP access logs
        return


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((HOST, PORT), FFmpegHandler)
    print(f"FFmpeg worker listening on {HOST}:{PORT} with data dir {DATA_DIR}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()