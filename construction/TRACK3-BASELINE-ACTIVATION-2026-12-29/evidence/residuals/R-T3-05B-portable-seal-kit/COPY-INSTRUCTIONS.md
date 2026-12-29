# Portable source seal kit (R-T3-05B)

This kit contains manifests, receipt, acceptance registry and verifier. It does NOT contain the 757 MB source-mine bytes and is NOT an off-disk second copy by itself.

When Owner authorizes an off-disk target:
1. Copy `C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\資料庫\SWNF資料庫` recursively to the authorized target, preserving relative paths.
2. Run `python verify_source_archive.py <offdisk_source_mine_root>`.
3. Require `ok=true`, files_checked=5,985, bad_count=0 and tree digest match to `sha256:9d5201473d62d5a556c7d5fe83b93d709e0b18437af8dd19203746febeec5adb`.
4. Record off-disk target path and readback receipt in shared ledger.

Until then `off_disk_copy_completed=false`; R-T3-05B remains open.
