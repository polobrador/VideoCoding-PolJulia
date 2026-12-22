import shutil
import tempfile
from pathlib import Path

from fastapi import HTTPException, UploadFile
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask


VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}


class UploadedVideoJob:
    def __init__(
        self,
        video: UploadFile,
        data_dir: Path,
        prefix: str,
        *,
        job_dir: Path | None = None,
        remove_empty_parent: bool = False,
    ) -> None:
        self.video = video
        self.data_dir = data_dir
        self.prefix = prefix
        self._job_dir = job_dir
        self.remove_empty_parent = remove_empty_parent
        self._input_path: Path | None = None
        self._keep = False
        self._deferred_cleanup = False

    def __enter__(self) -> "UploadedVideoJob":
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if self._job_dir is None:
            self._job_dir = Path(
                tempfile.mkdtemp(prefix=self.prefix, dir=self.data_dir)
            )
        else:
            self._job_dir.mkdir(parents=True, exist_ok=False)

        suffix = Path(self.video.filename or "").suffix.lower()
        if suffix not in VIDEO_SUFFIXES:
            suffix = ".mp4"
        self._input_path = self.job_dir / f"input{suffix}"

        completed = False
        try:
            with self.input_path.open("wb") as input_file:
                shutil.copyfileobj(self.video.file, input_file)
            if self.input_path.stat().st_size == 0:
                raise HTTPException(status_code=400, detail="Uploaded video is empty")
            completed = True
            return self
        finally:
            if not completed:
                self.cleanup()

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        if not self._keep and not self._deferred_cleanup:
            self.cleanup()

    def output_path(self, filename: str) -> Path:
        return self.job_dir / filename

    @property
    def job_dir(self) -> Path:
        if self._job_dir is None:
            raise RuntimeError("Video job has not been started")
        return self._job_dir

    @property
    def input_path(self) -> Path:
        if self._input_path is None:
            raise RuntimeError("Video job has not been started")
        return self._input_path

    def file_response(
        self,
        path: Path,
        *,
        media_type: str,
        filename: str | None = None,
    ) -> FileResponse:
        response = FileResponse(
            path,
            media_type=media_type,
            filename=filename,
            background=BackgroundTask(self.cleanup),
        )
        self._deferred_cleanup = True
        return response

    def keep(self) -> None:
        self._keep = True

    def cleanup(self) -> None:
        if self._job_dir is not None and self._job_dir.exists():
            shutil.rmtree(self.job_dir)
        if self.remove_empty_parent:
            try:
                self.data_dir.rmdir()
            except OSError:
                pass
