"""
Custom exceptions for the worker module.
These exceptions are used across various worker tasks.
"""


class NetworkError(Exception):
    """Custom exception for network-related errors."""

    pass


class DatabaseError(Exception):
    """Custom exception for database-related errors."""

    pass


class ValidationError(Exception):
    """Custom exception for validation-related errors."""

    pass
