# Redmi Note 17 5G stock kernel

The prebuilt kernel, DTB, DTBO, and modules come from the full HyperOS 4 OTA
`17OS4.0.261119.210009701.QCPEGL.S`. The kernel release is
`6.6.118-android15-8-gc4127a25dcf3-ab15863337-4k`.

After extracting the OTA payload, unpack the boot and vendor boot components
under `boot_components/`, vendor boot and recovery ramdisks under
`ramdisks/`, and the two DLKM filesystems under `filesystems/`. Leave the
original OTA partition images under `images/`. Run
`python3 stage-prebuilts.py path/to/HyperOS4` to populate `prebuilts/`
and record SHA-256 checksums for each staged file.

The base kernel source is available from [MiCode](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/tree/mist-w-oss).
