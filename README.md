# OMACARCHY

OMACARCHY is a fork of Omarchy 4.5.0 for Intel Macs. It uses Omarchy’s configurator, partitioner, Btrfs system image, Limine bootloader and desktop. Its live kernel and installed hardware setup use the driver profiles from Arch-on-Mac.

The installer selects the Mac model from DMI and the Wi-Fi driver from the radio’s PCI ID. The T2 profiles use the KaiT2en bridge, keyboard, trackpad, audio, fan, Touch Bar and Touch ID packages. Earlier models get their own keyboard, cooling, FaceTime HD camera and Cirrus audio support. The image also carries Thunderbolt networking and Target Disk Mode, Broadcom Wi-Fi, Bluetooth, Intel and discrete graphics drivers, and APFS support. Apple-specific radio firmware can be recovered from a readable macOS volume before partitioning. An owner whose firmware is unavailable at install time can run the included `apple-bcm-firmware-fetcher` against their macOS installation.

## Build the Intel Mac ISO

Build on x86_64 Arch Linux as a regular user with sudo. The builder uses makepkg, pacman, Python 3.11 or newer, btrfs-progs, squashfs-tools, libarchive, xorriso, rsync, patch, mkinitcpio, kmod, bubblewrap, gcc, make and zstd. It needs space for the temporary extracted hardware packages and the roughly 7 GB output ISO. Set `TMPDIR` to select the build filesystem.

```sh
mac/build-image omarchy-4.5.0.iso arch-on-mac-2026.11.28-base-x86_64.iso \
    esp-linux.zip OMACARCHY-4.5.0-x86_64.iso
sha256sum -c OMACARCHY-4.5.0-x86_64.iso.sha256
```

The first input is the official Omarchy 4.5.0 x86_64 ISO. The second is the Arch-on-Mac hardware release with its adjacent SHA-256 file. The third is the matching EFI bootstrap built without saved Wi-Fi credentials. They supply the upstream system image, binary driver packages and early network tools. The builder builds the fork’s runtime from this checkout, builds the Mac Cirrus codec against the release kernel without network access, and includes both in the installation media. USB boot works offline. An Intel Mac selects `linux-hardened` at the EFI boot menu. [Omarchy source](https://github.com/omacom/omarchy/tree/v4.5.0) · [Omarchy ISO source](https://github.com/omacom/omarchy-iso/tree/d5136a697)

## Boot over Thunderbolt or Wi-Fi

Serve the same OMACARCHY ISO you use to build the EFI archive. The bootstrap uses a read-only NBD export named `archiso` on TCP port 10809. For Wi-Fi fallback, run another instance of `mac/serve-iso` on the server's reachable LAN address and pass both addresses, separated by a comma, to `mac/build-efi`. Restrict NBD access to the installation networks.

### Start a direct Thunderbolt boot server

On a Linux host with NetworkManager, install Python and the commands `dnsmasq`, `qemu-nbd` and `nbdinfo`. Connect the Macs with a Thunderbolt data cable. The examples use an otherwise unused `192.168.248.0/24` subnet. The setup script creates two NetworkManager profiles. The dummy profile holds the server address while the target is still in Target Disk Mode. The Thunderbolt profile supplies DHCP when the live installer starts its Thunderbolt network interface.

```bash
sudo mac/setup-thunderbolt-boot 192.168.248.1
mac/serve-iso OMACARCHY-4.5.0-x86_64.iso 192.168.248.1
```

Leave the foreground server running until installation finishes. From another terminal, use `nbdinfo nbd://192.168.248.1:10809/archiso` to check that it exports the expected ISO size and reports `is_read_only: true`. If the Mac waits for the ISO, check `nmcli device status` for the Thunderbolt interface on the server. Activate the profile with `sudo nmcli connection up omacarchy-boot-thunderbolt` if the interface is present and the profile is inactive. Once installation is complete, stop the server with Ctrl+C and delete the two profiles with `sudo nmcli connection delete omacarchy-boot-thunderbolt omacarchy-boot-address`.

If a network boot stalls during systemd startup, check the server's DHCP log with `sudo journalctl -b -t dnsmasq-dhcp`. The initramfs and the live system should get the same IPv4 address. Older EFI bundles can acquire a different lease when the live system starts, cutting off the ISO while boot jobs are still reading it. Rebuild the ISO and EFI bundle from this checkout for the DHCP handoff fix, or configure the DHCP server to reserve one IPv4 address for the Mac's Thunderbolt MAC address across both boot stages.

### Prepare the Mac’s internal disk from Linux

This procedure erases the target disk’s partition layout, including macOS and local recovery if present. Back up anything you need, including Apple Wi-Fi firmware, before erasing. On a T2 Mac, set Secure Boot to **No Security** from macOS Recovery before erasing. If you plan to use an external EFI volume, also allow booting from external media. [Apple Startup Security Utility](https://support.apple.com/guide/mac-help/use-macos-recovery-on-an-intel-based-mac-mchl338cf9a8/mac)

Install `targetdm-dkms` and the headers for the running host kernel. Turn on the Intel Mac while holding **T**, then connect it over Thunderbolt. Identify the whole disk by its size and the attached device. If the driver is already loaded read-only, unmount its volumes and unload it before loading it with write access. [Apple Intel Mac boot modes](https://support.apple.com/guide/security-pdf/boot-modes-sec7703b1423/web)

```bash
sudo modprobe targetdm writable=1
lsblk -o PATH,SIZE,RO,TYPE,MOUNTPOINTS
mac/build-efi OMACARCHY-4.5.0-x86_64.iso 192.168.248.1 OMACARCHY-efi.zip
sudo mac/prepare-target-disk --erase /dev/tdm-1-1.0 OMACARCHY-efi.zip
sudo modprobe -r targetdm
```

Replace `/dev/tdm-1-1.0` with the device shown on your host. The writer needs Python, util-linux, udev and dosfstools. It validates the EFI archive, creates a fresh GPT with one 1 GiB FAT32 EFI System Partition, and leaves the rest of the disk available for installation. It checks the partition table and filesystem, then reads back the three EFI files. The erase removes old filesystem signatures and does not securely overwrite the drive.

Shut down the Mac to exit Target Disk Mode. Keep the cable connected, power on while holding **Option**, and select **EFI Boot**. The bootstrap requests DHCP over Thunderbolt or Ethernet and offers a Wi-Fi picker when a supported radio can scan. Once the installer is running from the NBD export, use the whole-disk install option for the Mac's internal disk. For a removable bootstrap instead, extract the same ZIP to the root of a blank FAT32 EFI boot volume.

## Driver sources and tests

The target hook lives in `install/hardware/apple/intel-mac.sh`. The model and PCI tables, driver selection and target configuration live in `install/hardware/apple/omacarchy/`. Package sources and patches live in `mac/pkgbuilds/`. KaiT2en’s individual driver packages come from the verified hardware mirror. Rebuild this fork when adopting a new Omarchy or kernel release. The upstream Omarchy update channel serves its own runtime package.

The Target Disk Mode host package `targetdm-dkms 1.3-1` comes from driver commit `fb3f642`. It tests reads before allowing transfers above 1 MiB, with a default ceiling of 8 MiB and 32 µs interrupt moderation. Duplex I/O is opt-in. The earlier 1.2 build reached 641 MB/s on a 10 Gb/s Thunderbolt link and matched 224 read checksums. The 1.3 downshift and duplex paths passed simulated checks and still need hardware verification. [Driver source and README](https://github.com/arf-io/target-disk-mode/tree/fb3f642d580b95417bb9145c0777e13534def6e0)

To release a driver update, update the driver's README and DKMS version in the source repository, then copy the committed sources into the matching package recipes. Set `pkgver` to the new DKMS version, reset `pkgrel` to 1, refresh the checksums, and build with `makepkg`. Verify the package builds its module against the running host kernel and check a read-back after unmounting and reattaching a target. The ISO picks up the packaged driver on the next build with a refreshed Arch-on-Mac hardware release. [Omarchy package recipe](https://github.com/arf-io/omarchy-intel-mac-pkgs/tree/omacarchy/pkgbuilds/targetdm-dkms)

The ISO integration test uses the upstream ISO test harness, a new virtual disk, Apple SMBIOS and a network restricted to a local SSH connection. It installs, boots the disk with the ISO detached, and checks the running kernel, the driver modules and the display manager.

```sh
git clone https://github.com/omacom/omarchy-iso.git /tmp/omacarchy-iso-tools
git -C /tmp/omacarchy-iso-tools checkout d5136a697
mac/test-install OMACARCHY-4.5.0-x86_64.iso /tmp/omacarchy-iso-tools /tmp/omacarchy-vm MacBookPro11,4
```

## The Omarchy Manual

The manual lives in [`manual/`](manual/), which is its authoritative source.

- [Welcome to Omarchy!](manual/01-welcome-to-omarchy.md)

**The Basics**

- [Getting Started](manual/02-getting-started.md)
- [Coming From Mac or Windows](manual/03-coming-from-mac-or-windows.md)
- [Navigation](manual/04-navigation.md)
- [The top bar](manual/05-the-top-bar.md)
- [Themes](manual/06-themes.md)
- [Hotkeys](manual/07-hotkeys.md)
- [Unified Clipboard & History](manual/08-unified-clipboard-history.md)
- [Reminders](manual/09-reminders.md)
- [Notices](manual/10-notices.md)
- [Text Extraction & Dictation](manual/11-text-extraction-dictation.md)
- [Screenshots & Recording](manual/12-screenshots-recording.md)
- [Toggles, idle & screensaver](manual/13-toggles-idle-screensaver.md)
- [Omarchy CLI](manual/14-omarchy-cli.md)

**The Applications**

- [Terminal](manual/15-terminal.md)
- [Neovim](manual/16-neovim.md)
- [AI](manual/17-ai.md)
- [Development Tools](manual/18-development-tools.md)
- [Shell Tools](manual/19-shell-tools.md)
- [Shell Functions](manual/20-shell-functions.md)
- [TUIs](manual/21-tuis.md)
- [GUIs](manual/22-guis.md)
- [Browsers](manual/23-browsers.md)
- [Commercial apps/services](manual/24-commercial-apps-services.md)
- [Web Apps](manual/25-web-apps.md)
- [Gaming](manual/26-gaming.md)
- [Filling out PDFs](manual/27-filling-out-pdfs.md)
- [Windows VM](manual/28-windows-vm.md)
- [Other Packages](manual/29-other-packages.md)

**Configuration**

- [Updates](manual/30-updates.md)
- [Dotfiles](manual/31-dotfiles.md)
- [Shell plugins](manual/32-shell-plugins.md)
- [Monitors](manual/33-monitors.md)
- [Keyboard, Mouse, Trackpad](manual/34-keyboard-mouse-trackpad.md)
- [Networking](manual/35-networking.md)
- [System sleep](manual/36-system-sleep.md)
- [Hardware authentication](manual/37-hardware-authentication.md)
- [Fonts](manual/38-fonts.md)
- [Backgrounds](manual/39-backgrounds.md)
- [Prompt](manual/40-prompt.md)
- [Branding](manual/41-branding.md)
- [Common tweaks](manual/42-common-tweaks.md)
- [Making your own theme](manual/43-making-your-own-theme.md)

**The Rest**

- [Mac support](manual/44-mac-support.md)
- [Troubleshooting](manual/45-troubleshooting.md)
- [FAQ](manual/46-faq.md)
- [System snapshots](manual/47-system-snapshots.md)
- [Security](manual/48-security.md)
- [Omarchy on...](manual/49-omarchy-on.md)
- [Dual Boot Install](manual/50-dual-boot-install.md)
- [Unattended Installs](manual/51-unattended-installs.md)

## License

Omarchy is released under the [MIT License](https://opensource.org/licenses/MIT).
