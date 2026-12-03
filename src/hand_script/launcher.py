"""Console entry point for ``hand-script``.

``hand-script doctor`` is dispatched here, before :mod:`hand_script.cli` is
imported: several CLI modules load package registries at import time, so a
missing or corrupt registry would otherwise crash with a traceback before the
doctor could report it. Every other command goes to :func:`hand_script.cli.main`.
"""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    """Run the ``hand-script`` command and return its exit status."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["doctor"]:
        from hand_script import doctor

        return doctor.main(args[1:])
    from hand_script.cli import main as cli_main

    return cli_main(args)
