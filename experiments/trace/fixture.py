"""Isolated synthetic project. Never read a personal installation or call a model."""
from pathlib import Path
import json
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"progress"))
import project


def samples():
    return json.loads((HERE/"demo.json").read_bytes())


def setup(area,src,visits):
    root=project.setup(area,src)
    work=area/"work"
    pid=project.feed.sample.register(root,work)
    # The export writer dates the first source last.
    sources=project.add(root,pid,area,list(reversed(visits)))
    return root,pid,work,sources[::-1]
