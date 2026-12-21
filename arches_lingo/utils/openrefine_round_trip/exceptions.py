from http import HTTPStatus


class RoundTripRequestError(Exception):
    """A worksheet or match-link request the caller got wrong; its message is
    safe to send back.

    Kept apart from ValueError so a bug while reading or validating a file is
    never reported to the editor as a problem with their request.
    """

    def __init__(self, message, http_status=HTTPStatus.BAD_REQUEST):
        super().__init__(message)
        self.http_status = http_status
