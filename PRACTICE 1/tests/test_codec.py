from unittest.mock import patch

import numpy as np
import pytest

from services.jpeg import codec
from services.metrics import calculate_psnr


@pytest.fixture
def image():
    return np.random.default_rng(42).integers(0, 256, (32, 32, 3), dtype=np.uint8)


def test_encode(image):
    encoded, u, v = codec.jpeg_encode(image, 50)
    assert len(encoded) == 16
    assert u.shape == v.shape == (32, 32)
    assert all(len(codec.rle_decode(block)) == 64 for block in encoded)


def test_decode(image):
    encoded, u, v = codec.jpeg_encode(image, 50)
    decoded = codec.jpeg_decode(encoded, u, v, 50, image.shape)
    assert decoded.shape == image.shape
    assert decoded.dtype == np.uint8


@pytest.mark.parametrize("height, width", [(8, 8), (16, 24), (13, 19), (1, 1), (7, 9), (365, 547)])
def test_padding(height, width):
    image = np.full((height, width, 3), 128, dtype=np.uint8)
    encoded, u, v = codec.jpeg_encode(image, 50)
    expected_block_count = ((height + 7) // 8) * ((width + 7) // 8)

    assert len(encoded) == expected_block_count
    assert codec.jpeg_decode(encoded, u, v, 50, image.shape).shape == image.shape


def test_constant_image_roundtrip():
    image = np.full((16, 16, 3), 128, dtype=np.uint8)
    encoded, u, v = codec.jpeg_encode(image, 100)
    decoded = codec.jpeg_decode(encoded, u, v, 100, image.shape)
    np.testing.assert_allclose(decoded.astype(float), image.astype(float), atol=1)


def test_high_quality_has_good_psnr(image):
    encoded, u, v = codec.jpeg_encode(image, 100)
    decoded = codec.jpeg_decode(encoded, u, v, 100, image.shape)
    assert calculate_psnr(image, decoded) > 25


def test_decoded_blocks_are_clipped():
    image = np.full((8, 8, 3), 128, dtype=np.uint8)
    encoded, u, v = codec.jpeg_encode(image, 50)
    block = np.full((8, 8), 300.0)
    block[0, 0] = -20

    with patch.object(codec.dct, "decode", return_value=block):
        decoded = codec.jpeg_decode(encoded, u, v, 50, image.shape)

    assert np.all(decoded[0, 0] == 0)
    assert np.all(decoded[1, 1] == 255)


@pytest.mark.xfail(reason="JPEG block count not validated")
def test_decode_rejects_missing_blocks():
    image = np.full((16, 16, 3), 128, dtype=np.uint8)
    encoded, u, v = codec.jpeg_encode(image, 50)
    with pytest.raises(ValueError):
        codec.jpeg_decode(encoded[:-1], u, v, 50, image.shape)
