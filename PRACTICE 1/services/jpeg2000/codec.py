import cv2
import numpy as np

from services.jpeg.rle import rle_decode, rle_encode
from .dwt import dwt


def jpeg2000_encode(image, q_factor):
    img_yuv = cv2.cvtColor(image, cv2.COLOR_BGR2YCrCb)
    y, Cr, Cb = cv2.split(img_yuv)

    height, width = y.shape
    y = np.pad(y, ((0, height % 2), (0, width % 2)), mode="edge")

    subbands, quantized_subbands = dwt.encode(y, q_factor)
    encoded = [
        rle_encode(band.flatten().tolist())
        for band in quantized_subbands
    ]
    return encoded, Cr, Cb


def jpeg2000_decode(encoded, Cr, Cb, q_factor, image_shape):
    height, width = image_shape[:2]
    subband_shape = ((height + 1) // 2, (width + 1) // 2)
    quantized_subbands = [
        np.asarray(rle_decode(band), dtype=int).reshape(subband_shape)
        for band in encoded
    ]

    decoded_y = dwt.decode(quantized_subbands, q_factor)
    decoded_y = np.clip(np.rint(decoded_y[:height, :width]), 0, 255).astype(np.uint8)

    img_yuv = cv2.merge([decoded_y, Cr, Cb])
    return cv2.cvtColor(img_yuv, cv2.COLOR_YCrCb2BGR)
