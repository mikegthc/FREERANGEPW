"""HTTP exceptions for the application."""

from fastapi import HTTPException


class NotFoundException(HTTPException):
    """Exception raised when a resource is not found."""

    def __init__(self, detail: str = "Resource not found"):
        super().__init__(status_code=404, detail=detail)


class ForbiddenException(HTTPException):
    """Exception raised when a user doesn't have permission to access a resource."""

    def __init__(self, detail: str = "Not enough permissions"):
        super().__init__(status_code=403, detail=detail)


class UnauthorizedException(HTTPException):
    """Exception raised when a user is not authenticated."""

    def __init__(self, detail: str = "Not authenticated"):
        super().__init__(status_code=401, detail=detail)


class BadRequestException(HTTPException):
    """Exception raised when the request is malformed or invalid."""

    def __init__(self, detail: str = "Bad request"):
        super().__init__(status_code=400, detail=detail)


class ConflictException(HTTPException):
    """Exception raised when there's a conflict with existing data."""

    def __init__(self, detail: str = "Resource conflict"):
        super().__init__(status_code=409, detail=detail)


class UnprocessableEntityException(HTTPException):
    """Exception raised when the request data is invalid."""

    def __init__(self, detail: str = "Unprocessable entity"):
        super().__init__(status_code=422, detail=detail)
