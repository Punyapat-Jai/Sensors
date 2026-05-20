# =========================================================
# AWARENESS / VIGILANCE TEST
# Research Style Version
#
# INSTALL:
# pip install customtkinter
#
# RUN:
# python awareness.py
# =========================================================

import customtkinter as ctk
import tkinter as tk
import random
import time
import winsound
import csv
from datetime import datetime
import movement
import heartrate

# =========================================================
# SETTINGS
# =========================================================

TEST_DURATION = 20  # default, overridden by UI input

#จุดสิ้นสุดที่จะตอบสนองในช่วง1ได้
RESPONSE_LIMIT = 3 # seconds

# softer beep
BEEP_FREQ = 900 # Hz | The sound frequency
BEEP_DURATION = 180 # ms

VERY_ALERT_THRESHOLD = 0.5 # seconds
NORMAL_THRESHOLD = 1.5 # seconds

CONSECUTIVE_MISS_LIMIT = 3

# =========================================================
# THEME
# =========================================================

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# =========================================================
# VARIABLES
# =========================================================

running = False
waiting_for_click = False
allow_response = False

baseline_running  = False
baseline_done     = False
BASELINE_DURATION = 180  # default 3 min, overridden by UI

session_timestamp = ""
subject_id = ""

start_time = 0
signal_time = 0

signal_schedule = []
current_signal_index = 0

total_signals = 0
correct_clicks = 0
missed_signals = 0
consecutive_misses = 0


reaction_times = []

log_data = []

# =========================================================
# WINDOW
# =========================================================

root = ctk.CTk()

root.geometry("1100x900")
root.minsize(1100, 900)
root.title("Awareness Vigilance Test")

# =========================================================
# LEFT PANEL
# =========================================================

left_frame = ctk.CTkFrame(
    root,
    corner_radius=20
)

left_frame.pack(
    side="left",
    fill="both",
    expand=True,
    padx=20,
    pady=20
)

# =========================================================
# TITLE
# =========================================================

title_label = ctk.CTkLabel(
    left_frame,
    text="Awareness / Vigilance Test",
    font=("Arial", 34, "bold")
)

title_label.pack(pady=(15, 5))

# =========================================================
# STATUS
# =========================================================

status_label = ctk.CTkLabel(
    left_frame,
    text="Press START",
    font=("Arial", 22)
)

status_label.pack(pady=5)

# =========================================================
# TIMER
# =========================================================

timer_label = ctk.CTkLabel(
    left_frame,
    text=f"{TEST_DURATION//60:02d}:{TEST_DURATION%60:02d}",
    font=("Consolas", 80, "bold"),
    text_color="#ffd700"
)

timer_label.pack(pady=(5, 0))

# =========================================================
# TIMER CANVAS
# =========================================================

canvas = tk.Canvas(
    left_frame,
    width=200,
    height=200,
    bg="#2b2b2b",
    highlightthickness=0
)

canvas.pack(pady=5)

# =========================================================
# PROGRESS BAR
# =========================================================

progress = ctk.CTkProgressBar(
    left_frame,
    width=500,
    height=18
)

progress.pack(pady=8)
progress.set(0)

# =========================================================
# SUBJECT ID INPUT
# =========================================================

subject_id_label = ctk.CTkLabel(
    left_frame,
    text="Subject ID",
    font=("Arial", 14)
)

subject_id_label.pack(pady=(10, 0))

subject_id_entry = ctk.CTkEntry(
    left_frame,
    width=240,
    height=40,
    font=("Arial", 16),
    placeholder_text="e.g. P001"
)

subject_id_entry.pack(pady=(4, 0))

# =========================================================
# BASELINE DURATION INPUT
# =========================================================

baseline_duration_label = ctk.CTkLabel(
    left_frame,
    text="Baseline Duration (minutes)",
    font=("Arial", 14)
)

baseline_duration_label.pack(pady=(10, 0))

baseline_duration_entry = ctk.CTkEntry(
    left_frame,
    width=240,
    height=40,
    font=("Arial", 16),
    placeholder_text="e.g. 3"
)

baseline_duration_entry.pack(pady=(4, 0))
baseline_duration_entry.insert(0, "3")

# =========================================================
# DURATION INPUT
# =========================================================

duration_label = ctk.CTkLabel(
    left_frame,
    text="Test Duration (minutes)",
    font=("Arial", 14)
)

duration_label.pack(pady=(10, 0))

duration_entry = ctk.CTkEntry(
    left_frame,
    width=240,
    height=40,
    font=("Arial", 16),
    placeholder_text="e.g. 10"
)

duration_entry.pack(pady=(4, 0))
duration_entry.insert(0, str(TEST_DURATION // 60) if TEST_DURATION >= 60 else "")

# =========================================================
# BASELINE BUTTON
# =========================================================

baseline_button = ctk.CTkButton(
    left_frame,
    text="START BASELINE",
    width=240,
    height=55,
    font=("Arial", 18, "bold"),
    corner_radius=15,
    fg_color="#2d6a4f",
    hover_color="#1b4332",
    command=lambda: start_baseline()
)

baseline_button.pack(pady=(20, 5))

# =========================================================
# START BUTTON  (disabled until baseline done)
# =========================================================

start_button = ctk.CTkButton(
    left_frame,
    text="START TEST",
    width=240,
    height=60,
    font=("Arial", 20, "bold"),
    corner_radius=15,
    state="disabled",
    command=lambda: start_test()
)

start_button.pack(pady=(5, 20))

# =========================================================
# RESPONSE BUTTON
# =========================================================

root.bind(
    "<Button-1>",
    lambda event: register_response("Mouse")
)

# =========================================================
# RIGHT PANEL
# =========================================================

right_frame = ctk.CTkFrame(
    root,
    width=320,
    corner_radius=20
)

right_frame.pack(
    side="right",
    fill="y",
    padx=(0, 20),
    pady=20
)

# =========================================================
# STATS TITLE
# =========================================================

stats_title = ctk.CTkLabel(
    right_frame,
    text="Statistics",
    font=("Arial", 28, "bold")
)

stats_title.pack(pady=20)

# =========================================================
# STATS LABEL
# =========================================================

stats_label = ctk.CTkLabel(
    right_frame,
    text="Waiting...",
    justify="left",
    font=("Arial", 18)
)

stats_label.pack(pady=10)

# =========================================================
# DRAW TIMER
# =========================================================

def draw_timer(progress_value):

    canvas.delete("all")

    center_x = 100
    center_y = 100
    radius = 65

    # background circle
    canvas.create_oval(
        center_x - radius,
        center_y - radius,
        center_x + radius,
        center_y + radius,
        outline="#444444",
        width=14
    )

    # progress arc
    extent = -360 * progress_value

    canvas.create_arc(
        center_x - radius,
        center_y - radius,
        center_x + radius,
        center_y + radius,
        start=90,
        extent=extent,
        style="arc",
        outline="#ffd700",
        width=14
    )

    # inner circle
    canvas.create_oval(
        center_x - radius + 14,
        center_y - radius + 14,
        center_x + radius - 14,
        center_y + radius - 14,
        fill="#2b2b2b",
        outline=""
    )

# =========================================================
# GENERATE SIGNAL SCHEDULE
# =========================================================

# Manual Schedule
"""
def generate_signal_schedule():

    # signal at:
    # 3s, 7s, 11s, 15s, 19s

    return [3, 7, 11, 15, 19]
"""

#Loop Interval

def generate_signal_schedule():

    interval = 1

    schedule = []

    current = interval

    while current < TEST_DURATION:

        schedule.append(current)

        current += interval

    return schedule

# =========================================================
# UPDATE TIMER
# =========================================================

def update_timer():

    if not running:
        return

    elapsed = time.time() - start_time

    remaining = max(
        0,
        TEST_DURATION - elapsed
    )

    minutes = int(remaining // 60)
    seconds = int(remaining % 60)

    timer_label.configure(
        text=f"{minutes:02d}:{seconds:02d}"
    )

    progress_value = elapsed / TEST_DURATION

    progress.set(progress_value)

    draw_timer(progress_value)

    update_stats()

    check_signal_time(elapsed)

    if remaining <= 0:
        end_test()
        return

    root.after(30, update_timer)

# =========================================================
# CHECK SIGNAL TIME
# =========================================================

def check_signal_time(elapsed):

    global current_signal_index

    if current_signal_index >= len(signal_schedule):
        return

    target_time = signal_schedule[current_signal_index]

    if elapsed >= target_time:

        play_signal()

        current_signal_index += 1

# =========================================================
# PLAY SIGNAL
# =========================================================

def play_signal():

    global waiting_for_click
    global signal_time
    global total_signals

    if not running:
        return

    waiting_for_click = True

    total_signals += 1

    signal_time = time.time()

    status_label.configure(
        text="Signal Detected"
    )

    # subtle flash
    left_frame.configure(
        fg_color="#343434"
    )

    root.after(
        180,
        lambda: left_frame.configure(
            fg_color="#2b2b2b"
        )
    )

    # softer beep
    winsound.Beep(
        BEEP_FREQ,
        BEEP_DURATION
    )

    root.after(
        RESPONSE_LIMIT * 1000,
        check_missed
    )

# =========================================================
# CHECK MISSED
# =========================================================

def check_missed():

    global waiting_for_click
    global missed_signals
    global consecutive_misses

    if waiting_for_click:

        missed_signals += 1
        consecutive_misses += 1

        waiting_for_click = False

        # 3 misses in a row
        if consecutive_misses >= CONSECUTIVE_MISS_LIMIT:

            status_label.configure(
                text="ATTENTION LAPSE DETECTED"
            )

            print(
                "\n[WARNING] Attention lapse pattern detected\n"
            )

        else:

            status_label.configure(
                text="MISSED SIGNAL"
            )

        log_event(
            "MISS_NO_RESPONSE",
            -1,
            "None"
        )

# =========================================================
# RESPONSE
# =========================================================

def register_response(input_type):

    global waiting_for_click
    global correct_clicks
    global missed_signals
    global consecutive_misses

    if not running:
        return

    if not allow_response:
        return

    # =====================================================
    # CORRECT RESPONSE
    # User clicked during active signal window
    # =====================================================

    if waiting_for_click:

        reaction = time.time() - signal_time

        reaction_times.append(reaction)

        correct_clicks += 1

        # reset miss streak
        consecutive_misses = 0

        print(
            f"[CLICK {correct_clicks}] "
            f"Reaction Time = {reaction:.2f} sec"
        )

        waiting_for_click = False

        # reaction classification
        if reaction < 0.5:
            state = "VERY ALERT"

        elif reaction < 1.5:
            state = "NORMAL"

        else:
            state = "DROWSY"

        status_label.configure(
            text=f"{reaction:.2f} sec | {state}"
        )

        log_event(
            "CORRECT",
            reaction,
            input_type
        )

    # =====================================================
    # MISS TYPE 1
    # User clicked when there was NO signal
    # (false response / impulsive response)
    # =====================================================

    else:

        missed_signals += 1

        consecutive_misses += 1

        status_label.configure(
            text="MISS"
        )

        # multiple misses in a row
        if consecutive_misses >= CONSECUTIVE_MISS_LIMIT:

            status_label.configure(
                text="ATTENTION LAPSE DETECTED"
            )

            print(
                "\n[WARNING] Attention lapse pattern detected\n"
            )

        log_event(
            "MISS_FALSE_RESPONSE",
            -1,
            input_type
        )

# =========================================================
# UPDATE STATS
# =========================================================

def update_stats():

    avg = 0

    if reaction_times:
        avg = sum(reaction_times) / len(reaction_times)

    stats_label.configure(
        text=(
            f"Scheduled Signals: {len(signal_schedule)}\n\n"
            f"Total Signals: {total_signals}\n"
            f"Correct Clicks: {correct_clicks}\n"
            f"Missed Signals: {missed_signals}\n"
            
            f"Average Reaction:\n{avg:.2f} sec"
        )
    )

# =========================================================
# LOG EVENT
# =========================================================

def log_event(event_type, reaction, input_type):

    elapsed = round(
        time.time() - start_time,
        2
    )

    log_data.append([
        subject_id,
        elapsed,
        event_type,
        reaction,
        input_type
    ])

# =========================================================
# SAVE CSV
# =========================================================

def save_csv():

    filename = f"vigilance_test_{session_timestamp}.csv"

    with open(
        filename,
        "w",
        newline=""
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "Subject_ID",
            "Time",
            "Event",
            "Reaction",
            "Input"
        ])

        writer.writerows(log_data)

    print(f"Saved: {filename}")

# =========================================================
# START BASELINE
# =========================================================

def start_baseline():

    global baseline_running, baseline_done
    global session_timestamp, subject_id
    global BASELINE_DURATION

    if baseline_running or running:
        return

    # ── validate subject ID ───────────────────────────────
    sid = subject_id_entry.get().strip()

    if not sid:
        status_label.configure(text="Please enter a Subject ID first.")
        return

    subject_id = sid

    # ── validate baseline duration ────────────────────────
    try:
        bl_minutes = float(baseline_duration_entry.get().strip())
        if bl_minutes <= 0:
            raise ValueError
        BASELINE_DURATION = int(bl_minutes * 60)
    except ValueError:
        status_label.configure(text="Please enter a valid baseline duration.")
        return

    # ── validate test duration too (catch early) ──────────
    try:
        dur_minutes = float(duration_entry.get().strip())
        if dur_minutes <= 0:
            raise ValueError
    except ValueError:
        status_label.configure(text="Please enter a valid test duration.")
        return

    # ── lock all inputs ───────────────────────────────────
    subject_id_entry.configure(state="disabled")
    baseline_duration_entry.configure(state="disabled")
    duration_entry.configure(state="disabled")
    baseline_button.configure(state="disabled")
    start_button.configure(state="disabled")

    # ── session timestamp (shared across all files) ───────
    session_timestamp = f"{subject_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    baseline_running = True
    baseline_done    = False

    # start sensors for baseline
    baseline_start = time.time()
    movement.start_baseline(baseline_start, session_timestamp)
    heartrate.start_baseline(baseline_start, session_timestamp)

    status_label.configure(
        text="BASELINE\nPlease sit still and relax."
    )

    print(f"\n[BASELINE] Started — {BASELINE_DURATION}s")

    update_baseline_timer(baseline_start)


def update_baseline_timer(baseline_start):

    global baseline_running, baseline_done

    if not baseline_running:
        return

    elapsed   = time.time() - baseline_start
    remaining = max(0, BASELINE_DURATION - elapsed)

    minutes = int(remaining // 60)
    seconds = int(remaining % 60)

    timer_label.configure(text=f"{minutes:02d}:{seconds:02d}")
    progress.set(elapsed / BASELINE_DURATION)
    draw_timer(elapsed / BASELINE_DURATION)

    if remaining <= 0:
        end_baseline()
        return

    root.after(30, lambda: update_baseline_timer(baseline_start))


def end_baseline():

    global baseline_running, baseline_done

    baseline_running = False
    baseline_done    = True

    # stop baseline sensor logging
    movement.stop_baseline()
    heartrate.stop_baseline()

    # reset display
    timer_label.configure(text="00:00")
    progress.set(0)
    draw_timer(0)

    status_label.configure(
        text="Baseline complete.\nReady to start test."
    )

    # unlock START TEST only — also re-show it in case a previous test hid it
    start_button.pack(pady=(5, 20))
    start_button.configure(state="normal")

    print("[BASELINE] Complete — START TEST is now unlocked")

# =========================================================
# START TEST
# =========================================================

def start_test():

    global running
    global start_time
    global signal_schedule
    global current_signal_index
    global allow_response
    global session_timestamp
    global subject_id
    global TEST_DURATION

    global total_signals
    global correct_clicks
    global missed_signals
    global consecutive_misses

    global reaction_times
    global log_data

    if running:
        return

    # ── read test duration ────────────────────────────────
    try:
        dur_minutes = float(duration_entry.get().strip())
        if dur_minutes <= 0:
            raise ValueError
        TEST_DURATION = int(dur_minutes * 60)
    except ValueError:
        status_label.configure(text="Please enter a valid test duration.")
        return

    # ── lock inputs during test ───────────────────────────
    start_button.configure(state="disabled")

    allow_response = False

    root.after(
        500,
        enable_response
    )

    # reset
    total_signals = 0
    correct_clicks = 0
    missed_signals = 0
    consecutive_misses = 0

    reaction_times = []

    log_data = []

    current_signal_index = 0

    signal_schedule = generate_signal_schedule()

    print("\n========== SIGNAL SCHEDULE ==========")

    for i, t in enumerate(signal_schedule):

        minutes = int(t // 60)
        seconds = int(t % 60)

        print(
        f"Signal {i+1}: "
        f"{minutes:02d}:{seconds:02d}"
        )

    print("====================================\n")

    running = True

    start_time = time.time()

    # shared timestamp for all output files this session
    session_timestamp = f"{subject_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    # start movement collector (synced to same start_time)
    movement.start(start_time, session_timestamp)

    # start heart rate logging (connection already live from init)
    heartrate.start(start_time, session_timestamp)

    status_label.configure(
        text="Relax and maintain awareness."
    )

    start_button.pack_forget()

    update_timer()

def enable_response():

    global allow_response

    allow_response = True
# =========================================================
# END TEST
# =========================================================

def end_test():

    global running

    running = False

    # stop movement collector
    movement.stop()

    # stop heart rate collector
    heartrate.stop()

    avg = 0

    if reaction_times:
        avg = sum(reaction_times) / len(reaction_times)

    status_label.configure(
        text=(
            "TEST FINISHED\n\n"
            f"Average Reaction:\n{avg:.2f} sec"
        )
    )

    start_button.configure(
    text="TEST AGAIN"
    )

    start_button.pack(pady=20)

    # unlock all inputs for next participant
    subject_id_entry.configure(state="normal")
    subject_id_entry.delete(0, "end")
    baseline_duration_entry.configure(state="normal")
    duration_entry.configure(state="normal")
    baseline_button.configure(state="normal", text="START BASELINE")
    # Keep START TEST disabled until a new baseline is completed
    start_button.configure(state="disabled", text="START TEST")

    # reset baseline state for next participant
    global baseline_running, baseline_done
    baseline_running = False
    baseline_done    = False

    save_csv()

# =========================================================
# KEYBOARD SUPPORT
# =========================================================

root.bind(
    "<space>",
    lambda event: register_response("Keyboard")
)

# =========================================================
# INITIAL DRAW
# =========================================================

draw_timer(0)

# =========================================================
# HR INIT — connect to HW9 at launch
# =========================================================

heartrate.init()

# =========================================================
# MOVEMENT PREVIEW — show monitor window immediately
# so researcher can adjust camera before session
# =========================================================

movement.preview()

# =========================================================
# SHUTDOWN HOOK
# =========================================================

def on_close():
    heartrate.shutdown()
    root.destroy()

root.protocol("WM_DELETE_WINDOW", on_close)

# =========================================================
# MAIN LOOP
# =========================================================

root.mainloop()