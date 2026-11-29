# This file contains the main code and functions developed throughout the seminar.
# The code used to complete the report can be found in first_seminar.ipynb,
# where the procedures followed to solve each task are reflected in the implementation.

import cv2
import numpy as np
import pywt
import scipy
import subprocess
from pathlib import Path


#EXERCISE 2:
class ColorTranslator:
    @staticmethod
    def rgb_to_yuv(rgb_color):
        r = rgb_color[0]
        g = rgb_color[1]
        b = rgb_color[2]

        Y = 0.257*r + 0.504*g + 0.098*b + 16
        Cb = -0.148 * r - 0.291 * g + 0.439 * b + 128
        Cr = 0.439 * r - 0.368 * g - 0.071 * b + 128

        return (Y, Cb, Cr)

    @staticmethod
    def yuv_to_rgb(yuv_color):
        y = yuv_color[0]
        u = yuv_color[1]
        v = yuv_color[2]

        b = 1.164 * (y - 16) + 2.018 * (u - 128)
        g = 1.164 * (y - 16) - 0.813 * (v - 128) - 0.391 * (u - 128)
        r = 1.164 * (y - 16) + 1.596 * (v - 128)
        return (r,g,b)


#EXERCISE 3:
INPUT_IMAGE = "images/input.jpeg"
OUTPUT_DIR = Path("images")

OUTPUT_DIR.mkdir(exist_ok=True)

image = cv2.imread(INPUT_IMAGE)

img_yuv = cv2.cvtColor(image, cv2.COLOR_BGR2YUV)
y, u, v = cv2.split(img_yuv) 
U_blur = cv2.GaussianBlur(u, (0, 0), sigmaX=15)
V_blur = cv2.GaussianBlur(v, (0, 0), sigmaX=15)
Y_blur = cv2.GaussianBlur(y, (0, 0), sigmaX=15)

chroma_blurred = cv2.merge([y, U_blur, V_blur])
luma_blurred = cv2.merge([Y_blur, u, v])

chroma_result = cv2.cvtColor(chroma_blurred, cv2.COLOR_YUV2BGR)
luma_result = cv2.cvtColor(luma_blurred, cv2.COLOR_YUV2BGR)


cv2.imwrite(str(OUTPUT_DIR / "chroma_blurred.jpeg"), chroma_result)
cv2.imwrite(str(OUTPUT_DIR / "luma_blurred.jpeg"), luma_result)



#EXERCISE 4:
def resize(image, output_dir, ratio):

  subprocess.run(["ffmpeg", "-i", image, "-vf", f"scale=iw*{ratio}:ih*{ratio}", str(output_dir / f"resized_{ratio}.jpeg")])

resize("images/input.jpeg", Path("images"), 0.5)
resize("images/input.jpeg", Path("images"), 0.25)
resize("images/input.jpeg", Path("images"), 0.125)

def resize_sws(image, output_dir, ratio):

  subprocess.run(["ffmpeg", "-i", image, "-vf", f"scale=iw*{ratio}:ih*{ratio}", "-sws_flags", "lanczos", str(output_dir / f"resized_{ratio}_sws.jpeg")])

resize_sws("images/input.jpeg", Path("images"), 0.5)
resize_sws("images/input.jpeg", Path("images"), 0.25)
resize_sws("images/input.jpeg", Path("images"), 0.125)


#EXERCISE 5:
ZIGZAG_ORDER = [
    0, 1, 8, 16, 9, 2, 3, 10,
    17, 24, 32, 25, 18, 11, 4, 5,
    12, 19, 26, 33, 40, 48, 41, 34,
    27, 20, 13, 6, 7, 14, 21, 28,
    35, 42, 49, 56, 57, 50, 43, 36,
    29, 22, 15, 23, 30, 37, 44, 51,
    58, 59, 52, 45, 38, 31, 39, 46,
    53, 60, 61, 54, 47, 55, 62, 63
    ]

def zigzag(matrix):    
    return matrix.flatten()[ZIGZAG_ORDER].tolist()

def inverse_zigzag(arr):
    block = np.zeros(64)
    block[ZIGZAG_ORDER] = arr
    return block.reshape(8, 8)


#EXERCISE 6:
class dct:
    JPEG_LUMINANCE = np.array([
    [16, 11, 10, 16, 24, 40, 51, 61],
    [12, 12, 14, 19, 26, 58, 60, 55],
    [14, 13, 16, 24, 40, 57, 69, 56],
    [14, 17, 22, 29, 51, 87, 80, 62],
    [18, 22, 37, 56, 68, 109, 103, 77],
    [24, 35, 55, 64, 81, 104, 113, 92],
    [49, 64, 78, 87, 103, 121, 120, 101],
    [72, 92, 95, 98, 112, 100, 103, 99]
    ])

    def quantization_matrix(quality):
        #scaling factor (based on quality factor from 1 to 100) defined by IJG (the traditionally used)          #quality 50: original quantization matrix
        
        if quality < 50:        #If quality is small, scalling factor is bigger (more info discarded --> stronger compression)
            s = 5000 / quality
        else:                   #smaller scaling factor --> smaller quantization --> preserve more information
            s = 200 - 2 * quality

        new_quant_matrix = np.floor((dct.JPEG_LUMINANCE * s + 50)/ 100) #+50 for rounding to nearest int, devide by 100 for normalization
                                                                  #use floor, np.round() round to nearest even int
        new_quant_matrix = np.clip(new_quant_matrix, 1, 255).astype(np.uint8) #ensure all values between 1 and 255 (assuming 8 bit quantization)
        return new_quant_matrix
            
    def encode(block, quantization_matrix):
        # First: transform vertically (rows)
        temp = scipy.fftpack.dct(block, axis=0, norm='ortho')

        # Second: transform horizontally (columns)
        dct_coeffs = scipy.fftpack.dct(temp, axis=1, norm='ortho')

        return np.round(dct_coeffs/quantization_matrix) #Add quantization


    def decode(arr, quantization_matrix):
        dequantized = arr * quantization_matrix

        temp = scipy.fftpack.idct(dequantized, axis =1, norm='ortho')
        idct_coeffs = scipy.fftpack.idct(temp, axis=0, norm='ortho')
        return idct_coeffs


#EXERCISE 7:
def rle_encode(s: list) -> list:
    result = []
    n = len(s)
    i = 0

    while i < n:

        # Count occurrences of current character
        count = 1
        while i < n - 1 and s[i] == s[i + 1]:
            count += 1
            i += 1

        # Append character and its count to result list
        if count > 1:
            vec = [s[i], count]
            result.append(vec)
        else:
            result.append(s[i])
            
        i += 1

    return result

def rle_decode(s: list) -> list:
    result = []

    for i in s:
        if isinstance(i, list):
            value = i[0]
            reps = i[1]
            for j in range(reps):
                result.append(value)
        else:
            result.append(i)

    return result

#EXERCISE 8:
def jpeg_encode(image, q_factor):
    img_yuv = cv2.cvtColor(image, cv2.COLOR_BGR2YUV)
    y, u, v = cv2.split(img_yuv)
    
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

    return encoded, u, v

def jpeg_decode(encoded, u, v, q_factor, image_shape):
    height, width = image_shape[:2]

    h = height + (-height % 8)
    w = width + (-width % 8)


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
        decoded_y[row:row + 8, col:col + 8] = block
        index += 1

     # Remove padding
    decoded_y = decoded_y[:height, :width]


    img_yuv = cv2.merge([decoded_y, u, v])
    image = cv2.cvtColor(img_yuv, cv2.COLOR_YUV2BGR)
    return image    

def calculate_psnr(original, decoded):

    mse = np.mean(
        (original.astype(np.float64) - decoded.astype(np.float64)) ** 2
    )
    if mse == 0:
       return float("inf")

    return 10 * np.log10((255.0 ** 2) / mse)

#EXERCISE 9:
class dwt:    
    def encode(block, quantization_matrix):
        LL, (LH, HL, HH) = pywt.dwt2(block, 'haar')
        subbands = [LL, LH, HL, HH]
        # Quantize coefficients
        LL = np.round(LL / quantization_matrix)
        LH = np.round(LH / quantization_matrix)
        HL = np.round(HL / quantization_matrix)
        HH = np.round(HH / quantization_matrix)

        encoded = LL, (LH, HL, HH)
        return subbands, encoded


    def decode(coeffs, quantization_matrix):
        # Extract coefficients
        LL, (LH, HL, HH) = coeffs

        # Dequantize
        LL = LL * quantization_matrix
        LH = LH * quantization_matrix
        HL = HL * quantization_matrix
        HH = HH * quantization_matrix

        reconstructed = pywt.idwt2((LL, (LH, HL, HH)), 'haar')

        return reconstructed



    
