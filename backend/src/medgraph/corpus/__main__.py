"""Command line for the question corpus.

    uv run python -m medgraph.corpus build      # write data/questions/v1 from scratch
    uv run python -m medgraph.corpus validate   # QC rules over the files on disk
    uv run python -m medgraph.corpus check      # validate, and rebuild to confirm the files reproduce
    uv run python -m medgraph.corpus report     # print the quality measurements as JSON

Exit status 1 when any rule fails or a file does not reproduce.
"""

from __future__ import annotations

import argparse
import json
import sys

from medgraph.corpus import contract as ct
from medgraph.corpus.build import reproduction_differences, write_corpus
from medgraph.corpus.validate import validate_corpus


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="medgraph.corpus", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("build", "validate", "check", "report"))
    args = parser.parse_args(argv)
    if args.command == "build":
        built = write_corpus()
        print(json.dumps(built["manifest"]["counts"], indent=2))
        print("benchmark fingerprint", built["manifest"]["fingerprints"]["benchmark"])
        return 0
    if args.command == "report":
        from medgraph.corpus.quality import measure

        print(json.dumps(measure(ct.load_corpus()), indent=2, sort_keys=True))
        return 0
    violations = validate_corpus(ct.load_corpus())
    for v in violations:
        print(f"{v.rule} {v.subject}: {v.message}")
    status = 0 if not violations else 1
    print(f"corpus {ct.CORPUS_VERSION}: {len(violations)} violations")
    if args.command == "check":
        diffs = reproduction_differences()
        for name in diffs:
            print(f"does not reproduce: {name}")
        print("reproduction: " + ("identical" if not diffs else f"{len(diffs)} files differ"))
        status = status or (1 if diffs else 0)
    return status


if __name__ == "__main__":
    sys.exit(main())
