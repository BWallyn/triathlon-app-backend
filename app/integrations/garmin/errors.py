class GarminError(Exception):
    """Base des erreurs Garmin. Les messages ne contiennent jamais la clé ni un token."""


class GarminAuthError(GarminError):
    pass


class GarminApiError(GarminError):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class GarminRateLimitError(GarminApiError):
    def __init__(self, retry_after: int | None = None):
        super().__init__("Limite de débit Garmin atteinte (HTTP 429).", 429)
        self.retry_after = retry_after
