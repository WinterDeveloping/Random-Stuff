#!/usr/bin/env python3
"""
Pokemon HnS (pokehns-expansion 2.0.x) - change the Level Cap challenge setting in a .sav

Usage:
    python hns_levelcap.py MySave.sav            -> sets Level Cap to NORMAL
    python hns_levelcap.py MySave.sav hard       -> sets Level Cap to HARD
    python hns_levelcap.py MySave.sav off        -> sets Level Cap to OFF
    python hns_levelcap.py MySave.sav --show     -> only shows the current value

Writes a new file next to the original (MySave_levelcap_normal.sav); the original is untouched.

Where the setting lives (from the repo source):
  - gSaveBlock3.challengeSettings.tx_Challenges_LevelCap  (0 = OFF, 1 = NORMAL, 2 = HARD)
  - SaveBlock3 offset 16 (fakeRTC 12 bytes incl. padding, dexNavChain, align 4)
    + ChallengeSettings byte 8, bits 5-6 (mask 0x60)  -> SaveBlock3 byte 24
  - SaveBlock3 is stored in 116-byte chunks after the 3968 data bytes of each flash
    sector; byte 24 is in the chunk of the sector whose logical id is 0, at sector
    offset 3968 + 24 = 3992.
  - The sector checksum only covers the 3968 data bytes, so no checksum needs fixing.
"""
import struct
import sys
from pathlib import Path

SECTOR_SIZE = 0x1000
SECTOR_DATA_SIZE = 3968
SB3_CHUNK_SIZE = 116
SIGNATURE = 0x08012025
SECTORS_PER_SLOT = 14

SB3_LEVELCAP_BYTE = 24          # offset inside SaveBlock3
LEVELCAP_MASK = 0x60
LEVELCAP_SHIFT = 5

NAMES = {0: "OFF", 1: "NORMAL", 2: "HARD", 3: "(invalid 3)"}
VALUES = {"off": 0, "normal": 1, "hard": 2}


def footer(buf, base):
    sid, csum, sig, counter = struct.unpack_from("<HHII", buf, base + SECTOR_DATA_SIZE + SB3_CHUNK_SIZE)
    return sid, csum, sig, counter


def find_slot_sector0(buf):
    """Return list of (slot, sector_index, counter) for the logical-id-0 sector of each valid slot."""
    found = []
    for slot in range(2):
        for i in range(SECTORS_PER_SLOT):
            idx = slot * SECTORS_PER_SLOT + i
            base = idx * SECTOR_SIZE
            if base + SECTOR_SIZE > len(buf):
                continue
            sid, _, sig, counter = footer(buf, base)
            if sig == SIGNATURE and sid == 0:
                found.append((slot, idx, counter))
    return found


def main():
    args = [a for a in sys.argv[1:]]
    if not args:
        print(__doc__)
        sys.exit(1)
    path = Path(args[0])
    show_only = "--show" in args
    choice = next((a.lower() for a in args[1:] if a.lower() in VALUES), "normal")
    new_val = VALUES[choice]

    buf = bytearray(path.read_bytes())
    if len(buf) < 28 * SECTOR_SIZE:
        sys.exit(f"{path} is only {len(buf)} bytes - doesn't look like a 128 KB GBA flash save.")

    sectors = find_slot_sector0(buf)
    if not sectors:
        sys.exit("No valid save sector found (signature missing). Is this the right .sav?")

    newest = max(sectors, key=lambda s: s[2])
    for slot, idx, counter in sectors:
        off = idx * SECTOR_SIZE + SECTOR_DATA_SIZE + SB3_LEVELCAP_BYTE
        cur = (buf[off] & LEVELCAP_MASK) >> LEVELCAP_SHIFT
        tag = "  <- loaded by the game" if (slot, idx, counter) == newest else ""
        print(f"Slot {slot + 1} (save counter {counter}): Level Cap = {NAMES[cur]}{tag}")

    if show_only:
        return

    for slot, idx, counter in sectors:
        off = idx * SECTOR_SIZE + SECTOR_DATA_SIZE + SB3_LEVELCAP_BYTE
        buf[off] = (buf[off] & ~LEVELCAP_MASK & 0xFF) | (new_val << LEVELCAP_SHIFT)

    out = path.with_name(f"{path.stem}_levelcap_{choice}{path.suffix}")
    out.write_bytes(buf)
    print(f"\nSet Level Cap to {NAMES[new_val]} -> wrote {out}")


if __name__ == "__main__":
    main()
