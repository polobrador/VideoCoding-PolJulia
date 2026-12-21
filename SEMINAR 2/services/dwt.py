import pywt
import numpy as np

class dwt:

    @staticmethod
    def _validate_q_factor(q_factor):
        factor = np.asarray(q_factor)
        if (
            not np.issubdtype(factor.dtype, np.number)
            or not np.all(np.isfinite(factor))
            or np.any(factor <= 0)
        ):
            raise ValueError("Quantization factor must contain finite positive values")

    @staticmethod
    def encode(block, q_factor):
        dwt._validate_q_factor(q_factor)

        LL, (LH, HL, HH) = pywt.dwt2(block, "haar")

        Q_LL = 4 * q_factor         #Changed quantization in ex.10
        Q_LH = 8 * q_factor
        Q_HL = 8 * q_factor
        Q_HH = 16 * q_factor

        subbands = [LL, LH, HL, HH]

        encoded = [np.round(LL / Q_LL).astype(int), np.round(LH / Q_LH).astype(int), np.round(HL / Q_HL).astype(int), np.round(HH / Q_HH).astype(int)]

        return subbands, encoded

    @staticmethod
    def decode(encoded, q_factor):
        dwt._validate_q_factor(q_factor)

        LL, LH, HL, HH = encoded

        LL = LL * (4 * q_factor)        #Quantization changed in ex.10
        LH = LH * (8 * q_factor)
        HL = HL * (8 * q_factor)
        HH = HH * (16 * q_factor)

        return pywt.idwt2((LL, (LH, HL, HH)), "haar")


