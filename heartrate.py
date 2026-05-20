# =========================================================
# HEART RATE COLLECTOR
# CooSpo HW9 - BLE GATT Heart Rate Service
#
# INSTALL:
# pip install bleak
#
# SETUP:
# 1. Run once to find MAC:  python heartrate.py --scan
# 2. Set HW9_MAC below (optional but faster)
# 3. Call init() when app launches — connects in background
# 4. Call start() / stop() to begin/end logging per session
# =========================================================

import asyncio
import argparse
import struct
import csv
import time
import threading
from bleak import BleakScanner, BleakClient
from bleak.exc import BleakError

# =========================================================
# SETTINGS
# =========================================================

# Set after running --scan once, e.g. "AA:BB:CC:DD:EE:FF"
# Leave empty to auto-scan on every launch
HW9_MAC = ""

# =========================================================
# BLE GATT UUIDs
# =========================================================

HEART_RATE_MEASUREMENT_UUID = "00002a37-0000-1000-8000-00805f9b34fb"
BODY_SENSOR_LOCATION_UUID   = "00002a38-0000-1000-8000-00805f9b34fb"
BATTERY_LEVEL_UUID          = "00002a19-0000-1000-8000-00805f9b34fb"

# =========================================================
# STATE
# =========================================================

_connected     = False   # BLE connection is live
_logging       = False   # actively writing to CSV
_shutdown      = False   # app is closing

_thread        = None
_loop          = None

_writer        = None
_file          = None
_session_start = 0.0
_filename      = ""
_subject_id    = ""

# baseline uses same BLE connection, separate file
_baseline_writer  = None
_baseline_file    = None
_baseline_logging = False



# =========================================================
# HEART RATE PACKET PARSER
# =========================================================

def _parse_heart_rate(data: bytearray) -> dict:
    """
    Parse Heart Rate Measurement characteristic.
    Byte 0 flags:
      bit 0 → 0 = HR uint8,  1 = HR uint16
      bit 4 → RR-interval data present
    """
    flags      = data[0]
    hr_16bit   = bool(flags & 0x01)
    rr_present = bool(flags & 0x10)

    idx = 1
    if hr_16bit:
        hr   = struct.unpack_from("<H", data, idx)[0]
        idx += 2
    else:
        hr   = data[idx]
        idx += 1

    rr_intervals = []
    if rr_present:
        while idx + 1 < len(data):
            rr_raw = struct.unpack_from("<H", data, idx)[0]
            rr_intervals.append(round(rr_raw / 1024 * 1000))  # → ms
            idx += 2

    return {"heart_rate": hr, "rr_intervals_ms": rr_intervals}

# =========================================================
# INIT  — called once when PVT app launches
# =========================================================

def init():
    """
    Connect to HW9 in background when PVT app starts.
    Does not log anything yet — just establishes BLE connection
    so it is ready by the time researcher presses START.
    """

    global _thread

    _thread = threading.Thread(
        target=_run_ble_loop,
        daemon=True
    )

    _thread.start()

    print("[HR] Connecting to HW9 in background...")

# =========================================================
# START BASELINE  — called by PVT.py when baseline begins
# =========================================================

def start_baseline(session_start: float, session_timestamp: str):
    """Begin logging to baseline_heartrate_*.csv."""

    global _baseline_logging, _baseline_writer, _baseline_file
    global _session_start, _subject_id

    if _baseline_logging:
        return

    if not _connected:
        print("[HR] WARNING: Not connected yet — baseline HR may be missing at start")

    _session_start    = session_start
    _subject_id       = session_timestamp.split("_")[0]

    bl_filename       = f"baseline_heartrate_{session_timestamp}.csv"
    _baseline_file    = open(bl_filename, "w", newline="")
    _baseline_writer  = csv.writer(_baseline_file)

    _baseline_writer.writerow([
        "subject_id",
        "elapsed_sec",
        "unix_time",
        "bpm",
        "rr_ms",
        "rr_available"
    ])

    _baseline_logging = True

    print(f"[HR] Baseline started → {bl_filename}")


def _sort_csv_by_elapsed(filepath: str):
    """Re-write a heartrate CSV sorted by elapsed_sec."""
    try:
        with open(filepath, "r", newline="") as f:
            reader = csv.reader(f)
            header = next(reader)
            rows   = list(reader)

        rows.sort(key=lambda r: float(r[1]))  # sort by elapsed_sec

        with open(filepath, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)

        print(f"[HR] Sorted by elapsed_sec → {filepath}")
    except Exception as e:
        print(f"[HR] Could not sort {filepath}: {e}")


def stop_baseline():
    """Stop baseline logging. Keeps BLE connection alive."""

    global _baseline_logging, _baseline_file, _baseline_writer, _baseline_filename

    _baseline_logging = False

    if _baseline_file is not None:
        fname = _baseline_file.name
        _baseline_file.close()
        _baseline_file   = None
        _baseline_writer = None
        _sort_csv_by_elapsed(fname)

    print("[HR] Baseline stopped")

# =========================================================
# START  — called by PVT.py when test begins
# =========================================================

def start(session_start: float, session_timestamp: str):
    """Begin logging to CSV. BLE should already be connected via init()."""

    global _logging, _writer, _file, _session_start, _filename, _subject_id

    if _logging:
        return

    if not _connected:
        print("[HR] WARNING: Not connected yet — waiting for connection...")

    _session_start = session_start
    _subject_id    = session_timestamp.split("_")[0]  # e.g. "P001"
    _filename      = f"heartrate_{session_timestamp}.csv"

    _file   = open(_filename, "w", newline="")
    _writer = csv.writer(_file)

    _writer.writerow([
        "subject_id",
        "elapsed_sec",
        "unix_time",
        "bpm",
        "rr_ms",        # -1 if no RR this notification
        "rr_available"  # 1 = real RR, 0 = no RR (motion/poor signal)
    ])

    _logging = True

    print(f"[HR] Logging started → {_filename}")

# =========================================================
# STOP  — called by PVT.py when test ends
# =========================================================

def stop():
    """Stop logging. Keeps BLE connection alive for next session."""

    global _logging, _file, _writer

    _logging = False

    if _file is not None:
        fname = _file.name
        _file.close()
        _file   = None
        _writer = None
        _sort_csv_by_elapsed(fname)

    print(f"[HR] Logging stopped → {_filename}")

# =========================================================
# SHUTDOWN  — called when app window closes
# =========================================================

def shutdown():
    """Disconnect BLE cleanly on app exit."""

    global _shutdown, _loop

    _shutdown = True

    if _loop and _loop.is_running():
        _loop.call_soon_threadsafe(_loop.stop)

    if _thread is not None:
        _thread.join(timeout=3)

    print("[HR] Disconnected.")

# =========================================================
# BLE THREAD ENTRY
# =========================================================

def _run_ble_loop():

    global _loop

    _loop = asyncio.new_event_loop()
    asyncio.set_event_loop(_loop)

    try:
        _loop.run_until_complete(_ble_connect_and_hold())
    except Exception as e:
        print(f"[HR] ERROR in BLE loop: {e}")
    finally:
        _loop.close()

# =========================================================
# BLE CONNECT AND HOLD
# Connects once, stays connected, auto-retries on drop
# =========================================================

async def _ble_connect_and_hold():

    global _connected

    while not _shutdown:

        address = HW9_MAC if HW9_MAC else None

        # if MAC set but not found, fall back to scan
        if address:
            found = await _device_visible(address)
            if not found:
                print("[HR] Set MAC not found, falling back to scan...")
                address = None

        if not address:
            address = await _scan_for_hw9()

        if not address:
            print("[HR] HW9 not found. Retrying in 10s...")
            await asyncio.sleep(10)
            continue

        print(f"[HR] Connecting to {address} ...")

        try:
            async with BleakClient(address, timeout=15.0) as client:

                if not client.is_connected:
                    print("[HR] Failed to connect, retrying in 5s...")
                    await asyncio.sleep(5)
                    continue

                _connected = True

                try:
                    bat = await client.read_gatt_char(BATTERY_LEVEL_UUID)
                    print(f"[HR] Connected! Battery: {bat[0]}%")
                except Exception:
                    print("[HR] Connected!")

                await client.start_notify(
                    HEART_RATE_MEASUREMENT_UUID,
                    _hr_callback
                )

                # hold until shutdown or connection drops
                while not _shutdown:
                    if not client.is_connected:
                        print("[HR] Connection lost, reconnecting...")
                        break
                    await asyncio.sleep(0.5)

                try:
                    await client.stop_notify(HEART_RATE_MEASUREMENT_UUID)
                except Exception:
                    pass

        except BleakError as e:
            print(f"[HR] BLE error: {e}")

        _connected = False

        if not _shutdown:
            print("[HR] Retrying in 5s...")
            await asyncio.sleep(5)

# =========================================================
# CHECK IF A SPECIFIC MAC IS CURRENTLY VISIBLE
# =========================================================

async def _device_visible(address: str, timeout: float = 8.0) -> bool:
    """Quick scan to check if a specific MAC address is advertising."""

    try:
        devices = await BleakScanner.discover(
            timeout=timeout,
            return_adv=True
        )
        return address.upper() in [a.upper() for a in devices.keys()]
    except Exception:
        return False

# =========================================================
# HR NOTIFICATION CALLBACK
# =========================================================

def _hr_callback(sender, data: bytearray):

    # determine which writer is active
    if _baseline_logging and _baseline_writer is not None:
        active_writer = _baseline_writer
    elif _logging and _writer is not None:
        active_writer = _writer
    else:
        return

    result  = _parse_heart_rate(data)
    bpm     = result["heart_rate"]
    rr_list = result["rr_intervals_ms"]

    now     = time.time()
    elapsed = round(now - _session_start, 3)

    # one row per RR interval — all use packet arrival time as elapsed_sec
    # deduplicate within the same packet only (CooSpo sometimes repeats
    # the same RR value twice inside a single notification)
    if rr_list:
        seen = []
        for rr in rr_list:
            if rr in seen:
                continue
            seen.append(rr)
            active_writer.writerow([
                _subject_id,
                elapsed,
                round(now, 3),
                bpm,
                rr,
                1
            ])
    else:
        active_writer.writerow([
            _subject_id,
            elapsed,
            round(now, 3),
            bpm,
            -1,
            0
        ])

    rr_str = ", ".join(str(r) for r in rr_list) or "—"
    print(f"[HR] {elapsed:>8.2f}s  {bpm} BPM  RR: {rr_str}")

# =========================================================
# SCAN HELPER
# =========================================================

async def _scan_for_hw9(timeout: float = 10.0) -> str | None:

    print(f"[HR] Scanning ({timeout}s)...")

    try:
        devices = await BleakScanner.discover(
            timeout=timeout,
            return_adv=True
        )
    except Exception as e:
        print(f"[HR] Scan error: {e}")
        return None

    candidates = []

    for addr, (device, adv) in devices.items():
        name = device.name or ""
        if any(k in name.lower() for k in ["coospo", "hw9", "hrm", "heart"]):
            candidates.append((addr, name, adv.rssi))

    if candidates:
        candidates.sort(key=lambda x: x[2], reverse=True)
        addr, name, rssi = candidates[0]
        print(f"[HR] Found: {name} [{addr}] RSSI {rssi} dBm")
        return addr

    return None

# =========================================================
# STANDALONE — run to find MAC address
# =========================================================

async def _standalone_scan():

    print(f"\n{'Address':<20} {'RSSI':>5}  Name")
    print("-" * 50)

    devices = await BleakScanner.discover(timeout=10.0, return_adv=True)

    for addr, (device, adv) in devices.items():
        name = device.name or "(unknown)"
        print(f"{addr:<20} {adv.rssi:>5}  {name}")

    print("\nSet HW9_MAC in heartrate.py to the address shown for your HW9.")


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="CooSpo HW9 — find MAC address"
    )
    parser.add_argument(
        "--scan",
        action="store_true",
        help="Scan and list all nearby BLE devices"
    )
    args = parser.parse_args()

    if args.scan:
        asyncio.run(_standalone_scan())
    else:
        print("This file is a module used by PVT.py.")
        print("To find your HW9 MAC address run:")
        print("  python heartrate.py --scan")