import sys
from datetime import date


def days_between(start, end):
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


if __name__ == "__main__":
    print(days_between(sys.argv[1], sys.argv[2]))
