#!/usr/bin/env python3
"""Validate real GNU-make staging against the inactive Arch-package contract."""
import argparse, pathlib, stat, sys

def audit(root, component, with_license=False):
    errors = []
    needed = {
        "journal": ["usr/bin/t2journal"],
        "common": ["usr/lib/t2-services/lifecycle.py", "usr/lib/t2-services/t2-ncm-sleep",
                   "usr/lib/systemd/system/t2-services-suspend.service",
                   "usr/share/kait2en/arch-integration/common/NetworkManager/10-t2-services.conf"],
        "touchid": ["usr/bin/t2-touchid", "usr/lib/systemd/system/kait2en-t2-touchid.service",
                    "usr/share/kait2en/arch-integration/touchid/fprintd/kait2en-t2-touchid.conf",
                    "usr/share/kait2en/arch-integration/touchid/dbus/org.kait2en.TouchId.conf",
                    "usr/share/kait2en/arch-integration/touchid/config/t2-touchid.conf"]
    }[component]
    for relative in needed:
        path = root / relative
        if not path.is_file(): errors.append("missing " + relative)
        elif path.stat().st_mode & 0o022: errors.append("writable by another principal: " + relative)
    for relative in ["etc", "usr/lib/systemd/system/fprintd.service.d",
                     "usr/lib/systemd/system/multi-user.target.wants"]:
        path = root / relative
        if path.exists() and any(p.is_file() or p.is_symlink() for p in path.rglob("*")):
            errors.append("active integration present: " + relative)
    for path in root.rglob("*"):
        if path.is_symlink(): errors.append("unexpected package symlink: " + str(path.relative_to(root)))
    unit = root / "usr/lib/systemd/system/kait2en-t2-touchid.service"
    if component == "touchid" and unit.exists():
        text = unit.read_text()
        if "network-online.target" in text: errors.append("bridge waits for global network-online")
        if "ExecStart=/usr/bin/t2-touchid " not in text: errors.append("incorrect native executable path")
        if "RuntimeDirectoryMode=0700" not in text: errors.append("virtual authentication socket directory is not private")
    binary = root / "usr/bin/t2-touchid"
    if component == "touchid" and binary.exists():
        if binary.read_bytes()[:4] != b"\x7fELF": errors.append("daemon is not a real native ELF binary")
        if stat.S_IMODE(binary.stat().st_mode) != 0o755: errors.append("incorrect daemon mode")
    if component == "journal":
        actual = {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()}
        expected = {"usr/bin/t2journal"}
        if with_license:
            expected.add("usr/share/licenses/t2-journal/LICENSE")
            license_file = root/"usr/share/licenses/t2-journal/LICENSE"
            if not license_file.is_file() or stat.S_IMODE(license_file.stat().st_mode) != 0o644:
                errors.append("missing or incorrect journal license")
        if actual != expected: errors.append("unexpected journal payload")
        binary = root/"usr/bin/t2journal"
        if binary.is_file():
            with binary.open("rb") as stream: header = stream.read(20)
            if len(header) != 20 or header[:6] != b"\x7fELF\x02\x01" or int.from_bytes(header[18:20], "little") != 62:
                errors.append("journal is not an x86_64 ELF binary")
            if stat.S_IMODE(binary.stat().st_mode) != 0o755: errors.append("incorrect journal mode")
        for directory in root.rglob("*"):
            if directory.is_dir() and not directory.is_symlink() and stat.S_IMODE(directory.stat().st_mode) != 0o755:
                errors.append("incorrect journal directory mode: " + str(directory.relative_to(root)))
    return errors

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=pathlib.Path, required=True)
    parser.add_argument("--component", choices=["common", "touchid", "journal"], required=True)
    parser.add_argument("--with-license", action="store_true")
    args = parser.parse_args()
    problems = audit(args.root, args.component, args.with_license)
    for problem in problems: print("FAIL:", problem)
    print("STAGING_CONTRACT", "FAIL" if problems else "PASS", args.component)
    sys.exit(bool(problems))
