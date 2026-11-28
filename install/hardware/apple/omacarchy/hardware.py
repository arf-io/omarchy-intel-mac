"""Intel Mac driver selection shared by the live image and Omarchy's target setup."""
import argparse
import os
import re
import subprocess
import tomllib
from pathlib import Path

DATA = Path(__file__).resolve().parent
COMMON = ["linux-hardened", "linux-hardened-headers", "dkms", "linux-firmware", "intel-ucode",
          "targetdm-dkms", "bluez", "bluez-utils", "bolt", "thermald", "arch-mac-power",
          "omarchy-power-profiles-daemon", "iwd", "wpa_supplicant", "apfsprogs", "apfs-fuse-git",
          "linux-apfs-rw-dkms-git", "hfsprogs", "pcsclite", "ccid", "opensc", "libfido2"]
BASE_MODULES = ["btusb", "uvcvideo", "thunderbolt", "thunderbolt_net"]

def table(name):
    return tomllib.loads((DATA / f"{name}.toml").read_text())

def selection(model, pci):
    family = next((f for f in table("models")["family"] if re.fullmatch(f["match"], model)), None)
    chips = table("wifi")["chip"]
    return family, [chips[key] for key in dict.fromkeys(pci) if key in chips]

def packages(family, chips):
    if family is None:
        return []
    names = COMMON.copy()
    for group in ["graphics", *family["package_lists"]]:
        for line in (DATA / f"{group}.list").read_text().splitlines():
            name = line.partition("#")[0].strip()
            if name:
                names.append(name.split(":")[-1])
    for chip in chips:
        names.extend(chip["packages"])
    if family.get("apple_firmware") or any(c.get("apple_firmware") for c in chips):
        names.append("apple-bcm-firmware-fetcher")
    return list(dict.fromkeys(names))

def detect(sysfs):
    model = sysfs / "class/dmi/id/product_name"
    ids = []
    for device in (sysfs / "bus/pci/devices").glob("*"):
        if (device / "class").read_text().strip().startswith("0x0280"):
            ids.append(":".join((device / name).read_text().strip().removeprefix("0x")
                                for name in ("vendor", "device")))
    return model.read_text().strip() if model.exists() else "", ids

def write(root, name, text, mode=0o644):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(mode)

def configure(root, family, chips):
    wifi = [chip["module"] for chip in chips]
    options = list(family.get("modprobe", []))
    for chip in chips:
        options.extend(chip.get("modprobe", []))
    # Override broadcom-wl-dkms' blanket blacklist. Only wl-only adapters
    # should displace the open drivers on this machine.
    if "wl" in wifi:
        blacklists = ["b43", "bcma", "ssb", "brcmsmac"] + ([] if "brcmfmac" in wifi else ["brcmfmac"])
    else:
        blacklists = ["wl"]
    write(root, "etc/modprobe.d/broadcom-wl-dkms.conf", "".join(f"blacklist {m}\n" for m in blacklists))
    write(root, "etc/modprobe.d/omacarchy.conf", "\n".join(dict.fromkeys(options)) + "\n")
    modules = BASE_MODULES + family.get("modules_load", []) + wifi
    write(root, "etc/modules-load.d/omacarchy.conf", "\n".join(dict.fromkeys(modules)) + "\n")
    early = family.get("initramfs_modules", []) + ["usbhid", "hid_apple"]
    write(root, "etc/mkinitcpio.conf.d/zz-omacarchy.conf", "MODULES+=(" + " ".join(dict.fromkeys(early)) + ")\n")
    if family.get("cmdline"):
        write(root, "etc/limine-entry-tool.d/omacarchy.conf",
              'KERNEL_CMDLINE[default]+=" ' + " ".join(family["cmdline"]) + '"\n')
    if chips:
        backend = next((c["nm_backend"] for c in chips if "nm_backend" in c), "wpa_supplicant")
        write(root, "etc/NetworkManager/conf.d/90-omacarchy-wifi.conf", f"[device]\nwifi.backend={backend}\n")

def run(*args):
    subprocess.run(args, check=True)

def t2_services(model):
    assets = Path("/usr/share/kait2en/arch-integration")
    for source, dest, mode in (
        ("common/NetworkManager/10-t2-services.conf", "/etc/NetworkManager/conf.d/10-t2-services.conf", "644"),
        ("common/NetworkManager/t2-ncm.nmconnection", "/etc/NetworkManager/system-connections/t2-ncm.nmconnection", "600"),
        ("touchid/dbus/org.kait2en.TouchId.conf", "/etc/dbus-1/system.d/org.kait2en.TouchId.conf", "644"),
        ("touchid/fprintd/kait2en-t2-touchid.conf", "/etc/systemd/system/fprintd.service.d/kait2en-t2-touchid.conf", "644"),
    ):
        run("install", "-Dm" + mode, assets / source, dest)
    user = os.environ.get("OMARCHY_INSTALL_USER")
    conf = Path("/etc/kait2en/t2-touchid.conf")
    if not conf.exists():
        settings = (assets / "touchid/config/t2-touchid.conf").read_text()
        settings = re.sub(r"(?m)^T2_TOUCHID_BIND_USER=.*$", "", settings)
        write(Path("/"), "etc/kait2en/t2-touchid.conf", settings + (f"\nT2_TOUCHID_BIND_USER={user}\n" if user else ""), 0o600)
    unit = "t2-fancontrol.service"
    write(Path("/"), f"etc/systemd/system/{unit}", (Path("/usr/lib/systemd/system") / unit).read_text()
          .replace("After=multi-user.target", "After=systemd-modules-load.service"))
    run("systemctl", "enable", "t2-services-suspend.service", "kait2en-t2-touchid.service",
        "kait2en-t2-remote.service", unit)
    if model.startswith("MacBookPro"):
        if user:
            run("usermod", "-aG", "kait2en-touchbar", user)
        run("systemctl", "--global", "enable", "kait2en-touchbar.service")
        run("systemctl", "enable", "kait2en-touchbar-attach.service")

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["live", "target", "supports", "packages", "all-packages"])
    args = cli.parse_args()
    if args.action == "all-packages":
        names = set()
        for family in table("models")["family"]:
            names.update(packages(family, list(table("wifi")["chip"].values())))
        print("\n".join(sorted(names)))
        return
    model, ids = detect(Path("/sys"))
    family, chips = selection(model, ids)
    if args.action == "supports":
        raise SystemExit(0 if family else 1)
    if not family:
        return
    if args.action == "packages":
        print("\n".join(packages(family, chips)))
        return
    if args.action == "target":
        run("omarchy-pkg-add", *packages(family, chips))
    configure(Path("/"), family, chips)
    if args.action == "live":
        for chip in chips:
            if chip["module"] == "wl":
                for module in ["b43", "brcmsmac", "bcma", "ssb"]:
                    subprocess.run(["modprobe", "-r", module], stderr=subprocess.DEVNULL)
            run("modprobe", chip["module"])
        return
    run("systemctl", "enable", "bluetooth.service", "thermald.service", "power-profiles-daemon.service",
        "pcscd.socket", "arch-mac-power-source.service",
        *family.get("services", []))
    run("systemctl", "add-wants", "multi-user.target", "bolt.service")
    if family["kernel"] == "t2":
        t2_services(model)

if __name__ == "__main__":
    main()
