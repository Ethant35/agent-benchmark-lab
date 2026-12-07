import sqlite3
from app import config


def save(row):
    return sqlite3.connect(config.PATH)
