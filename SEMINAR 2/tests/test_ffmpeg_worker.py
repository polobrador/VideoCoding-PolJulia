import json
from http.server import ThreadingHTTPServer
from threading import Thread
from types import SimpleNamespace
from urllib.request import Request, urlopen

import ffmpeg


def test_probe_worker_returns_ffprobe_metadata(monkeypatch, tmp_path):
    monkeypatch.setattr(ffmpeg, "DATA_DIR", tmp_path.resolve())
    input_path = tmp_path / "input.mp4"
    input_path.write_bytes(b"video")
    probe_data = {"streams": [{"codec_type": "video", "codec_name": "h264"}]}

    def fake_run(command, **kwargs):
        assert command[0] == "ffprobe"
        assert command[-1] == str(input_path)
        assert kwargs["timeout"] == 60
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps(probe_data),
            stderr="",
        )

    monkeypatch.setattr(ffmpeg.subprocess, "run", fake_run)
    server = ThreadingHTTPServer(("127.0.0.1", 0), ffmpeg.FFmpegHandler)
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        request = Request(
            f"http://127.0.0.1:{server.server_port}/probe",
            data=json.dumps({"input_path": str(input_path)}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=5) as response:
            result = json.loads(response.read().decode("utf-8"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert result == {"returncode": 0, "metadata": probe_data}
