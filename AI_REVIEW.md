# AI Review — Video Coding Seminar 1: Build Your Own JPEG

Conversation with ChatGPT. Interactive elements are represented in static Markdown; code examples and substantive responses are retained. The downloadable test script is a separate file, `test_first_seminar.py`.

## Prompt 1 — Code review

**User**

[https://github.com/polobrador/VideoCoding-PolJulia](https://github.com/polobrador/VideoCoding-PolJulia)

Hi! I am currently working on the last exercise of this Seminar for a subject on video coding. I am asked to review my code using AI. Could you review the code, explain if there are any inconsistencies or errors and provide main suggestions? Also, provide tests for each class and method.

**ChatGPT**

I'll check the repository, review the JPEG encoding and decoding logic, and prepare tests covering the individual functions and the complete pipeline.

# AI Code Review – Video Coding Seminar 1: Build Your Own JPEG

I have accessed your [GitHub repository](https://github.com/polobrador/VideoCoding-PolJulia) and reviewed the implementation in `first_seminar.py`, including the colour conversion, image resizing, zigzag scanning, DCT, quantization, run-length encoding, JPEG encoding and decoding, PSNR calculation and DWT.

Overall, the code is well structured for an introductory video coding seminar. The main stages of a simplified JPEG compression pipeline are correctly identified and implemented separately, making the code relatively easy to understand and test.

However, I have identified several numerical, conceptual and software implementation issues that could affect the quality, accuracy and reliability of the results.

## 1. Summary of the code review

| Component | Assessment | Main observation |
|---|---|---|
| `ColorTranslator` | Needs improvement | Inconsistent colour space conventions |
| Chroma and luma blurring | Correct | Should be encapsulated in a function |
| `resize()` | Needs improvement | Missing error handling |
| `resize_sws()` | Needs improvement | Explicitly specify the interpolation algorithm |
| `zigzag()` | Correct | Missing input validation |
| `inverse_zigzag()` | Correct | Missing input validation |
| `dct.quantization_matrix()` | Needs improvement | Invalid quality factors are not handled |
| `dct.encode()` | Needs improvement | Missing JPEG level shifting |
| `dct.decode()` | Needs improvement | Numerical reconstruction considerations |
| `rle_encode()` | Correct | Generic RLE rather than standard JPEG RLE |
| `rle_decode()` | Correct | Missing malformed input validation |
| `jpeg_encode()` | Needs improvement | Chrominance channels are not compressed |
| `jpeg_decode()` | Numerical error | Possible pixel overflow and truncation |
| `calculate_psnr()` | Needs improvement | Division by zero for identical images |
| `dwt.encode()` | Needs improvement | Quantization matrix dimension compatibility |
| `dwt.decode()` | Needs improvement | Reconstruction dimensions for odd-sized inputs |

## 2. Main inconsistencies and errors

### 2.1. Pixel overflow during JPEG decoding

**Priority: High**

In `jpeg_decode()`, the reconstructed luminance image is initialized as an unsigned 8-bit integer array:

```python
decoded_y = np.zeros((h, w), dtype=np.uint8)
```

The reconstructed blocks are then assigned directly:

```python
decoded_y[row:row + 8, col:col + 8] = block
```

The inverse DCT produces floating-point values that can fall outside the valid pixel range of 0–255, particularly after strong quantization.

Direct conversion to `uint8` can produce unexpected values.

| Reconstructed value | Possible current result | Desired result |
|---:|---:|---:|
| -10 | 246 | 0 |
| 0 | 0 | 0 |
| 127.8 | 127 | 128 |
| 255 | 255 | 255 |
| 260 | 4 | 255 |

This could introduce significant visual artefacts and incorrectly reduce the PSNR.

**Suggested correction:**

```python
block = np.clip(np.rint(block), 0, 255).astype(np.uint8)

decoded_y[row:row + 8, col:col + 8] = block
```

This is one of the most important corrections I would make before submitting the seminar.

### 2.2. Missing level shifting before applying the DCT

**Priority: High**

In standard JPEG compression, pixel values are shifted from the range 0–255 to approximately -128–127 before applying the DCT.

Level shifting centres the pixel values around zero without changing the original image information.

Your current implementation applies the DCT directly to the original pixel values. Although the transform is still mathematically valid, it is not fully consistent with conventional JPEG encoding.

At the beginning of `dct.encode()`, add:

```python
block = block.astype(np.float64) - 128.0
```

At the end of `dct.decode()`, replace the return statement with:

```python
return idct_coeffs + 128.0
```

The conversion to floating point before subtracting 128 is essential to avoid unsigned integer overflow.

### 2.3. Inconsistent colour space conversion

**Priority: Medium**

The equations implemented in `ColorTranslator` correspond to limited-range BT.601 YCbCr, whereas the JPEG pipeline uses OpenCV's `COLOR_BGR2YUV` and `COLOR_YUV2BGR`.

These are not equivalent transformations.

| Input colour (RGB) | Custom YCbCr result | OpenCV YUV result |
|---|---|---|
| Black | (16, 128, 128) | (0, 128, 128) |
| White | (235, 128, 128) | (255, 128, 128) |

This is not necessarily incorrect if the exercises are intended to be independent, but the distinction should be documented.

I recommend either consistently using the same colour conversion throughout the seminar or explicitly explaining the differences between YUV and YCbCr.

For the JPEG pipeline, a more conventional option would be:

```python
img_ycrcb = cv2.cvtColor(image, cv2.COLOR_BGR2YCrCb)
y, cr, cb = cv2.split(img_ycrcb)
```

And during decoding:

```python
img_ycrcb = cv2.merge([decoded_y, cr, cb])
image = cv2.cvtColor(img_ycrcb, cv2.COLOR_YCrCb2BGR)
```

Notice that OpenCV uses the channel order Y, Cr, Cb.

### 2.4. Chrominance channels are not compressed

**Priority: Medium — depending on the seminar requirements**

Your current JPEG encoder only compresses the luminance channel. The two chrominance channels are returned without compression.

```text
Input image
  Y -> 8x8 blocks -> DCT -> Quantization -> Zigzag -> RLE
  U -> Stored without compression
  V -> Stored without compression
```

This is a valid simplified approach for educational purposes. However, a complete JPEG encoder also compresses the chrominance components, often applying chroma subsampling such as 4:2:0.

If the seminar only requires luminance compression, keep your implementation and mention this limitation in the report.

### 2.5. The number of encoded symbols is not the compression ratio

**Priority: Medium**

If you use:

```python
len(encoded)
```

to measure the number of encoded symbols, the result actually represents the number of encoded 8×8 blocks, not the number of RLE symbols.

For a better estimate of the symbol count:

```python
symbol_count = sum(len(block) for block in encoded)
```

To count individual numerical values, including the run lengths:

```python
value_count = sum(
    2 if isinstance(symbol, list) else 1
    for block in encoded
    for symbol in block
)
```

Neither measurement represents the actual compressed file size in bytes. A real compression ratio would require defining a binary representation for the encoded coefficients and accounting for the chrominance data.

### 2.6. Division by zero in PSNR calculation

**Priority: Medium**

When the original and decoded images are identical, the Mean Squared Error (MSE) is zero.

Your implementation can consequently produce a division-by-zero warning.

The mathematically correct result is infinite PSNR.

```python
def calculate_psnr(original, decoded):
    if original.shape != decoded.shape:
        raise ValueError("Images must have the same shape")

    mse = np.mean(
        (original.astype(np.float64)
         - decoded.astype(np.float64)) ** 2
    )

    if mse == 0:
        return float("inf")

    return 10 * np.log10(255.0 ** 2 / mse)
```

### 2.7. Missing validation of the quantization quality factor

**Priority: Medium**

Your quantization scaling formula is correct for the intended quality range of 1 to 100.

However, the method does not validate its input:

- Quality 0 causes division by zero.
- Negative quality values produce meaningless matrices.
- Quality values greater than 100 are silently accepted.

Add the following at the beginning of `quantization_matrix()`:

```python
if not 1 <= quality <= 100:
    raise ValueError("Quality must be between 1 and 100")
```

Your implementation correctly uses the convention that a higher quality factor means less aggressive quantization.

The interactive quantization example used the following base matrix at quality 50:

```text
16 11 10 16 24 40 51 61
12 12 14 19 26 58 60 55
14 13 16 24 40 57 69 56
14 17 22 29 51 87 80 62
18 22 37 56 68 109 103 77
24 35 55 64 81 104 113 92
49 64 78 87 103 121 120 101
72 92 95 98 112 100 103 99
```

Scaling factor: `5000 / quality` for quality below 50; otherwise `200 - 2 * quality`. Each scaled element is rounded using `floor((value * scale + 50) / 100)` and clipped to 1–255. Lower quality produces stronger quantization, generally lower image quality and greater compression; higher quality produces weaker quantization.

### 2.8. DWT quantization matrix dimensions

**Priority: Medium**

When applying a single-level Haar DWT to an 8×8 block, the four resulting subbands have dimensions of 4×4 (LL, LH, HL, HH).

Therefore, if you pass the 8×8 quantization matrix generated by the DCT class directly to `dwt.encode()`, NumPy will raise a broadcasting error.

Your implementation works when using a scalar quantization factor or a compatible 4×4 matrix.

I recommend using a positive scalar for this exercise, or defining independent quantization matrices for each wavelet subband.

Also note that applying inverse DWT to an originally odd-sized block may produce an extra row or column. The original dimensions should be retained so the reconstructed image can be cropped when necessary.

### 2.9. FFmpeg execution and file handling

**Priority: High**

Both `resize()` and `resize_sws()` call FFmpeg without checking whether the operation was successful.

Furthermore, your notebook already contains a `KeyboardInterrupt` because FFmpeg asks for confirmation before overwriting an existing image.

I suggest modifying `resize_sws()` as follows:

```python
def resize_sws(image, output_dir, ratio):
    if ratio <= 0:
        raise ValueError("Ratio must be positive")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    subprocess.run([
        "ffmpeg",
        "-y",
        "-i", str(image),
        "-vf", f"scale=iw*{ratio}:ih*{ratio}:flags=lanczos",
        str(output_dir / f"resized_{ratio}_sws.jpeg")
    ], check=True)
```

The main improvements are:

- `-y`: automatically overwrites existing files.
- `check=True`: raises an exception when FFmpeg fails.
- `flags=lanczos`: explicitly selects the interpolation algorithm inside the scaling filter.
- Input validation prevents invalid resizing ratios.

Apply the same changes to `resize()`, without the Lanczos flag.

### 2.10. Problems when importing the Python module

**Priority: High**

Some instructions in `first_seminar.py` are executed automatically when the module is imported.

For example:

```python
image = cv2.imread(INPUT_IMAGE)
img_yuv = cv2.cvtColor(image, cv2.COLOR_BGR2YUV)
```

This means that importing a single function from your file may trigger image processing, file creation and FFmpeg execution.

Additionally, the input image is not included in the visible repository file listing. If the image is missing, importing the module will fail.

Move the experimental code into the notebook or protect it with:

```python
if __name__ == "__main__":
    # Image processing experiments
    # Function calls
```

You should also check whether the image was loaded successfully:

```python
image = cv2.imread(INPUT_IMAGE)

if image is None:
    raise FileNotFoundError(INPUT_IMAGE)
```

This modification is particularly important for running automated unit tests.

### 2.11. Run-length encoding is not standard JPEG RLE

Your RLE implementation correctly compresses consecutive repetitions of any numerical value.

However, conventional JPEG encoding focuses on consecutive zero-valued AC coefficients following zigzag scanning.

| Feature | Your implementation | Conventional JPEG |
|---|---|---|
| Repeated zeros | Compressed | Compressed |
| Repeated non-zero values | Compressed | Encoded individually |
| DC coefficient | Treated normally | Differential encoding |
| End-of-block marker | No | Yes |
| Entropy encoding | No | Yes |

Your implementation is perfectly reasonable if the exercise asks for generic RLE. I would not introduce the additional complexity of standard JPEG entropy coding unless explicitly required.

### 2.12. Class naming and static methods

The classes `dct` and `dwt` contain methods that do not use instance attributes. Therefore, these methods should be explicitly declared as static methods.

You have already done this correctly in `ColorTranslator`.

```python
class DCT:

    @staticmethod
    def encode(block, quantization_matrix):
        ...

    @staticmethod
    def decode(arr, quantization_matrix):
        ...
```

Python naming conventions also recommend using `DCT` and `DWT` as class names rather than `dct` and `dwt`.

This is a software quality improvement rather than a mathematical correction.

## 3. Unit tests for each class and function

I recommend using `pytest` together with NumPy's testing utilities.

These tests use synthetic images and matrices, meaning that you do not need to rely on external images for most of the tests.

Install pytest if necessary:

```bash
pip install pytest
```

Create a file named `test_first_seminar.py` in the root of your repository.

**Important:** Move the automatically executed experiments out of `first_seminar.py` before running these tests.

### 3.1. Imports

```python
import numpy as np
import pytest
import cv2
import shutil

from unittest.mock import patch

from first_seminar import (
    ColorTranslator,
    resize,
    resize_sws,
    zigzag,
    inverse_zigzag,
    dct,
    dwt,
    rle_encode,
    rle_decode,
    jpeg_encode,
    jpeg_decode,
    calculate_psnr
)
```

The following tests retain your existing class and function names so that they are compatible with your current implementation.

### 3.2. ColorTranslator

Test the forward transformation against known reference values and verify that the inverse transformation approximately reconstructs the original colour.

```python
class TestColorTranslator:

    def test_rgb_to_yuv_black(self):
        result = ColorTranslator.rgb_to_yuv((0, 0, 0))

        np.testing.assert_allclose(
            result, (16, 128, 128), atol=0.01
        )

    def test_rgb_to_yuv_white(self):
        result = ColorTranslator.rgb_to_yuv(
            (255, 255, 255)
        )

        np.testing.assert_allclose(
            result, (235, 128, 128), atol=0.1
        )

    def test_rgb_to_yuv_red(self):
        result = ColorTranslator.rgb_to_yuv(
            (255, 0, 0)
        )

        np.testing.assert_allclose(
            result, (81.535, 90.26, 239.945),
            atol=0.01
        )

    def test_yuv_to_rgb_black(self):
        result = ColorTranslator.yuv_to_rgb(
            (16, 128, 128)
        )

        np.testing.assert_allclose(
            result, (0, 0, 0), atol=0.01
        )

    @pytest.mark.parametrize("rgb", [
        (0, 0, 0),
        (255, 255, 255),
        (255, 0, 0),
        (0, 255, 0),
        (0, 0, 255),
        (222, 100, 32)
    ])
    def test_color_roundtrip(self, rgb):
        yuv = ColorTranslator.rgb_to_yuv(rgb)
        reconstructed = ColorTranslator.yuv_to_rgb(yuv)

        np.testing.assert_allclose(
            reconstructed, rgb, atol=1
        )
```

The tolerance is necessary because your colour transformation coefficients are rounded approximations.

### 3.3. Image resizing

These tests verify that FFmpeg is called with the appropriate arguments without actually executing the external program.

```python
def test_resize(tmp_path):
    with patch("first_seminar.subprocess.run") as mock:

        resize("input.jpeg", tmp_path, 0.5)

        mock.assert_called_once()

        command = mock.call_args.args[0]

        assert command[0] == "ffmpeg"
        assert "scale=iw*0.5:ih*0.5" in command
        assert command[-1].endswith("resized_0.5.jpeg")


def test_resize_sws(tmp_path):
    with patch("first_seminar.subprocess.run") as mock:

        resize_sws("input.jpeg", tmp_path, 0.25)

        mock.assert_called_once()

        command = mock.call_args.args[0]

        assert command[0] == "ffmpeg"
        assert "lanczos" in " ".join(command)
        assert command[-1].endswith(
            "resized_0.25_sws.jpeg"
        )
```

You can also test actual image resizing with FFmpeg installed:

```python
@pytest.mark.skipif(
    shutil.which("ffmpeg") is None,
    reason="FFmpeg is not installed"
)
@pytest.mark.parametrize("method,suffix", [
    (resize, ""),
    (resize_sws, "_sws")
])
def test_resize_dimensions(tmp_path, method, suffix):
    image = np.full((32, 48, 3), 128, dtype=np.uint8)

    path = tmp_path / "input.jpeg"
    assert cv2.imwrite(str(path), image)

    method(str(path), tmp_path, 0.5)

    output = tmp_path / f"resized_0.5{suffix}.jpeg"
    result = cv2.imread(str(output))

    assert result is not None
    assert result.shape == (16, 24, 3)
```

### 3.4. Zigzag and inverse zigzag

Expected zigzag scanning order for a sequential 8×8 matrix:

```text
0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5,
12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7, 14, 21, 28,
35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51,
58, 59, 52, 45, 38, 31, 39, 46, 53, 60, 61, 54, 47, 55, 62, 63
```

```python
class TestZigzag:

    def test_zigzag_order(self):
        matrix = np.arange(64).reshape(8, 8)
        result = zigzag(matrix)

        assert len(result) == 64

        assert result[:10] == [
            0, 1, 8, 16, 9, 2, 3, 10, 17, 24
        ]

        assert result[-1] == 63

    def test_zigzag_constant(self):
        matrix = np.full((8, 8), 5)

        assert zigzag(matrix) == [5] * 64

    def test_inverse_zigzag(self):
        result = inverse_zigzag(list(range(64)))

        assert result.shape == (8, 8)
        assert result[0, 0] == 0
        assert result[0, 1] == 1
        assert result[1, 0] == 2
        assert result[7, 7] == 63

    def test_roundtrip(self):
        matrix = np.arange(64).reshape(8, 8)

        reconstructed = inverse_zigzag(zigzag(matrix))

        np.testing.assert_array_equal(
            matrix, reconstructed
        )

    def test_random_roundtrip(self):
        rng = np.random.default_rng(42)
        matrix = rng.integers(-100, 100, (8, 8))

        np.testing.assert_array_equal(
            inverse_zigzag(zigzag(matrix)),
            matrix
        )
```

Zigzag scanning is a lossless operation. Therefore, the reconstructed matrix should be exactly equal to the original.

### 3.5. DCT class

The most useful tests for the DCT are quantization matrix validation, constant-block transformation and reconstruction.

```python
class TestDCT:

    def test_quantization_quality_50(self):
        matrix = dct.quantization_matrix(50)

        np.testing.assert_array_equal(
            matrix, dct.JPEG_LUMINANCE
        )

    def test_quantization_quality_100(self):
        matrix = dct.quantization_matrix(100)

        np.testing.assert_array_equal(
            matrix, np.ones((8, 8))
        )

    @pytest.mark.parametrize("quality", [
        1, 10, 25, 50, 75, 100
    ])
    def test_quantization_range(self, quality):
        matrix = dct.quantization_matrix(quality)

        assert matrix.shape == (8, 8)
        assert np.all(matrix >= 1)
        assert np.all(matrix <= 255)

    def test_quantization_quality_order(self):
        low_quality = dct.quantization_matrix(10)
        high_quality = dct.quantization_matrix(90)

        assert np.all(low_quality >= high_quality)

    def test_encode_constant_block(self):
        block = np.full((8, 8), 128.0)
        q_matrix = np.ones((8, 8))

        coefficients = dct.encode(block, q_matrix)

        assert coefficients.shape == (8, 8)

        # All AC coefficients must be zero.
        coefficients[0, 0] = 0

        np.testing.assert_allclose(
            coefficients, 0, atol=1e-8
        )

    def test_decode_constant_block(self):
        block = np.full((8, 8), 150.0)
        q_matrix = np.ones((8, 8))

        encoded = dct.encode(block, q_matrix)
        decoded = dct.decode(encoded, q_matrix)

        np.testing.assert_allclose(
            decoded, block, atol=1e-8
        )

    def test_random_block_roundtrip(self):
        rng = np.random.default_rng(42)
        block = rng.integers(0, 256, (8, 8))

        q_matrix = np.ones((8, 8))

        encoded = dct.encode(block, q_matrix)
        decoded = dct.decode(encoded, q_matrix)

        mse = np.mean((block - decoded) ** 2)

        assert mse <= 0.25 + 1e-8

    def test_quality_reconstruction(self):
        rng = np.random.default_rng(42)
        block = rng.integers(0, 256, (8, 8))

        q_low = dct.quantization_matrix(10)
        q_high = dct.quantization_matrix(100)

        low = dct.decode(dct.encode(block, q_low), q_low)
        high = dct.decode(dct.encode(block, q_high), q_high)

        mse_low = np.mean((block - low) ** 2)
        mse_high = np.mean((block - high) ** 2)

        assert mse_high <= mse_low
```

The DCT itself is reversible. Quantization is the stage responsible for information loss.

Even at quality 100, your implementation rounds the DCT coefficients, so an exact reconstruction of arbitrary images is not guaranteed.

After implementing level shifting, you can add this additional test:

```python
def test_dct_level_shift():
    block = np.full((8, 8), 128, dtype=np.uint8)
    q_matrix = np.ones((8, 8))

    encoded = dct.encode(block, q_matrix)

    np.testing.assert_allclose(encoded, 0)
```

This test should fail with the original implementation and pass after the suggested correction.

### 3.6. Run-length encoding and decoding

```python
class TestRLE:

    def test_encode_empty(self):
        assert rle_encode([]) == []

    def test_encode_single(self):
        assert rle_encode([5]) == [5]

    def test_encode_repeated(self):
        assert rle_encode([3, 3, 3]) == [[3, 3]]

    def test_encode_no_repetitions(self):
        assert rle_encode([1, 2, 3]) == [1, 2, 3]

    def test_encode_mixed(self):
        data = [1, 1, 1, 2, 3, 3, 0, 0, 0]

        expected = [[1, 3], 2, [3, 2], [0, 3]]

        assert rle_encode(data) == expected

    def test_encode_negative_values(self):
        assert rle_encode([-2, -2, 0]) == [
            [-2, 2], 0
        ]

    def test_decode_empty(self):
        assert rle_decode([]) == []

    def test_decode_mixed(self):
        encoded = [[1, 3], 2, [0, 4]]

        expected = [1, 1, 1, 2, 0, 0, 0, 0]

        assert rle_decode(encoded) == expected

    def test_roundtrip(self):
        data = [5, 5, 3, 0, 0, 0, -1, -1, 4]

        assert rle_decode(rle_encode(data)) == data

    def test_compression_of_zeros(self):
        data = [0] * 64

        encoded = rle_encode(data)

        assert encoded == [[0, 64]]
        assert rle_decode(encoded) == data
```

RLE is lossless. Decoding must always recover the exact original sequence.

### 3.7. JPEG encoding and decoding

These are integration tests because they verify that several independent components work together correctly.

```python
class TestJPEG:

    @pytest.fixture
    def image(self):
        rng = np.random.default_rng(42)

        return rng.integers(
            0, 256, (32, 32, 3), dtype=np.uint8
        )

    def test_encode_block_count(self, image):
        encoded, u, v = jpeg_encode(image, 50)

        assert len(encoded) == 16
        assert u.shape == (32, 32)
        assert v.shape == (32, 32)

    def test_encoded_block_length(self, image):
        encoded, u, v = jpeg_encode(image, 50)

        for block in encoded:
            assert len(rle_decode(block)) == 64

    def test_decode_dimensions(self, image):
        encoded, u, v = jpeg_encode(image, 50)

        decoded = jpeg_decode(
            encoded, u, v, 50, image.shape
        )

        assert decoded.shape == image.shape
        assert decoded.dtype == np.uint8

    @pytest.mark.parametrize("height,width", [
        (8, 8),
        (16, 24),
        (13, 19),
        (1, 1),
        (7, 9),
        (365, 547)
    ])
    def test_padding(self, height, width):
        image = np.full(
            (height, width, 3), 128, dtype=np.uint8
        )

        encoded, u, v = jpeg_encode(image, 50)

        expected_blocks = (
            ((height + 7) // 8) *
            ((width + 7) // 8)
        )

        assert len(encoded) == expected_blocks

        decoded = jpeg_decode(
            encoded, u, v, 50, image.shape
        )

        assert decoded.shape == image.shape

    def test_constant_image(self):
        image = np.full((16, 16, 3), 128, dtype=np.uint8)

        encoded, u, v = jpeg_encode(image, 100)

        decoded = jpeg_decode(
            encoded, u, v, 100, image.shape
        )

        np.testing.assert_allclose(
            decoded.astype(float),
            image.astype(float),
            atol=1
        )

    def test_high_quality_psnr(self, image):
        encoded, u, v = jpeg_encode(image, 100)

        decoded = jpeg_decode(
            encoded, u, v, 100, image.shape
        )

        assert calculate_psnr(image, decoded) > 25
```

Your current padding implementation is correct. It extends the luminance dimensions to multiples of eight and removes the padding before merging the three colour channels.

The tests explicitly include images whose dimensions are not divisible by eight, as well as images smaller than a single block.

**Additional regression test for pixel overflow**

This test specifically targets the decoding error identified earlier.

```python
def test_jpeg_decoder_clipping():
    image = np.full((8, 8, 3), 128, dtype=np.uint8)

    encoded, u, v = jpeg_encode(image, 50)

    invalid_block = np.full((8, 8), 300.0)
    invalid_block[0, 0] = -20.0

    with patch(
        "first_seminar.dct.decode",
        return_value=invalid_block
    ):
        decoded = jpeg_decode(
            encoded, u, v, 50, image.shape
        )

    assert np.all(decoded[0, 0] == 0)
    assert np.all(decoded[1, 1] == 255)
```

This test should fail with your current implementation and pass once clipping has been introduced.

### 3.8. PSNR

```python
class TestPSNR:

    def test_identical_images(self):
        image = np.zeros((8, 8), dtype=np.uint8)

        assert np.isinf(calculate_psnr(image, image))

    def test_maximum_difference(self):
        original = np.zeros((8, 8), dtype=np.uint8)
        decoded = np.full((8, 8), 255, dtype=np.uint8)

        assert calculate_psnr(original, decoded) == (
            pytest.approx(0.0)
        )

    def test_known_difference(self):
        original = np.zeros((8, 8), dtype=np.uint8)
        decoded = np.full((8, 8), 10, dtype=np.uint8)

        assert calculate_psnr(original, decoded) == (
            pytest.approx(28.1308, abs=0.001)
        )

    def test_symmetry(self):
        a = np.full((8, 8), 50, dtype=np.uint8)
        b = np.full((8, 8), 100, dtype=np.uint8)

        assert calculate_psnr(a, b) == (
            calculate_psnr(b, a)
        )
```

The known-difference test independently validates the PSNR formula rather than simply checking whether the output is positive.

### 3.9. DWT class

```python
class TestDWT:

    def test_encode_subband_dimensions(self):
        block = np.ones((8, 8))

        subbands, encoded = dwt.encode(block, 1)

        assert len(subbands) == 4

        for subband in subbands:
            assert subband.shape == (4, 4)

    def test_encode_constant_block(self):
        block = np.full((8, 8), 10.0)

        subbands, encoded = dwt.encode(block, 1)

        ll, lh, hl, hh = subbands

        np.testing.assert_allclose(ll, 20, atol=1e-8)
        np.testing.assert_allclose(lh, 0, atol=1e-8)
        np.testing.assert_allclose(hl, 0, atol=1e-8)
        np.testing.assert_allclose(hh, 0, atol=1e-8)

    def test_decode_constant_block(self):
        block = np.full((8, 8), 10.0)

        _, encoded = dwt.encode(block, 1)
        decoded = dwt.decode(encoded, 1)

        np.testing.assert_allclose(
            decoded, block, atol=1e-8
        )

    def test_decode_dimensions(self):
        block = np.ones((8, 8))

        _, encoded = dwt.encode(block, 1)
        decoded = dwt.decode(encoded, 1)

        assert decoded.shape == block.shape

    def test_random_roundtrip(self):
        rng = np.random.default_rng(42)
        block = rng.integers(0, 256, (8, 8))

        _, encoded = dwt.encode(block, 1)
        decoded = dwt.decode(encoded, 1)

        mse = np.mean((block - decoded) ** 2)

        assert mse <= 0.25 + 1e-8

    def test_quantization_effect(self):
        block = np.arange(64).reshape(8, 8)

        _, encoded_low = dwt.encode(block, 1)
        _, encoded_high = dwt.encode(block, 50)

        decoded_low = dwt.decode(encoded_low, 1)
        decoded_high = dwt.decode(encoded_high, 50)

        mse_low = np.mean((block - decoded_low) ** 2)
        mse_high = np.mean((block - decoded_high) ** 2)

        assert mse_low <= mse_high

    def test_quantization_matrix(self):
        block = np.full((8, 8), 10.0)
        q_matrix = np.ones((4, 4))

        _, encoded = dwt.encode(block, q_matrix)
        decoded = dwt.decode(encoded, q_matrix)

        np.testing.assert_allclose(
            decoded, block, atol=1e-8
        )
```

Notice that the DWT uses a quantization step rather than the JPEG quality factor convention. A larger DWT quantization step means greater information loss.

## 4. Additional tests after implementing input validation

The following tests describe desirable behaviour that your current implementation does not fully support.

```python
@pytest.mark.parametrize("quality", [-1, 0, 101])
def test_invalid_quality(quality):
    with pytest.raises(ValueError):
        dct.quantization_matrix(quality)


def test_invalid_psnr_dimensions():
    original = np.zeros((8, 8))
    decoded = np.zeros((1, 8))

    with pytest.raises(ValueError):
        calculate_psnr(original, decoded)


@pytest.mark.parametrize("ratio", [0, -0.5])
def test_invalid_resize_ratio(tmp_path, ratio):
    with pytest.raises(ValueError):
        resize("input.jpeg", tmp_path, ratio)


def test_invalid_zigzag_shape():
    with pytest.raises(ValueError):
        zigzag(np.zeros((4, 4)))


def test_invalid_inverse_zigzag_length():
    with pytest.raises(ValueError):
        inverse_zigzag([1, 2, 3])


def test_invalid_rle_count():
    with pytest.raises(ValueError):
        rle_decode([[5, -2]])


def test_missing_jpeg_blocks():
    image = np.full((16, 16, 3), 128, dtype=np.uint8)

    encoded, u, v = jpeg_encode(image, 50)

    with pytest.raises(ValueError):
        jpeg_decode(
            encoded[:-1], u, v, 50, image.shape
        )


def test_invalid_dwt_quantization():
    with pytest.raises(ValueError):
        dwt.encode(np.ones((8, 8)), 0)
```

The objective of these tests is to ensure that incorrect inputs produce meaningful exceptions instead of silently generating incorrect results.

## 5. How to run the tests

Your repository could be organized as follows:

```text
VideoCoding-PolJulia/
├── first_seminar.py
├── first_seminar.ipynb
├── test_first_seminar.py
├── requirements.txt
├── README.md
├── .gitignore
└── images/
    └── input.jpeg
```

Run the tests from the terminal:

```bash
python -m pytest -v
```

Or directly from your Jupyter Notebook:

```python
!python -m pytest -v
```

To obtain a code coverage report:

```bash
pip install pytest-cov
```

```bash
python -m pytest --cov=first_seminar --cov-report=term-missing
```

I would also add the following dependencies to `requirements.txt`:

```text
numpy
opencv-python
scipy
PyWavelets
Pillow
pytest
pytest-cov
```

FFmpeg must additionally be installed on the operating system.

## 6. Recommended experimental analysis

For a video coding subject, I would complement the functional tests with a quantitative comparison of different quality factors.

For each quality factor, measure PSNR, RLE symbol count, percentage of zero coefficients and execution time.

```python
import time

for quality in [1, 10, 25, 50, 75, 90, 100]:

    start = time.perf_counter()

    encoded, u, v = jpeg_encode(image, quality)

    decoded = jpeg_decode(
        encoded, u, v, quality, image.shape
    )

    elapsed = time.perf_counter() - start

    coefficients = [
        value
        for block in encoded
        for value in rle_decode(block)
    ]

    symbols = sum(len(block) for block in encoded)

    zero_percentage = (
        100 * np.count_nonzero(
            np.asarray(coefficients) == 0
        ) / len(coefficients)
    )

    psnr = calculate_psnr(image, decoded)

    print(
        f"Quality: {quality:3d} | "
        f"PSNR: {psnr:6.2f} dB | "
        f"Symbols: {symbols:6d} | "
        f"Zeros: {zero_percentage:5.1f}% | "
        f"Time: {elapsed:.4f}s"
    )
```

You should generally observe the following trends: as the JPEG quality factor increases, PSNR tends to increase and the percentage of zero coefficients tends to decrease. These are illustrative expected trends, not measured experimental results.

This would demonstrate your understanding of the trade-off between compression and reconstruction quality. Actual results will depend on the image content.

## 7. Main recommendations in order of priority

- [ ] High: Clip and round reconstructed pixels before converting to uint8.
- [ ] High: Introduce level shifting before DCT and reverse it after IDCT.
- [ ] High: Prevent experimental code from running when importing the module.
- [ ] High: Fix FFmpeg overwrite behaviour and error handling.
- [ ] Medium: Correct the calculation of encoded symbol count.
- [ ] Medium: Validate quality factors, matrix dimensions and other inputs.
- [ ] Medium: Handle infinite PSNR for identical images.
- [ ] Medium: Document the differences between YUV and YCbCr.
- [ ] Medium: Run automated unit and integration tests.
- [ ] Low: Improve class naming, static methods and documentation.

## 8. Overall conclusion

The implementation correctly demonstrates the fundamental concepts of image compression, including colour space conversion, frequency-domain transformations, quantization, zigzag scanning and run-length encoding.

The main weaknesses are related to numerical precision, input validation, reproducibility and differences between the simplified implementation and the actual JPEG standard.

For this seminar, I would prioritize correcting the numerical errors rather than attempting to implement a fully standard-compliant JPEG encoder. Your existing structure is a good foundation, and most of the recommended changes can be introduced without significantly increasing the complexity of the code.

**Review limitations:** I reviewed the publicly available Python source and inspected the notebook source, but I have not executed the repository or the proposed test suite. The tests are designed from the implementation and mathematical expectations; they are not reported as having passed. I have also distinguished actual implementation errors from optional improvements that may go beyond the seminar requirements.

---

## Prompt 2 — DCT level shifting

**User**

About **2.2. Missing level shifting before applying the DCT, what happens if there is no shifting**

**ChatGPT**

If you do not apply level shifting before the DCT, **the DCT and inverse DCT still work correctly**, but the DC coefficient will be significantly larger, and your implementation will differ from the JPEG standard.

### 1. What does level shifting do?

In an 8-bit image, pixel values range from 0 to 255. JPEG subtracts 128 from every pixel before applying the DCT.

```text
Without level shifting: 0 ... 128 ... 255
Subtract 128:           -128 ... 0 ... 127
```

This centres the available pixel range around zero.

### 2. How does it affect the DCT coefficients?

The DCT separates the image information into two types of coefficients:

- **DC coefficient:** represents the average intensity of the block.
- **AC coefficients:** represent spatial variations, such as edges, textures and details.

Subtracting a constant from every pixel **only affects the DC coefficient. All AC coefficients remain exactly the same**, apart from possible floating-point precision differences.

Consider an 8×8 block where every pixel has a value of 150.

| Without shifting | With shifting |
|---|---|
| DC = 8 × 150 = 1200 | DC = 8 × (150 − 128) = 176 |
| All AC coefficients = 0 | All AC coefficients = 0 |

The difference between the DC coefficients is always 1024 for an orthonormal 8×8 DCT.

### 3. What are the actual consequences?

| Aspect | Without level shifting |
|---|---|
| DCT calculation | Still correct |
| Inverse DCT reconstruction | Still correct |
| AC coefficients | Unchanged |
| DC coefficient | Increased by 1024 |
| Compression efficiency | Potentially affected, depending on the encoding method |
| PSNR | May change due to DC quantization |
| JPEG standard compliance | Not compliant |

In standard JPEG, DC coefficients are encoded differentially between consecutive blocks, so the constant offset cancels out in most DC differences. Consequently, level shifting does not necessarily produce a significant compression improvement by itself.

In your simplified implementation, which uses generic RLE, the difference in compression efficiency may be negligible.

### 4. How to test this yourself

You can demonstrate the effect using a simple experiment:

```python
import numpy as np
import cv2

block = np.arange(64, dtype=np.float64).reshape(8, 8)

# DCT without level shifting
dct_original = cv2.dct(block)

# DCT with level shifting
dct_shifted = cv2.dct(block - 128)

print("Original DC:", dct_original[0, 0])
print("Shifted DC:", dct_shifted[0, 0])

print("Difference:")
print(np.round(dct_original - dct_shifted, 6))
```

Expected difference matrix:

```text
[[1024.    0.    0.    0.    0.    0.    0.    0.]
 [   0.    0.    0.    0.    0.    0.    0.    0.]
 [   0.    0.    0.    0.    0.    0.    0.    0.]
 ...
 [   0.    0.    0.    0.    0.    0.    0.    0.]]
```

### 5. Is it necessary for your seminar?

I would revise my previous assessment from high priority to **medium priority**.

Not applying level shifting is not a mathematical error in your implementation. Your encoder and decoder can work perfectly without it.

However, since the seminar is called *Build Your Own JPEG*, I would recommend implementing it to better reproduce the conventional JPEG compression pipeline.

Remember that if you subtract 128 before the DCT, you must also add 128 after the inverse DCT. Otherwise, the reconstructed image will have an incorrect brightness.

---

## Prompt 3 — Encoding efficiency with level shifting

**User**

so, If there is a shift, the encoding will be better as the value to encode is smaller?

**ChatGPT**

Yes, **potentially, but it depends on the encoding method.**

By applying level shifting, you reduce the maximum absolute value of the DC coefficient:

| | Without shifting | With shifting |
|---|---:|---:|
| Pixel range | 0 to 255 | −128 to 127 |
| DC coefficient range | 0 to 2040 | −1024 to 1016 |
| Maximum bits for magnitude | 11 bits | 10 bits |
| AC coefficients | Unchanged | Unchanged |

If the encoding method uses fewer bits to represent smaller magnitudes, this can improve encoding efficiency.

**However, in your implementation, you use Run-Length Encoding (RLE).** RLE compresses consecutive repetitions of values, regardless of their magnitude.

For example, consider these two sequences:

```python
# Without level shifting
[1200, 0, 0, 0, 0, 0, 0, 0]

# With level shifting
[176, 0, 0, 0, 0, 0, 0, 0]
```

After RLE:

```python
# Without level shifting
[1200, [0, 7]]

# With level shifting
[176, [0, 7]]
```

Both contain the same number of encoded symbols.

If you subsequently implemented an entropy encoding technique that efficiently represents smaller magnitudes, you could benefit from level shifting, although standard JPEG's differential DC encoding largely cancels the constant offset between blocks.

**In conclusion:** level shifting reduces the dynamic range of the DC coefficient, but it does not necessarily improve the compression efficiency of your current implementation. Its main benefit in your exercise is making the algorithm more consistent with the JPEG standard.

---

## Prompt 4 — DWT quantization matrices

**User**

about 2.8. DWT quantization matrix dimensions, what quantization matrices should i use? Are there any standard ones?

**ChatGPT**

Unlike the DCT in JPEG, **there is no universal standard quantization matrix for the DWT**. The appropriate quantization depends on the wavelet used, the decomposition level and the importance of each frequency subband.

JPEG 2000, which uses DWT instead of DCT, generally assigns quantization step sizes to individual subbands rather than using a fixed 8×8 quantization matrix like conventional JPEG.

### 1. Understanding the DWT subbands

When you apply a single-level Haar DWT to an 8×8 block, you obtain four 4×4 subbands.

| Subband | Information | Suggested quantization |
|---|---|---|
| LL | Low-frequency approximation | Weak |
| LH | Directional details | Moderate |
| HL | Directional details | Moderate |
| HH | High-frequency diagonal details | Strong |

The general idea is to preserve the approximation coefficients more accurately while allowing greater information loss in the detail subbands.

### 2. Which quantization values should you use?

For your seminar, I would recommend starting with four scalar quantization steps, one for each subband:

| LL | LH |
|---:|---:|
| 4 | 8 |
| **HL** | **HH** |
| 8 | 16 |

In Python:

```python
Q_LL = 4
Q_LH = 8
Q_HL = 8
Q_HH = 16
```

These are experimental values, not standardized ones.

There is no need to create four 4×4 matrices because NumPy can divide every coefficient in each subband by a scalar.

This also makes more conceptual sense than using the JPEG DCT quantization matrix. In DCT, the position of a coefficient represents a spatial frequency. In DWT, the subband represents the frequency range and the position within that subband represents spatial location.

### 3. How to implement it in your DWT class

You can adapt your existing class as follows:

```python
class dwt:

    @staticmethod
    def encode(block, q_factor):

        LL, (LH, HL, HH) = pywt.dwt2(block, "haar")

        Q_LL = 4 * q_factor
        Q_LH = 8 * q_factor
        Q_HL = 8 * q_factor
        Q_HH = 16 * q_factor

        subbands = [LL, LH, HL, HH]

        encoded = [
            np.round(LL / Q_LL).astype(int),
            np.round(LH / Q_LH).astype(int),
            np.round(HL / Q_HL).astype(int),
            np.round(HH / Q_HH).astype(int)
        ]

        return subbands, encoded

    @staticmethod
    def decode(encoded, q_factor):

        LL, LH, HL, HH = encoded

        LL = LL * (4 * q_factor)
        LH = LH * (8 * q_factor)
        HL = HL * (8 * q_factor)
        HH = HH * (16 * q_factor)

        return pywt.idwt2(
            (LL, (LH, HL, HH)), "haar"
        )
```

Make sure that `q_factor` is strictly positive.

### 4. Adjusting the compression level

You can use `q_factor` to control the quantization strength across all four subbands.

| q_factor | LL | LH | HL | HH | Expected information loss |
|---:|---:|---:|---:|---:|---|
| 0.25 | 1 | 2 | 2 | 4 | Low |
| 0.5 | 2 | 4 | 4 | 8 | Low |
| 1 | 4 | 8 | 8 | 16 | Moderate |
| 2 | 8 | 16 | 16 | 32 | High |
| 4 | 16 | 32 | 32 | 64 | Very high |

Illustrative quantization strength, not measured image quality.

Notice that this convention is the opposite of your JPEG quality factor: increasing the DWT quantization factor generally reduces image quality and increases the potential for compression.

### 5. What does the JPEG 2000 standard actually use?

The official JPEG 2000 standard (ISO/IEC 15444-1 / ITU-T T.800) defines two main wavelet approaches.

| Feature | Lossless JPEG 2000 | Lossy JPEG 2000 |
|---|---|---|
| Wavelet | Reversible 5/3 | Irreversible 9/7 |
| Quantization | Step size of 1 | Configurable per subband |
| Fixed quantization matrix | No | No |
| Exact reconstruction | Yes | Not guaranteed |

The standard explicitly leaves the selection of lossy quantization step sizes to the encoder.

Your Haar implementation is therefore a simplified educational approach inspired by wavelet-based image compression, rather than a standard JPEG 2000 implementation.

### 6. My recommendation for your seminar

I would compare three approaches experimentally:

| Approach | LL | LH | HL | HH |
|---|---:|---:|---:|---:|
| Uniform quantization | 8 | 8 | 8 | 8 |
| Weighted quantization | 4 | 8 | 8 | 16 |
| Aggressive weighted quantization | 4 | 16 | 16 | 32 |

For each approach, measure:

- PSNR.
- Percentage of zero coefficients.
- Number of RLE symbols.
- Visual reconstruction quality.

**The weighted quantization approach is the one I would recommend as a starting point.** It demonstrates how the DWT allows you to treat different frequency subbands independently.

However, the proposed values are heuristic and have not been optimized or experimentally validated against your images. Comparing the three approaches would allow you to justify your final choice scientifically in the seminar.

---

## Prompt 5 — Complete Python test script

**User**

about 3. Unit tests for each class and function, can you provide the python script with all the tests?

**ChatGPT**

I'll consolidate the tests into a single downloadable pytest script, separating tests for the current implementation from those requiring the recommended fixes.

I've created a single Python script containing all the unit tests, integration tests and additional validation tests from the code review.

File: [`test_first_seminar.py`](test_first_seminar.py) — Python, pytest, 13 KB.

### 1. Test coverage

The script covers all the classes and functions in your current `first_seminar.py`.

| Class or function | Tests included |
|---|---|
| `ColorTranslator.rgb_to_yuv()` | Reference colours and accuracy |
| `ColorTranslator.yuv_to_rgb()` | Inverse transformation and roundtrip |
| Chroma and luma blurring | Constant image preservation |
| `resize()` | FFmpeg command and output dimensions |
| `resize_sws()` | Lanczos interpolation and output dimensions |
| `zigzag()` | Scanning order and consistency |
| `inverse_zigzag()` | Reconstruction and dimensions |
| `dct.quantization_matrix()` | Quality factors and matrix values |
| `dct.encode()` | DC and AC coefficients, level shifting |
| `dct.decode()` | Reconstruction accuracy |
| `rle_encode()` | Repetitions, zeros, negative values and empty inputs |
| `rle_decode()` | Decoding and lossless reconstruction |
| `jpeg_encode()` | Block generation and padding |
| `jpeg_decode()` | Reconstruction, clipping and image dimensions |
| `calculate_psnr()` | Mathematical accuracy and boundary cases |
| `dwt.encode()` | Subbands, dimensions and quantization |
| `dwt.decode()` | Reconstruction and quantization error |

### 2. How to use it

Place the downloaded file in the same directory as `first_seminar.py`.

```text
VideoCoding-PolJulia/
├── first_seminar.py
├── first_seminar.ipynb
├── test_first_seminar.py
└── images/
```

Install pytest:

```bash
pip install pytest
```

Run all the tests:

```bash
python -m pytest test_first_seminar.py -v
```

Alternatively, execute them directly from your Jupyter Notebook:

```python
!python -m pytest test_first_seminar.py -v
```

### 3. Understanding the test results

| Result | Meaning |
|---|---|
| PASSED | The implementation behaves as expected. |
| FAILED | A test has detected an unexpected problem. |
| XFAIL | An expected failure related to a known issue or proposed improvement. |
| XPASS | A previously expected failure now passes. |
| SKIPPED | A test could not run, for example because FFmpeg is unavailable. |

I have marked the tests related to the proposed improvements with `@pytest.mark.xfail`. This allows you to distinguish existing problems from unexpected errors.

For example:

```python
@pytest.mark.xfail(
    reason="Decoder does not yet clip reconstructed pixels"
)
def test_clipping(self, seminar):
    ...
```

Once you correct the corresponding issue, you can remove the `xfail` decorator.

### 4. Additional considerations

I have adapted the script to your current GitHub source, including:

- Preventing the experimental code from modifying image files when importing the module.
- Using reproducible synthetic images instead of requiring external images.
- Supporting DCT implementations both with and without level shifting.
- Testing the original DWT coefficient structure and quantization parameters.

**Verification:** I have checked the Python script's syntax successfully. However, I could not clone the GitHub repository into my execution environment, so I have not executed the complete test suite. The script targets your currently published implementation, rather than the proposed modified DWT class with separate subband quantization steps.

---

## Prompt 6 — Export conversation

**User**

now, can you create a .md file called **AI_REVIEW.md with all the prompts and answers in this conversation?**

**ChatGPT**

I'll format the conversation as a Markdown transcript, preserving the prompts, explanations and code examples. Interactive diagrams and controls will be represented as static text or tables.

The conversation has been exported to `AI_REVIEW.md`.

---

**Export note:** This transcript preserves the conversation's original technical claims, including later refinements to earlier recommendations. It does not independently revalidate those claims. Interactive figures and controls are converted to text or tables, and chat-specific citation markers are not reproduced as live references. Repository source: <https://github.com/polobrador/VideoCoding-PolJulia>. The original responses also referenced the JPEG 2000 standard (ISO/IEC 15444-1 / ITU-T T.800).
