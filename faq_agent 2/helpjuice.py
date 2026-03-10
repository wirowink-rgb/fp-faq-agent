"""
helpjuice.py

No API needed — returns a consistent message directing the CM
to search HelpJuice themselves, then fall back to helpform/ops triage.
"""

HELPJUICE_URL = "https://freshprints.helpjuice.com"

HELPJUICE_MSG = (
    "Can't find that one off the top of my head — try searching on "
    "HelpJuice: freshprints.helpjuice.com\n\n"
    "If you still can't find it, use the helpform in the bottom "
    "left corner of v4."
)


def search(query: str) -> str:
    """Returns the standard HelpJuice redirect message."""
    return HELPJUICE_MSG
