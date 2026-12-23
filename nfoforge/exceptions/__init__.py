from pathlib import Path

from nfotokens.errors import (  # noqa: F401 - raised by the engine, caught as NfoForge's
    GuessitParsingError,
    InvalidTokenError,
    MissingVideoTrackError,
    NfoTokensError,
)


class NfoForgeError(Exception):
    """Base exception for NfoForge"""


def plain_error(error: BaseException) -> str:
    """`error` for a person. One of ours says what is wrong as it is; any other
    is not something to act on, and its class is in the log."""
    text = str(error).strip()
    if text and isinstance(error, (NfoForgeError, NfoTokensError)):
        return text
    text = text.rstrip(".") or "no reason was given"
    return f"NfoForge ran into an unexpected error: {text}. The log has the details."


class ConfigError(NfoForgeError):
    """Exception incorrect screenshot count"""


class ConfigSchemaError(ConfigError):
    """Exception for incompatible or missing config schema versions"""

    def __init__(self, message: str, config_path: Path | None = None) -> None:
        super().__init__(message)
        self.config_path = config_path


class ProfileMigrationRequired(ConfigError):
    """A profile written by an older NfoForge was opened read-only, which cannot
    upgrade it"""


class MediaParsingError(NfoForgeError):
    """Exception for media parsing errors"""


class ResolutionMappingError(NfoForgeError):
    """Error for missing video resolution map"""


class MediaFrameCountError(NfoForgeError):
    """Error for failure to detect media frame count"""


class ImageUploadError(NfoForgeError):
    """Custom exception class to call when uploading images"""


class TrackerError(NfoForgeError):
    """Custom exception class for tracker errors"""

    def __init__(
        self,
        message: str,
        *,
        retryable: bool | None = None,
        server_accepted: bool = False,
        phase: str | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.server_accepted = server_accepted
        self.phase = phase
        self.status_code = status_code


class ProcessError(NfoForgeError):
    """Custom exception class for process errors"""


class ProcessCancelled(ProcessError):
    """The user cancelled the remaining processing work."""


class TrackerClientError(NfoForgeError):
    """Custom exception class for tracker client errors"""


class PluginError(NfoForgeError):
    """Custom exception for plugin related errors"""


class PluginExecutionError(PluginError):
    """A validated plugin failed while executing one of its capabilities."""

    def __init__(self, plugin_id: str, capability: str, cause: BaseException) -> None:
        super().__init__(f"Plugin '{plugin_id}' failed in {capability}: {cause}")
        self.plugin_id = plugin_id
        self.capability = capability
        self.cause = cause


class MediaSearchError(NfoForgeError):
    """Custom exception for media search related errors"""


class MediaSearchUnavailableError(MediaSearchError):
    """Raised when a required media metadata service cannot be reached."""


class ImageHostError(NfoForgeError):
    """Custom exception for image host related errors"""


class URLFormattingError(NfoForgeError):
    """Custom exception for URL formatting related errors"""


class MkbrrTorrentError(NfoForgeError):
    """Custom exception mkbrr torrent related errors"""
