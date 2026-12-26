from starlette.exceptions import HTTPException


class Refused(HTTPException):
    """A request that the app turns down. The message goes to the user, so it says what to do."""

    def __init__(self, status: int, code: str, message: str, details: list[str] | None = None):
        super().__init__(status, message)
        self.code = code
        self.details = details or []


def not_found() -> Refused:
    # The same answer for "does not exist" and "belongs to someone else", so ids cannot be probed.
    return Refused(404, "not_found", "This item does not exist, or you do not have access to it.")
