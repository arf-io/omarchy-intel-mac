"""Assemble OMACARCHY from the verified Omarchy image and a matching Arch-on-Mac hardware build."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "install/hardware/apple/omacarchy"
STOCK_SHA256 = "5d6288bc57f96f6231719830457582c846a2291985201c36a9a7d1216978b00f"
LIVE = "arch/x86_64/airootfs.sfs"
BOOT = "arch/boot/x86_64"

def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)

def capture(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL)

def iso_file(iso, name, dest):
    with dest.open("wb") as out:
        run("bsdtar", "-xOf", iso, name, stdout=out)

def unpack(iso, dest, *patterns):
    rows = capture("xorriso", "-indev", iso, "-find", "/" + LIVE, "-exec", "report_lba")
    extents = re.findall(r"File data lba:\s*\d+\s*,\s*(\d+)\s*,\s*(\d+)", rows)
    if not extents or any(int(s) + int(n) != int(next_s)
            for (s, n), (next_s, _) in zip(extents, extents[1:])):
        raise ValueError("Unsupported non-contiguous SquashFS")
    run("unsquashfs", "-processors", "4", "-quiet", "-no-progress", "-offset",
        str(int(extents[0][0]) * 2048), "-dest", dest, iso, *patterns)

def sha256(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def replace_once(file, before, after):
    text = file.read_text()
    if text.count(before) != 1:
        raise ValueError(f"{file}: incompatible upstream file")
    file.write_text(text.replace(before, after))

def initramfs(donor, bundle, tree, work):
    # The regular image contains NBD. The matching Mac bootstrap adds Wi-Fi,
    # firmware selection, Thunderbolt, DHCP and the console input drivers.
    regular = work / "regular"
    regular.mkdir()
    iso_file(donor, f"{BOOT}/initramfs-linux-hardened.img", work / "regular.img")
    run("lsinitcpio", "-x", work / "regular.img", cwd=regular)
    tree.mkdir()
    with zipfile.ZipFile(bundle) as z:
        for src, dst in [("vmlinuz-linux", "bootstrap.kernel"), ("initramfs-linux.img", "bootstrap.img")]:
            with z.open("EFI/arch-mac/bootstrap/" + src) as a, (work / dst).open("wb") as b:
                shutil.copyfileobj(a, b)
    if sha256(work / "bootstrap.kernel") != sha256(work / "vmlinuz-linux-hardened"):
        raise ValueError("EFI bootstrap and hardware ISO have different kernels")
    run("lsinitcpio", "-x", work / "bootstrap.img", cwd=tree)
    run("rsync", "-a", "--ignore-existing", str(regular) + "/", str(tree) + "/")
    # Re-index the union so modprobe can find modules unique to either image.
    version, = (tree / "usr/lib/modules").iterdir()
    for metadata in ("modules.order", "modules.builtin", "modules.builtin.modinfo"):
        shutil.copy(work / "donor/usr/lib/modules" / version.name / metadata, version)
    if (tree / "etc/arch-mac-bootstrap/wpa.conf").exists():
        raise ValueError("Use a bootstrap built without saved Wi-Fi credentials")
    run("depmod", "-b", tree, version.name)
    shutil.copy(HERE / "live/network", tree / "hooks/omacarchy")
    config = tree / "config"
    modules = re.search(r'^MODULES="([^"]*)"$', (regular / "config").read_text(), re.M)[1].split()
    config.write_text('MODULES="' + ' '.join(dict.fromkeys(["loop", *modules])) + '"\n'
                      'EARLYHOOKS="udev"\nHOOKS="udev memdisk archiso omacarchy"\n'
                      'LATEHOOKS="omacarchy"\nCLEANUPHOOKS="udev"\nEMERGENCYHOOKS=""\n')
    hook = tree / "hooks/archiso"
    replace_once(hook, '_mnt_overlayfs "/run/archiso/airootfs" "${newroot}" "/"',
        '_mnt_fs "/run/archiso/bootmnt/arch/x86_64/omacarchy.sfs" "/run/archiso/omacarchy"\n'
        '        _mnt_overlayfs "/run/archiso/omacarchy:/run/archiso/airootfs" "${newroot}" "/"')
    for required in ("usr/bin/nbd-client", "usr/bin/wpa_supplicant", "usr/bin/iw", "hooks/omacarchy"):
        if not (tree / required).exists():
            raise ValueError(f"Missing early boot dependency: {required}")
    # lsinitcpio extracts early microcode as well. Keep it in an uncompressed
    # leading cpio, which is where x86 firmware looks for it.
    out = work / "initramfs-linux-hardened.img"
    if (tree / "kernel/x86/microcode").exists():
        run("bash", "-o", "pipefail", "-c",
            'find kernel early_cpio -print0 | bsdcpio --null -o --format newc > "$1"', "_", out, cwd=tree)
    run("bash", "-o", "pipefail", "-c",
        'find . -path ./kernel -prune -o -name early_cpio -prune -o -print0 | bsdcpio --null -o --format newc | zstd -q -T4 -6 >> "$1"',
        "_", out, cwd=tree)

def assemble(stock_iso, donor_iso, bundle, output, runtime, work):
    if output.exists():
        raise FileExistsError(output)
    if sha256(stock_iso) != STOCK_SHA256:
        raise ValueError("Expected the signed Omarchy 4.5.0 x86 ISO")
    sidecar = Path(str(donor_iso) + ".sha256")
    if not sidecar.is_file() or sha256(donor_iso) != sidecar.read_text().split()[0]:
        raise ValueError("Arch-on-Mac ISO needs its matching .sha256 sidecar")
    stock, donor, layer = (work / name for name in ("stock", "donor", "layer"))
    unpack(stock_iso, stock, "usr/share/omarchy-iso", "root/configurator",
           "var/cache/omarchy/mirror/offline/offline.db.tar.gz")
    unpack(donor_iso, donor, "opt/arch-mac/repo", "usr/lib/modules")
    populate(stock, donor, layer, runtime, work)
    iso_file(donor_iso, f"{BOOT}/vmlinuz-linux-hardened", work / "vmlinuz-linux-hardened")
    initramfs(donor_iso, bundle, work / "initrd", work)
    with tempfile.TemporaryDirectory(prefix=".omacarchy-", dir=output.parent) as staging:
        staged = Path(staging) / output.name
        finish(stock_iso, work, staged)
        # Publish complete files only. link refuses to replace another build.
        os.link(staged, output)
        try:
            os.link(str(staged) + ".sha256", str(output) + ".sha256")
        except OSError:
            output.unlink()
            raise

def populate(stock, donor, layer, runtime, work):
    repo = donor / "opt/arch-mac/repo"
    audio, = (work / "audio").glob("*.pkg.tar.zst")
    run(sys.executable, HERE / "packaging/add-mirror.py", stock, repo, layer, runtime, audio, work / "resolve")
    version, = (donor / "usr/lib/modules").iterdir()
    target = layer / "usr/lib/modules" / version.name
    target.mkdir(parents=True)
    run("rsync", "-a", "--exclude=/build", "--exclude=/source", str(version) + "/", str(target) + "/")
    run(HERE / "packaging/live-audio", repo, audio, layer, work / "audio-module", version.name)
    for pkg in ("b43-firmware", "facetimehd-firmware"):
        archive, = repo.glob(pkg + "-[0-9]*.pkg.tar.*st")
        run("bsdtar", "-xf", archive, "-C", layer, "usr/lib/firmware")
    # Extract into a private runtime directory before the owner's macOS volume
    # is repartitioned. Leave the live radio alone when it carries the ISO.
    fetcher = layer / "usr/share/omacarchy-fetch-apple-firmware"
    fetcher.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / "pkgbuilds/apple-bcm-firmware-fetcher/apple-bcm-firmware-fetcher", fetcher)
    replace_once(fetcher, "brcm_dir=/lib/firmware/brcm", "brcm_dir=/run/omacarchy-firmware/brcm")
    replace_once(fetcher, "\nreload_kernel_modules\n", "\n# The NBD connection can depend on this radio.\n")
    share = layer / "usr/share/omacarchy"
    shutil.copytree(DATA, share, ignore=shutil.ignore_patterns("__pycache__"))
    units = layer / "etc/systemd/system"
    (units / "multi-user.target.wants").mkdir(parents=True)
    shutil.copy(HERE / "live/omacarchy-live.service", units)
    (units / "multi-user.target.wants/omacarchy-live.service").symlink_to("../omacarchy-live.service")
    # The live root keeps its native configurator and btrfs image writer.
    # Request matching kernel headers before DKMS and build a UKI for that kernel.
    cfg = layer / "root/configurator"
    cfg.parent.mkdir(mode=0o750)
    shutil.copy(stock / "root/configurator", cfg)
    replace_once(cfg, 'detect_kernel() {', 'detect_kernel() {\n  if [[ $(uname -r) == *-hardened ]]; then echo linux-hardened; return; fi')
    module = Path("usr/share/omarchy-iso/orchestrator/phases_impl.py")
    (layer / module.parent).mkdir(parents=True, exist_ok=True)
    shutil.copy(stock / module, layer / module)
    run("patch", "--batch", "--fuzz=0", "-p1", "-i", HERE / "live/finalizer.patch", cwd=layer / module.parent)
    # A driver package's global wl blacklist must never disable the open radios.
    modprobe = layer / "etc/modprobe.d"
    modprobe.mkdir(parents=True)
    (modprobe / "broadcom-wl-dkms.conf").write_text("blacklist wl\n")
    (modprobe / "facetimehd.conf").write_text("blacklist bdc_pci\n")

def finish(stock, work, output):
    run("mksquashfs", work / "layer", work / "omacarchy.sfs", "-noappend", "-no-progress", "-all-root",
        "-comp", "zstd", "-Xcompression-level", "8", "-processors", "4", "-b", "1M")
    run(*iso_command(stock, work, f"stdio:{output}"))
    Path(str(output) + ".sha256").write_text(f"{sha256(output)}  {output.name}\n")

def iso_command(stock, work, device):
    grub = work / "grub.cfg"
    iso_file(stock, "boot/grub/grub.cfg", grub)
    text = grub.read_text()
    if "set live_kernel=linux-t2" not in text:
        raise ValueError("Unrecognized GRUB kernel selection")
    options = capture(HERE / "grub-options")
    text = text.replace("set live_kernel=linux-omarchy", options + "\nset live_kernel=linux-omarchy")
    text = text.replace(" archisobasedir=arch archisosearchuuid=", " ${omacarchy_options} archisobasedir=arch archisosearchuuid=")
    grub.write_text(text.replace("linux-t2", "linux-hardened").replace('menuentry "Omarchy (x86_64,', 'menuentry "OMACARCHY (x86_64,'))
    run("grub-script-check", grub)
    release = work / "release"
    release.write_text("OMACARCHY 4.5.0 x86_64\n")
    pvd = capture("xorriso", "-indev", stock, "-pvd_info")
    stamp = re.search(r"Creation Time:\s*(\d{16})", pvd)[1]
    # The stock boot configuration finds the medium by this filesystem UUID.
    args = ["xorriso", "-indev", stock, "-outdev", device, "-boot_image", "any", "replay",
            "-volume_date", "uuid", stamp, "-map", grub, "/boot/grub/grub.cfg"]
    args += ["-map", release, "/boot/omacarchy-release",
             "-find", "/boot/omacarchy-release", "-exec", "sort_weight", "300000000", "--"]
    for name in ["vmlinuz-linux-hardened", "initramfs-linux-hardened.img"]:
        args += ["-map", work / name, f"/{BOOT}/{name}"]
    args += ["-map", work / "omacarchy.sfs", "/arch/x86_64/omacarchy.sfs", "-commit", "-end"]
    return args

if __name__ == "__main__":
    assemble(*map(Path, sys.argv[1:]))
