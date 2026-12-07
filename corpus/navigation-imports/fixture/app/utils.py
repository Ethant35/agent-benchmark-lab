import json, os


def load():
    return json.loads(os.environ.get("DATA", "{}"))


def clean(x):
    return x
