"""Convenience helper for the IFC Viewer repo."""

from textwrap import dedent


def main():
    print(
        dedent(
            """
            IFC Viewer launchers
            ====================
            - uv run python app.py                # Flask web backend
            - uv run python app/ifc_viewer.py     # Static browser viewer
            - uv run python ifc_viewer.py         # Desktop viewer
            """
        ).strip()
    )


if __name__ == "__main__":
    main()
