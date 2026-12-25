import json, sys


def main(a, b):
    base = json.load(open(a))
    over = json.load(open(b))

    def m(x, y):
        r = dict(x)
        for k, v in y.items():
            r[k] = m(r[k], v) if isinstance(r.get(k), dict) and isinstance(v, dict) else v
        return r
    print(json.dumps(m(base, over), sort_keys=True))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
