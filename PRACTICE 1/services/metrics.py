import numpy as np

def calculate_psnr(original, decoded):
    if original.shape != decoded.shape:
        raise ValueError("Images must have the same shape")

    mse = np.mean(
        (original.astype(np.float64) - decoded.astype(np.float64)) ** 2
    )
    if mse == 0:
       return float("inf")          #Added in ex.10

    return 10 * np.log10((255.0 ** 2) / mse)