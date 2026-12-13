#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0

import argparse
import hashlib
import shutil
import struct
import tempfile
from pathlib import Path


KERNEL_RELEASE = "6.6.118-android15-8-gc4127a25dcf3-ab15863337-4k"
RECOVERY_AUDIO_MODULES = (
    "q6_pdr_dlkm.ko",
    "q6_notifier_dlkm.ko",
    "snd_event_dlkm.ko",
    "gpr_dlkm.ko",
    "spf_core_dlkm.ko",
    "adsp_loader_dlkm.ko",
)
RECOVERY_TOUCH_MODULES = (
    "lct_tp.ko",
    "xiaomi_tp.ko",
    "qts.ko",
    "focaltech_fts.ko",
    "ft3683g_spi.ko",
    "gt9916k_spi.ko",
    "goodix_ts.ko",
)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_checksums(directory, manifest):
    for line in manifest.read_text().splitlines():
        expected, name = line.split(maxsplit=1)
        if digest(directory / name) != expected:
            raise ValueError(f"SHA-256 mismatch for {directory / name}")


def stock_load_list(path):
    return list(dict.fromkeys(
        Path(line.strip()).name for line in path.read_text().splitlines() if line.strip()
    ))


def write_load_list(destination, name, modules):
    missing = [module for module in modules if not (destination / module).is_file()]
    if missing:
        raise ValueError(f"{name} references missing modules: {', '.join(missing)}")
    (destination / name).write_text("".join(f"{module}\n" for module in modules))


def stage_modules(source, destination):
    destination.mkdir(parents=True)
    for module in sorted(source.rglob("*.ko")):
        target = destination / module.name
        if target.exists():
            raise ValueError(f"Duplicate module basename in {source}: {module.name}")
        shutil.copyfile(module, target)
    write_load_list(destination, "modules.load", stock_load_list(source / "modules.load"))
    for name in ("modules.blocklist", "modules.options"):
        if (source / name).is_file():
            shutil.copyfile(source / name, destination / name)


def stage_dtbo(source, target):
    # Copy the DT table only. The Android build appends the new AVB footer.
    with source.open("rb") as stream:
        magic, size = struct.unpack(">II", stream.read(8))
        if magic != 0xD7B7AB1E or not 32 <= size <= source.stat().st_size:
            raise ValueError(f"Invalid DTBO table in {source}")
        stream.seek(0)
        target.write_bytes(stream.read(size))


def stage(firmware, output):
    boot = firmware / "boot_components"
    ramdisks = firmware / "ramdisks"
    filesystems = firmware / "filesystems"
    ramdisk_modules = ramdisks / "vendor_boot/lib/modules"
    recovery_modules = ramdisks / "recovery/vendor/lib/modules"
    vendor_modules = filesystems / "vendor_dlkm/lib/modules"
    # The separate stock flatten/ copy has vermagic from an older build.
    system_modules = filesystems / "system_dlkm/lib/modules" / KERNEL_RELEASE

    kernel = (boot / "boot/kernel").read_bytes()
    if KERNEL_RELEASE.encode() not in kernel:
        raise ValueError("Unexpected stock kernel release")
    (output / "Image").write_bytes(kernel)
    (output / "dtbs").mkdir()
    shutil.copyfile(boot / "vendor_boot/dtb", output / "dtbs/stock.dtb")
    stage_dtbo(firmware / "images/dtbo.img", output / "dtbo.img")

    staged_ramdisk = output / "modules/vendor_boot"
    stage_modules(ramdisk_modules, staged_ramdisk)
    stage_modules(vendor_modules, output / "modules/vendor_dlkm")
    stage_modules(system_modules, output / "modules/system_dlkm")

    for name in RECOVERY_AUDIO_MODULES:
        shutil.copyfile(recovery_modules / name, staged_ramdisk / name)
    for name in RECOVERY_TOUCH_MODULES:
        shutil.copyfile(vendor_modules / name, staged_ramdisk / name)
    recovery_order = stock_load_list(ramdisk_modules / "modules.load.recovery")
    recovery_order.extend(RECOVERY_AUDIO_MODULES + RECOVERY_TOUCH_MODULES)
    write_load_list(staged_ramdisk, "modules.load.recovery", dict.fromkeys(recovery_order))

    files = sorted(path for path in output.rglob("*") if path.is_file())
    manifest = "".join(f"{digest(path)}  {path.relative_to(output)}\n" for path in files)
    (output / "SHA256SUMS").write_text(manifest)


def fill_prebuilts(staged, destination):
    staged_paths = {path.relative_to(staged) for path in staged.rglob("*") if path.is_file()}
    existing_paths = set()
    for path in destination.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink in {destination}: {path}")
        if path.is_file():
            existing_paths.add(path.relative_to(destination))
    if not existing_paths <= staged_paths:
        raise ValueError(f"Unexpected file layout in {destination}")

    # Verify every existing file before filling the files absent from a checkout.
    for path in sorted(existing_paths):
        if digest(destination / path) != digest(staged / path):
            raise ValueError(f"SHA-256 mismatch for {destination / path}")
    for path in sorted(staged_paths - existing_paths):
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.hardlink_to(staged / path)


def main():
    parser = argparse.ArgumentParser(description="Stage the verified mist HyperOS 4 kernel")
    parser.add_argument("firmware", type=Path, help="Unpacked HyperOS 4 firmware directory")
    args = parser.parse_args()
    repository = Path(__file__).resolve().parent
    verify_checksums(args.firmware / "images", repository / "stock-images.sha256")
    destination = repository / "prebuilts"
    if destination.is_symlink():
        raise ValueError(f"Unexpected symlink: {destination}")
    with tempfile.TemporaryDirectory(prefix=".prebuilts-", dir=repository) as temporary:
        output = Path(temporary) / "prebuilts"
        output.mkdir()
        stage(args.firmware, output)
        if destination.exists():
            fill_prebuilts(output, destination)
        else:
            output.rename(destination)
    print(f"Verified stock kernel artifacts in {destination}")


if __name__ == "__main__":
    main()
