class ServiceError(Exception):
    status = 400


class ValidationError(ServiceError):
    status = 400


class UnauthorizedError(ServiceError):
    status = 401


class NotFoundError(ServiceError):
    status = 404


class ConflictError(ServiceError):
    status = 409


class CycleError(ValidationError):
    pass