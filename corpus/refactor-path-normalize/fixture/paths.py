import json, sys


def main(path):
    out = []
    for line in open(path, encoding="utf-8").read().splitlines():
        absolute = line.startswith("/")
        stack = []
        for part in line.split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                if stack and stack[-1] != "..":
                    stack.pop()
                elif not absolute:
                    stack.append("..")
                continue
            stack.append(part)
        out.append("/" + "/".join(stack) if absolute else "/".join(stack) or ".")
    print(json.dumps(out))


if __name__ == "__main__":
    main(sys.argv[1])
