# Redmi Note 17 5G stock kernel

The prebuilt kernel, DTB, DTBO, and modules come from the full HyperOS 4 OTA
`17OS4.0.261119.210009701.QCPEGL.S`. The kernel release is
`6.6.118-android15-8-gc4127a25dcf3-ab15863337-4k`.

The published `Image` and 96 system DLKM modules are byte-for-byte matches
for [Google GKI build 15863337](https://ci.android.com/builds/submitted/15863337/kernel_aarch64/latest).
The GPLv2 corresponding source and build scripts are available in the
[GKI source release](https://github.com/Xiaomi-Mist/android_kernel_xiaomi_mist-prebuilt/releases/tag/gki-source-15863337).

The DTB, DTBO, and Xiaomi/Qualcomm vendor and recovery modules are supplied by
the local firmware staging step.

After extracting the OTA payload, unpack the boot and vendor boot components
under `boot_components/`, vendor boot and recovery ramdisks under
`ramdisks/`, and the two DLKM filesystems under `filesystems/`. Leave the
original OTA partition images under `images/`. Run
`python3 stage-prebuilts.py path/to/HyperOS4` to verify the published files
and fill the remaining paths listed in `prebuilts/SHA256SUMS`.

The device-specific source releases are listed by [MiCode](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/tree/mist-w-oss).
