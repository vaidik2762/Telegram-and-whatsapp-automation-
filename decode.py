import random
import string

CHARS = string.ascii_letters + string.digits

def encode_number(number):
    number = str(number)

    if len(number) != 2:
        raise ValueError("This version supports exactly 2-digit numbers.")

    # Data area is 14 chars (positions 0-13 after the 2-char header)
    while True:
        idx1 = random.randint(0, 13)
        idx2 = random.randint(0, 13)

        # Must be different and not adjacent
        if idx1 != idx2 and abs(idx1 - idx2) > 1:
            break

    data = [random.choice(CHARS) for _ in range(14)]

    # First digit -> second hex index
    data[idx2] = number[0]

    # Second digit -> first hex index
    data[idx1] = number[1]

    # Header:
    # First hex = second digit position
    # Second hex = first digit position
    header = f"{idx1:X}{idx2:X}"

    return header + "".join(data)


def decode_number(encoded):
    if len(encoded) != 16:
        raise ValueError("Encoded string must be 16 characters.")

    data = encoded[2:]

    idx1 = int(encoded[0], 16)
    idx2 = int(encoded[1], 16)

    # First digit from second header nibble
    first_digit = data[idx2]

    # Second digit from first header nibble
    second_digit = data[idx1]

    return int(first_digit + second_digit)


# Example
enc = encode_number("0")
print("Encoded :", enc)
print("Decoded :", decode_number(enc))