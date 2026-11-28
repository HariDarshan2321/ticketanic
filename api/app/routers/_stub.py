"""Shared router helpers: the fixture-only guard and the 404 builder."""

from fastapi import HTTPException, status

from app.settings import get_settings


def require_fixtures(task: str) -> None:
    """Serve fixtures while USE_FIXTURES=true; otherwise the real implementation is missing."""
    if not get_settings().use_fixtures:
        raise HTTPException(
            status.HTTP_501_NOT_IMPLEMENTED, f"Not implemented yet ({task}); set USE_FIXTURES=true."
        )


def not_found(what: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{what} not found")
