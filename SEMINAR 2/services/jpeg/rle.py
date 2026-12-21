from numbers import Integral


def rle_encode(s: list) -> list:
    result = []
    n = len(s)
    i = 0

    while i < n:
        count = 1

        while i < n - 1 and s[i] == s[i + 1] == 0:
            count += 1
            i += 1

        if count > 1:
            result.append([0, count])
        else:
            result.append(s[i])

        i += 1

    return result


def rle_decode(s: list) -> list:
    result = []

    for i in s:
        if isinstance(i, list):
            if len(i) != 2:
                raise ValueError("RLE run must contain a value and count")
            value, reps = i
            if isinstance(reps, bool) or not isinstance(reps, Integral) or reps <= 0:
                raise ValueError("RLE count must be a positive integer")
            result.extend([value] * reps)
        else:
            result.append(i)

    return result
