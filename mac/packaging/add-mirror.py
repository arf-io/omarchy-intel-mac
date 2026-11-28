"""Extend Omarchy's verified offline mirror using only the hardware package closure."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE / "install/hardware/apple/omacarchy"))
import hardware

def digest(p):
    with p.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()

def stage(stock, donor, layer, runtime, audio, work):
    mirror_dir = Path("var/cache/omarchy/mirror/offline")
    info = Path("usr/share/omarchy-iso")
    mirror = layer / mirror_dir
    mirror.mkdir(parents=True)
    (layer / info).mkdir(parents=True, exist_ok=True)
    db = work / "db"
    (db / "sync").mkdir(parents=True)
    stock_index = stock / mirror_dir / "offline.db.tar.gz"
    # Upstream indexes the live system's own packages too. The target image
    # and its shipped mirror both omit these entries, so they cannot satisfy
    # a new hardware dependency when the installer runs without a network.
    missing = set((HERE / "mac/packaging/stock-index-only").read_text().splitlines())
    # Regenerate stock-index-only with stock-index.py for a new upstream ISO.
    with tarfile.open(stock_index) as original, tarfile.open(db / "sync/offline.db", "w:gz") as usable:
        for member in original:
            if member.name.split("/", 1)[0] not in missing:
                usable.addfile(member, original.extractfile(member) if member.isfile() else None)
    shutil.copyfile(donor / "arch-mac.db", db / "sync/mac.db")
    conf = work / "resolve.conf"
    conf.write_text(f"[options]\nArchitecture = x86_64\nSigLevel = Never\n[offline]\nServer = file:///offline\n[mac]\nServer = file://{donor}\n")
    available = set()
    # The T2 and legacy driver sets have different providers and must resolve independently.
    chips = list(hardware.table("wifi")["chip"].values())
    for family in hardware.table("models")["family"]:
        pkgs = hardware.packages(family, chips)
        pkgs = ["mac/" + p if p == "apple-bcm-firmware-fetcher" else p for p in pkgs]
        plan = subprocess.check_output(["pacman", "--config", conf, "--dbpath", db, "-Sp",
             "--noconfirm", "--print-format", "%r %f", *pkgs], text=True)
        available.update(line.split(" ", 1)[1] for line in plan.splitlines() if line.startswith("mac "))
    sums = dict((name, hash_) for hash_, name in (line.split(maxsplit=1) for line in (donor / "SHA256SUMS").read_text().splitlines()))
    archives = []
    for name in sorted(available):
        if name.startswith("snd-hda-macbookpro-dkms-git-"):
            continue
        src = donor / name
        if digest(src) != sums[name]:
            raise ValueError(f"hardware package checksum failed: {name}")
        dest = mirror / name
        # A copy works across build filesystems too.
        try:
            os.link(src, dest)
        except OSError:
            shutil.copyfile(src, dest)
        archives.append(dest)
    archives.extend(Path(shutil.copy(package, mirror)) for package in (runtime, audio))
    index = mirror / "offline.db.tar.gz"
    shutil.copyfile(stock_index, index)
    subprocess.run(["repo-add", "-q", index, *archives], check=True)
    for old in mirror.glob("*.old"):
        old.unlink()
    # repo-add cannot reconstruct the upstream .files database from its .db alone.
    # This installer only uses the package index.
    for unused in mirror.glob("offline.files*"):
        unused.unlink()
    existing = {line.split(maxsplit=1)[1]: line.split(maxsplit=1)[0] for line in
                (stock / info / "offline-mirror.sha256").read_text().splitlines()}
    for path in [*archives, index]:
        existing[path.name] = digest(path)
    (layer / info / "offline-mirror.sha256").write_text("".join(f"{value}  {name}\n" for name,value in sorted(existing.items())))
    shipped = set((stock / info / "offline-mirror.shipped").read_text().splitlines())
    (layer / info / "offline-mirror.shipped").write_text("".join(n + "\n" for n in sorted(shipped | {p.name for p in archives})))

if __name__ == "__main__":
    stage(*map(Path, sys.argv[1:]))
