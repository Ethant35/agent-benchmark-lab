import argparse


def build():
    parser = argparse.ArgumentParser(prog="tool")
    sub = parser.add_subparsers(dest="command")
    add = sub.add_parser("add")
    add.add_argument("name")
    add.add_argument("--tag", action="append")
    remove = sub.add_parser("remove", aliases=["rm"])
    remove.add_argument("name")
    remove.add_argument("--force", action="store_true")
    listing = sub.add_parser("list")
    listing.add_argument("--limit", type=int, default=20)
    listing.add_argument("pattern", nargs="?")
    return parser
