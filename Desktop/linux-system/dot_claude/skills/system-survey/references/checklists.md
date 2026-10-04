# Survey checklists

Starting points, not a fixed script: follow up on whatever the first answers reveal (an unfamiliar service, a locally built package, a custom unit). Prefer commands that exist on the system; check with `command -v` before relying on one. Commands marked **root** must go to the user as `! sudo ...`.

## hardware.md

- Platform: `cat /sys/class/dmi/id/{sys_vendor,product_name,product_version,product_family,board_vendor,board_name,bios_vendor,bios_version}` (do not record serial numbers).
- CPU and memory: `lscpu`, `free -h`.
- PCI devices and drivers: `lspci -nnk` — GPUs, network, audio, storage controllers with the kernel module in use.
- GPU from user space: `nvidia-smi -L` if NVIDIA; DRM devices under `/sys/class/drm/` and which outputs belong to which card.
- USB devices that matter: `lsusb`.
- Disks: `lsblk -d -o NAME,MODEL,SIZE,TRAN,ROTA`.
- Battery: `/sys/class/power_supply/BAT*/{manufacturer,model_name,technology,energy_full_design}`.
- Platform drivers and sensors: `lsmod`, `/sys/class/hwmon/hwmon*/name`, WMI devices and bound drivers under `/sys/bus/wmi/devices/*/driver`.

## storage.md

- Layout: `lsblk -o NAME,SIZE,TYPE,FSTYPE,LABEL,UUID,PARTLABEL,MOUNTPOINTS`.
- Persistent mounts: `/etc/fstab`, `/etc/crypttab`; current mounts and options: `findmnt -R -o TARGET,SOURCE,FSTYPE,OPTIONS /`.
- Encryption: kernel command line in `/etc/default/grub` and `/proc/cmdline`; **root** `cryptsetup luksDump <device>` for LUKS version only (no key slot details).
- Btrfs: `btrfs filesystem show`; **root** `btrfs subvolume list -a /` for the subvolume tree.
- Swap: `swapon --show`, swap entries in fstab, zram (`zramctl`).
- Snapshots: `/etc/snapper/configs/*` (may need **root**), `systemctl list-timers` for snapper timers and their drop-ins (`systemctl cat snapper-timeline.timer`).
- Other drives: partitions not in fstab and not mounted — record them as present and not mounted.

## components.md

- Base: `/etc/os-release`, init, package manager, `/etc/locale.conf`, `/etc/vconsole.conf`, `readlink /etc/localtime`.
- Boot: boot mode (`/sys/firmware/efi` exists?), bootloader and its config (`/etc/default/grub`, EFI image path), `/etc/mkinitcpio.conf` hooks and modules.
- Packages that are not plain repo installs: `pacman -Qm` (AUR/local), `IgnorePkg` in `/etc/pacman.conf`, `dkms status`, sources of local builds (e.g. under `~/.local/src/`).
- Services: `systemctl list-unit-files --state=enabled`, `systemctl --user list-unit-files --state=enabled`, custom units in `/etc/systemd/system/` and `~/.config/systemd/user/`, drop-ins (`systemctl cat <unit>`), scripts in `/usr/local/bin/`.
- Kernel module options: `/etc/modprobe.d/`, `/etc/modules-load.d/`.
- Graphical session: display manager config, compositor config and its `exec-once` entries, autostart entries, portals.
- Dotfiles: `chezmoi source-path`, `chezmoi managed` — which configs are managed and where their source lives.
- Network: NetworkManager and resolver config files (not the connection profiles), SSH server config, VPN services, firewall (`nft list ruleset` may need **root**; record only who owns the configuration).
- Containers and user-level daemons: Docker/Compose projects, Syncthing folders, other daemons found among enabled units.
- Audio, Bluetooth, power management services.
- Project copies: if the project has a `files/` directory, it mirrors system files by path; note in the relevant section that a copy exists, and report any copy that differs from the system file.
