import numpy as np

from services.jpeg.rle import rle_decode
from services.jpeg2000.codec import jpeg2000_decode, jpeg2000_encode


def test_encode_and_decode_odd_sized_image():
    image = np.random.default_rng(42).integers(0, 256, (13, 19, 3), dtype=np.uint8)

    encoded, Cr, Cb = jpeg2000_encode(image, 1)

    assert len(encoded) == 4
    assert all(len(rle_decode(band)) == 70 for band in encoded)
    assert Cr.shape == Cb.shape == image.shape[:2]

    decoded = jpeg2000_decode(encoded, Cr, Cb, 1, image.shape)
    assert decoded.shape == image.shape
    assert decoded.dtype == np.uint8


def test_constant_image_roundtrip():
    image = np.full((16, 16, 3), 128, dtype=np.uint8)

    encoded, Cr, Cb = jpeg2000_encode(image, 1)
    decoded = jpeg2000_decode(encoded, Cr, Cb, 1, image.shape)

    np.testing.assert_allclose(decoded, image, atol=1)
