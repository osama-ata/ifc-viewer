"""Consolidated CLI entry points for the IFC Viewer project."""

from __future__ import annotations


def run_web() -> None:
    """Run the FastHTML web application."""
    from .web.main import main as web_main

    web_main()


def run_desktop() -> None:
    """Run the desktop PyQt IFC viewer."""
    from .desktop.app import main as desktop_main

    desktop_main()
