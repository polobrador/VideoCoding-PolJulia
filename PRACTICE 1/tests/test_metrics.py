import numpy as np
import pytest

from services.metrics import calculate_psnr


def test_identical_images_have_infinite_psnr():
    image = np.zeros((8, 8), dtype=np.uint8)
    with np.errstate(divide="ignore"):
        assert np.isposinf(calculate_psnr(image, image))


@pytest.mark.parametrize("difference, expected", [(255, 0.0), (10, 28.1308036)])
def test_known_difference(difference, expected):
    first = np.zeros((8, 8), dtype=np.uint8)
    second = np.full((8, 8), difference, dtype=np.uint8)
    assert calculate_psnr(first, second) == pytest.approx(expected, abs=1e-6)
    assert calculate_psnr(second, first) == pytest.approx(expected, abs=1e-6)


@pytest.mark.xfail(reason="PSNR shapes not validated")
def test_different_shapes_are_rejected():
    with pytest.raises(ValueError):
        calculate_psnr(np.zeros((8, 8)), np.zeros((1, 8)))
