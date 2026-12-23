"""What the engine raises."""


class NfoTokensError(Exception):
    """Base of every error of this package."""


class GuessitParsingError(NfoTokensError):
    """A file name was read into something that cannot be used."""


class MissingVideoTrackError(NfoTokensError):
    """MediaInfo lists no video in a file that needs some."""


class InvalidTokenError(NfoTokensError):
    """An option of the engine has a value it does not know."""


class InputError(NfoTokensError):
    """There is nothing to work on: no such file, or no video in it."""
