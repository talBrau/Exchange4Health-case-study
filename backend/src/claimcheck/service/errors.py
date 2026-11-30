class ServiceError(Exception):
    """A request we refuse. `status` is the HTTP status, `code` is for the screens, the message for the biller."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def not_found(what: str) -> ServiceError:
    return ServiceError(404, "not_found", f"{what} not found.")
