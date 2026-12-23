"""One error type for every business-rule refusal, with a stable machine-readable code."""


class DomainError(Exception):
    def __init__(self, code: str, message: str, status: int = 409):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def not_found(what: str) -> DomainError:
    return DomainError("NOT_FOUND", f"{what} was not found.", 404)
