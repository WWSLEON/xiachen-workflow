#!/usr/bin/env python3
"""Extract vocal melody from source_a.mp3 and render 简谱 + MIDI + previews."""
from __future__ import annotations

import json
import math
import os
import warnings
from dataclasses import dataclass, field, asdict
from pathlib import Path

import numpy as np
import soundfile as sf
import librosa
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter
import mido

warnings.filterwarnings("ignore")

WORKDIR = Path("/workspace/leon/suno_outputs/yizhangchepiao/jianpu_test")
LYRICS_PATH = Path("/workspace/leon/suno_outputs/yizhangchepiao/lyrics_v4.txt")
SOURCE = WORKDIR / "source_a.mp3"
VOCALS = WORKDIR / "sep/htdemucs/source_a.vocals.wav"
CACHE = WORKDIR / "analysis_cache.npz"
NOTES_JSON = WORKDIR / "notes_debug.json"
RIGHTS_PDF = Path("/workspace/leon/qishui/output/一张车票一场团圆_词曲著作权确认书.pdf")
RIGHTS_BACKUP = WORKDIR / "rights_p1-2_backup.pdf"
PREVIEW_OUT = Path("/workspace/leon/qishui/output/一张车票一场团圆_简谱_预览.png")

FONT_REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FONT_SC = 2  # Noto Sans CJK SC
FONT_MUSIC = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

SR = 22050
HOP = 256
FMIN = librosa.note_to_hz("C2")
FMAX = librosa.note_to_hz("E5")
TARGET_BPM = 101.0

KEY_NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
# 简谱常用写法
KEY_JIANPU = ["C", "#C", "D", "bE", "E", "F", "#F", "G", "bA", "A", "bB", "B"]

MAJOR_PROF = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.23, 2.52, 3.42, 2.34, 4.38, 2.29, 3.23])
MINOR_PROF = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
NATURAL = {0: (1, ""), 2: (2, ""), 4: (3, ""), 5: (4, ""), 7: (5, ""), 9: (6, ""), 11: (7, "")}
ACCIDENTAL = {
    1: (1, "#"),
    3: (2, "#"),
    6: (4, "#"),
    8: (5, "#"),
    10: (6, "#"),
}


def font(path, size, index=FONT_SC):
    return ImageFont.truetype(path, size=size, index=index)


# ---------------------------------------------------------------------------
# Lyrics / form
# ---------------------------------------------------------------------------
def parse_lyrics(text: str):
    """Return unique section bodies and the performance order."""
    unique = {}
    order = []
    cur = None
    buf = []

    def flush():
        if cur is None:
            return
        lines = []
        for ln in buf:
            s = ln.strip()
            if not s or s.startswith("(") and s.endswith(")"):
                continue
            lines.append(s)
        chars = "".join(lines)
        unique.setdefault(cur, {"lines": lines, "chars": chars})
        inst = cur in ("Intro", "Interlude") or not chars
        order.append({"tag": cur, "instrumental": inst, "lines": lines, "chars": chars})

    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            flush()
            cur = line[1:-1]
            buf = []
        else:
            buf.append(line)
    flush()

    # Chinese labels
    label_map = {
        "Intro": "前奏",
        "Verse 1": "主歌一",
        "Verse 2": "主歌二",
        "Chorus 1": "副歌一",
        "Chorus 2": "副歌二",
        "Interlude": "间奏",
        "Outro": "尾声",
    }
    for sec in order:
        sec["label"] = label_map.get(sec["tag"], sec["tag"])
    return unique, order


# ---------------------------------------------------------------------------
# Tempo / key
# ---------------------------------------------------------------------------
def as_float(x):
    if isinstance(x, np.ndarray):
        return float(np.atleast_1d(x)[0])
    return float(x)


def estimate_tempo(y, sr):
    onset = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)
    tempo = as_float(librosa.feature.tempo(onset_envelope=onset, sr=sr, hop_length=HOP, start_bpm=TARGET_BPM, aggregate=np.mean))
    # also get candidates
    cands = librosa.feature.tempo(onset_envelope=onset, sr=sr, hop_length=HOP, start_bpm=TARGET_BPM, aggregate=None)
    cands = np.atleast_1d(cands)
    # normalize to mid-tempo range around 101
    def fold(t):
        while t < 70:
            t *= 2
        while t > 140:
            t /= 2
        return t

    tempo_f = fold(tempo)
    # If close to 101, also compute a tighter estimate around 101
    tempo_std, beats = librosa.beat.beat_track(onset_envelope=onset, sr=sr, hop_length=HOP, start_bpm=TARGET_BPM, units="time")
    tempo_std = fold(as_float(tempo_std))
    # median IOI from beats
    tempo_ioi = None
    if len(beats) > 8:
        ioi = np.diff(beats)
        ioi = ioi[(ioi > 0.35) & (ioi < 0.90)]  # around 101 BPM beat ~0.594s
        if len(ioi) > 4:
            tempo_ioi = 60.0 / float(np.median(ioi))
    chosen = tempo_ioi or tempo_std or tempo_f
    # if very close to target, keep estimated (don't force 101)
    confidence = "low"
    if tempo_ioi:
        if abs(tempo_ioi - TARGET_BPM) <= 2:
            confidence = "high"
        elif abs(tempo_ioi - TARGET_BPM) <= 5:
            confidence = "medium"
        else:
            confidence = "medium-low"
    return {
        "tempo_raw": float(tempo),
        "tempo_beat_track": float(tempo_std),
        "tempo_ioi": float(tempo_ioi) if tempo_ioi else None,
        "bpm": float(round(chosen, 1)),
        "beats": beats.astype(float),
        "confidence": confidence,
        "onset": onset,
    }


def estimate_key(y, sr, f0=None, times=None, voiced=None):
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=HOP)
    ch = chroma.mean(axis=1)
    ch = ch / (ch.sum() + 1e-9)

    def scores(profile):
        out = []
        for i in range(12):
            p = np.roll(profile, i)
            p = p / p.sum()
            out.append(float(np.corrcoef(ch, p)[0, 1]))
        return np.array(out)

    smaj = scores(MAJOR_PROF)
    smin = scores(MINOR_PROF)
    imaj = int(np.nanargmax(smaj))
    imin = int(np.nanargmax(smin))
    maj_s, min_s = float(smaj[imaj]), float(smin[imin])

    # Also score by how many voiced melody notes fall on the scale (prefer fewer accidentals)
    melody_pcs = None
    if f0 is not None and voiced is not None:
        midi = librosa.hz_to_midi(f0[voiced])
        midi = np.round(midi).astype(int)
        if len(midi):
            melody_pcs = np.array([(m % 12) for m in midi])

    def accidental_rate(tonic_pc):
        if melody_pcs is None or len(melody_pcs) == 0:
            return 1.0
        nat = {(tonic_pc + s) % 12 for s in (0, 2, 4, 5, 7, 9, 11)}
        return float(np.mean([pc not in nat for pc in melody_pcs]))

    # Prefer writing with 1 = major tonic (relative major if minor).
    # If minor wins, 1 = relative major (imin + 3) % 12, home note is 6.
    if min_s > maj_s + 0.05:
        mode = "minor"
        tonic_home = imin  # minor tonic pc
        do_pc = (imin + 3) % 12  # relative major
        mode_conf = min_s - maj_s
    else:
        mode = "major"
        tonic_home = imaj
        do_pc = imaj
        mode_conf = maj_s - min_s

    # Compare accidental rate of 1=do_pc vs 1=minor tonic (if minor)
    acc_rel = accidental_rate(do_pc)
    choice = {
        "mode": mode,
        "do_pc": int(do_pc),
        "home_pc": int(tonic_home),
        "major_best": KEY_NAMES[imaj],
        "minor_best": KEY_NAMES[imin] + "m",
        "major_score": maj_s,
        "minor_score": min_s,
        "mode_margin": float(mode_conf),
        "accidental_rate": acc_rel,
        "confidence": "high" if abs(mode_conf) > 0.15 and acc_rel < 0.15 else ("medium" if acc_rel < 0.25 else "low"),
    }
    return choice


# ---------------------------------------------------------------------------
# Pitch path
# ---------------------------------------------------------------------------
def extract_f0(y, sr):
    f0, voiced_flag, voiced_prob = librosa.pyin(
        y,
        fmin=FMIN,
        fmax=FMAX,
        sr=sr,
        hop_length=HOP,
        frame_length=2048,
        fill_na=np.nan,
    )
    times = librosa.times_like(f0, sr=sr, hop_length=HOP)
    return f0.astype(np.float64), voiced_flag.astype(bool), voiced_prob.astype(np.float64), times.astype(np.float64)


def correct_octaves(f0, voiced, times):
    """Reduce octave jumps with a stepwise + range prior."""
    midi = np.full_like(f0, np.nan)
    idx = np.where(voiced & np.isfinite(f0))[0]
    if len(idx) < 8:
        return f0, midi
    raw = librosa.hz_to_midi(f0[idx])
    # first pass median of mid range
    med = float(np.median(raw))
    # snap each frame to the octave closest to a slowly changing target
    out = raw.copy()
    target = med
    for i, m in enumerate(raw):
        cands = [m, m + 12, m - 12, m + 24, m - 24]
        # keep in male mid range roughly G2-C5 (43-72) when possible
        def cost(x):
            jump = abs(x - target)
            range_pen = 0.0
            if x < 43:
                range_pen += (43 - x) * 0.6
            if x > 74:
                range_pen += (x - 74) * 0.6
            return jump + range_pen

        best = min(cands, key=cost)
        out[i] = best
        target = 0.85 * target + 0.15 * best
    # median filter 5 frames
    k = 5
    sm = out.copy()
    for i in range(len(out)):
        a, b = max(0, i - k // 2), min(len(out), i + k // 2 + 1)
        sm[i] = np.median(out[a:b])
    midi[idx] = sm
    f0_corr = f0.copy()
    f0_corr[idx] = librosa.midi_to_hz(sm)
    return f0_corr, midi


@dataclass
class Note:
    start: float
    end: float
    midi: int
    conf: float
    cents_dev: float
    doubtful: bool = False
    reasons: list = field(default_factory=list)
    q_start: float = 0.0
    q_end: float = 0.0
    dur_16ths: int = 0  # duration in sixteenth notes
    lyric: str = ""


def segment_notes(f0, voiced, prob, times, midi_cont):
    notes = []
    n = len(times)
    hop_t = float(np.median(np.diff(times))) if n > 1 else 0.01
    i = 0
    while i < n:
        if not voiced[i] or not np.isfinite(midi_cont[i]):
            i += 1
            continue
        j = i
        pitches = [midi_cont[i]]
        confs = [prob[i] if np.isfinite(prob[i]) else 0.0]
        while j + 1 < n and voiced[j + 1] and np.isfinite(midi_cont[j + 1]):
            if abs(midi_cont[j + 1] - np.median(pitches)) >= 0.8:
                break
            # also break if a long enough same-pitch is about to change; handled by threshold
            j += 1
            pitches.append(midi_cont[j])
            confs.append(prob[j] if np.isfinite(prob[j]) else 0.0)
        start = float(times[i])
        end = float(times[j] + hop_t)
        med = float(np.median(pitches))
        midi = int(round(med))
        cents = (med - midi) * 100
        conf = float(np.mean(confs))
        dur = end - start
        doubtful = False
        reasons = []
        if conf < 0.5:
            doubtful, reasons = True, reasons + [f"low_conf={conf:.2f}"]
        if abs(cents) > 30:
            doubtful, reasons = True, reasons + [f"cents={cents:.0f}"]
        if dur < 0.06:
            # very short; skip unless reasonably confident
            if conf < 0.6 or dur < 0.04:
                i = j + 1
                continue
            doubtful, reasons = True, reasons + [f"short={dur:.3f}s"]
        notes.append(Note(start=start, end=end, midi=midi, conf=conf, cents_dev=cents, doubtful=doubtful, reasons=reasons))
        i = j + 1
    # merge adjacent same-pitch with tiny gaps
    merged = []
    for nt in notes:
        if merged and nt.midi == merged[-1].midi and nt.start - merged[-1].end <= 0.08:
            merged[-1].end = nt.end
            merged[-1].conf = max(merged[-1].conf, nt.conf)
            if nt.doubtful:
                merged[-1].doubtful = True
                merged[-1].reasons += nt.reasons
        else:
            merged.append(nt)
    return merged


def choose_downbeat(beats, notes, bpm):
    """Pick a phase (0-3 beats) that aligns phrase/note onsets to barlines reasonably."""
    if len(beats) < 8:
        return 0.0, 0
    beat_p = 60.0 / bpm
    # use first beat as reference grid
    t0 = float(beats[0])
    onsets = np.array([nt.start for nt in notes if (nt.end - nt.start) >= 0.12])
    if len(onsets) < 4:
        return t0, 0
    best = (1e9, 0, t0)
    for k in range(4):
        origin = t0 + k * beat_p
        # distance of onsets to nearest 16th? prefer closeness to quarter beats, especially beat 1
        rel = onsets - origin
        # position within bar (4 beats)
        bar = 4 * beat_p
        pos = np.mod(rel, bar)
        # cost: distance to nearest beat (0,1,2,3)*beat_p, with extra reward for beat 0
        # also: strong onsets near barline
        d = []
        for p in pos:
            ds = [abs(p - i * beat_p) for i in range(5)]  # 0..4 (=next bar)
            d.append(min(ds))
        d = np.array(d)
        # fraction close to a beat (< 40ms) and to a barline
        near_beat = np.mean(d < 0.06)
        pos_bar = np.minimum(pos, bar - pos)
        near_bar = np.mean(pos_bar < 0.08)
        cost = d.mean() - 0.15 * near_bar - 0.05 * near_beat
        if cost < best[0]:
            best = (cost, k, origin)
    return float(best[2]), int(best[1])


def quantize_notes(notes, bpm, origin):
    grid = 60.0 / bpm / 4.0  # sixteenth
    qnotes = []
    for nt in notes:
        dur = nt.end - nt.start
        s = origin + round((nt.start - origin) / grid) * grid
        n16 = max(1, int(round(dur / grid)))
        e = s + n16 * grid
        q = Note(
            start=nt.start,
            end=nt.end,
            midi=nt.midi,
            conf=nt.conf,
            cents_dev=nt.cents_dev,
            doubtful=nt.doubtful,
            reasons=list(nt.reasons),
            q_start=float(s),
            q_end=float(e),
            dur_16ths=n16,
        )
        # mark if start moved a lot
        if abs(s - nt.start) > grid * 0.6:
            q.doubtful = True
            q.reasons.append(f"snap={s-nt.start:+.3f}s")
        qnotes.append(q)
    # resolve overlaps: if next starts before this ends, shrink this
    qnotes.sort(key=lambda x: x.q_start)
    out = []
    for q in qnotes:
        if out and q.q_start < out[-1].q_end - 1e-6:
            # same start: keep higher conf / longer
            if abs(q.q_start - out[-1].q_start) < 1e-6:
                if q.conf > out[-1].conf:
                    out[-1] = q
                continue
            # shrink previous
            prev = out[-1]
            prev.q_end = q.q_start
            prev.dur_16ths = max(1, int(round((prev.q_end - prev.q_start) / grid)))
            prev.q_end = prev.q_start + prev.dur_16ths * grid
            if prev.q_end > q.q_start:
                prev.dur_16ths = max(0, int(round((q.q_start - prev.q_start) / grid)))
                prev.q_end = prev.q_start + prev.dur_16ths * grid
            if prev.dur_16ths <= 0:
                out.pop()
        out.append(q)
    # merge adjacent same pitch
    merged = []
    for q in out:
        if merged and q.midi == merged[-1].midi and abs(q.q_start - merged[-1].q_end) < 1e-6:
            merged[-1].q_end = q.q_end
            merged[-1].dur_16ths += q.dur_16ths
            merged[-1].end = max(merged[-1].end, q.end)
            merged[-1].conf = max(merged[-1].conf, q.conf)
        else:
            merged.append(q)
    return merged


# ---------------------------------------------------------------------------
# 简谱 spelling
# ---------------------------------------------------------------------------
def choose_central_octave(notes, do_pc):
    if not notes:
        return 4
    midis = [n.midi for n in notes]
    med = int(np.median(midis))
    # candidate central 1 midis
    cands = []
    m = do_pc  # C-1? MIDI 0 is C-1, so midi = do_pc + 12*oct, C4=60=0+12*5, scientific octave 4 -> 12*(4+1)+pc
    # MIDI number for pitch class do_pc in scientific octave o: 12*(o+1)+do_pc
    for o in range(2, 6):
        c1 = 12 * (o + 1) + do_pc
        cands.append((o, c1))
    # pick the one whose no-dot window [c1-3, c1+8) covers the most notes
    best = (4, 0)
    for o, c1 in cands:
        cover = sum(1 for m in midis if (c1 - 3) <= m < (c1 + 8))
        if cover > best[1]:
            best = (o, cover)
    return best[0]


def midi_to_jianpu(midi, do_pc, central_oct):
    c1 = 12 * (central_oct + 1) + do_pc
    rel = midi - c1
    k = int(math.floor((rel + 3) / 12))
    off = rel - 12 * k  # -3..7
    # map off to degree + accidental
    # off=-3 -> 6, -2 -> #6, -1 -> 7, 0 -> 1, ...
    table = {
        -3: (6, ""),
        -2: (6, "#"),
        -1: (7, ""),
        0: (1, ""),
        1: (1, "#"),
        2: (2, ""),
        3: (2, "#"),
        4: (3, ""),
        5: (4, ""),
        6: (4, "#"),
        7: (5, ""),
    }
    deg, acc = table.get(int(off), (1, "?"))
    return deg, acc, k  # k = octave dots (positive above, negative below)


def dur_name(n16):
    """Describe duration in 16ths as 简谱 rhythmic type."""
    # return list of (kind, dotted) written units that sum to n16
    # kinds: 16,8,4,2,1  meaning 16th,8th,quarter,half,whole in *quarters*? 
    # We'll encode as units of 16ths: 1,2,4,8,16 with optional dotted (x1.5) if it fits.
    units = []
    left = n16
    # greedy with dots: 16, 12 (dotted half), 8, 6 (dotted quarter), 4, 3 (dotted 8th), 2, 1
    table = [16, 12, 8, 6, 4, 3, 2, 1]
    while left > 0:
        for t in table:
            if t <= left:
                units.append(t)
                left -= t
                break
    return units


# ---------------------------------------------------------------------------
# Sections / lyric alignment
# ---------------------------------------------------------------------------
def vocal_mask(y, sr, times_ref):
    rms = librosa.feature.rms(y=y, hop_length=HOP, frame_length=2048)[0]
    # match length
    if len(rms) < len(times_ref):
        rms = np.pad(rms, (0, len(times_ref) - len(rms)))
    elif len(rms) > len(times_ref):
        rms = rms[: len(times_ref)]
    # smooth ~0.25s
    win = max(1, int(0.25 * sr / HOP))
    ker = np.ones(win) / win
    sm = np.convolve(rms, ker, mode="same")
    thr = max(float(np.percentile(sm, 40)) * 1.15, float(sm.max()) * 0.12)
    mask = sm > thr
    # close holes < 0.35s, drop islands < 0.25s
    hop_t = HOP / sr
    mask = _close_gaps(mask, hop_t, 0.35, 0.25)
    return sm, thr, mask


def _close_gaps(mask, hop_t, close_s, min_s):
    m = mask.copy()
    n = len(m)
    # close gaps
    i = 0
    while i < n:
        if m[i]:
            i += 1
            continue
        j = i
        while j < n and not m[j]:
            j += 1
        if i > 0 and j < n and (j - i) * hop_t <= close_s:
            m[i:j] = True
        i = j
    # drop short islands
    i = 0
    out = m.copy()
    while i < n:
        if not out[i]:
            i += 1
            continue
        j = i
        while j < n and out[j]:
            j += 1
        if (j - i) * hop_t < min_s:
            out[i:j] = False
        i = j
    return out


def mask_regions(mask, times):
    regions = []
    n = len(mask)
    i = 0
    while i < n:
        if not mask[i]:
            i += 1
            continue
        j = i
        while j < n and mask[j]:
            j += 1
        regions.append((float(times[i]), float(times[min(j, n - 1)])))
        i = j
    return regions


def split_phrases(notes, min_gap=0.28):
    """Split notes into phrases at rests/gaps."""
    if not notes:
        return []
    phrases = []
    cur = [notes[0]]
    for nt in notes[1:]:
        gap = nt.q_start - cur[-1].q_end
        if gap >= min_gap:
            phrases.append(cur)
            cur = [nt]
        else:
            cur.append(nt)
    phrases.append(cur)
    return phrases



def note_energy(nt, rms, rms_t):
    sel = (rms_t >= nt.start) & (rms_t <= max(nt.end, nt.start + 0.03))
    if not np.any(sel):
        i = int(np.clip(np.searchsorted(rms_t, 0.5 * (nt.start + nt.end)), 0, len(rms) - 1))
        return float(rms[i])
    return float(np.percentile(rms[sel], 75))


def filter_notes_by_energy(notes, y_voc, sr):
    rms = librosa.feature.rms(y=y_voc, hop_length=HOP, frame_length=2048)[0]
    rms_t = librosa.times_like(rms, sr=sr, hop_length=HOP)
    # noise floor from the quietest early window
    early = rms[rms_t < 6.0] if np.any(rms_t < 6.0) else rms[:20]
    floor = float(np.median(early) + 3 * (np.percentile(early, 80) - np.median(early) + 1e-6))
    thr = max(0.012, floor, float(np.percentile(rms, 25)) * 0.8)
    kept, dropped = [], 0
    for n in notes:
        e = note_energy(n, rms, rms_t)
        if e >= thr:
            kept.append(n)
        else:
            dropped += 1
    return kept, dropped, thr, rms, rms_t


def longest_quiet_gap(rms, rms_t, t0, t1, thr, min_len=3.0):
    """Return (gap_len, mid, start, end) of the longest low-energy gap inside (t0,t1)."""
    sel = (rms_t >= t0) & (rms_t <= t1)
    tt, rr = rms_t[sel], rms[sel]
    if len(tt) < 8:
        return None
    low = rr < thr
    gaps = []
    i = 0
    n = len(low)
    while i < n:
        if not low[i]:
            i += 1
            continue
        j = i
        while j < n and low[j]:
            j += 1
        gs, ge = float(tt[i]), float(tt[min(j - 1, n - 1)])
        if ge - gs >= min_len:
            gaps.append((ge - gs, 0.5 * (gs + ge), gs, ge))
        i = j
    if not gaps:
        return None
    return max(gaps, key=lambda x: x[0])


def assign_sections(notes, order, mask_regs, interlude_span=None):
    """Assign time spans to each performance section."""
    sung = [s for s in order if not s["instrumental"]]
    if not notes:
        return []

    t0, t1 = notes[0].q_start, notes[-1].q_end
    interlude = None
    if interlude_span:
        gs, ge = interlude_span
        interlude = (ge - gs, 0.5 * (gs + ge), None, None)
    if interlude is None:
        # Longest internal gap in notes -> interlude
        gaps = []
        for a, b in zip(notes[:-1], notes[1:]):
            g = b.q_start - a.q_end
            mid_t = (a.q_end + b.q_start) / 2
            gaps.append((g, mid_t, a, b))
        mid_gaps = [g for g in gaps if (t0 + 0.25 * (t1 - t0)) < g[1] < (t0 + 0.75 * (t1 - t0))]
        if mid_gaps:
            interlude = max(mid_gaps, key=lambda x: x[0])

    # Build expected two blocks: before/after interlude
    # Count sung sections before first Interlude in order, and after
    before, after = [], []
    seen_inter = False
    for s in order:
        if s["tag"] == "Interlude":
            seen_inter = True
            continue
        if s["instrumental"] and s["tag"] == "Intro":
            continue
        if s["instrumental"]:
            continue
        (after if seen_inter else before).append(s)

    # split notes
    if interlude and interlude[0] >= 2.0:
        split_t = interlude[1]
        notes_a = [n for n in notes if n.q_end <= split_t + 0.2]
        notes_b = [n for n in notes if n.q_start >= split_t - 0.2]
        # avoid overlap
        notes_a = [n for n in notes if n.q_start < split_t]
        notes_b = [n for n in notes if n.q_start >= split_t]
    else:
        # no clear interlude: split proportional to character counts
        nchar_a = sum(len(s["chars"]) for s in before) or 1
        nchar_b = sum(len(s["chars"]) for s in after) or 1
        frac = nchar_a / (nchar_a + nchar_b)
        # use cumulative note duration
        durs = np.cumsum([n.dur_16ths for n in notes])
        cut = int(np.searchsorted(durs, durs[-1] * frac))
        cut = max(1, min(len(notes) - 1, cut))
        notes_a, notes_b = notes[:cut], notes[cut:]
        split_t = notes_b[0].q_start if notes_b else notes[-1].q_end
        interlude = (0.0, split_t, None, None)

    def allocate(sec_list, nts):
        if not nts or not sec_list:
            return []
        weights = np.array([max(1, len(s["chars"])) for s in sec_list], dtype=float)
        weights = weights / weights.sum()
        total = sum(n.dur_16ths for n in nts)
        # cumulative cut points
        cuts = np.round(np.cumsum(weights) * total).astype(int)
        cuts[-1] = total
        out = []
        acc = 0
        idx = 0
        for si, s in enumerate(sec_list):
            target = int(cuts[si])
            chunk = []
            while idx < len(nts) and acc < target:
                chunk.append(nts[idx])
                acc += nts[idx].dur_16ths
                idx += 1
            if not chunk and idx < len(nts) and si == len(sec_list) - 1:
                chunk = nts[idx:]
                idx = len(nts)
            if chunk:
                out.append({**s, "notes": chunk, "t0": chunk[0].q_start, "t1": chunk[-1].q_end})
            else:
                out.append({**s, "notes": [], "t0": None, "t1": None})
        # leftover notes go to last section
        if idx < len(nts) and out:
            out[-1]["notes"].extend(nts[idx:])
            if out[-1]["notes"]:
                out[-1]["t0"] = out[-1]["notes"][0].q_start
                out[-1]["t1"] = out[-1]["notes"][-1].q_end
        return out

    assigned = []
    # Intro placeholder
    intro_end = notes[0].q_start
    assigned.append({"tag": "Intro", "label": "前奏", "instrumental": True, "lines": [], "chars": "", "notes": [], "t0": 0.0, "t1": intro_end})
    assigned.extend(allocate(before, notes_a))
    if interlude:
        t_il0 = notes_a[-1].q_end if notes_a else split_t
        t_il1 = notes_b[0].q_start if notes_b else split_t
        assigned.append({"tag": "Interlude", "label": "间奏", "instrumental": True, "lines": [], "chars": "", "notes": [], "t0": t_il0, "t1": t_il1})
    assigned.extend(allocate(after, notes_b))
    return assigned, (interlude[0] if interlude else None), (interlude[1] if interlude else None)


def align_lyrics_to_notes(section):
    """Attach lyric characters to notes; one lyric line per system, split by duration."""
    notes = section.get("notes") or []
    lines = section.get("lines") or []
    chars = section.get("chars") or ""
    if not notes:
        return []
    if not lines:
        return [_attach_chars(notes, chars)]
    weights = np.array([max(1, len(ln)) for ln in lines], dtype=float)
    weights = weights / weights.sum()
    total = sum(n.dur_16ths for n in notes) or 1
    cuts = np.round(np.cumsum(weights) * total).astype(int)
    cuts[-1] = total
    # prefer snapping cuts to a nearby gap (>0.15s) within 2 notes
    systems = []
    acc = 0
    idx = 0
    for ci, ln in zip(cuts, lines):
        chunk = []
        while idx < len(notes) and acc < ci:
            chunk.append(notes[idx])
            acc += notes[idx].dur_16ths
            idx += 1
        # if next note starts after a rest and we are very close to the cut, leave it for next line
        if idx < len(notes) and chunk:
            gap = notes[idx].q_start - chunk[-1].q_end
            # if we overshot a lot and the last note is isolated, later lines can take leftovers at the end
            pass
        systems.append(_attach_chars(chunk, ln) if chunk else [])
    if idx < len(notes):
        extra = notes[idx:]
        if systems and systems[-1]:
            systems[-1] = systems[-1] + _attach_chars(extra, "")
        elif extra:
            systems.append(_attach_chars(extra, lines[-1] if lines else ""))
    # drop empty
    systems = [s for s in systems if s]
    return systems


def _rebalance_phrases(phrases, n_lines):
    if n_lines <= 0:
        return phrases
    # merge smallest gaps if too many
    ph = [list(p) for p in phrases]
    while len(ph) > n_lines and len(ph) >= 2:
        # find smallest gap between adjacent phrases
        gaps = []
        for i in range(len(ph) - 1):
            gaps.append((ph[i + 1][0].q_start - ph[i][-1].q_end, i))
        i = min(gaps, key=lambda x: x[0])[1]
        ph[i] = ph[i] + ph[i + 1]
        del ph[i + 1]
    # split longest if too few
    while len(ph) < n_lines:
        lengths = [p[-1].q_end - p[0].q_start if p else 0 for p in ph]
        i = int(np.argmax(lengths))
        if len(ph[i]) < 2:
            break
        mid = len(ph[i]) // 2
        ph[i : i + 1] = [ph[i][:mid], ph[i][mid:]]
    return ph


def _attach_chars(notes, text):
    """Assign characters to notes: 1:1 if counts close; extra notes = melisma; extra chars squeezed."""
    chars = [c for c in text if c.strip()]
    out = []  # list of (note, lyric)
    if not notes:
        return out
    if not chars:
        return [(n, "") for n in notes]
    nN, nC = len(notes), len(chars)
    if nN == nC:
        for n, c in zip(notes, chars):
            n.lyric = c
            out.append((n, c))
        return out
    if nN > nC:
        # distribute extra notes as melisma; prefer attaching extras to longer notes
        extras = nN - nC
        # weights: longer notes more likely to take melisma after them
        weights = np.array([max(1, n.dur_16ths) for n in notes], dtype=float)
        # assign how many notes each char occupies (at least 1)
        occupy = np.ones(nC, dtype=int)
        # give extras to largest notes in order, but we need to map chars along the timeline
        # Use cumulative duration of notes vs equal/proportional char positions
        cum = np.cumsum([n.dur_16ths for n in notes])
        total = cum[-1]
        # char i ideally centered at (i+0.5)/nC
        targets = [(i + 0.5) / nC * total for i in range(nC)]
        assign = [-1] * nN
        used = set()
        # first place each char on the note whose midpoint is closest to target, unique
        mids = []
        acc = 0
        for n in notes:
            mids.append(acc + n.dur_16ths / 2)
            acc += n.dur_16ths
        mids = np.array(mids)
        taken = set()
        char_at = []
        for t in targets:
            order = np.argsort(np.abs(mids - t))
            pick = None
            for k in order:
                if int(k) not in taken:
                    pick = int(k)
                    break
            taken.add(pick)
            char_at.append(pick)
        char_at_sorted = sorted((pos, i) for i, pos in enumerate(char_at))
        # fill: notes before first char are melisma of first, between chars: belong to left char as melisma, etc.
        mapping = [""] * nN
        for pos, i in char_at_sorted:
            mapping[pos] = chars[i]
        # any unassigned note: empty (melisma)
        for n, ly in zip(notes, mapping):
            n.lyric = ly
            out.append((n, ly))
        return out
    # more chars than notes: put 2+ chars on longer notes
    cum = np.cumsum([n.dur_16ths for n in notes]).astype(float)
    total = cum[-1]
    # split chars into nN groups with sizes proportional to duration
    sizes = []
    acc_c = 0
    for i, n in enumerate(notes):
        target = int(round((cum[i] / total) * nC))
        sz = max(1, target - acc_c)
        sizes.append(sz)
        acc_c += sz
    # adjust to exact nC
    while sum(sizes) > nC:
        j = int(np.argmax(sizes))
        if sizes[j] > 1:
            sizes[j] -= 1
        else:
            break
    while sum(sizes) < nC:
        j = int(np.argmax([n.dur_16ths for n in notes]))
        sizes[j] += 1
    idx = 0
    for n, sz in zip(notes, sizes):
        chunk = "".join(chars[idx : idx + sz])
        idx += sz
        n.lyric = chunk
        out.append((n, chunk))
    return out


def _group_by_lines(attached, lines):
    if not lines:
        return [attached]
    nC = sum(len(ln) for ln in lines)
    if nC == 0:
        return [attached]
    systems = []
    i = 0
    for ln in lines:
        need = len(ln)
        got = 0
        chunk = []
        while i < len(attached) and got < need:
            chunk.append(attached[i])
            got += len(attached[i][1]) if attached[i][1] else 0
            # if this note has no lyric (melisma) after we already started, include it
            i += 1
        # trailing melisma
        while i < len(attached) and attached[i][1] == "" and (len(systems) + 1 < len(lines) or True):
            # only swallow trailing melisma that belongs to this line: stop if next line needs notes
            # conservative: swallow empty lyrics only if we already have the chars
            if got >= need:
                chunk.append(attached[i])
                i += 1
            else:
                break
        systems.append(chunk)
    if i < len(attached) and systems:
        systems[-1].extend(attached[i:])
    return systems


# ---------------------------------------------------------------------------
# Text 简谱
# ---------------------------------------------------------------------------
def token_text(deg, acc, octv):
    s = acc + str(deg)
    if octv > 0:
        s += "'" * octv
    elif octv < 0:
        s += "," * (-octv)
    return s


def rhythm_text(token, n16):
    """Apply text duration convention to a token (or 0 for rest)."""
    # split into written units
    parts = []
    for u in dur_name(n16):
        if u == 1:  # 16th
            parts.append("{" + token + "}")
        elif u == 2:  # 8th
            parts.append("[" + token + "]")
        elif u == 3:  # dotted 8th
            parts.append("[" + token + "·]")
        elif u == 4:  # quarter
            parts.append(token)
        elif u == 6:  # dotted quarter
            parts.append(token + "·")
        elif u == 8:  # half
            parts.append(token + " —")
        elif u == 12:  # dotted half
            parts.append(token + " — —")
        elif u == 16:  # whole
            parts.append(token + " — — —")
        else:
            parts.append(token)
    return " ".join(parts)


def render_system_text(attached, do_pc, central_oct, bpm, origin):
    beat_p = 60.0 / bpm
    bar = 4 * beat_p
    tokens = []
    lyric_tokens = []
    if not attached:
        return "", ""
    # optional leading rest / pickup barline
    first = attached[0][0]
    last = attached[-1][0]
    # bar positions inside the system
    def bar_index(t):
        return math.floor((t - origin) / bar + 1e-8)

    cur_bar = bar_index(first.q_start)
    # pickup: if not on barline, no leading bar
    for i, (nt, ly) in enumerate(attached):
        b = bar_index(nt.q_start)
        if b > cur_bar:
            # insert barlines (usually 1)
            for _ in range(min(3, b - cur_bar)):
                tokens.append("|")
                lyric_tokens.append(" ")
            cur_bar = b
        deg, acc, octv = midi_to_jianpu(nt.midi, do_pc, central_oct)
        tok = token_text(deg, acc, octv)
        tokens.append(rhythm_text(tok, nt.dur_16ths))
        lyric_tokens.append(ly if ly else "—")
    tokens.append("|")
    return " ".join(tokens), " ".join(lyric_tokens)


# ---------------------------------------------------------------------------
# PDF / PNG rendering
# ---------------------------------------------------------------------------
A4 = (595.2, 841.92)  # pts
DPI = 180
PX = (int(A4[0] / 72 * DPI), int(A4[1] / 72 * DPI))  # ~1488 x 2105


def _header_with_crotchet(dr, cx, y, do_name, bpm, f_cjk, f_music, fill=(20, 20, 20), extra="词曲：顾志强"):
    """Draw '1=X    4/4    ♩=NN    词曲：顾志强' centered, using DejaVu for ♩."""
    left = f"1={do_name}    4/4    "
    mid = f"♩={bpm:.0f}"
    right = f"    {extra}"
    w_left = dr.textbbox((0, 0), left, font=f_cjk)[2]
    w_mid = dr.textbbox((0, 0), mid, font=f_music)[2]
    w_right = dr.textbbox((0, 0), right, font=f_cjk)[2]
    total = w_left + w_mid + w_right
    x = cx - total / 2
    dr.text((x, y), left, font=f_cjk, fill=fill, anchor="lt")
    x += w_left
    # DejaVu baseline tweak: align visually with CJK
    dr.text((x, y + 1), mid, font=f_music, fill=fill, anchor="lt")
    x += w_mid
    dr.text((x, y), right, font=f_cjk, fill=fill, anchor="lt")


def _item_width(typ, nt, ly, unit=26):
    if typ == "bar":
        return 16
    w = max(36, nt.dur_16ths * unit)
    if ly and len(ly) > 1:
        w = max(w, 22 * len(ly) + 8)
    # reserved space for extension dashes (half and longer)
    if nt.dur_16ths >= 8:
        dashes = max(1, nt.dur_16ths // 4 - 1)
        w = max(w, 36 + dashes * 24)
    # dotted
    if nt.dur_16ths in (3, 6, 12):
        w = max(w, w) + 8
    return int(w)


def draw_pages(assigned, meta):
    title = "《一张车票一场团圆》 简谱"
    disclaimer = "（由 a 版人声自动听写试转，供校对，并非人工定谱）"

    f_title = font(FONT_BOLD, 42)
    f_head = font(FONT_REG, 22)
    f_disc = font(FONT_REG, 14)
    f_sec = font(FONT_BOLD, 20)
    f_note = font(FONT_BOLD, 30)
    f_lyr = font(FONT_REG, 20)
    f_small = font(FONT_REG, 13)
    f_music = ImageFont.truetype(FONT_MUSIC, 22)
    f_music_s = ImageFont.truetype(FONT_MUSIC, 14)

    margin_x = 64
    margin_top = 64
    margin_bot = 64
    width, height = PX

    pages = []

    def new_page():
        im = Image.new("RGB", (width, height), "white")
        dr = ImageDraw.Draw(im)
        return im, dr

    im, dr = new_page()
    y = margin_top
    page_i = 0

    def finish_page(img, draw, ycur, first):
        footer = f"第 {page_i + 1} 页"
        draw.text((width / 2, height - 36), footer, font=f_small, fill=(80, 80, 80), anchor="mm")
        pages.append(img)

    # title block only on first page
    dr.text((width / 2, y), title, font=f_title, fill=(0, 0, 0), anchor="mt")
    y += 56
    _header_with_crotchet(dr, width / 2, y, KEY_JIANPU[meta["do_pc"]], meta["bpm"], f_head, f_music)
    y += 36
    dr.text((width / 2, y), disclaimer, font=f_disc, fill=(90, 90, 90), anchor="mt")
    y += 28
    conv = "记谱：1 为 do；音符上方圆点为高八度，下方圆点为低八度；下划一线为八分、两线为十六分；右侧“—” 延长一拍；右侧圆点为附点；| 为小节线。拖腔只在首音下标字。"
    y = _draw_wrapped(dr, conv, f_small, margin_x, y, width - 2 * margin_x, 18, fill=(90, 90, 90))
    y += 14

    do_pc = meta["do_pc"]
    central_oct = meta["central_oct"]
    bpm = meta["bpm"]
    origin = meta["origin"]
    bar = 4 * (60.0 / bpm)
    usable_w = width - 2 * margin_x
    sys_h = 108

    def need_space(h):
        nonlocal im, dr, y, page_i
        if y + h > height - margin_bot:
            finish_page(im, dr, y, page_i == 0)
            page_i += 1
            im, dr = new_page()
            y = margin_top
            dr.text((width / 2, y), title + "（续）", font=f_head, fill=(0, 0, 0), anchor="mt")
            y += 30
            _header_with_crotchet(dr, width / 2, y, KEY_JIANPU[meta["do_pc"]], meta["bpm"], f_small, f_music_s, fill=(40, 40, 40))
            y += 28

    def bar_index(t):
        return math.floor((t - origin) / bar + 1e-8)

    def attached_to_items(attached):
        items = []
        first = attached[0][0]
        cur_bar = bar_index(first.q_start)
        for nt, ly in attached:
            b = bar_index(nt.q_start)
            if b > cur_bar:
                for _ in range(min(4, b - cur_bar)):
                    items.append(("bar", None, None))
                cur_bar = b
            items.append(("note", nt, ly))
        items.append(("bar", None, None))
        return items

    def split_rows(items):
        """Wrap to multiple rows at barlines if the line would be too tight."""
        widths = [_item_width(typ, nt, ly) for typ, nt, ly in items]
        if sum(widths) <= usable_w:
            return [list(zip(items, widths))]
        rows = []
        acc_i, acc_w = [], 0
        last_bar = -1
        for i, ((typ, nt, ly), w) in enumerate(zip(items, widths)):
            if typ == "bar":
                last_bar = len(acc_i)
            if acc_w + w > usable_w and acc_i:
                # wrap at last bar if possible, else hard wrap before this item
                cut = last_bar + 1 if last_bar >= 1 else len(acc_i)
                if cut <= 0:
                    cut = len(acc_i)
                row_items = acc_i[:cut]
                rows.append(row_items)
                acc_i = acc_i[cut:]
                acc_w = sum(ww for _, ww in acc_i)
                last_bar = -1
                for j, (it, ww) in enumerate(acc_i):
                    if it[0] == "bar":
                        last_bar = j
            acc_i.append(((typ, nt, ly), w))
            acc_w += w
        if acc_i:
            rows.append(acc_i)
        return rows

    def draw_row(row):
        nonlocal y
        need_space(sys_h)
        widths = [w for _, w in row]
        tw = sum(widths)
        # only slightly squeeze if just a bit over
        if tw > usable_w:
            scale = usable_w / tw
            widths = [max(30 if typ != "bar" else 12, int(w * scale)) for (typ, nt, ly), w in row]
        x = margin_x
        note_y = y + 36
        lyr_y = y + 90
        underline_clearance = 16

        for (typ, nt, ly), w in zip([it for it, _ in row], widths):
            if typ == "bar":
                x1 = x + w / 2
                dr.line((x1, y + 8, x1, lyr_y - 18), fill=(30, 30, 30), width=2)
                x += w
                continue
            deg, acc, octv = midi_to_jianpu(nt.midi, do_pc, central_oct)
            # leave right padding for dashes / dots inside the slot
            dash_n = max(0, nt.dur_16ths // 4 - 1) if nt.dur_16ths >= 8 else 0
            pad_r = dash_n * 24 + (10 if nt.dur_16ths in (3, 6, 12) else 0)
            cx = x + (w - pad_r) / 2
            num = str(deg)
            if acc:
                dr.text((cx - 11, note_y), acc, font=f_small, fill=(0, 0, 0), anchor="mm")
                nx = cx + 6
                dr.text((nx, note_y), num, font=f_note, fill=(0, 0, 0), anchor="mm")
            else:
                nx = cx
                dr.text((nx, note_y), num, font=f_note, fill=(0, 0, 0), anchor="mm")
            bbox = dr.textbbox((nx, note_y), num, font=f_note, anchor="mm")
            if octv > 0:
                for d in range(octv):
                    dy = bbox[1] - 7 - d * 7
                    r = 2.3
                    dr.ellipse((nx - r, dy - r, nx + r, dy + r), fill=(0, 0, 0))
            elif octv < 0:
                for d in range(-octv):
                    dy = bbox[3] + 6 + d * 7
                    r = 2.3
                    dr.ellipse((nx - r, dy - r, nx + r, dy + r), fill=(0, 0, 0))
            _draw_rhythm(dr, nx, bbox, nt.dur_16ths, w, octv)
            if ly:
                dr.text((cx, lyr_y), ly, font=f_lyr, fill=(0, 0, 0), anchor="mm")
            else:
                dr.text((cx, lyr_y), "—", font=f_small, fill=(110, 110, 110), anchor="mm")
            x += w
        y += sys_h

    for sec in assigned:
        if sec["instrumental"]:
            t0, t1 = sec.get("t0"), sec.get("t1")
            if t0 is None or t1 is None or (t1 - t0) < 0.4:
                continue
            need_space(44)
            label = f"【{sec['label']}】  （器乐  {t0:.1f}–{t1:.1f}秒）"
            dr.text((margin_x, y), label, font=f_sec, fill=(40, 40, 40), anchor="lt")
            y += 40
            continue

        systems = sec.get("systems") or []
        need_space(44)
        t0, t1 = sec.get("t0"), sec.get("t1")
        tspan = f"  {t0:.1f}–{t1:.1f}秒" if t0 is not None else ""
        dr.text((margin_x, y), f"【{sec['label']}】{tspan}", font=f_sec, fill=(0, 0, 0), anchor="lt")
        y += 38

        for attached in systems:
            if not attached:
                continue
            items = attached_to_items(attached)
            for row in split_rows(items):
                draw_row(row)
        y += 10

    finish_page(im, dr, y, page_i == 0)
    return pages


def _draw_wrapped(dr, text, fnt, x, y, max_w, lh, fill=(0, 0, 0)):
    line = ""
    for ch in text:
        trial = line + ch
        w = dr.textbbox((0, 0), trial, font=fnt)[2]
        if w > max_w and line:
            dr.text((x, y), line, font=fnt, fill=fill, anchor="lt")
            y += lh
            line = ch
        else:
            line = trial
    if line:
        dr.text((x, y), line, font=fnt, fill=fill, anchor="lt")
        y += lh
    return y


def _draw_rhythm(dr, nx, bbox, n16, box_w, octv=0):
    """Underlines below the numeral (and below lower-octave dots); dashes to the right."""
    # underlines sit below lower-octave dots if any
    lower_dots = max(0, -octv)
    y0 = bbox[3] + 8 + lower_dots * 7
    cx = nx
    cy = (bbox[1] + bbox[3]) / 2
    if n16 == 1:  # 16th
        for i in range(2):
            yy = y0 + i * 4
            dr.line((cx - 11, yy, cx + 11, yy), fill=(0, 0, 0), width=2)
    elif n16 == 2:  # 8th
        dr.line((cx - 11, y0, cx + 11, y0), fill=(0, 0, 0), width=2)
    elif n16 == 3:  # dotted 8th
        dr.line((cx - 11, y0, cx + 11, y0), fill=(0, 0, 0), width=2)
        dr.ellipse((cx + 15 - 2.2, cy - 2.2, cx + 15 + 2.2, cy + 2.2), fill=(0, 0, 0))
    elif n16 == 4:
        pass
    elif n16 == 6:  # dotted quarter
        dr.ellipse((cx + 16 - 2.4, cy - 2.4, cx + 16 + 2.4, cy + 2.4), fill=(0, 0, 0))
    elif n16 >= 8:
        dashes = n16 // 4 - 1
        if n16 % 4 == 2:
            dashes = max(dashes, 1)
        for i in range(max(0, dashes)):
            x0 = cx + 18 + i * 24
            dr.line((x0, cy, x0 + 16, cy), fill=(0, 0, 0), width=3)
        if n16 in (6, 12) or n16 == 12:
            pass
        if n16 == 12 or n16 == 6:
            # dotted half already represented as 1 — — ; ok
            pass

# fallback: write the 16th count as a tiny hint
        pass


# ---------------------------------------------------------------------------
# MIDI + audio preview
# ---------------------------------------------------------------------------
def write_midi(notes, bpm, path):
    mid = mido.MidiFile(ticks_per_beat=480)
    tr = mido.MidiTrack()
    mid.tracks.append(tr)
    tempo = int(60_000_000 / bpm)
    tr.append(mido.MetaMessage("set_tempo", tempo=tempo, time=0))
    tr.append(mido.MetaMessage("time_signature", numerator=4, denominator=4, time=0))
    tr.append(mido.Message("program_change", program=0, time=0))  # piano
    # convert to ticks from origin of first note, using quantized times
    if not notes:
        mid.save(path)
        return
    t0 = 0.0
    beat = 60.0 / bpm
    t_ticks = 0
    events = []
    for n in notes:
        on = int(round((n.q_start - t0) / beat * 480))
        off = int(round((n.q_end - t0) / beat * 480))
        if off <= on:
            off = on + 60
        vel = int(np.clip(40 + n.conf * 50, 40, 96))
        events.append((on, "on", n.midi, vel))
        events.append((off, "off", n.midi, 0))
    events.sort(key=lambda e: (e[0], 0 if e[1] == "off" else 1))
    for t, typ, pitch, vel in events:
        dt = max(0, t - t_ticks)
        if typ == "on":
            tr.append(mido.Message("note_on", note=int(np.clip(pitch, 0, 127)), velocity=vel, time=dt))
        else:
            tr.append(mido.Message("note_off", note=int(np.clip(pitch, 0, 127)), velocity=0, time=dt))
        t_ticks = t
    mid.save(path)


def synth_melody(notes, sr, duration):
    out = np.zeros(int(sr * duration) + sr, dtype=np.float64)
    for n in notes:
        freq = float(librosa.midi_to_hz(n.midi))
        t0 = max(0.0, n.q_start)
        t1 = max(t0 + 0.03, n.q_end)
        i0 = int(t0 * sr)
        i1 = min(len(out), int(t1 * sr))
        if i1 <= i0:
            continue
        t = np.arange(i1 - i0) / sr
        # piano-ish additive + light inharmonicity
        wave = (
            0.70 * np.sin(2 * np.pi * freq * t)
            + 0.22 * np.sin(2 * np.pi * freq * 2 * t)
            + 0.10 * np.sin(2 * np.pi * freq * 3 * t)
            + 0.05 * np.sin(2 * np.pi * freq * 4 * t)
        )
        att = min(0.012, (t1 - t0) * 0.15)
        rel = min(0.07, (t1 - t0) * 0.35)
        env = np.ones_like(t)
        na, nr = int(att * sr), int(rel * sr)
        if na > 0:
            env[:na] = np.linspace(0, 1, na)
        if nr > 0:
            env[-nr:] *= np.linspace(1, 0, nr)
        # mild decay
        env *= np.exp(-1.8 * t)
        vel = 0.35 + 0.35 * n.conf
        chunk = wave * env * vel
        if i1 > len(out):
            chunk = chunk[: max(0, len(out) - i0)]
            i1 = i0 + len(chunk)
        out[i0:i1] += chunk
    mx = np.max(np.abs(out)) + 1e-9
    out = out / mx * 0.89
    return out


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    print("Loading lyrics…")
    unique, order = parse_lyrics(LYRICS_PATH.read_text(encoding="utf-8"))
    print("Performance sections:", [s["tag"] for s in order])

    print("Loading audio…")
    y_mix, sr = librosa.load(str(SOURCE), sr=SR, mono=True)
    y_voc, sr2 = librosa.load(str(VOCALS), sr=SR, mono=True)
    duration = len(y_mix) / sr
    print(f"duration={duration:.3f}s sr={sr}")

    if CACHE.exists():
        print("Loading cached pyin…")
        z = np.load(CACHE, allow_pickle=True)
        f0, voiced, prob, times = z["f0"], z["voiced"], z["prob"], z["times"]
        # if length mismatch, recompute
        if len(f0) < 100:
            CACHE.unlink()
    if not CACHE.exists():
        print("Running pyin on vocals (may take a couple of minutes)…")
        f0, voiced, prob, times = extract_f0(y_voc, sr)
        np.savez(CACHE, f0=f0, voiced=voiced, prob=prob, times=times)
        print("cached", CACHE)

    print("Estimating tempo on mix…")
    tempo_info = estimate_tempo(y_mix, sr)
    bpm = tempo_info["bpm"]
    print("tempo:", {k: tempo_info[k] for k in ("tempo_raw", "tempo_beat_track", "tempo_ioi", "bpm", "confidence")})

    print("Correcting octaves / segmenting notes…")
    f0c, midi_cont = correct_octaves(f0, voiced, times)
    notes_raw = segment_notes(f0c, voiced, prob, times, midi_cont)
    print("raw notes", len(notes_raw))

    origin, phase = choose_downbeat(tempo_info["beats"], notes_raw, bpm)
    print(f"downbeat origin={origin:.3f}s phase={phase}")
    notes_q = quantize_notes(notes_raw, bpm, origin)
    print("quantized notes", len(notes_q))
    notes, n_drop, e_thr, rms_e, rms_t = filter_notes_by_energy(notes_q, y_voc, sr)
    print(f"energy filter: kept {len(notes)} dropped {n_drop} thr={e_thr:.4f}")
    if not notes:
        raise SystemExit("no notes left after energy filter")

    print("Estimating key…")
    key = estimate_key(y_mix, sr, f0=f0c, voiced=voiced)
    do_pc = key["do_pc"]
    central_oct = choose_central_octave(notes, do_pc)
    print("key", key, "central_oct", central_oct)

    # voicing coverage
    hop_t = HOP / sr
    voiced_time = float(np.sum(voiced) * hop_t)
    coverage = voiced_time / duration

    print("Section allocation…")
    sm, thr, mask = vocal_mask(y_voc, sr, times)
    regs = mask_regions(mask, times)
    # prefer the actual quiet gap in vocal energy (mid-song interlude)
    t_first, t_last = notes[0].q_start, notes[-1].q_end
    mid_gap = longest_quiet_gap(rms_e, rms_t, t_first + 20, t_last - 20, e_thr, min_len=3.0)
    print("mid quiet gap", mid_gap)
    il_span = (mid_gap[2], mid_gap[3]) if mid_gap else None
    assigned, il_gap, il_t = assign_sections(notes, order, regs, interlude_span=il_span)
    for s in assigned:
        nts = s.get("notes") or []
        print(f"  {s['label']}: notes={len(nts)} t={s.get('t0')}-{s.get('t1')} chars={len(s.get('chars') or '')}")
        if not s["instrumental"]:
            s["systems"] = align_lyrics_to_notes(s)

    meta = {
        "bpm": bpm,
        "tempo_raw": tempo_info["tempo_raw"],
        "tempo_beat_track": tempo_info["tempo_beat_track"],
        "tempo_ioi": tempo_info["tempo_ioi"],
        "tempo_confidence": tempo_info["confidence"],
        "do_pc": do_pc,
        "do_name": KEY_JIANPU[do_pc],
        "key": key,
        "central_oct": central_oct,
        "origin": origin,
        "phase": phase,
        "duration": duration,
        "voiced_time": voiced_time,
        "coverage": coverage,
        "n_notes_raw": len(notes_raw),
        "n_notes_quantized": len(notes_q),
        "n_notes_dropped_energy": n_drop,
        "energy_thr": e_thr,
        "n_notes": len(notes),
        "n_doubtful": sum(1 for n in notes if n.doubtful),
        "first_vocal": notes[0].q_start if notes else None,
        "last_vocal": notes[-1].q_end if notes else None,
        "interlude_span": il_span,
    }

    # large interval jumps
    jumps = []
    for a, b in zip(notes, notes[1:]):
        d = abs(b.midi - a.midi)
        if d >= 7:
            jumps.append((a.q_start, a.midi, b.midi, d))
    meta["large_jumps"] = len(jumps)

    # ------- markdown -------
    md_path = WORKDIR / "jianpu.md"
    lines = []
    lines.append("# 《一张车票一场团圆》 简谱（自动听写试转）")
    lines.append("")
    lines.append(f"- 来源：Suno a 版 4:06，本地 `source_a.mp3`（未上传）")
    lines.append(f"- 1={KEY_JIANPU[do_pc]}　4/4　♩={bpm:.0f}　词曲：顾志强")
    if key["mode"] == "minor":
        home = KEY_NAMES[key["home_pc"]]
        lines.append(f"- 调式估计：{home} 小调 / 羽（1 取关系大调 {KEY_JIANPU[do_pc]}，落音多为 6）")
    else:
        lines.append(f"- 调式估计：{KEY_JIANPU[do_pc]} 大调（宫）")
    lines.append(f"- 调性把握：{key['confidence']}（major {key['major_best']} {key['major_score']:.2f} / minor {key['minor_best']} {key['minor_score']:.2f}，旋律变化音比例 {key['accidental_rate']:.0%}）")
    lines.append(f"- 速度：估计 {bpm:.1f} BPM（beat_track {tempo_info['tempo_beat_track']:.1f}，IOI {tempo_info['tempo_ioi']}，把握 {tempo_info['confidence']}；作品目标约 101）")
    lines.append("")
    lines.append("## 记谱约定")
    lines.append("")
    lines.append("- 音级 `1 2 3 4 5 6 7`，`#` 为升号。")
    lines.append("- 高八度在数字后加 `'`（如 `1'`），低八度加 `,`（如 `6,`）；两八度为 `''` / `,,`。对应 PDF 里写在数字上/下方的圆点。")
    lines.append("- 时值：四分音符写作 `1`；八分加方括号 `[1]`（PDF 一条下划线）；十六分加大括号 `{1}`（PDF 两条下划线）；附点用 `·`；二分及更长用 `—` 每加一拍。")
    lines.append("- `0` 休止，`|` 小节线。拖腔（一字多音）只在首音下标字，后续用 `—`。")
    lines.append("- 这是从人声自动抽音高、量化到十六分网格的近似谱，不是人工校对定稿。可疑音在 PDF 左上角有淡红点。")
    lines.append("")
    for sec in assigned:
        if sec["instrumental"]:
            t0, t1 = sec.get("t0"), sec.get("t1")
            if t0 is None:
                continue
            lines.append(f"## 【{sec['label']}】")
            lines.append("")
            lines.append(f"器乐，约 {t0:.1f}–{t1:.1f} 秒，不记人声谱。")
            lines.append("")
            continue
        t0, t1 = sec.get("t0"), sec.get("t1")
        lines.append(f"## 【{sec['label']}】")
        lines.append("")
        if t0 is not None:
            lines.append(f"约 {t0:.1f}–{t1:.1f} 秒。")
            lines.append("")
        for attached in sec.get("systems") or []:
            nline, lline = render_system_text(attached, do_pc, central_oct, bpm, origin)
            lines.append("```")
            lines.append(nline)
            lines.append(lline)
            lines.append("```")
            lines.append("")
    # accuracy section filled later after we know more
    md_body_end = len(lines)
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", md_path)

    # ------- pages -------
    print("Rendering 简谱 pages…")
    pages = draw_pages(assigned, meta)
    print("pages", len(pages))
    png_paths = []
    for i, im in enumerate(pages, 1):
        p = WORKDIR / f"jianpu_page_{i}.png"
        im.save(p, "PNG")
        png_paths.append(p)
        print(" wrote", p)

    # PDF of 简谱 only
    jianpu_pdf = WORKDIR / "jianpu.pdf"
    rgb_pages = [im.convert("RGB") for im in pages]
    rgb_pages[0].save(jianpu_pdf, save_all=True, append_images=rgb_pages[1:], resolution=DPI)
    print("wrote", jianpu_pdf)

    # ------- merge into rights PDF, keep p1-2 exactly -------
    src_rights = RIGHTS_BACKUP if RIGHTS_BACKUP.exists() else RIGHTS_PDF
    reader_r = PdfReader(str(src_rights))
    reader_j = PdfReader(str(jianpu_pdf))
    assert len(reader_r.pages) == 2, f"expected 2-page backup, got {len(reader_r.pages)}"
    writer = PdfWriter()
    for p in reader_r.pages:
        writer.add_page(p)
    for p in reader_j.pages:
        # ensure A4 box
        p.mediabox.lower_left = (0, 0)
        p.mediabox.upper_right = (A4[0], A4[1])
        writer.add_page(p)
    tmp_out = WORKDIR / "rights_with_jianpu_tmp.pdf"
    with open(tmp_out, "wb") as f:
        writer.write(f)
    # write to destination then chmod
    os.replace(tmp_out, RIGHTS_PDF)
    os.chmod(RIGHTS_PDF, 0o600)
    chk = PdfReader(str(RIGHTS_PDF))
    print(f"merged {RIGHTS_PDF} pages={len(chk.pages)} (2 original + {len(reader_j.pages)} 简谱)")

    # preview of first 简谱 page = page 3 of merged
    # render from merged to be faithful
    import subprocess

    prev_tmp = WORKDIR / "merged_page3"
    subprocess.check_call(
        ["pdftoppm", "-f", "3", "-l", "3", "-png", "-r", "150", str(RIGHTS_PDF), str(prev_tmp)]
    )
    # pdftoppm writes merged_page3-3.png or merged_page3.png
    cands = list(WORKDIR.glob("merged_page3*.png"))
    if not cands:
        raise SystemExit("pdftoppm did not produce page 3 preview")
    # copy to official preview path
    from shutil import copyfile

    copyfile(cands[0], PREVIEW_OUT)
    os.chmod(PREVIEW_OUT, 0o600)
    print("preview", PREVIEW_OUT)

    # ------- MIDI + audio -------
    midi_path = WORKDIR / "melody.mid"
    write_midi(notes, bpm, midi_path)
    print("wrote", midi_path)

    print("Synthesizing melody preview…")
    y_mel = synth_melody(notes, SR, duration)
    preview_wav = WORKDIR / "_melody_preview.wav"
    sf.write(preview_wav, y_mel, SR)
    mix_wav = WORKDIR / "_melody_check_mix.wav"
    # mix with original (resampled)
    n = min(len(y_mix), len(y_mel))
    # original a bit lower so melody is audible
    mix = 0.28 * y_mix[:n] + 0.85 * y_mel[:n]
    mx = np.max(np.abs(mix)) + 1e-9
    mix = mix / mx * 0.89
    sf.write(mix_wav, mix, SR)
    # ffmpeg to mp3
    for wav, mp3 in (
        (preview_wav, WORKDIR / "melody_preview.mp3"),
        (mix_wav, WORKDIR / "melody_check_mix.mp3"),
    ):
        subprocess.check_call(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-codec:a", "libmp3lame", "-q:a", "2", str(mp3)]
        )
        print("wrote", mp3)
        wav.unlink(missing_ok=True)

    # ------- accuracy notes -------
    doubtful = [n for n in notes if n.doubtful]
    # per-section stats
    sec_stats = []
    for s in assigned:
        nts = s.get("notes") or []
        if s["instrumental"] or not nts:
            continue
        n_d = sum(1 for n in nts if n.doubtful)
        chars = s.get("chars") or ""
        n_lyr_notes = sum(1 for n in nts if n.lyric)
        # jump inside section
        jp = sum(1 for a, b in zip(nts, nts[1:]) if abs(b.midi - a.midi) >= 7)
        # char vs note ratio
        sec_stats.append(
            {
                "label": s["label"],
                "t0": s.get("t0"),
                "t1": s.get("t1"),
                "n_notes": len(nts),
                "n_chars": len(chars),
                "n_doubtful": n_d,
                "n_jumps": jp,
                "lyric_notes": n_lyr_notes,
            }
        )

    # humming / sparse tail
    acc_lines = [
        "",
        "## 自动听写的准确度（如实评估，不是定稿）",
        "",
        f"- 人声有音高的覆盖：约 {voiced_time:.1f}s / 全曲 {duration:.1f}s = **{coverage:.0%}**（含前奏/间奏等器乐段；只看有人声的段落会更高）。",
        f"- 量化后音符 {len(notes)} 个；其中标记为可疑的 {len(doubtful)} 个（{len(doubtful)/max(1,len(notes)):.0%}），原因包括：抽音置信偏低、音分偏离较大、时值过短、或对齐到网格时移位偏大。",
        f"- 相邻音符跳进 ≥ 五度（7 半音）的次数：{len(jumps)}。本曲风格是逐步级进、句尾下行，这类跳进里有一部分可能是八度误判或滑音被量化成跳进，需要听 melody_check_mix.mp3 核对。",
        f"- 调性：估计 1={KEY_JIANPU[do_pc]}"
        + (f"（{KEY_NAMES[key['home_pc']]} 小调/羽，用关系大调作 1）" if key["mode"] == "minor" else "（大调）")
        + f"，把握 {key['confidence']}。作品提示是小调五声、副歌升高二三度但不转调；若实际主音听起来不是这个，整页唱名要对移。",
        f"- 速度：用 {bpm:.1f} BPM 的十六分网格。目标约 101，估计把握 {tempo_info['confidence']}。若你听起来略赶或略拖，可能是网格和演唱自由速度之间的偏差（尤其句尾散一点的地方）。",
        "- 歌词对齐是按曲式段落 + 乐句空隙做的启发式对应，**没有**做强制音素对齐。主歌一、副歌一已按句铺在谱下；全曲（含反复和尾声）都写出来了，但个别字可能错位一两个音，拖腔位置也不一定准。",
        "- 前奏、间奏只标了时间，没有记器乐旋律。尾声若有气口/哼鸣，音高可能不稳。",
        "- 请用 `melody_preview.mp3`（合成旋律）和 `melody_check_mix.mp3`（旋律叠在原曲上，原曲音量较低）对照听：能跟上主旋律轮廓就算这次试转可用，细节仍需人工改。",
        "",
        "### 分段情况",
        "",
    ]
    for st in sec_stats:
        acc_lines.append(
            f"- 【{st['label']}】{st['t0']:.1f}–{st['t1']:.1f}s：音符 {st['n_notes']}，歌词 {st['n_chars']} 字（对上字的音符 {st['lyric_notes']}），可疑 {st['n_doubtful']}，大跳 {st['n_jumps']}。"
        )
    # flag sections that look off
    flags = []
    for st in sec_stats:
        if st["n_chars"] and abs(st["n_notes"] - st["n_chars"]) / max(st["n_chars"], 1) > 0.45:
            flags.append(f"【{st['label']}】音符数与字数差较多（{st['n_notes']} vs {st['n_chars']} 字），拖腔或切分可能不准，或段落边界切错。")
        if st["n_jumps"] >= 4:
            flags.append(f"【{st['label']}】大跳偏多，听写可能有八度或滑音问题。")
        if st["n_doubtful"] / max(1, st["n_notes"]) > 0.3:
            flags.append(f"【{st['label']}】可疑音比例偏高。")
    acc_lines.append("")
    if flags:
        acc_lines.append("看起来比较不稳的地方：")
        acc_lines.append("")
        for f in flags:
            acc_lines.append(f"- {f}")
    else:
        acc_lines.append("各段字数和音符数大致能对上，没有整段明显崩掉；仍建议整首对照试听，不要当作已校对的正式谱。")
    acc_lines.append("")

    with md_path.open("a", encoding="utf-8") as f:
        f.write("\n".join(acc_lines) + "\n")

    # debug json (no huge arrays)
    dbg = {
        "meta": meta,
        "sec_stats": sec_stats,
        "flags": flags,
        "jumps_head": jumps[:20],
    }
    NOTES_JSON.write_text(json.dumps(dbg, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print("wrote accuracy into jianpu.md and", NOTES_JSON)
    print("DONE")
    print(json.dumps({"bpm": bpm, "key": KEY_JIANPU[do_pc], "mode": key["mode"], "pages": len(pages), "notes": len(notes), "coverage": coverage}, ensure_ascii=False))


if __name__ == "__main__":
    main()
