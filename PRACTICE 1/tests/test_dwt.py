import numpy as np
import pytest

from services.dwt import dwt


def test_encode_dimensions():
    subbands, encoded = dwt.encode(np.ones((8, 8)), 1)
    assert len(subbands) == 4
    assert all(band.shape == (4, 4) for band in subbands)
    assert len(encoded) == 4
    assert all(band.shape == (4, 4) for band in encoded)


def test_constant_encode():
    subbands, _ = dwt.encode(np.full((8, 8), 10.0), 1)
    np.testing.assert_allclose(subbands[0], 20, atol=1e-8)
    np.testing.assert_allclose(subbands[1:], 0, atol=1e-8)


@pytest.mark.parametrize("quantization", [1, np.ones((4, 4))], ids=["scalar", "matrix"])
def test_constant_decode(quantization):
    block = np.full((8, 8), 10.0)
    _, encoded = dwt.encode(block, quantization)
    decoded = dwt.decode(encoded, quantization)
    assert decoded.shape == block.shape
    np.testing.assert_allclose(decoded, block, atol=1e-8)


def test_random_roundtrip_error_is_bounded():
    block = np.random.default_rng(42).integers(0, 256, (8, 8))
    quantization = 1
    _, encoded = dwt.encode(block, quantization)
    decoded = dwt.decode(encoded, quantization)
    steps = np.array([4, 8, 8, 16]) * quantization
    max_mse = np.mean((steps / 2) ** 2)
    assert decoded.shape == block.shape
    assert np.mean((block - decoded) ** 2) <= max_mse + 1e-8


def test_higher_quality_reconstructs_better():
    block = np.arange(64).reshape(8, 8)

    def mse(quantization):
        _, encoded = dwt.encode(block, quantization)
        return np.mean((block - dwt.decode(encoded, quantization)) ** 2)

    assert mse(1) <= mse(50)


@pytest.mark.xfail(reason="DWT quantization step not validated")
def test_zero_quantization_is_rejected():
    with np.errstate(divide="ignore", invalid="ignore"):
        with pytest.raises(ValueError):
            dwt.encode(np.ones((8, 8)), 0)
