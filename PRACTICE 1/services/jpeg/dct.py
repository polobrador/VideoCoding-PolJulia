import numpy as np
import scipy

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
    
    @staticmethod
    def quantization_matrix(quality):
        if not 1 <= quality <= 100:                                 #Added in ex.10
            raise ValueError("Quality must be between 1 and 100")
        #scaling factor (based on quality factor from 1 to 100) defined by IJG (the traditionally used)          #quality 50: original quantization matrix
        
        if quality < 50:        #If quality is small, scalling factor is bigger (more info discarded --> stronger compression)
            s = 5000 / quality
        else:                   #smaller scaling factor --> smaller quantization --> preserve more information
            s = 200 - 2 * quality

        new_quant_matrix = np.floor((dct.JPEG_LUMINANCE * s + 50)/ 100) #+50 for rounding to nearest int, devide by 100 for normalization
                                                                  #use floor, np.round() round to nearest even int
        new_quant_matrix = np.clip(new_quant_matrix, 1, 255).astype(np.uint8) #ensure all values between 1 and 255 (assuming 8 bit quantization)
        return new_quant_matrix
    
    @staticmethod         
    def encode(block, quantization_matrix):
        block = np.asarray(block) - 128

        # First: transform vertically (rows)
        temp = scipy.fftpack.dct(block, axis=0, norm='ortho')

        # Second: transform horizontally (columns)
        dct_coeffs = scipy.fftpack.dct(temp, axis=1, norm='ortho')

        return np.round(dct_coeffs/quantization_matrix) #Add quantization

    @staticmethod
    def decode(arr, quantization_matrix):
        dequantized = arr * quantization_matrix

        temp = scipy.fftpack.idct(dequantized, axis =1, norm='ortho')
        idct_coeffs = scipy.fftpack.idct(temp, axis=0, norm='ortho')
        return idct_coeffs + 128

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
    if np.shape(matrix) != (8, 8):
        raise ValueError("Zigzag input must have shape (8, 8)")
    return matrix.flatten()[ZIGZAG_ORDER].tolist()

def inverse_zigzag(arr):
    block = np.zeros(64)
    block[ZIGZAG_ORDER] = arr
    return block.reshape(8, 8)
