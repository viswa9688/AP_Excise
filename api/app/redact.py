def redact(text: str, secret: str) -> str:
    if not text or not secret:
        return text
    return text.replace(secret, "[redacted]")
