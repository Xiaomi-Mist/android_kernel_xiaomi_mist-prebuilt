# Redmi Note 17 5G stock kernel

The prebuilt kernel, DTB, DTBO, and modules come from the full HyperOS 4 OTA
`17OS4.0.261119.210009701.QCPEGL.S`. The kernel release is
`6.6.118-android15-8-gc4127a25dcf3-ab15863337-4k`.

The published `Image` and 96 system DLKM modules are byte-for-byte matches
for [Google GKI build 15863337](https://ci.android.com/builds/submitted/15863337/kernel_aarch64/latest).
The GPLv2 corresponding source and build scripts are available in the
[GKI source release](https://github.com/Xiaomi-Mist/android_kernel_xiaomi_mist-prebuilt/releases/tag/gki-source-15863337).

`uapi/include` contains arm64 userspace API headers exported with
`make ARCH=arm64 headers_install` from the release's `common.tar.gz`
at kernel/common commit `c4127a25dcf3c8923daffa62632816f6acf0e135`.
That source archive has SHA-256
`9225275fc7d8a29fa23d889358402dbb15b647204598df59614626e43b918efb`.
For compatibility with Android's libc, the export runs the existing LineageOS
`vendor/lineage/tools/clean_headers.sh` on `asm/signal.h`,
`asm-generic/signal.h`, and `linux/eventpoll.h`. This used LineageOS vendor commit
`be774b63454706df377dffaeaa2f55a06a4ecb72` and Bionic commit
`ff3bb041547924ac1a7504e4b3bd3ea18169ca2f`. The export omits
`linux/sched/types.h` so Bionic supplies its own copy without redefining
`sched_param`. The headers retain their upstream SPDX identifiers and the
associated license texts are in `LICENSES/`.

The DTB, DTBO, and Xiaomi/Qualcomm vendor and recovery modules are supplied by
the local firmware staging step. Staging uses `fdtput` from
`device-tree-compiler` to remove the incomplete PM7250B `socd` CPU cooling
map from the stock DTBO. It replaces the previously staged, verified stock
DTBO in existing checkouts.

After extracting the OTA payload, unpack the boot and vendor boot components
under `boot_components/`, vendor boot and recovery ramdisks under
`ramdisks/`, and the two DLKM filesystems under `filesystems/`. Leave the
original OTA partition images under `images/`. Run
`python3 stage-prebuilts.py path/to/HyperOS4` to verify the published files
and fill the remaining paths listed in `prebuilts/SHA256SUMS`.

The device-specific source releases are listed by [MiCode](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/tree/mist-w-oss).
