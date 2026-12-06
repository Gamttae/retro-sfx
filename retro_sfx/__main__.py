"""Allow ``python -m retro_sfx``."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
