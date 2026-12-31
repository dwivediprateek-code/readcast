"""What a person may be shown when something fails.

Readcast's own checks (a plain ValueError or ProviderError, such as "This PDF has no readable text.") are
written for people, so everyone sees them. Raw output from a program or a provider (ProviderFailure, ToolError)
and anything unexpected is shown to the owner as it is, and to a member as one generic sentence. The detail
goes to the server log either way."""

from __future__ import annotations

from pdf_podcast.providers import ProviderError

GENERIC = "Something went wrong. Try again, or ask the owner."
TOOL_HINT_TEXT = "This file needs a tool that isn't available here."
TOOL_HINTS = ("Install tesseract",)  # warnings written for whoever runs the machine


def is_public(exc: BaseException) -> bool:
    """True when the message was written for people. Subclasses (ProviderFailure, ToolError) are raw output."""
    return type(exc) in (ValueError, ProviderError) or getattr(exc, "public", False)


def failed(exc: BaseException) -> dict:
    """The meta fields a failed job leaves behind."""
    return {"error": str(exc), "error_public": is_public(exc)}


def is_member() -> bool:
    """Whether the account in scope is a member (the owner sees everything)."""
    from pdf_podcast import store

    return store.current_member.get()


def for_member(warnings: list) -> list:
    return [TOOL_HINT_TEXT if any(hint in str(w) for hint in TOOL_HINTS) else w for w in warnings]
