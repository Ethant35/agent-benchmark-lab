import json
from app import services, utils


def run():
    return services.handle(utils.load())
