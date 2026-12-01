import numpy as np
import pytest

from services.jpeg.dct import dct, inverse_zigzag, zigzag


def test_zigzag_order():
    expected = [
        0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5,
        12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7, 14, 21, 28,
        35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51,
        58, 59, 52, 45, 38, 31, 39, 46, 53, 60, 61, 54, 47, 55, 62, 63,
    ]
    assert zigzag(np.arange(64).reshape(8, 8)) == expected


def test_zigzag_constant():
    assert zigzag(np.full((8, 8), 5)) == [5] * 64


def test_inverse_zigzag():
    result = inverse_zigzag(list(range(64)))
    assert result.shape == (8, 8)
    assert (result[0, 0], result[0, 1], result[1, 0], result[7, 7]) == (0, 1, 2, 63)


def test_zigzag_roundtrip():
    block = np.random.default_rng(42).integers(-100, 100, (8, 8))
    np.testing.assert_array_equal(inverse_zigzag(zigzag(block)), block)


def test_quality_50_uses_luminance_matrix():
    np.testing.assert_array_equal(dct.quantization_matrix(50), dct.JPEG_LUMINANCE)


def test_quality_100_uses_unit_matrix():
    np.testing.assert_array_equal(dct.quantization_matrix(100), np.ones((8, 8)))


@pytest.mark.parametrize("quality", [1, 10, 25, 50, 75, 100])
def test_quantization_range(quality):
    matrix = dct.quantization_matrix(quality)
    assert matrix.shape == (8, 8)
    assert np.all((matrix >= 1) & (matrix <= 255))


def test_lower_quality_uses_larger_steps():
    assert np.all(dct.quantization_matrix(10) >= dct.quantization_matrix(90))


def test_constant_encode():
    encoded = dct.encode(np.full((8, 8), 150.0), np.ones((8, 8)))
    assert encoded.shape == (8, 8)
    assert encoded[0, 0] in (1200, 176)
    np.testing.assert_allclose(encoded.ravel()[1:], 0, atol=1e-8)


def test_constant_decode():
    block = np.full((8, 8), 150.0)
    quantization_matrix = np.ones((8, 8))
    np.testing.assert_allclose(
        dct.decode(dct.encode(block, quantization_matrix), quantization_matrix),
        block,
        atol=1e-8,
    )


def test_random_roundtrip():
    block = np.random.default_rng(42).integers(0, 256, (8, 8))
    quantization_matrix = np.ones((8, 8))
    decoded = dct.decode(dct.encode(block, quantization_matrix), quantization_matrix)
    assert np.mean((block - decoded) ** 2) <= 0.25 + 1e-8


def test_higher_quality_reconstructs_better():
    block = np.random.default_rng(42).integers(0, 256, (8, 8))

    def mse(quality):
        matrix = dct.quantization_matrix(quality)
        decoded = dct.decode(dct.encode(block, matrix), matrix)
        return np.mean((block - decoded) ** 2)

    assert mse(100) <= mse(10)


@pytest.mark.xfail(reason="Optional JPEG level shifting not yet implemented")
def test_level_shift():
    np.testing.assert_allclose(
        dct.encode(np.full((8, 8), 128, dtype=np.uint8), np.ones((8, 8))),
        0,
    )


@pytest.mark.parametrize("quality", [-1, 0, 101])
def test_invalid_quality(quality):
    with pytest.raises(ValueError):
        dct.quantization_matrix(quality)


@pytest.mark.xfail(reason="Zigzag shape not explicitly validated")
def test_zigzag_rejects_non_8_by_8_input():
    with pytest.raises(ValueError):
        zigzag(np.zeros((4, 4)))


def test_inverse_zigzag_rejects_invalid_length():
    with pytest.raises(ValueError):
        inverse_zigzag([1, 2, 3])
