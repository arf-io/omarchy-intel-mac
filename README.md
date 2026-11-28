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

Serve the ISO as a read-only NBD export on the boot server. Use the server address reachable from the Mac. For Wi-Fi fallback, pass both the Thunderbolt-side address and the LAN-side address to `mac/build-efi` and make the export reachable through both interfaces.

```sh
qemu-nbd --read-only --persistent --shared=8 --format=raw --export-name=archiso \
    --bind=192.168.247.1 --port=10809 OMACARCHY-4.5.0-x86_64.iso
```

```sh
mac/build-efi OMACARCHY-4.5.0-x86_64.iso 192.168.247.1 OMACARCHY-efi.zip
```

Extract the ZIP at the root of a blank FAT32 EFI boot volume. Hold Option at startup and choose **EFI Boot**. The bootstrap raises the Thunderbolt interface, requests DHCP on links with carrier, and offers a Wi-Fi network picker when a supported radio can scan. The network supplies the entire OMACARCHY ISO to Omarchy’s installer. Leave the boot server running until installation finishes.

## Driver sources and tests

The target hook lives in `install/hardware/apple/intel-mac.sh`. The model and PCI tables, driver selection and target configuration live in `install/hardware/apple/omacarchy/`. Package sources and patches live in `mac/pkgbuilds/`. KaiT2en’s individual driver packages come from the verified hardware mirror. Rebuild this fork when adopting a new Omarchy or kernel release. The upstream Omarchy update channel serves its own runtime package.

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
