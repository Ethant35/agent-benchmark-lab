class AppError(Exception):
    code = 1


class NotFound(AppError):
    code = 44


class Conflict(AppError):
    code = 49


class Timeout(Exception):
    code = 7


class Missing(NotFound):
    pass


class Gone(Missing):
    code = 41
