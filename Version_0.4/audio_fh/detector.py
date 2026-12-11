"""Blind FH-v1 recognition using noise-weighted tone measurements and ordered symbols."""

from dataclasses import dataclass

import numpy as np
import soundfile as sf

from .protocol import (
    CORE, EXTENSION, FREQUENCIES, MIN_SECONDS, PROFILE, AudioError,
    open_audio, require_profile, validate_duration,
)


# One analysis step is 20 ms, one symbol is five steps, one frame is 128 symbols.
STEPS_PER_HOP = 5
FRAME_STEPS = 128 * STEPS_PER_HOP
CORE_STEPS = 64 * STEPS_PER_HOP
OFFSET_LIMIT = 64
THRESHOLD_PROFILE = "fh-v1-trial-2"
SYNC_MIN = 12
MARKER_MIN = 39
EXTENSION_MIN = 48
PAIR_SYNC_MIN = 10
PAIR_MARKER_MIN = 32
PAIR_MAX_ERRORS = 4


def _tone_evidence(samples, taper, bins, noise_floor):
    """Measure complex sine coefficients and local interference every 20 ms."""
    windows = samples.reshape(-1, len(taper))
    spectrum = np.fft.rfft(windows * taper, axis=1) * (2j / taper.sum())
    tones = spectrum[:, bins]
    # Skip the immediately adjacent bins, which receive energy from the taper.
    neighbors = bins[:, None] + np.array([-5, -4, -3, -2, 2, 3, 4, 5])
    noise = np.median(np.abs(spectrum[:, neighbors]), axis=2)
    if len(windows) >= 100:
        # A stationary whistle has nearly constant phase and amplitude.
        # Subtract it only where present, so a dropout stays silent.
        center = np.median(tones.real, axis=0) + 1j * np.median(tones.imag, axis=0)
        distance = np.abs(tones - center)
        spread = np.quantile(distance, 0.8, axis=0)
        stable = np.abs(center) > 4 * spread
        present = distance < np.abs(tones)
        tones -= np.where(stable & present, center, 0)
    return tones, np.maximum(noise, noise_floor)


def _combine_steps(tones, noise):
    """Integrate five adjacent measurements, reducing the weight of noisy intervals."""
    windows = np.lib.stride_tricks.sliding_window_view(tones, STEPS_PER_HOP, axis=0)
    noise = np.lib.stride_tricks.sliding_window_view(noise, STEPS_PER_HOP, axis=0)
    # Every carrier completes an integer number of cycles per step. The signal
    # adds in phase across a hop, even when a crop shifts its starting phase.
    floor = 0.04 * np.median(noise, axis=2, keepdims=True)
    weights = 1 / np.maximum(noise, floor) ** 2
    uncertainty = np.sqrt(np.sum((noise * weights) ** 2, axis=2))
    return np.sum(windows * weights, axis=2) / uncertainty


def _decisions(prominence, minimum):
    """Keep only a distinct winner. An unresolved hop is an erasure (-1)."""
    ranking = np.argsort(prominence, axis=1)
    rows = np.arange(len(prominence))
    winner = ranking[:, -1]
    first = prominence[rows, winner]
    second = prominence[rows, ranking[:, -2]]
    decisive = (first >= minimum) & (first >= 1.30 * second)
    return np.where(decisive, winner, -1).astype(np.int8)


def _recover_symbols(evidence, symbols, core, phases):
    """Use the sync tones to estimate a crop's phase, independently of the marker."""
    sync = core[:16]
    matched = np.flatnonzero(symbols[:16] == sync)
    if len(matched) < 5 or len(np.unique(sync[matched])) < 3:
        return symbols
    tones = evidence[matched, sync[matched]]
    # Equal votes keep a loud interfering frequency from dominating the fit.
    alignment = (phases[:, sync[matched]] * (tones / np.abs(tones))).real.mean(axis=1)
    best = int(alignment.argmax())
    if alignment[best] < 0.85:
        return symbols
    # Score all eight carriers, including those that contradict the protocol.
    # Only resolve previously ambiguous observations, never overwrite a decision.
    projected = (evidence * phases[best]).real
    recovered = _decisions(projected, minimum=2.25)
    return np.where(symbols < 0, recovered, symbols)


def _counts(observed, expected):
    matches = int(np.count_nonzero(observed == expected))
    decided = int(np.count_nonzero(observed >= 0))
    total = len(expected)
    return {
        "matches": matches, "errors": decided - matches, "erasures": total - decided,
        "coverage": decided / total, "score_all": matches / total,
        "score_observed": matches / decided if decided else None,
    }


def _symbol_text(symbols):
    """Preserve unknowns and observed errors, even when the template is known."""
    return "".join("?" if symbol < 0 else str(symbol) for symbol in symbols)


@dataclass
class _Candidate:
    offset: int  # steps from the beginning of this recording
    sync: dict
    marker: dict
    strength: float
    symbols: np.ndarray
    extension: dict | None = None
    block: int | None = None

    def rank(self):
        return (self.has_core(), self.can_combine(), self.sync["matches"] + self.marker["matches"],
                self.marker["matches"], self.strength)

    def has_core(self):
        return self.sync["matches"] >= SYNC_MIN and self.marker["matches"] >= MARKER_MIN

    def can_combine(self):
        return (self.sync["matches"] >= PAIR_SYNC_MIN and self.marker["matches"] >= PAIR_MARKER_MIN
                and self.sync["errors"] + self.marker["errors"] <= PAIR_MAX_ERRORS)


def _frame_gap(previous, current):
    """Recover elapsed whole frames, allowing missing frames and small timing errors."""
    distance = current - previous
    periods = round(distance / FRAME_STEPS)
    if periods > 0 and abs(distance - periods * FRAME_STEPS) <= 3 + periods:
        return periods
    return None


class _CoreSearch:
    def __init__(self, rate):
        self.core = np.asarray(CORE, dtype=np.int8)
        self.blocks = np.asarray(EXTENSION, dtype=np.int8).reshape(16, 64)
        # A crop shifts all carriers by multiples of one 600 Hz phase.
        period = rate // np.gcd(rate, 600)
        offsets = np.arange(period)[:, None] / rate
        self.phases = np.exp(-2j * np.pi * offsets * FREQUENCIES)
        self.symbols = np.empty(0, dtype=np.int8)
        self.evidence = np.empty((0, len(FREQUENCIES)), dtype=np.complex64)
        self.base = 0
        self.best = None
        self.confirmed = None
        self.pending = None
        self.offsets = []
        self.core_count = 0
        self.strong_count = 0
        self.extension_count = 0
        self.best_extension = None
        self.last_core = None
        self.last_block = None
        self.length_classes = {1, 2, 4, 8, 16}
        self.pair_evidence = None
        self.pair_symbols = None
        self.partial = False

    def _confirm(self, candidate):
        if self.confirmed is None or candidate.rank() > self.confirmed.rank():
            self.confirmed = candidate

    def _compare_pair(self, previous, current):
        if _frame_gap(previous.offset, current.offset) is None:
            return
        # A second frame can fill pauses at different symbol positions. A
        # disagreement between two decided symbols counts as an erasure.
        a, b = previous.symbols, current.symbols
        merged = np.where(a < 0, b, np.where((b < 0) | (a == b), a, -1))
        sync = _counts(merged[:16], self.core[:16])
        marker = _counts(merged[16:], self.core[16:])
        if sync["matches"] < SYNC_MIN or marker["matches"] < MARKER_MIN:
            return
        self._confirm(previous)
        self._confirm(current)
        if self.pair_evidence is None or marker["matches"] > self.pair_evidence["marker"]["matches"]:
            self.pair_evidence = {"offsets": [previous.offset / 50, current.offset / 50],
                                  "sync": sync, "marker": marker}
            self.pair_symbols = merged

    def _cleaned_sequence(self):
        if self.pair_evidence:
            symbols = self.pair_symbols
            offsets = self.pair_evidence["offsets"]
        else:
            symbols = self.confirmed.symbols
            offsets = [self.confirmed.offset / 50]
        return {"offsets_seconds": offsets, "sync": _symbol_text(symbols[:16]),
                "marker": _symbol_text(symbols[16:])}

    def _record(self, candidate):
        if self.last_core is not None:
            self._compare_pair(self.last_core, candidate)
        self.last_core = candidate
        self.core_count += 1
        self.strong_count += int(candidate.has_core())
        if len(self.offsets) < OFFSET_LIMIT:
            self.offsets.append(candidate.offset / 50)
        if candidate.block is None:
            return
        if candidate.has_core():
            self._confirm(candidate)
        self.extension_count += 1
        if self.best_extension is None or candidate.extension["matches"] > self.best_extension["matches"]:
            self.best_extension = candidate.extension
        self.length_classes = {b for b in self.length_classes if candidate.block < b}
        if self.last_block is not None:
            old_offset, old_block = self.last_block
            gap = _frame_gap(old_offset, candidate.offset)
            self.length_classes = {b for b in self.length_classes
                                   if gap is not None and (old_block + gap) % b == candidate.block}
        self.last_block = candidate.offset, candidate.block

    def _consider(self, start):
        selected = slice(start, start + FRAME_STEPS, STEPS_PER_HOP)
        evidence = self.evidence[selected]
        frame = _recover_symbols(evidence, self.symbols[selected], self.core, self.phases)
        received = frame[:64]
        correct = received == self.core
        strengths = np.log1p(np.abs(evidence[:64]).max(axis=1))
        candidate = _Candidate(self.base + start, _counts(received[:16], self.core[:16]),
                               _counts(received[16:], self.core[16:]),
                               float(strengths[correct].sum()), received.copy())
        if self.best is None or candidate.rank() > self.best.rank():
            self.best = candidate
        if not (candidate.has_core() or candidate.can_combine()):
            return
        extension = frame[64:]
        if len(extension):
            votes = (extension == self.blocks[:, :len(extension)]).sum(axis=1)
            block = int(votes.argmax())
            # Keep a 64-symbol denominator on excerpts; missing tail symbols are erasures.
            observed = np.full(64, -1, dtype=np.int8)
            observed[:len(extension)] = extension
            unique = np.count_nonzero(votes == votes[block]) == 1
            if len(extension) == 64 and votes[block] >= EXTENSION_MIN:
                candidate.block = block
            candidate.extension = dict(_counts(observed, self.blocks[block]),
                                       block_index=block if unique else None, analyzed_hops=len(extension),
                                       core_offset_seconds=candidate.offset / 50,
                                       symbols=_symbol_text(observed),
                                       recognized=candidate.block is not None)
        # Several window phases can describe one core; keep only its best alignment.
        if self.pending and candidate.offset - self.pending.offset > STEPS_PER_HOP:
            self._record(self.pending)
            self.pending = None
        if self.pending is None or candidate.rank() > self.pending.rank():
            self.pending = candidate

    def _scan(self, starts):
        if starts <= 0:
            return
        view = np.lib.stride_tricks.sliding_window_view(self.symbols, CORE_STEPS - 4)
        observed = view[:starts, ::STEPS_PER_HOP]
        sync = (observed[:, :16] == self.core[:16]).sum(axis=1)
        marker = (observed[:, 16:] == self.core[16:]).sum(axis=1)
        # This shortlist controls phase refinement only. The final sync,
        # marker and corroboration requirements still apply.
        qualified = np.flatnonzero((sync >= 5) & (marker >= 12))
        self.partial |= bool(np.any((sync >= 8) & (marker >= 24)))
        self._check_fragments(observed[:, :16])
        # Keep the strongest rejected alignment for diagnostics, too.
        best = int(np.argmax((sync + marker) * 64 + marker))
        for start in np.union1d(qualified, [best]):
            self._consider(int(start))
        self.base += starts
        self.symbols = self.symbols[starts:]
        self.evidence = self.evidence[starts:]

    def _check_fragments(self, observed):
        # A cropped boundary may contain only part of the marker or its sync.
        if not self.partial:
            self.partial = any(np.any((observed == part).sum(axis=1) >= 13)
                               for part in self.core.reshape(4, 16))

    def add(self, evidence):
        symbols = _decisions(np.abs(evidence), minimum=2.75)
        self.symbols = np.concatenate((self.symbols, symbols))
        self.evidence = np.concatenate((self.evidence, evidence))
        self._scan(len(self.symbols) - FRAME_STEPS + 1)

    def finish(self, total_steps):
        # The end of a clip can contain a complete core with a partial extension.
        self._scan(total_steps - CORE_STEPS + 1 - self.base)
        if len(self.symbols) >= 76:
            tail = np.lib.stride_tricks.sliding_window_view(self.symbols, 76)
            self._check_fragments(tail[:, ::STEPS_PER_HOP])
        if self.pending:
            self._record(self.pending)

    def report(self, frames, rate, active_samples):
        self.finish(frames // (rate // 50))
        # Every eligible recording has room for corroboration from a complete
        # extension or a second aligned core, even after an arbitrary crop.
        if self.confirmed is not None and self.length_classes:
            status = "MARKER_DETECTED"
            explanation = "The ordered FH-v1 tones met the experimental recognition thresholds."
            self.best = self.confirmed
        elif self.core_count:
            status = "INCONCLUSIVE"
            explanation = "The core and extension evidence did not establish a consistent FH-v1 sequence."
        elif active_samples < frames * 0.05:
            status = "INCONCLUSIVE"
            explanation = "Too little signal was present for a reliable negative result."
        elif self.partial:
            status = "INCONCLUSIVE"
            explanation = "The recording yielded only part of the expected FH-v1 sequence."
        else:
            status = "MARKER_NOT_FOUND"
            explanation = "The search did not find the supported FH-v1 sequence."
        return _report(status, frames / rate, explanation, self)


def _report(status, duration, explanation, search=None):
    """Keep the same evidence fields when the duration gate precludes a search."""
    best = search.best if search else None
    marker = best.marker if best else None
    offsets = search.offsets if search else []
    core_count = search.core_count if search else 0
    extension = search.best_extension if search else None
    inferred = None
    if search and search.extension_count >= 2 and len(search.length_classes) == 1:
        inferred = 64 * next(iter(search.length_classes))
    return {
        "status": status, "profile_version": PROFILE, "detection_threshold_profile": THRESHOLD_PROFILE,
        "source_duration_seconds": duration, "required_minimum_seconds": MIN_SECONDS,
        "analyzed_duration_seconds": duration, "cores_found": core_count,
        "strong_cores_found": search.strong_count if search else 0,
        "extension_blocks_found": search.extension_count if search else 0,
        "candidate_offsets": offsets, "repeated_core_evidence": search.pair_evidence if search else None,
        "cleaned_sequence": search._cleaned_sequence() if status == "MARKER_DETECTED" else None,
        "candidate_offsets_truncated": len(offsets) < core_count,
        "best_candidate_offset_seconds": best.offset / 50 if best else None,
        "sync": best.sync if best else None, "marker": marker,
        "extension": extension or (best.extension if best else None),
        "marker_match_score": marker["score_all"] if marker else None,
        "observation_coverage": marker["coverage"] if marker else None,
        "erasure_count": marker["erasures"] if marker else None,
        "inferred_length_class": inferred, "explanation": explanation,
    }


def _analyze(audio):
    rate = audio.samplerate
    step = rate // 50
    taper = np.ones(step, dtype=np.float32)
    ramp = round(0.002 * rate)
    taper[:ramp] = np.hanning(2 * ramp)[:ramp]
    taper[-ramp:] = taper[:ramp][::-1]
    bins = np.array(FREQUENCIES) // 50
    # A quarter of one PCM step guards against numerical peaks in quiet bins.
    # Using the source precision keeps low-level 24-bit evidence usable.
    noise_floor = 0.25 / (2 ** (15 if audio.subtype == "PCM_16" else 23))
    search = _CoreSearch(rate)
    tail_tones = np.empty((0, len(bins)), dtype=np.complex64)
    tail_noise = np.empty((0, len(bins)), dtype=np.float32)
    frames = active = 0
    for samples in audio.blocks(blocksize=256 * step, dtype="float32", always_2d=True):
        # The common in-phase marker survives an ordinary stereo downmix.
        mono = samples.mean(axis=1) if samples.shape[1] == 2 else samples[:, 0]
        active += int(np.count_nonzero(np.abs(mono) >= 0.0001))
        frames += len(samples)
        complete = len(mono) // step * step
        if not complete:
            continue
        tones, noise = _tone_evidence(mono[:complete], taper, bins, noise_floor)
        tones = np.concatenate((tail_tones, tones))
        noise = np.concatenate((tail_noise, noise))
        if len(tones) >= STEPS_PER_HOP:
            search.add(_combine_steps(tones, noise))
        # Carry the last four subwindows into the next batch exactly once.
        tail_tones = tones[1 - STEPS_PER_HOP:]
        tail_noise = noise[1 - STEPS_PER_HOP:]
    if frames != audio.frames:
        raise AudioError("INVALID_AUDIO", "The decoded sample count disagrees with the audio stream.")
    return search.report(frames, rate, active)


def detect_audio_watermark(input_path, profile=PROFILE):
    """Search recordings of at least 30 seconds and return JSON-serializable evidence."""
    try:
        require_profile(profile)
        with open_audio(input_path) as audio:
            # open_audio verifies the complete WAV/FLAC timeline before yielding.
            frames, rate = audio.frames, audio.samplerate
            validate_duration(frames, rate)
            return _analyze(audio)
    except AudioError as exc:
        if exc.code == "SOURCE_TOO_SHORT":
            report = _report("INSUFFICIENT_AUDIO", frames / rate, str(exc))
            report["error_code"] = exc.code
            return report
        return {"status": exc.code, "profile_version": profile, "explanation": str(exc)}
    except (OSError, sf.SoundFileError) as exc:
        return {"status": "INVALID_AUDIO", "profile_version": profile, "explanation": str(exc)}
