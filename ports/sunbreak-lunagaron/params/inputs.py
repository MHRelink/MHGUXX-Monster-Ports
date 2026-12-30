"""Private Switch em133_00 input reader. Cache only in this hunt's run."""
import os
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "01_plugins/relink_monsters/tools"))
from sunbreak import DUMP, REGISTRY, TypeRegistry, read_dump, write
from file_handlers.rsz.inspection import load_rsz, scalar, type_name

ENUMS = Path(os.environ["MHGU_TOOLS"]) / "reasy-8c35b7c/source/resources/data/enums/mhrise_enums.json"


def inputs(run, paths):
    cache = Path(run) / "params"
    lookup = {path: cache / Path(path).name for path in paths}
    if len(set(lookup.values())) != len(lookup):
        raise ValueError("Conflicting input names")
    missing = [src for src, dest in lookup.items() if not dest.exists()]
    if missing:
        for src, raw in read_dump(DUMP, missing).items():
            write(lookup[src], raw)
    return lookup


def enums():
    return json.loads(ENUMS.read_bytes())


def tables(run, paths):
    registry = TypeRegistry(str(REGISTRY))
    local = inputs(run, paths.values())
    for key, src in paths.items():
        doc = load_rsz(local[src], registry)
        root, = doc.object_table
        records = {i: scalar(dict(fields)) for i, fields in doc.parsed_elements.items() if i}
        yield key, (records[root], records)
