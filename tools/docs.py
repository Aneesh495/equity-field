"""Check diagram availability and optionally render editable DOT sources."""

import argparse
from pathlib import Path
import subprocess
from xml.etree import ElementTree


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / "docs"
    diagrams = sorted((root / "diagrams").glob("*.dot"))
    if len(diagrams) != 12:
        raise SystemExit("expected twelve editable diagrams")
    for diagram in diagrams:
        svg = diagram.with_suffix(".svg")
        if args.render:
            subprocess.run(["dot", "-Tsvg", str(diagram), "-o", str(svg)], timeout=15, check=True)
        tree = ElementTree.parse(svg)
        if not tree.getroot().tag.endswith("}svg"):
            raise SystemExit(f"invalid SVG diagram {svg.name}")
    decisions = (root / "ARCHITECTURE.md").read_text().count("### ADR ")
    if decisions != 12:
        raise SystemExit("expected twelve architecture decisions")
    print(f"{len(diagrams)} editable and rendered diagrams. {decisions} architecture decisions.")


if __name__ == "__main__":
    main()
