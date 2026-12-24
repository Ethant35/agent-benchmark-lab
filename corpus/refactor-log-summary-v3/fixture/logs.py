import json, sys

LEVELS = {"DEBUG", "INFO", "WARN", "ERROR"}


def main(path):
    counts, errors = {}, []
    for raw in open(path, encoding="utf-8"):
        parts = raw.strip().split(None, 2)
        if len(parts) < 2 or parts[1] not in LEVELS:
            continue
        level = parts[1]
        message = parts[2].strip() if len(parts) == 3 else ""
        counts[level] = counts.get(level, 0) + 1
        if level == "ERROR":
            errors.append(message)
    print(json.dumps({"counts": counts, "errors": errors}, sort_keys=True))


if __name__ == "__main__":
    main(sys.argv[1])
