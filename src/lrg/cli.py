"""The `lrg` command. Subcommands arrive with the phases that need them."""

import argparse
from importlib.metadata import version


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="lrg", description="Release gate for LLM changes.")
    parser.add_argument("--version", action="version", version=version("llm-release-guard"))
    parser.parse_args(argv)
    parser.print_help()
