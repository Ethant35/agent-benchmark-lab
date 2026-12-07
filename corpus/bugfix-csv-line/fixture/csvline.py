import json, sys


def parse_line(line):
    return line.split(",")


if __name__ == "__main__":
    print(json.dumps(parse_line(sys.stdin.read().rstrip("\n"))))
