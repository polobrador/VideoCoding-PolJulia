import numpy as np
from skimage.metrics import structural_similarity


def calculate_psnr(original, decoded):
    if original.shape != decoded.shape:
        raise ValueError("Images must have the same shape")

    mse = np.mean(
        (original.astype(np.float64) - decoded.astype(np.float64)) ** 2
    )
    if mse == 0:
       return float("inf")          #Added in ex.10

    return 10 * np.log10((255.0 ** 2) / mse)


def calculate_ssim(original: np.ndarray, reconstructed: np.ndarray) -> float:
    """Compute mean SSIM between two images with matching shape and uint8/float values."""
    if original.shape != reconstructed.shape:
        raise ValueError(
            f"Shape mismatch for SSIM: original {original.shape} vs reconstructed {reconstructed.shape}"
        )

    if original.ndim == 3 and original.shape[2] in (1, 3, 4):
        channel_axis = 2
        win_size = min(7, original.shape[0], original.shape[1])
        if win_size % 2 == 0:
            win_size -= 1
        score = structural_similarity(
            original,
            reconstructed,
            channel_axis=channel_axis,
            win_size=win_size if win_size >= 3 else None,
            data_range=255 if np.issubdtype(original.dtype, np.integer) else 1.0,
        )
    else:
        win_size = min(7, original.shape[0], original.shape[1])
        if win_size % 2 == 0:
            win_size -= 1
        score = structural_similarity(
            original,
            reconstructed,
            win_size=win_size if win_size >= 3 else None,
            data_range=255 if np.issubdtype(original.dtype, np.integer) else 1.0,
        )

    return float(score)