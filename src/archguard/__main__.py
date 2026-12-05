"""Support ``python -m archguard`` as an alias for the ``archguard`` CLI."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
