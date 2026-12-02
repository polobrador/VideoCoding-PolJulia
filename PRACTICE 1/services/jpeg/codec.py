import cv2
import numpy as np
from .dct import dct, zigzag, inverse_zigzag
from .rle import rle_encode, rle_decode

def jpeg_encode(image, q_factor):
    img_yuv = cv2.cvtColor(image, cv2.COLOR_BGR2YCrCb)
    y, Cr, Cb = cv2.split(img_yuv)
    
    # Pad the luminance channel to multiples of 8 to account for shape
    h, w = y.shape
    y = np.pad(y, ((0, -h % 8), (0, -w % 8)), mode="edge")

    a, b = y.shape
    blocks = []

    for i in range(0, a, 8):
        for j in range(0, b, 8):
            x = y[i:i+8, j:j+8]
            blocks.append(x)

    encoded = []
    q_matrix = dct.quantization_matrix(q_factor)
    for item in blocks:
        quantizied_coeffs = dct.encode(item, q_matrix)
        ordered = zigzag(quantizied_coeffs)
        rle = rle_encode(ordered)
        encoded.append(rle)

    return encoded, Cr, Cb

def jpeg_decode(encoded, Cr, Cb, q_factor, image_shape):
    height, width = image_shape[:2]

    h = height + (-height % 8)
    w = width + (-width % 8)

    expected_blocks = (h // 8) * (w // 8)
    if len(encoded) != expected_blocks:
        raise ValueError(f"Expected {expected_blocks} encoded blocks, got {len(encoded)}")

    blocks_per_row = w // 8
    q_matrix = dct.quantization_matrix(q_factor)
    index = 0
    decoded_y = np.zeros((h, w), dtype=np.uint8)
    for item in encoded:
        rle = rle_decode(item)
        ordered = inverse_zigzag(rle)
        block = dct.decode(ordered, q_matrix)
        row = (index // blocks_per_row) * 8
        col = (index % blocks_per_row) * 8
        block = np.clip(np.rint(block), 0, 255).astype(np.uint8)        #Added in ex. 10
        decoded_y[row:row + 8, col:col + 8] = block
        index += 1

     # Remove padding
     
    decoded_y = decoded_y[:height, :width]


    img_yuv = cv2.merge([decoded_y, Cr, Cb])
    image = cv2.cvtColor(img_yuv, cv2.COLOR_YCrCb2BGR)
    return image    
