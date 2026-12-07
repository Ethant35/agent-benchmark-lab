import sys

PAIRS = [(1000, "M"), (500, "D"), (100, "C"), (50, "L"), (10, "X"), (5, "V"), (1, "I")]


def to_roman(n):
    out = ""
    for value, letter in PAIRS:
        while n >= value:
            out += letter
            n -= value
    return out


if __name__ == "__main__":
    print(to_roman(int(sys.argv[1])))
