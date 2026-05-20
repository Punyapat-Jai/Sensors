# =========================================================
# MOVEMENT COLLECTOR
# Optical Flow (Farneback) - Webcam Based
#
# INSTALL:
# pip install opencv-python
#
# Used as a module by PVT.py — do not run directly
# =========================================================

import cv2
import csv
import time
import threading
import numpy as np
from datetime import datetime

# =========================================================
# SETTINGS
# =========================================================

# How much motion triggers a postural change flag
POSTURAL_THRESHOLD = 0.8

# Minimum plausible magnitude — frames below this are glitches
GLITCH_FLOOR = 0.05

# Monitor window size (researcher view)
MONITOR_WIDTH  = 480
MONITOR_HEIGHT = 360

# =========================================================
# STATE
# =========================================================

_running        = False
_thread         = None
_writer         = None
_file           = None
_session_start  = 0.0
_filename       = ""
_subject_id     = ""

# baseline uses the same webcam thread but separate file
_baseline_writer   = None
_baseline_file     = None
_baseline_logging  = False

# =========================================================
# PREVIEW  — called at app launch, monitor only, no logging
# =========================================================

def preview():
    """
    Start webcam monitor window immediately so researcher
    can adjust camera position before the session begins.
    No data is logged.
    """

    global _running, _thread

    if _running:
        return

    _running = True

    _thread = threading.Thread(
        target=_capture_loop,
        daemon=True
    )

    _thread.start()

    print("[MOVEMENT] Preview started — adjust camera position")

# =========================================================
# START BASELINE
# =========================================================

def start_baseline(session_start: float, session_timestamp: str):
    """Start logging to baseline_movement_*.csv. Webcam may already be running from preview()."""

    global _running, _thread, _baseline_writer, _baseline_file
    global _baseline_logging, _session_start, _subject_id

    _session_start    = session_start
    _subject_id       = session_timestamp.split("_")[0]
    _baseline_logging = True

    bl_filename      = f"baseline_movement_{session_timestamp}.csv"
    _baseline_file   = open(bl_filename, "w", newline="")
    _baseline_writer = csv.writer(_baseline_file)

    _baseline_writer.writerow([
        "subject_id",
        "elapsed_sec",
        "unix_time",
        "motion_magnitude",
        "velocity",
        "acceleration",
        "postural_change"
    ])

    # start webcam thread only if not already running from preview()
    if not _running:
        _running = True
        _thread  = threading.Thread(target=_capture_loop, daemon=True)
        _thread.start()

    print(f"[MOVEMENT] Baseline started → {bl_filename}")


def stop_baseline():
    """Stop baseline logging but keep thread alive for test."""

    global _baseline_logging, _baseline_file, _baseline_writer

    _baseline_logging = False

    if _baseline_file is not None:
        _baseline_file.close()
        _baseline_file   = None
        _baseline_writer = None

    print("[MOVEMENT] Baseline stopped")

# =========================================================
# START
# =========================================================

def start(session_start: float, session_timestamp: str):
    """
    Called by PVT.py when the test starts.
    Webcam thread already running from preview() or baseline.
    """

    global _running, _thread, _writer, _file
    global _session_start, _filename, _subject_id

    _session_start = session_start
    _subject_id    = session_timestamp.split("_")[0]

    _filename = f"movement_{session_timestamp}.csv"
    _file     = open(_filename, "w", newline="")
    _writer   = csv.writer(_file)

    _writer.writerow([
        "subject_id",
        "elapsed_sec",
        "unix_time",
        "motion_magnitude",
        "velocity",
        "acceleration",
        "postural_change"
    ])

    # start thread only if not already running
    if not _running:
        _running = True
        _thread  = threading.Thread(target=_capture_loop, daemon=True)
        _thread.start()

    print(f"[MOVEMENT] Started → {_filename}")

# =========================================================
# STOP
# =========================================================

def stop():
    """Called by PVT.py when the test ends."""

    global _running, _file

    _running = False

    # give thread time to exit cleanly
    if _thread is not None:
        _thread.join(timeout=2)

    if _file is not None:
        _file.close()
        _file = None

    print(f"[MOVEMENT] Stopped → {_filename}")

# =========================================================
# CAPTURE LOOP (runs in background thread)
# =========================================================

def _capture_loop():

    cap = cv2.VideoCapture(0)

    if not cap.isOpened():
        print("[MOVEMENT] ERROR: Cannot open webcam")
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    ret, prev_frame = cap.read()

    if not ret:
        print("[MOVEMENT] ERROR: Cannot read from webcam")
        cap.release()
        return

    prev_gray = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2GRAY)

    prev_magnitude = 0.0
    prev_velocity  = 0.0

    while _running:

        ret, frame = cap.read()

        if not ret:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # -------------------------------------------------
        # OPTICAL FLOW (Farneback)
        # -------------------------------------------------

        flow = cv2.calcOpticalFlowFarneback(
            prev_gray,
            gray,
            None,
            pyr_scale  = 0.5,
            levels     = 3,
            winsize    = 15,
            iterations = 3,
            poly_n     = 5,
            poly_sigma = 1.2,
            flags      = 0
        )

        # magnitude and angle of motion vectors
        magnitude, angle = cv2.cartToPolar(
            flow[..., 0],
            flow[..., 1]
        )

        mean_magnitude = float(np.mean(magnitude))

        # -------------------------------------------------
        # GLITCH FILTER
        # Farneback occasionally returns near-zero magnitude
        # on certain frames — replace with previous value
        # to avoid corrupting velocity/acceleration
        # -------------------------------------------------

        if mean_magnitude < GLITCH_FLOOR:
            mean_magnitude = prev_magnitude

        # velocity = change in magnitude per frame
        velocity = abs(mean_magnitude - prev_magnitude)

        # acceleration = change in velocity per frame
        acceleration = abs(velocity - prev_velocity)

        postural_change = int(mean_magnitude > POSTURAL_THRESHOLD)

        # -------------------------------------------------
        # LOG — write to baseline file or test file
        # depending on which phase is active
        # -------------------------------------------------

        now     = time.time()
        elapsed = round(now - _session_start, 3)

        row = [
            _subject_id,
            elapsed,
            round(now, 3),
            round(mean_magnitude, 4),
            round(velocity, 4),
            round(acceleration, 4),
            postural_change
        ]

        if _baseline_logging and _baseline_writer is not None:
            _baseline_writer.writerow(row)
        elif _writer is not None:
            _writer.writerow(row)

        # -------------------------------------------------
        # MONITOR WINDOW (researcher view)
        # -------------------------------------------------

        _draw_monitor(frame, flow, magnitude, mean_magnitude,
                      velocity, postural_change)

        prev_gray      = gray
        prev_magnitude = mean_magnitude
        prev_velocity  = velocity

        # ~30 fps
        if cv2.waitKey(33) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()

# =========================================================
# DRAW MONITOR WINDOW
# =========================================================

def _draw_monitor(frame, flow, magnitude, mean_mag,
                  velocity, postural_change):

    monitor = cv2.resize(frame, (MONITOR_WIDTH, MONITOR_HEIGHT))

    # motion overlay — draw flow vectors (sparse grid)
    step   = 20
    h, w   = monitor.shape[:2]
    scale  = MONITOR_WIDTH / frame.shape[1]

    for y in range(0, h, step):
        for x in range(0, w, step):

            # sample flow at original resolution
            oy = int(y / scale)
            ox = int(x / scale)

            fx = flow[oy, ox, 0]
            fy = flow[oy, ox, 1]

            mag = np.sqrt(fx**2 + fy**2)

            if mag > POSTURAL_THRESHOLD:

                end_x = int(x + fx * 2)
                end_y = int(y + fy * 2)

                cv2.arrowedLine(
                    monitor,
                    (x, y),
                    (end_x, end_y),
                    (0, 255, 100),
                    1,
                    tipLength=0.4
                )

    # status bar background
    cv2.rectangle(
        monitor,
        (0, MONITOR_HEIGHT - 80),
        (MONITOR_WIDTH, MONITOR_HEIGHT),
        (30, 30, 30),
        -1
    )

    # metrics text
    cv2.putText(
        monitor,
        f"Magnitude : {mean_mag:.3f}",
        (10, MONITOR_HEIGHT - 58),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (200, 200, 200),
        1
    )

    cv2.putText(
        monitor,
        f"Velocity  : {velocity:.3f}",
        (10, MONITOR_HEIGHT - 38),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (200, 200, 200),
        1
    )

    # postural change indicator
    if postural_change:

        label_color = (0, 60, 255)
        label_text  = "POSTURAL CHANGE"

    else:

        label_color = (0, 180, 80)
        label_text  = "STABLE"

    cv2.putText(
        monitor,
        label_text,
        (10, MONITOR_HEIGHT - 14),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        label_color,
        2
    )

    cv2.imshow("Movement Monitor [Researcher]", monitor)