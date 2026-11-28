The bundled archives contain the `sound/hda` directory from Linux 7.2.15 and 7.3.6. These match the Omarchy base kernel and the Mac hardware kernel in this release. They retain the kernel source files’ SPDX license identifiers. The package build verifies the hashes of both archives.

| Upstream archive | SHA-256 |
| --- | --- |
| [linux-7.2.15.tar.xz](https://cdn.kernel.org/pub/linux/kernel/v7.x/linux-7.2.15.tar.xz) | `d0f6b1d7324c937ccaeb5c4ca7084bfcf71db2edb3e2d3a31f0ad83a681809ab` |
| [linux-7.3.6.tar.xz](https://cdn.kernel.org/pub/linux/kernel/v7.x/linux-7.3.6.tar.xz) | `8183d475a76a0faffa92d6cd500af421f589dfd0300a0f1060bb875e11d45723` |

The kernel changed its HDA jack table from an array to a linked list in 7.3. The compatibility patch allocates, appends and counts entries the same way as the matching kernel’s `sound/hda/common/jack.c`. The Mac-specific code still controls unsolicited jack events. [Linux 7.3.6 HDA jack code](https://github.com/gregkh/linux/blob/v7.3.6/sound/hda/common/jack.c) · [Mac driver source](https://github.com/davidjo/snd_hda_macbookpro/tree/89b22ff90b86468b186706861dd18663562defa7)
