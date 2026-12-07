import json, sys
from decimal import Decimal, ROUND_HALF_UP


def main(path):
    out = {}
    for order in json.load(open(path)):
        sub = sum(i["qty"] * i["unit_cents"] for i in order["items"])
        total = Decimal(sub) * (100 - order["discount_percent"]) / 100
        out[order["id"]] = int(total.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    print(json.dumps(out, sort_keys=True))


if __name__ == "__main__":
    main(sys.argv[1])
