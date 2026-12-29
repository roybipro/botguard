"""Errors whose message is safe and useful to show to the user."""


class UserError(Exception):
    def __init__(self, code: str, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def not_found(thing: str) -> UserError:
    return UserError("not_found", f"This {thing} does not exist or was deleted.", 404)
