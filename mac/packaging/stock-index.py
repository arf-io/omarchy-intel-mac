"""List stock mirror entries that exist only in the live ISO package index."""
import argparse
from pathlib import Path
import subprocess
import tarfile
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("root_image", type=Path, help="uncompressed stock omarchy-root.img")
parser.add_argument("offline_db", type=Path)
parser.add_argument("shipped", type=Path, help="stock offline-mirror.shipped")
args = parser.parse_args()
with tempfile.TemporaryDirectory() as tmp:
    # The stock root filesystem lives in the @ subvolume (256).
    subprocess.run(["btrfs", "restore", "-r", "256", "--path-regex",
                    "^/(|var(|/lib(|/pacman(|/local(|/[^/]+(|/desc))))))$",
                    args.root_image, tmp], check=True)
    installed = {p.parent.name for p in (Path(tmp) / "var/lib/pacman/local").glob("*/desc")}
if not installed:
    raise SystemExit("The base image contains no installed package records")
shipped = set(args.shipped.read_text().splitlines())
missing = set()
with tarfile.open(args.offline_db) as index:
    for entry in index:
        name = entry.name.split("/", 1)[0]
        if entry.name.endswith("/desc") and name not in installed:
            data = index.extractfile(entry).read().decode()
            filename = data.split("%FILENAME%\n")[1].splitlines()[0]
            if filename not in shipped:
                missing.add(name)
print("\n".join(sorted(missing)))
