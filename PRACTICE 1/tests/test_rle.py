import numpy as np
import pytest

from services.jpeg.rle import rle_decode, rle_encode


@pytest.mark.parametrize("data, expected", [
    ([], []),
    ([5], [5]),
    ([3, 3, 3], [3, 3, 3]),
    ([1, 2, 3], [1, 2, 3]),
    ([1, 1, 1, 2, 3, 3, 0, 0, 0], [1, 1, 1, 2, 3, 3, [0, 3]]),
    ([-2, -2, 0], [-2, -2, 0]),
    ([0] * 64, [[0, 64]]),
])
def test_encode(data, expected):
    assert rle_encode(data) == expected


@pytest.mark.parametrize("encoded, expected", [
    ([], []),
    ([[1, 3], 2, [0, 4]], [1, 1, 1, 2, 0, 0, 0, 0]),
    ([[0, 64]], [0] * 64),
])
def test_decode(encoded, expected):
    assert rle_decode(encoded) == expected


def test_roundtrip():
    data = np.random.default_rng(42).integers(-3, 4, 1000).tolist()
    assert rle_decode(rle_encode(data)) == data


@pytest.mark.xfail(reason="RLE count not validated")
def test_decode_rejects_negative_count():
    with pytest.raises(ValueError):
        rle_decode([[5, -2]])
