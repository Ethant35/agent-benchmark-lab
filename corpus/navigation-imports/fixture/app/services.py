from app import db
from app.utils import clean


def handle(data):
    return db.save(clean(data))
