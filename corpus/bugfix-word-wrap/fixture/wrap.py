import sys


def wrap(text, width):
    lines, line = [], ""
    for word in text.split():
        if len(line) + len(word) + 1 < width:
            line = (line + " " + word).strip()
        else:
            lines.append(line)
            line = word
    return lines


if __name__ == "__main__":
    print("\n".join(wrap(sys.stdin.read(), int(sys.argv[1]))))
