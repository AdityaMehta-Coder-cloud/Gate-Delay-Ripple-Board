"""
Gate Delay Ripple Board
=======================
A standalone Tkinter application for visualising airline gate schedules,
dragging departure times to simulate delays, and detecting scheduling clashes.

Author : IBM Bob (generated)
Requires: Python 3.8+ (standard library only – tkinter, json, dataclasses)
"""

from __future__ import annotations

import json
import tkinter as tk
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from tkinter import messagebox, simpledialog, ttk
from typing import List, Optional, Tuple

# ── Constants ──────────────────────────────────────────────────────────────────

APP_TITLE       = "Gate Delay Ripple Board"
DAY_START_H     = 5          # 05:00 visible window start
DAY_END_H       = 23         # 23:00 visible window end
MIN_TURNAROUND  = 30         # minutes — minimum turnaround before clash fires
PIXELS_PER_MIN  = 2          # horizontal scale
GATE_ROW_H      = 54         # vertical height per gate row
HEADER_H        = 36         # top time-axis height
LABEL_W         = 90         # left gate-label column width
FLIGHT_H        = 34         # height of a drawn flight block
FLIGHT_Y_OFF    = (GATE_ROW_H - FLIGHT_H) // 2

# Palette
COL_BG          = "#1b1f2e"
COL_GRID        = "#2a2f45"
COL_HEADER_BG   = "#131623"
COL_LABEL_BG    = "#131623"
COL_FLIGHT_NRM  = "#3a6bc4"
COL_FLIGHT_DRG  = "#5a8be4"
COL_FLIGHT_CLH  = "#c43a3a"
COL_TEXT_LGT    = "#e8eaf6"
COL_TEXT_DIM    = "#7986cb"
COL_CLASH_BG    = "#2d1515"
COL_CLASH_TEXT  = "#ff6b6b"
COL_BTN_BG      = "#3a6bc4"
COL_BTN_FG      = "#ffffff"
COL_TICK        = "#3d4460"

# ── Data model ─────────────────────────────────────────────────────────────────

def _hm(h: int, m: int = 0) -> datetime:
    """Return a today-based datetime for hour/minute."""
    base = datetime.today().replace(second=0, microsecond=0)
    return base.replace(hour=h, minute=m)


@dataclass
class Flight:
    flight_no: str
    gate: str
    airline: str
    tail: str
    arrival: datetime
    departure: datetime
    # runtime state (not serialised)
    clash: bool = field(default=False, compare=False, repr=False)
    dragging: bool = field(default=False, compare=False, repr=False)

    def duration_min(self) -> int:
        return int((self.departure - self.arrival).total_seconds() / 60)

    def overlaps(self, other: "Flight") -> bool:
        """True if this flight's gate-occupation window overlaps another's."""
        return self.arrival < other.departure and self.departure > other.arrival

    def to_dict(self) -> dict:
        return {
            "flight_no" : self.flight_no,
            "gate"      : self.gate,
            "airline"   : self.airline,
            "tail"      : self.tail,
            "arrival"   : self.arrival.strftime("%H:%M"),
            "departure" : self.departure.strftime("%H:%M"),
        }


class ScheduleModel:
    """Owns all flights and clash-detection logic."""

    def __init__(self) -> None:
        self.flights: List[Flight] = []
        self.clashes: List[str] = []

    # ── Mutations ──────────────────────────────────────────────────────────────

    def add_flight(self, f: Flight) -> None:
        self.flights.append(f)
        self.recompute_clashes()

    def remove_all(self) -> None:
        self.flights.clear()
        self.clashes.clear()

    def set_departure(self, flight: Flight, new_dep: datetime) -> None:
        """Move departure; arrival slides too if dep would precede arr."""
        delta = new_dep - flight.departure
        flight.departure = new_dep
        if flight.departure <= flight.arrival:
            flight.arrival = flight.departure - timedelta(minutes=30)
        self.recompute_clashes()

    # ── Clash detection ────────────────────────────────────────────────────────

    def recompute_clashes(self) -> None:
        for f in self.flights:
            f.clash = False
        self.clashes = []
        self._detect_turnaround_clashes()
        self._detect_tail_clashes()

    def _detect_turnaround_clashes(self) -> None:
        by_gate: dict[str, List[Flight]] = {}
        for f in self.flights:
            by_gate.setdefault(f.gate, []).append(f)
        for gate, flist in by_gate.items():
            flist.sort(key=lambda x: x.arrival)
            for i in range(len(flist) - 1):
                gap = (flist[i + 1].arrival - flist[i].departure).total_seconds() / 60
                if gap < MIN_TURNAROUND:
                    flist[i].clash = True
                    flist[i + 1].clash = True
                    msg = (
                        f"⚠ Turnaround clash  Gate {gate}: "
                        f"{flist[i].flight_no} dep {flist[i].departure.strftime('%H:%M')} → "
                        f"{flist[i+1].flight_no} arr {flist[i+1].arrival.strftime('%H:%M')} "
                        f"(gap {int(gap)} min < {MIN_TURNAROUND} min)"
                    )
                    self.clashes.append(msg)

    def _detect_tail_clashes(self) -> None:
        by_tail: dict[str, List[Flight]] = {}
        for f in self.flights:
            by_tail.setdefault(f.tail, []).append(f)
        for tail, flist in by_tail.items():
            for i in range(len(flist)):
                for j in range(i + 1, len(flist)):
                    a, b = flist[i], flist[j]
                    if a.gate != b.gate and a.overlaps(b):
                        a.clash = True
                        b.clash = True
                        msg = (
                            f"✈ Tail-swap clash  Tail {tail}: "
                            f"{a.flight_no} (Gate {a.gate}) overlaps "
                            f"{b.flight_no} (Gate {b.gate})"
                        )
                        if msg not in self.clashes:
                            self.clashes.append(msg)

    # ── Serialisation ──────────────────────────────────────────────────────────

    def to_json(self) -> str:
        return json.dumps(
            {"flights": [f.to_dict() for f in self.flights], "clashes": self.clashes},
            indent=2,
        )


# ── Default seed data ──────────────────────────────────────────────────────────

def build_default_schedule() -> ScheduleModel:
    model = ScheduleModel()
    seed = [
        ("BA101", "A1", "British Airways", "G-EUPT", 6,  0,  7, 30),
        ("BA203", "A1", "British Airways", "G-EUPT", 8,  0, 10,  0),  # tail-swap candidate
        ("LH220", "A2", "Lufthansa",        "D-AIBB", 6, 30,  8, 15),
        ("LH330", "A2", "Lufthansa",        "D-ABCD", 8, 30, 10, 45),
        ("FR101", "B1", "Ryanair",          "EI-DCL", 7,  0,  9,  0),
        ("FR202", "B1", "Ryanair",          "EI-XYZ", 9, 20, 11, 30),  # tight turnaround
        ("EK501", "B2", "Emirates",         "A6-EBX", 7, 45, 10, 30),
        ("EK601", "B2", "Emirates",         "A6-EBY", 11,  0, 13, 15),
        ("U2301", "C1", "easyJet",          "G-EZAF", 8,  0, 10, 20),
        ("U2402", "C1", "easyJet",          "G-EZAG", 10, 25, 12, 40),  # tight turnaround
        ("AF701", "C2", "Air France",       "F-GFKJ", 9,  0, 11, 30),
        ("AF801", "C2", "Air France",       "F-GFKK", 12,  0, 14,  0),
        ("IB300", "D1", "Iberia",           "EC-LKG", 10,  0, 12, 45),
        ("IB400", "D1", "Iberia",           "EC-LKH", 13,  0, 15, 30),
        ("KL601", "D2", "KLM",              "PH-BXA", 11, 30, 14,  0),
        ("KL701", "D2", "KLM",              "PH-BXB", 14, 20, 17,  0),
    ]
    for (fn, gate, al, tail, ah, am, dh, dm) in seed:
        model.add_flight(Flight(
            flight_no=fn, gate=gate, airline=al, tail=tail,
            arrival=_hm(ah, am), departure=_hm(dh, dm),
        ))
    return model


# ── Timetable Canvas ───────────────────────────────────────────────────────────

class TimetableCanvas(tk.Canvas):
    """
    Scrollable canvas that renders the gate×time grid.
    Supports horizontal dragging of flight blocks to adjust departure time.
    """

    def __init__(self, parent: tk.Widget, model: ScheduleModel,
                 on_update: callable, **kw) -> None:
        super().__init__(parent, bg=COL_BG, highlightthickness=0, **kw)
        self.model     = model
        self.on_update = on_update          # callback after a drag commit
        self._drag: Optional[Tuple[Flight, int, int]] = None  # (flight, start_x, orig_x)

        self.bind("<ButtonPress-1>",   self._on_press)
        self.bind("<B1-Motion>",       self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Configure>",       lambda _e: self.redraw())

    # ── Time ↔ pixel helpers ───────────────────────────────────────────────────

    def _total_min(self) -> int:
        return (DAY_END_H - DAY_START_H) * 60

    def _canvas_width(self) -> int:
        return LABEL_W + self._total_min() * PIXELS_PER_MIN + 20

    def _time_to_x(self, t: datetime) -> int:
        mins = (t.hour - DAY_START_H) * 60 + t.minute
        return LABEL_W + max(0, mins) * PIXELS_PER_MIN

    def _x_to_time(self, x: int) -> datetime:
        mins = (x - LABEL_W) // PIXELS_PER_MIN
        total = DAY_START_H * 60 + mins
        total = max(DAY_START_H * 60, min((DAY_END_H - 1) * 60, total))
        h, m = divmod(total, 60)
        return _hm(h, m)

    def _gate_to_y(self, gate: str) -> int:
        gates = self._sorted_gates()
        idx = gates.index(gate) if gate in gates else 0
        return HEADER_H + idx * GATE_ROW_H

    def _sorted_gates(self) -> List[str]:
        return sorted(set(f.gate for f in self.model.flights))

    # ── Drawing ────────────────────────────────────────────────────────────────

    def redraw(self) -> None:
        self.delete("all")
        gates    = self._sorted_gates()
        cw       = self._canvas_width()
        ch       = HEADER_H + len(gates) * GATE_ROW_H + 10
        self.config(scrollregion=(0, 0, cw, ch))

        self._draw_background(gates, cw, ch)
        self._draw_time_axis(cw)
        self._draw_gate_labels(gates)
        self._draw_flights(gates)

    def _draw_background(self, gates: List[str], cw: int, ch: int) -> None:
        # Full canvas BG
        self.create_rectangle(0, 0, cw, ch, fill=COL_BG, outline="")
        # Header bar
        self.create_rectangle(0, 0, cw, HEADER_H, fill=COL_HEADER_BG, outline="")
        # Label column
        self.create_rectangle(0, 0, LABEL_W, ch, fill=COL_LABEL_BG, outline="")
        # Row alternating shading + horizontal grid lines
        for i, _g in enumerate(gates):
            y = HEADER_H + i * GATE_ROW_H
            shade = "#1e2336" if i % 2 == 0 else COL_BG
            self.create_rectangle(LABEL_W, y, cw, y + GATE_ROW_H,
                                  fill=shade, outline="")
            self.create_line(LABEL_W, y + GATE_ROW_H, cw, y + GATE_ROW_H,
                             fill=COL_GRID, width=1)
        # Vertical hour lines
        for h in range(DAY_START_H, DAY_END_H + 1):
            x = self._time_to_x(_hm(h))
            self.create_line(x, 0, x, ch, fill=COL_TICK, width=1)
            # 30-min tick
            if h < DAY_END_H:
                xh = self._time_to_x(_hm(h, 30))
                self.create_line(xh, HEADER_H, xh, ch, fill=COL_TICK,
                                 width=1, dash=(2, 6))

    def _draw_time_axis(self, cw: int) -> None:
        for h in range(DAY_START_H, DAY_END_H + 1):
            x = self._time_to_x(_hm(h))
            label = f"{h:02d}:00"
            self.create_text(x, HEADER_H // 2, text=label,
                             fill=COL_TEXT_DIM, font=("Segoe UI", 8), anchor="center")

    def _draw_gate_labels(self, gates: List[str]) -> None:
        for i, gate in enumerate(gates):
            y = HEADER_H + i * GATE_ROW_H + GATE_ROW_H // 2
            self.create_text(LABEL_W // 2, y, text=f"Gate\n{gate}",
                             fill=COL_TEXT_LGT, font=("Segoe UI", 9, "bold"),
                             anchor="center")

    def _draw_flights(self, gates: List[str]) -> None:
        for f in self.model.flights:
            x1 = self._time_to_x(f.arrival)
            x2 = self._time_to_x(f.departure)
            if x2 <= x1:
                x2 = x1 + 4
            y1 = self._gate_to_y(f.gate) + FLIGHT_Y_OFF
            y2 = y1 + FLIGHT_H

            colour = (COL_FLIGHT_DRG if f.dragging
                      else COL_FLIGHT_CLH if f.clash
                      else COL_FLIGHT_NRM)

            # Block
            r = 5  # corner radius (approximated with rectangle + two extra rects)
            self.create_rectangle(x1 + r, y1, x2 - r, y2,
                                  fill=colour, outline="", tags=("flight", f.flight_no))
            self.create_rectangle(x1, y1 + r, x1 + r, y2 - r,
                                  fill=colour, outline="", tags=("flight", f.flight_no))
            self.create_rectangle(x2 - r, y1 + r, x2, y2 - r,
                                  fill=colour, outline="", tags=("flight", f.flight_no))
            # Rounded end fill patches
            self.create_oval(x1, y1, x1 + 2*r, y1 + 2*r,
                             fill=colour, outline="", tags=("flight", f.flight_no))
            self.create_oval(x1, y2 - 2*r, x1 + 2*r, y2,
                             fill=colour, outline="", tags=("flight", f.flight_no))
            self.create_oval(x2 - 2*r, y1, x2, y1 + 2*r,
                             fill=colour, outline="", tags=("flight", f.flight_no))
            self.create_oval(x2 - 2*r, y2 - 2*r, x2, y2,
                             fill=colour, outline="", tags=("flight", f.flight_no))

            # Label (clip to block width)
            block_w = x2 - x1
            lbl = f"{f.flight_no}" if block_w > 60 else f.flight_no[:4]
            sub = f.airline[:12] if block_w > 100 else ""
            cx = (x1 + x2) / 2
            cy = (y1 + y2) / 2

            if sub:
                self.create_text(cx, cy - 7, text=lbl,
                                 fill=COL_TEXT_LGT,
                                 font=("Segoe UI", 8, "bold"),
                                 anchor="center", tags=("flight", f.flight_no))
                self.create_text(cx, cy + 7, text=sub,
                                 fill=COL_TEXT_LGT,
                                 font=("Segoe UI", 7),
                                 anchor="center", tags=("flight", f.flight_no))
            else:
                self.create_text(cx, cy, text=lbl,
                                 fill=COL_TEXT_LGT,
                                 font=("Segoe UI", 8, "bold"),
                                 anchor="center", tags=("flight", f.flight_no))

            # Arrival/departure time stamps
            if block_w > 55:
                self.create_text(x1 + 3, y1 + 3,
                                 text=f.arrival.strftime("%H:%M"),
                                 fill=COL_TEXT_LGT, font=("Segoe UI", 7),
                                 anchor="nw", tags=("flight", f.flight_no))
                self.create_text(x2 - 3, y2 - 3,
                                 text=f.departure.strftime("%H:%M"),
                                 fill=COL_TEXT_LGT, font=("Segoe UI", 7),
                                 anchor="se", tags=("flight", f.flight_no))

    # ── Drag interaction ───────────────────────────────────────────────────────

    def _flight_at(self, x: int, y: int) -> Optional[Flight]:
        for f in self.model.flights:
            x1 = self._time_to_x(f.arrival)
            x2 = self._time_to_x(f.departure)
            fy = self._gate_to_y(f.gate) + FLIGHT_Y_OFF
            if x1 <= x <= x2 and fy <= y <= fy + FLIGHT_H:
                return f
        return None

    def _canvas_x(self, event) -> int:
        return self.canvasx(event.x)

    def _canvas_y(self, event) -> int:
        return self.canvasy(event.y)

    def _on_press(self, event) -> None:
        cx, cy = self._canvas_x(event), self._canvas_y(event)
        f = self._flight_at(cx, cy)
        if f:
            f.dragging = True
            # store (flight, mouse_press_x, original_dep_x)
            self._drag = (f, cx, self._time_to_x(f.departure))
            self.redraw()

    def _on_drag(self, event) -> None:
        if not self._drag:
            return
        f, press_x, orig_dep_x = self._drag
        cx = self._canvas_x(event)
        delta_x = cx - press_x
        new_dep_x = orig_dep_x + delta_x
        new_dep = self._x_to_time(new_dep_x)
        # Ensure minimum 30-min block
        if (new_dep - f.arrival).total_seconds() / 60 >= 30:
            f.departure = new_dep
            self.model.recompute_clashes()
            self.redraw()

    def _on_release(self, event) -> None:
        if not self._drag:
            return
        f, *_ = self._drag
        f.dragging = False
        self._drag = None
        self.model.recompute_clashes()
        self.redraw()
        self.on_update()


# ── Clash Panel ────────────────────────────────────────────────────────────────

class ClashPanel(tk.Frame):
    """Scrollable panel listing active scheduling conflicts."""

    def __init__(self, parent: tk.Widget, **kw) -> None:
        super().__init__(parent, bg=COL_CLASH_BG, **kw)
        tk.Label(self, text="⚠  Scheduling Conflicts",
                 bg=COL_CLASH_BG, fg=COL_CLASH_TEXT,
                 font=("Segoe UI", 10, "bold"), anchor="w",
                 padx=8, pady=4).pack(fill="x")

        frame = tk.Frame(self, bg=COL_CLASH_BG)
        frame.pack(fill="both", expand=True)

        sb = tk.Scrollbar(frame, orient="vertical")
        self._lb = tk.Listbox(
            frame, bg=COL_CLASH_BG, fg=COL_CLASH_TEXT,
            font=("Segoe UI", 9), relief="flat", bd=0,
            selectbackground="#5a1a1a", activestyle="none",
            yscrollcommand=sb.set,
        )
        sb.config(command=self._lb.yview)
        sb.pack(side="right", fill="y")
        self._lb.pack(side="left", fill="both", expand=True)

    def refresh(self, clashes: List[str]) -> None:
        self._lb.delete(0, "end")
        if not clashes:
            self._lb.insert("end", "  ✓  No conflicts detected")
            self._lb.itemconfig(0, fg="#4caf50")
        else:
            for msg in clashes:
                self._lb.insert("end", f"  {msg}")


# ── Add Flight Dialog ──────────────────────────────────────────────────────────

class AddFlightDialog(tk.Toplevel):
    """Simple modal form to add a new flight."""

    FIELDS = [
        ("Flight No",  "flight_no",  "BA999"),
        ("Gate",       "gate",       "A1"),
        ("Airline",    "airline",    "British Airways"),
        ("Tail",       "tail",       "G-NEWF"),
        ("Arrival",    "arrival",    "12:00"),
        ("Departure",  "departure",  "14:30"),
    ]

    def __init__(self, parent: tk.Tk) -> None:
        super().__init__(parent)
        self.title("Add New Flight")
        self.resizable(False, False)
        self.grab_set()
        self.configure(bg=COL_BG)
        self.result: Optional[Flight] = None

        self._vars: dict[str, tk.StringVar] = {}
        for i, (label, key, placeholder) in enumerate(self.FIELDS):
            tk.Label(self, text=label, bg=COL_BG, fg=COL_TEXT_LGT,
                     font=("Segoe UI", 10), anchor="e", width=12).grid(
                row=i, column=0, padx=(12, 4), pady=6, sticky="e")
            var = tk.StringVar(value=placeholder)
            self._vars[key] = var
            tk.Entry(self, textvariable=var, bg=COL_GRID, fg=COL_TEXT_LGT,
                     insertbackground=COL_TEXT_LGT, relief="flat",
                     font=("Segoe UI", 10), width=22).grid(
                row=i, column=1, padx=(4, 12), pady=6, sticky="w")

        btn_f = tk.Frame(self, bg=COL_BG)
        btn_f.grid(row=len(self.FIELDS), column=0, columnspan=2, pady=(4, 12))
        tk.Button(btn_f, text="Add Flight", bg=COL_BTN_BG, fg=COL_BTN_FG,
                  font=("Segoe UI", 10, "bold"), relief="flat",
                  padx=14, pady=6, cursor="hand2",
                  command=self._submit).pack(side="left", padx=6)
        tk.Button(btn_f, text="Cancel", bg=COL_GRID, fg=COL_TEXT_LGT,
                  font=("Segoe UI", 10), relief="flat",
                  padx=14, pady=6, cursor="hand2",
                  command=self.destroy).pack(side="left", padx=6)

    def _submit(self) -> None:
        v = {k: var.get().strip() for k, var in self._vars.items()}
        try:
            arr = datetime.strptime(v["arrival"], "%H:%M")
            dep = datetime.strptime(v["departure"], "%H:%M")
            arr = _hm(arr.hour, arr.minute)
            dep = _hm(dep.hour, dep.minute)
        except ValueError:
            messagebox.showerror("Invalid time",
                                 "Use HH:MM format for arrival / departure.",
                                 parent=self)
            return
        if dep <= arr:
            messagebox.showerror("Invalid times",
                                 "Departure must be after arrival.",
                                 parent=self)
            return
        if not v["flight_no"] or not v["gate"]:
            messagebox.showerror("Missing fields",
                                 "Flight No and Gate are required.",
                                 parent=self)
            return
        self.result = Flight(
            flight_no=v["flight_no"], gate=v["gate"].upper(),
            airline=v["airline"], tail=v["tail"],
            arrival=arr, departure=dep,
        )
        self.destroy()


# ── Main Application ───────────────────────────────────────────────────────────

class GateDelayRippleBoard(tk.Tk):

    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1340x720")
        self.minsize(900, 500)
        self.configure(bg=COL_BG)

        self.model = build_default_schedule()
        self._build_ui()
        self._refresh()

    # ── UI Construction ────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        # ── Top toolbar ──────────────────────────────────────────────────────
        toolbar = tk.Frame(self, bg=COL_HEADER_BG, height=48)
        toolbar.pack(fill="x", side="top")
        toolbar.pack_propagate(False)

        tk.Label(toolbar, text=APP_TITLE,
                 bg=COL_HEADER_BG, fg=COL_TEXT_LGT,
                 font=("Segoe UI", 14, "bold"),
                 padx=16).pack(side="left", pady=8)

        # Status label (shows drag hint / conflict count)
        self._status_var = tk.StringVar(value="Drag any flight block to simulate a delay.")
        tk.Label(toolbar, textvariable=self._status_var,
                 bg=COL_HEADER_BG, fg=COL_TEXT_DIM,
                 font=("Segoe UI", 10), padx=12).pack(side="left", pady=8)

        # Right-side buttons
        for label, cmd in [
            ("＋ Add Flight",      self._add_flight),
            ("↺  Reset Schedule",  self._reset),
            ("⬇  Export Report",   self._export),
        ]:
            tk.Button(toolbar, text=label, bg=COL_BTN_BG, fg=COL_BTN_FG,
                      font=("Segoe UI", 10, "bold"),
                      relief="flat", padx=14, pady=6, cursor="hand2",
                      activebackground=COL_FLIGHT_DRG,
                      activeforeground=COL_BTN_FG,
                      command=cmd).pack(side="right", padx=6, pady=8)

        # ── Main pane: canvas + clash panel ──────────────────────────────────
        pane = tk.PanedWindow(self, orient="horizontal",
                              bg=COL_BG, sashwidth=6,
                              sashrelief="flat", sashpad=0)
        pane.pack(fill="both", expand=True)

        # Left: timetable canvas with scrollbars
        canvas_frame = tk.Frame(pane, bg=COL_BG)
        pane.add(canvas_frame, stretch="always")

        hbar = tk.Scrollbar(canvas_frame, orient="horizontal")
        hbar.pack(side="bottom", fill="x")
        vbar = tk.Scrollbar(canvas_frame, orient="vertical")
        vbar.pack(side="right", fill="y")

        self._canvas = TimetableCanvas(
            canvas_frame, self.model, on_update=self._refresh,
            xscrollcommand=hbar.set, yscrollcommand=vbar.set,
        )
        self._canvas.pack(fill="both", expand=True)
        hbar.config(command=self._canvas.xview)
        vbar.config(command=self._canvas.yview)

        # Right: clash panel
        self._clash_panel = ClashPanel(pane, width=360)
        pane.add(self._clash_panel, stretch="never")

        # ── Bottom info bar ───────────────────────────────────────────────────
        self._info_var = tk.StringVar()
        tk.Label(self, textvariable=self._info_var,
                 bg=COL_LABEL_BG, fg=COL_TEXT_DIM,
                 font=("Segoe UI", 9), anchor="w", padx=10).pack(
            fill="x", side="bottom")

    # ── Refresh / callbacks ────────────────────────────────────────────────────

    def _refresh(self) -> None:
        self._canvas.redraw()
        self._clash_panel.refresh(self.model.clashes)
        n_f = len(self.model.flights)
        n_c = len(self.model.clashes)
        self._info_var.set(
            f"  {n_f} flights across {len(self._canvas._sorted_gates())} gates  |  "
            f"{n_c} conflict{'s' if n_c != 1 else ''} detected  |  "
            f"Minimum turnaround: {MIN_TURNAROUND} min  |  "
            f"Drag any block right to simulate departure delay"
        )
        colour = COL_CLASH_TEXT if n_c else "#4caf50"
        self._status_var.set(
            f"{'⚠ ' + str(n_c) + ' conflict' + ('s' if n_c!=1 else '') + ' detected!' if n_c else '✓ Schedule clear'}"
        )

    def _reset(self) -> None:
        if messagebox.askyesno("Reset Schedule",
                               "Reset to the default schedule?\nAll manual changes will be lost.",
                               parent=self):
            self.model = build_default_schedule()
            self._canvas.model = self.model
            self._refresh()

    def _add_flight(self) -> None:
        dlg = AddFlightDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            self.model.add_flight(dlg.result)
            self._refresh()

    def _export(self) -> None:
        from tkinter.filedialog import asksaveasfilename
        path = asksaveasfilename(
            parent=self,
            title="Export Schedule Report",
            defaultextension=".json",
            filetypes=[("JSON report", "*.json"), ("All files", "*.*")],
            initialfile="gate_schedule_report.json",
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self.model.to_json())
            messagebox.showinfo("Export complete",
                                f"Report saved to:\n{path}", parent=self)
        except OSError as exc:
            messagebox.showerror("Export failed", str(exc), parent=self)


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app = GateDelayRippleBoard()
    app.mainloop()
