"""Entry point.

    python main.py                 # interactive menu
    python main.py --demo          # non-interactive: import, analyse, chart, export
    python main.py --csv path.csv  # import a different CSV than config.ini, then open the menu
    python main.py summary         # one-shot commands; list them with --help

The commands live in basket_system/cli.py; this file only runs them.
"""

import sys

from basket_system.cli import main

if __name__ == "__main__":
    sys.exit(main())
