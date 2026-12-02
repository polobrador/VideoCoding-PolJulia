import shutil
from unittest.mock import patch

import cv2
import numpy as np
import pytest

from services.image import resize


@pytest.mark.parametrize("name, suffix", [("resize", ""), ("resize_sws", "_sws")])
def test_command(tmp_path, name, suffix):
    with patch.object(resize.subprocess, "run") as run:
        getattr(resize, name)("input.jpeg", tmp_path, 0.5)

    run.assert_called_once()
    command = run.call_args.args[0]
    assert command[0] == "ffmpeg"
    assert "scale=iw*0.5:ih*0.5" in " ".join(command)
    assert command[-1].endswith(f"resized_0.5{suffix}.jpeg")
    if suffix:
        assert "lanczos" in " ".join(command)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg unavailable")
@pytest.mark.parametrize("name, suffix", [("resize", ""), ("resize_sws", "_sws")])
def test_dimensions(tmp_path, name, suffix):
    path = tmp_path / "input.jpeg"
    assert cv2.imwrite(str(path), np.full((32, 48, 3), 128, dtype=np.uint8))

    getattr(resize, name)(str(path), tmp_path, 0.5)

    result = cv2.imread(str(tmp_path / f"resized_0.5{suffix}.jpeg"))
    assert result is not None
    assert result.shape == (16, 24, 3)


@pytest.mark.parametrize("name", ["resize", "resize_sws"])
@pytest.mark.parametrize("ratio", [0, -0.5])
def test_nonpositive_ratio_is_rejected(tmp_path, name, ratio):
    with patch.object(resize.subprocess, "run"):
        with pytest.raises(ValueError):
            getattr(resize, name)("input.jpeg", tmp_path, ratio)
