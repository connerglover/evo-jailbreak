# Host Archive scan capacity

`tools/archive_checkpoint_scan.py` now scans until an erased header or the
Archive floor. Each accepted record advances at least 48 bytes, and its length
must fit above `0x00680000`, so the address range bounds the scan.

`python -m unittest discover -s tools -p test_archive_checkpoint_scan_capacity.py -v`
checks 63, 64, 65, and 128 records, then verifies that an invalid header and
an oversized record after the former 64-record limit are rejected.

This is a host-side recovery reader. Calculator-side Archive walkers have
their own limits and need separate capacity validation before a full
multi-carrier installer can run on hardware.
