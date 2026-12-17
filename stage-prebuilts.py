#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0

import argparse
import hashlib
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path


KERNEL_RELEASE = "6.6.118-android15-8-gc4127a25dcf3-ab15863337-4k"
STOCK_DTBO_TABLE_SHA256 = "9af28646ef1f543679a47965e3d3e0fd785411330dcb72bd3c81840a473145a3"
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
    # Keep the stock table layout. The Android build appends a new AVB footer.
    with source.open("rb") as stream:
        magic, size, header_size, entry_size, count, entries, _, version = struct.unpack(
            ">8I", stream.read(32)
        )
        if (magic, header_size, entry_size, count, entries, version) != (
            0xD7B7AB1E, 32, 32, 22, 32, 0
        ) or not 32 <= size <= source.stat().st_size:
            raise ValueError(f"Invalid DTBO table in {source}")
        stream.seek(0)
        table = bytearray(stream.read(size))
    if hashlib.sha256(table).hexdigest() != STOCK_DTBO_TABLE_SHA256:
        raise ValueError(f"Unexpected stock DTBO contents in {source}")

    # Stock entries 0–20 have a trip-only PM7250B CPU map. Entry 21 has no stub.
    # Remove the node and its trip phandle fixup before the base/overlay merge.
    cpu_map = "/fragment@18/__overlay__/socd/cooling-maps/socd_cpu_6_7"
    overlay = target.parent / ".socd-overlay.dtbo"
    for index in range(21):
        entry = entries + index * entry_size
        length, offset = struct.unpack_from(">II", table, entry)
        overlay.write_bytes(table[offset:offset + length])
        subprocess.run(
            ["fdtput", "-r", overlay, cpu_map, "/__local_fixups__" + cpu_map],
            check=True,
        )
        patched = overlay.read_bytes()
        if len(patched) > length:
            raise ValueError(f"Patched DTBO entry {index} exceeds its stock span")
        struct.pack_into(">I", table, entry, len(patched))
        table[offset:offset + length] = patched.ljust(length, b"\0")
    overlay.unlink()
    target.write_bytes(table)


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

    # Verify every existing file before filling or migrating the local stock DTBO.
    replace_dtbo = False
    for path in sorted(existing_paths):
        existing_hash = digest(destination / path)
        if path == Path("dtbo.img") and existing_hash == STOCK_DTBO_TABLE_SHA256:
            replace_dtbo = True
        elif existing_hash != digest(staged / path):
            raise ValueError(f"SHA-256 mismatch for {destination / path}")
    for path in sorted(staged_paths - existing_paths):
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.hardlink_to(staged / path)
    if replace_dtbo:
        (staged / "dtbo.img").replace(destination / "dtbo.img")


def main():
    parser = argparse.ArgumentParser(description="Stage the verified mist HyperOS 4 kernel")
    parser.add_argument("firmware", type=Path, help="Unpacked HyperOS 4 firmware directory")
    args = parser.parse_args()
    if shutil.which("fdtput") is None:
        parser.error("fdtput is required (provided by device-tree-compiler)")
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
    print(f"Verified stock kernel artifacts and corrected DTBO in {destination}")


if __name__ == "__main__":
    main()
