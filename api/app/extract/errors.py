from app.officer_messages import EXTRACT_FAILED

__all__ = ["EXTRACT_FAILED", "ExtractError"]


class ExtractError(Exception):
    def __init__(
        self,
        message: str,
        technical: str | None = None,
        audit_extra: dict | None = None,
        stored: dict | None = None,
    ) -> None:
        self.message = message
        self.technical = technical
        self.audit_extra = audit_extra or {}
        self.stored = stored
        super().__init__(message)
