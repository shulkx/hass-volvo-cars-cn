"""Generate the Python protobuf modules from api/proto/*.proto.

Usage:
    python script/gen_proto.py          # regenerate in place
    python script/gen_proto.py --check  # fail if the checked-in code is stale

Needs grpcio-tools (see requirements_test.txt). The bundled protoc must not
be newer than the protobuf runtime that Home Assistant pins, because the
generated code refuses to load on an older runtime.

protoc runs with custom_components/ as the include root, so descriptor file
names are "volvo_cars_cn/api/proto/<name>.proto" and cannot clash with other
integrations. The absolute imports protoc writes between our modules are then
rewritten to relative ones, since Home Assistant imports the integration as
custom_components.volvo_cars_cn.
"""

from __future__ import annotations

import argparse
import filecmp
import re
import shutil
import sys
import tempfile
from pathlib import Path

from grpc_tools import protoc

ROOT = Path(__file__).resolve().parent.parent
INCLUDE_ROOT = ROOT / "custom_components"
PROTO_PACKAGE = "volvo_cars_cn/api/proto"
PROTO_DIR = INCLUDE_ROOT / PROTO_PACKAGE

IMPORT_RE = re.compile(
    r"^from volvo_cars_cn\.api\.proto import (\w+_pb2)( as \w+)?$", re.MULTILINE
)


def generate(out_root: Path) -> list[Path]:
    """Run protoc into out_root and fix imports. Return generated files."""
    protos = sorted(PROTO_DIR.glob("*.proto"))
    if not protos:
        raise SystemExit(f"no .proto files in {PROTO_DIR}")
    args = [
        "protoc",
        f"-I{INCLUDE_ROOT}",
        f"--python_out={out_root}",
        f"--pyi_out={out_root}",
        *(f"{PROTO_PACKAGE}/{p.name}" for p in protos),
    ]
    if protoc.main(args) != 0:
        raise SystemExit("protoc failed")
    generated = sorted((out_root / PROTO_PACKAGE).glob("*_pb2.py*"))
    for path in generated:
        text = path.read_text(encoding="utf-8")
        path.write_text(
            IMPORT_RE.sub(r"from . import \1\2", text), encoding="utf-8", newline="\n"
        )
    return generated


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        generated = generate(Path(tmp))
        stale = []
        for path in generated:
            target = PROTO_DIR / path.name
            if not target.exists() or not filecmp.cmp(path, target, shallow=False):
                stale.append(target)
                if not args.check:
                    shutil.copyfile(path, target)
        names = {p.name for p in generated}
        extra = [p for p in PROTO_DIR.glob("*_pb2.py*") if p.name not in names]

    if args.check:
        for path in stale:
            print(f"stale: {path.relative_to(ROOT)}")
        for path in extra:
            print(f"no .proto for: {path.relative_to(ROOT)}")
        if stale or extra:
            print("run: python script/gen_proto.py")
            return 1
        print("generated protobuf code is up to date")
        return 0

    for path in extra:
        path.unlink()
    print(f"generated {len(generated)} files, {len(stale)} changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
