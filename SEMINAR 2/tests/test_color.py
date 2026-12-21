import numpy as np
import pytest

from services.color import ColorTranslator


@pytest.mark.parametrize("rgb, expected", [
    ((0, 0, 0), (16, 128, 128)),
    ((255, 255, 255), (235.045, 128, 128)),
    ((255, 0, 0), (81.535, 90.26, 239.945)),
])
def test_rgb_to_yuv(rgb, expected):
    np.testing.assert_allclose(ColorTranslator.rgb_to_yuv(rgb), expected, atol=0.01)


def test_yuv_to_rgb():
    np.testing.assert_allclose(
        ColorTranslator.yuv_to_rgb((16, 128, 128)),
        (0, 0, 0),
    )


@pytest.mark.parametrize(
    "rgb",
    [(0, 0, 0), (255, 255, 255), (255, 0, 0), (0, 255, 0), (0, 0, 255), (222, 100, 32)],
)
def test_roundtrip(rgb):
    yuv = ColorTranslator.rgb_to_yuv(rgb)
    np.testing.assert_allclose(ColorTranslator.yuv_to_rgb(yuv), rgb, atol=1)
