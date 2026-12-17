"""Regenerate synthetic inputs and candidate lists. Gold stays in score.py."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab import HERE, temporary, write


def generate(suite, folder, saved):
    times = {}
    if suite == "links":
        import links
        with temporary() as tmp:
            data, packets = links.run(tmp, saved, times)
        write(folder/"packets.json", packets)
    elif suite == "focus":
        import direction
        with temporary() as tmp:
            data = direction.run(tmp,times)
    else:
        import storage
        with temporary() as tmp:
            data = storage.run(tmp,times)
    write(folder/(suite+".json"),data)
    write(folder/(suite+".times.json"),times)
    print(suite, "ok", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--tags", default=HERE/"first", type=Path)
    parser.add_argument("--suite", choices=["links","focus","storage","all"], default="all")
    args = parser.parse_args()
    folder = args.out.resolve()
    folder.mkdir(parents=True,exist_ok=True)
    for name in (["links","focus","storage"] if args.suite=="all" else [args.suite]):
        generate(name, folder, args.tags)
