"""Game telemetry passphrase. Debug output never shows the secret."""

from __future__ import annotations

PASSPHRASE_MAX = 128
PASSPHRASE_HINT = (
    "Wrong or missing passphrase. Copy it from Options > Comms, FOIP, VR & Head Tracking "
    "in the game (Game Telemetry Passphrase)."
)


class PassphraseError(ValueError):
    pass


def parse_passphrase(value: object) -> str:
    """Trim a pasted passphrase. Empty means none. Raises PassphraseError if unusable."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise PassphraseError("The passphrase must be text.")
    trimmed = value.strip()
    if not trimmed:
        return ""
    if any(ord(char) < 0x20 or ord(char) > 0x7E for char in trimmed):
        raise PassphraseError("The passphrase may hold only printable ASCII characters.")
    if len(trimmed.encode("ascii")) > PASSPHRASE_MAX:
        raise PassphraseError(f"The passphrase is longer than {PASSPHRASE_MAX} characters.")
    return trimmed


def bearer_metadata(passphrase: str) -> tuple[tuple[str, str], ...]:
    """gRPC metadata for every telemetry call. 'Bearer ' is case-sensitive."""
    if not passphrase:
        return ()
    return (("authorization", f"Bearer {passphrase}"),)


def redact_passphrase(text: str, passphrase: str) -> str:
    if not text or not passphrase:
        return text
    return text.replace(passphrase, "***")
