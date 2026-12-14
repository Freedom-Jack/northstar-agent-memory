"""Northstar: a memory and focus layer for the AI you already use.

The design is docs/design/revision-2026-10-23/DESIGN.md (version 3.3) and
MEMORY-ARCHITECTURE.md; docs/GOAL.md overrides both.
"""

__version__ = "0.2.3"


def main() -> None:
    import sys
    if sys.argv[1:2] == ["organize"]:
        from .organizer import main as organize
        raise SystemExit(organize(sys.argv[2:]))
    if sys.argv[1:2] == ["desk"]:
        from .runtime_cli import desk_main
        raise SystemExit(desk_main(sys.argv[1:]))
    if sys.argv[1:2] == ["connect"]:
        from argparse import ArgumentParser
        from .connectors.cli import add_parser
        parser = ArgumentParser(prog="northstar")
        add_parser(parser.add_subparsers(required=True))
        args = parser.parse_args()
        raise SystemExit(args.func(args))
    from northstar_agent_memory.cli import main as cli_main

    cli_main()
