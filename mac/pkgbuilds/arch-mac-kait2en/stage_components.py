#!/usr/bin/env python3
"""Stage actual upstream assets without activating authentication or networking."""
import argparse, os, pathlib, shutil, subprocess

def stage(source, root, component, target):
    kernel_uid = next((int(line.split()[1]) for line in pathlib.Path("/proc/self/status").read_text().splitlines() if line.startswith("Uid:")), None)
    if kernel_uid is None or kernel_uid == 0: raise SystemExit("Build/staging must run as the agent user, never root")
    source, root = source.resolve(), root.resolve()
    if root == pathlib.Path("/") or root == source or root in source.parents:
        raise SystemExit("Unsafe staging root")
    if root.exists() and any(root.iterdir()): raise SystemExit('Staging root must be empty; existing data preserved')
    root.mkdir(parents=True, exist_ok=True)
    old = os.umask(0o022)
    try:
        def move(relative, destination):
            origin = root / relative
            dest = root / destination
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists(): raise RuntimeError("Destination already exists: " + str(dest))
            shutil.move(str(origin), str(dest))
        if component == "common":
            subprocess.run(["make", "-C", str(source/"t2-services/shared"), "install",
                            "DESTDIR="+str(root), "PREFIX=/usr", "LIBEXECDIR=/usr/lib",
                            "SYSTEMD_UNIT_DIR=/usr/lib/systemd/system", "INSTALL_NETWORK_PROFILE=no"], check=True)
            asset = "usr/share/kait2en/arch-integration/common/NetworkManager/"
            move("etc/NetworkManager/conf.d/10-t2-services.conf", asset+"10-t2-services.conf")
            profile = root/(asset+"t2-ncm.nmconnection")
            shutil.copyfile(source/"t2-services/shared/integration/NetworkManager/t2-ncm.nmconnection", profile)
            profile.chmod(0o600)
        elif component == "journal":
            if target is None: raise SystemExit("--target-dir required for a real compiled binary")
            subprocess.run(["make", "-C", str(source/"t2-services/t2-journal"), "install",
                            "DESTDIR="+str(root), "PREFIX=/usr",
                            "TARGET_DIR="+str(target.resolve())], check=True)
        else:
            if target is None: raise SystemExit("--target-dir required for a real compiled binary")
            subprocess.run(["make","-C",str(source/"t2-services/t2-touchid"),"install",
                            "DESTDIR="+str(root),"PREFIX=/usr","SYSTEMD_UNIT_DIR=/usr/lib/systemd/system",
                            "TARGET_DIR="+str(target.resolve())],check=True)
            asset="usr/share/kait2en/arch-integration/touchid/"
            move("usr/lib/systemd/system/fprintd.service.d/kait2en-t2-touchid.conf",asset+"fprintd/kait2en-t2-touchid.conf")
            move("usr/share/dbus-1/system.d/org.kait2en.TouchId.conf",asset+"dbus/org.kait2en.TouchId.conf")
            move("etc/kait2en/t2-touchid.conf",asset+"config/t2-touchid.conf")
            unit=root/"usr/lib/systemd/system/kait2en-t2-touchid.service"
            text=unit.read_text().replace("After=NetworkManager.service network-online.target","After=NetworkManager.service").replace("Wants=NetworkManager.service network-online.target","Wants=NetworkManager.service")
            unit.write_text(text);unit.chmod(0o644)
        for relative in ["etc","usr/lib/systemd/system/fprintd.service.d","usr/share/dbus-1/system.d"]:
            path=root/relative
            if path.exists():
                for child in sorted(path.rglob("*"),key=lambda p:len(p.parts),reverse=True):
                    if child.is_dir() and not child.is_symlink():
                        try:child.rmdir()
                        except OSError:pass
                try:path.rmdir()
                except OSError:pass
    finally: os.umask(old)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=pathlib.Path,required=True)
    p.add_argument("--root",type=pathlib.Path,required=True)
    p.add_argument("--component",choices=["common","touchid","journal"],required=True)
    p.add_argument("--target-dir",type=pathlib.Path)
    a=p.parse_args();stage(a.source,a.root,a.component,a.target_dir)
