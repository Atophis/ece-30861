"""FH-v1 protocol vectors, file contracts and signal-level regressions.

Set ECE30861_LONG_AUDIO_TESTS=1 to exercise the disk-backed long recordings.
"""

import hashlib
import os
from pathlib import Path
import tempfile
import tracemalloc
import unittest

import numpy as np
import soundfile as sf

from audio_fh import detect_audio_watermark, watermark_audio
from audio_fh.protocol import CORE, EXTENSION, build_cycle, extension_length


# Generated independently with .NET SHA256 and explicit big-endian counters.
SYNC = "6615157332321344"
MARKER = "433372773215656560511501465456723326722727367653"
FIRST_EXTENSION = "7025563405447562266704647217440245151417254261665406442760736757"
EXTENSION_DIGEST = "13c210e8f155dedcdc78c0ccc497bfff92bf5534bd746621a89918dafa9e3ee5"


def write_carrier(path, frames, rate, channels=1, subtype="PCM_16"):
    """Integer-period carrier well outside the watermark band, written in blocks."""
    time = np.arange(rate) / rate
    carrier = 0.20 * np.sin(2 * np.pi * 220 * time)
    if channels == 2:
        carrier = np.column_stack([carrier, -0.75 * carrier])
    with sf.SoundFile(path, "w", rate, channels, subtype=subtype) as stream:
        for _ in range(frames // rate):
            stream.write(carrier)
        stream.write(carrier[:frames % rate])


def copy_clip(source, target, start, frames):
    with sf.SoundFile(source) as stream:
        stream.seek(start)
        sf.write(target, stream.read(frames), stream.samplerate, subtype=stream.subtype)


def observed_symbol(stream, hop_index):
    """Independent FFT demodulation of one clean test hop at a known position."""
    hop_size = stream.samplerate // 10
    stream.seek(hop_index * hop_size)
    samples = stream.read(hop_size, always_2d=True).mean(axis=1)
    # Zero-pad the FFT alone for a partial final hop to keep the same bin spacing.
    power = np.abs(np.fft.rfft(samples * np.hanning(len(samples)), n=hop_size)) ** 2
    # A 100 ms transform places the eight carriers at bins 300, 360, ..., 720.
    energy = power[300:721:60]
    if np.max(energy) < 1e-5:
        raise AssertionError(f"No tone at hop {hop_index}")
    return int(np.argmax(energy))


class ProtocolTests(unittest.TestCase):
    def test_portable_vectors_and_frame_layout(self):
        core = tuple(int(symbol) for symbol in SYNC + MARKER)
        extension = tuple(EXTENSION)
        self.assertEqual(tuple(CORE), core)
        self.assertEqual(extension[:64], tuple(map(int, FIRST_EXTENSION)))
        self.assertEqual(hashlib.sha256(bytes(extension)).hexdigest(), EXTENSION_DIGEST)
        for length in (64, 128, 256, 512, 1024):
            with self.subTest(length=length):
                expected = []
                for offset in range(0, length, 64):
                    expected.extend(core)
                    expected.extend(extension[offset:offset + 64])
                self.assertEqual(list(build_cycle(length)), expected)

    def test_size_by_complete_hops(self):
        for rate in (44100, 48000):
            for seconds, length in ((30, 64), (60, 128), (120, 256), (300, 512),
                                    (600, 1024), (1200, 1024), (3600, 1024)):
                self.assertEqual(extension_length(seconds * rate, rate), length)
            for boundary in (128, 256, 512, 1024):
                frames = 4 * boundary * (rate // 10)
                self.assertEqual(extension_length(frames - 1, rate), boundary // 2)
                self.assertEqual(extension_length(frames, rate), boundary)
            for delta in (-1, 0, 1):
                self.assertEqual(extension_length(600 * rate + delta, rate), 1024)


class AudioFileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.source = self.folder / "source.wav"
        self.output = self.folder / "marked.wav"
        self.clip = self.folder / "clip.wav"

    def assert_short_query(self, path, frames, rate):
        report = detect_audio_watermark(path)
        self.assertEqual(report["status"], "INSUFFICIENT_AUDIO", report)
        self.assertEqual(report["error_code"], "SOURCE_TOO_SHORT")
        self.assertEqual(report["required_minimum_seconds"], 30)
        self.assertAlmostEqual(report["source_duration_seconds"], frames / rate)
        self.assertAlmostEqual(report["analyzed_duration_seconds"], frames / rate)
        self.assertEqual(report["candidate_offsets"], [])
        self.assertEqual(report["cores_found"], 0)
        self.assertEqual(report["extension_blocks_found"], 0)
        for field in ("sync", "marker", "extension", "repeated_core_evidence", "cleaned_sequence",
                      "marker_match_score", "observation_coverage", "inferred_length_class"):
            self.assertIsNone(report[field], field)

    def test_encoding_and_detection_duration_boundaries(self):
        for rate in (44100, 48000):
            for channels in (1, 2):
                for delta in (-1, 0, 1):
                    with self.subTest(rate=rate, channels=channels, delta=delta):
                        frames = rate * 30 + delta
                        write_carrier(self.source, frames, rate, channels)
                        source_hash = hashlib.sha256(self.source.read_bytes()).digest()
                        self.output.unlink(missing_ok=True)
                        result = watermark_audio(self.source, self.output)
                        self.assertEqual(hashlib.sha256(self.source.read_bytes()).digest(), source_hash)
                        self.assertAlmostEqual(result["source_duration_seconds"], frames / rate)
                        if delta < 0:
                            self.assertEqual(result["error_code"], "SOURCE_TOO_SHORT")
                            self.assertFalse(self.output.exists())
                            self.assert_short_query(self.source, frames, rate)
                        else:
                            self.assertEqual(result["status"], "success", result)
                            with sf.SoundFile(self.output) as stream:
                                self.assertEqual((len(stream), stream.samplerate, stream.channels),
                                                 (frames, rate, channels))
                            report = detect_audio_watermark(self.output)
                            self.assertEqual(report["status"], "MARKER_DETECTED", report)
                            self.assertAlmostEqual(report["analyzed_duration_seconds"], frames / rate)
                            if delta == 0:
                                copy_clip(self.output, self.clip, 0, frames - 1)
                                self.assert_short_query(self.clip, frames - 1, rate)

    def test_short_marked_recordings_are_ineligible_on_both_paths(self):
        rate = 48000
        write_carrier(self.source, 31 * rate, rate)
        self.assertEqual(watermark_audio(self.source, self.output)["status"], "success")
        target = self.folder / "rejected.wav"
        for frames in (rate, 64 * (rate // 10), 128 * (rate // 10), 25 * rate, 30 * rate - 48):
            with self.subTest(frames=frames):
                copy_clip(self.output, self.clip, 0, frames)
                self.assert_short_query(self.clip, frames, rate)
                result = watermark_audio(self.clip, target)
                self.assertEqual(result["error_code"], "SOURCE_TOO_SHORT", result)
                self.assertFalse(target.exists())

    def test_failed_write_preserves_existing_destination_and_source(self):
        write_carrier(self.source, 30 * 48000, 48000)
        existing = b"previous output"
        self.output.write_bytes(existing)
        result = watermark_audio(self.source, self.output)
        self.assertEqual(result["error_code"], "OUTPUT_EXISTS")
        self.assertEqual(self.output.read_bytes(), existing)
        source_hash = hashlib.sha256(self.source.read_bytes()).digest()
        result = watermark_audio(self.source, self.source)
        self.assertNotIn(result["status"], ("success", "degraded"))
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).digest(), source_hash)

    def test_malformed_and_unsupported_audio(self):
        for content in (b"not a WAV file", b"RIFF"):
            self.source.write_bytes(content)
            self.assertEqual(detect_audio_watermark(self.source)["status"], "INVALID_AUDIO")
            self.assertEqual(watermark_audio(self.source, self.output)["error_code"], "INVALID_AUDIO")
        write_carrier(self.source, 31 * 44100, 44100)
        # Header declares 31 seconds, but only 29 seconds of sample frames remain.
        with self.source.open("r+b") as stream:
            stream.truncate(self.source.stat().st_size - 2 * 44100 * 2)
        result = watermark_audio(self.source, self.output)
        self.assertNotIn(result["status"], ("success", "degraded"))
        self.assertFalse(self.output.exists())
        write_carrier(self.source, 30 * 8000, 8000)
        self.assertEqual(detect_audio_watermark(self.source)["status"], "UNSUPPORTED_AUDIO")
        self.assertEqual(watermark_audio(self.source, self.output)["error_code"], "UNSUPPORTED_AUDIO")

    def test_tone_order_cycle_wrap_and_partial_tail_without_time_shift(self):
        rate = 48000
        frames = 30 * rate + 37 * (rate // 1000) + 5
        write_carrier(self.source, frames, rate, 2)
        original, _ = sf.read(self.source, dtype="int16")
        # Unique bookends reveal inserted, removed or shifted audio at either end.
        original[:2] = [[22000, -9887], [-13517, 11284]]
        original[-2:] = [[-17003, 522], [23247, -25567]]
        sf.write(self.source, original, rate)
        result = watermark_audio(self.source, self.output)
        self.assertEqual(result["status"], "success", result)
        self.assertEqual(result["complete_cycles_embedded"], 2)
        marked, _ = sf.read(self.output, dtype="int16")
        self.assertEqual(marked.shape, original.shape)
        delta = marked.astype(np.int32) - original
        self.assertLessEqual(np.abs(delta).max(), 32768 * 10 ** (-45 / 20) + 1)
        expected = list(map(int, SYNC + MARKER + FIRST_EXTENSION))
        with sf.SoundFile(self.output) as stream:
            actual = [observed_symbol(stream, index) for index in range(301)]
        self.assertEqual(actual, [expected[index % 128] for index in range(301)])

    def test_flac_streaminfo_must_agree_with_decoded_frames(self):
        rate = 44100
        original_frames = 30 * rate + 100
        source = self.folder / "original.flac"
        write_carrier(source, original_frames, rate)
        original = bytearray(source.read_bytes())
        sample_fields = int.from_bytes(original[18:26], "big")
        count_mask = (1 << 36) - 1
        self.assertEqual(sample_fields & count_mask, original_frames)
        for declared, expected in ((30 * rate, "INVALID_AUDIO"),
                                   (30 * rate - 1, "INVALID_AUDIO"),
                                   (original_frames + 1, "INVALID_AUDIO"),
                                   (0, "UNSUPPORTED_AUDIO")):
            with self.subTest(declared=declared):
                # Rewrite only the 36-bit sample count. Every audio frame stays intact.
                original[18:26] = ((sample_fields & ~count_mask) | declared).to_bytes(8, "big")
                source.write_bytes(original)
                result = watermark_audio(source, self.output)
                self.assertEqual(result["error_code"], expected, result)
                self.assertFalse(self.output.exists())
                self.assertEqual(detect_audio_watermark(source)["status"], expected)

    def test_stored_watermark_peak_range_for_every_hop(self):
        # Subtract decoded PCM so the host audio and its own peak cannot
        # influence the measurement. Each section contains all eight tones.
        for rate in (44100, 48000):
            for bits in (16, 24):
                with self.subTest(rate=rate, bits=bits):
                    wave = np.sin(2 * np.pi * 220 * np.arange(10 * rate) / rate)
                    source = np.concatenate((np.zeros_like(wave), 0.1 * wave, 0.4 * wave))
                    sf.write(self.source, source, rate, subtype=f"PCM_{bits}")
                    self.output.unlink(missing_ok=True)
                    report = watermark_audio(self.source, self.output)
                    self.assertEqual(report["status"], "success", report)
                    original, _ = sf.read(self.source)
                    marked, _ = sf.read(self.output)
                    delta = (marked - original).reshape(300, rate // 10)
                    peaks = np.max(np.abs(delta), axis=1)
                    levels = 20 * np.log10(peaks)
                    self.assertGreaterEqual(levels.min(), -55)
                    self.assertLessEqual(levels.max(), -45)
                    self.assertAlmostEqual(report["min_hop_peak_dbfs"], levels.min())
                    self.assertAlmostEqual(report["max_hop_peak_dbfs"], levels.max())
                    scale = 2 ** (bits - 1)
                    self.assertTrue(np.all(peaks[:100] * scale == np.ceil(scale * 10 ** (-55 / 20))))
                    self.assertTrue(np.all(peaks[200:] * scale == np.floor(scale * 10 ** (-45 / 20))))
                    np.testing.assert_allclose(peaks[100:200], 0.04 * 0.1 / np.sqrt(2), atol=1 / scale)
                    self.assertEqual(report["marked_hops"], 300)
                    self.assertEqual(report["erased_hops"], 0)

    def test_blocked_hop_cannot_publish_a_gap(self):
        rate = 44100
        samples = np.zeros((30 * rate, 2), dtype=np.int16)
        # Opposite full-scale rails leave no room for a common stereo offset.
        samples[15 * rate:15 * rate + rate // 10] = (32767, -32768)
        sf.write(self.source, samples, rate)
        report = watermark_audio(self.source, self.output)
        self.assertEqual(report["status"], "degraded", report)
        self.assertEqual(report["error_code"], "INSUFFICIENT_HEADROOM")
        self.assertEqual(report["erased_hops"], 1)
        self.assertFalse(report["output_published"])
        self.assertFalse(self.output.exists())

    def test_quiet_hops_headroom_and_stereo_downmix(self):
        rate = 48000
        write_carrier(self.source, 30 * rate, rate, 2)
        samples, _ = sf.read(self.source, dtype="int16")
        samples[:rate] = 0
        samples[rate:2 * rate:2, 0] = 32767
        samples[rate + 1:2 * rate:2, 0] = -32768
        sf.write(self.source, samples, rate)
        result = watermark_audio(self.source, self.output)
        self.assertEqual(result["status"], "success", result)
        self.assertGreaterEqual(result["low_energy_hops"], 10)
        self.assertGreater(result["clipping_prevention_events"], 0)
        marked, _ = sf.read(self.output, dtype="int16")
        delta = marked.astype(np.int32) - samples
        quiet_peaks = np.abs(delta[:rate]).reshape(10, rate // 10, 2).max(axis=1)
        np.testing.assert_allclose(quiet_peaks, 32768 * 10 ** (-55 / 20), atol=1)
        # The trial peak is -45 dBFS. Allow two 16-bit quantization steps.
        bound = 32768 * 10 ** (-45 / 20) + 2
        self.assertLessEqual(np.abs(delta).max(), bound)
        work = delta[2 * rate:]
        self.assertGreater(np.abs(work).max(), 1)
        self.assertLessEqual(np.abs(work[:, 0] - work[:, 1]).max(), 1)
        # Mono downmix and a 12 dB level reduction preserve the in-phase tone.
        sf.write(self.clip, marked.astype(float).mean(axis=1) / 131072, rate)
        self.assertEqual(detect_audio_watermark(self.clip)["status"], "MARKER_DETECTED")

    def test_lossless_roundtrip_and_short_flac_rejection(self):
        rate = 44100
        source = self.folder / "original.flac"
        output = self.folder / "marked.flac"
        write_carrier(source, 30 * rate, rate, 2, subtype="PCM_24")
        result = watermark_audio(source, output, verify=True)
        self.assertEqual(result["status"], "success", result)
        info = sf.info(output)
        self.assertEqual((info.format, info.subtype, info.frames), ("FLAC", "PCM_24", 30 * rate))
        full = detect_audio_watermark(output)
        self.assertEqual(full["status"], "MARKER_DETECTED", full)
        self.assertGreaterEqual(full["cores_found"], 2)
        self.assertGreaterEqual(full["extension_blocks_found"], 2)
        self.assertEqual(full["inferred_length_class"], 64)
        crop = self.folder / "excerpt.flac"
        copy_clip(output, crop, 1, 30 * rate - 1)
        self.assert_short_query(crop, 30 * rate - 1, rate)
        rejected = watermark_audio(crop, self.output)
        self.assertEqual(rejected["error_code"], "SOURCE_TOO_SHORT")
        self.assertFalse(self.output.exists())
        marker = full["marker"]
        self.assertEqual(marker["matches"] + marker["errors"] + marker["erasures"], 48)
        self.assertEqual(marker["coverage"], (48 - marker["erasures"]) / 48)
        self.assertEqual(marker["score_all"], marker["matches"] / 48)

    def test_thirty_second_crops_at_start_middle_and_end(self):
        rate = 44100
        frames = 90 * rate + 731
        length = 30 * rate
        write_carrier(self.source, frames, rate)
        self.assertEqual(watermark_audio(self.source, self.output)["status"], "success")
        starts = {"start": 0, "middle": 30 * rate + 197, "end": frames - length}
        period = 128 * (rate // 10)
        for position, start in starts.items():
            with self.subTest(position=position):
                copy_clip(self.output, self.clip, start, length)
                result = detect_audio_watermark(self.clip)
                self.assertEqual(result["status"], "MARKER_DETECTED", result)
                self.assertEqual(result["analyzed_duration_seconds"], 30)
                self.assertAlmostEqual(result["candidate_offsets"][0], (-start % period) / rate,
                                       delta=0.04)
                if position == "middle":
                    self.assertIsNone(result["inferred_length_class"])

    def test_clean_controls_and_silence(self):
        rate = 48000
        # Unmarked audio containing a strong in-bank tone and broadband noise.
        times = np.arange(rate * 30) / rate
        noise = np.random.default_rng(30861).normal(0.0, 0.025, len(times))
        sf.write(self.source, 0.1 * np.sin(2 * np.pi * 4800 * times) + noise, rate)
        result = detect_audio_watermark(self.source)
        self.assertEqual(result["status"], "MARKER_NOT_FOUND", result)
        self.assertIsNone(result["cleaned_sequence"])
        sf.write(self.source, np.zeros(rate * 30), rate)
        self.assertEqual(detect_audio_watermark(self.source)["status"], "INCONCLUSIVE")
        result = watermark_audio(self.source, self.output, verify=True)
        self.assertEqual(result["status"], "success", result)
        self.assertTrue(result["output_published"])
        self.assertEqual(result["verification_status"], "MARKER_DETECTED")
        self.assertEqual(result["marked_hops"], 300)
        self.assertEqual(detect_audio_watermark(self.output)["status"], "MARKER_DETECTED")
        with sf.SoundFile(self.output) as stream:
            self.assertEqual(observed_symbol(stream, 0), int(SYNC[0]))
            self.assertEqual(observed_symbol(stream, 299), int((SYNC + MARKER)[299 % 128]))

    def test_partial_marker_does_not_score_as_complete(self):
        rate = 48000
        write_carrier(self.source, 30 * rate, rate)
        self.assertEqual(watermark_audio(self.source, self.output)["status"], "success")
        # Only the first sync and 16 marker symbols survive on the 30 s carrier.
        data, _ = sf.read(self.source)
        with sf.SoundFile(self.output) as stream:
            data[:32 * (rate // 10)] = stream.read(32 * (rate // 10))
        sf.write(self.clip, data, rate)
        result = detect_audio_watermark(self.clip)
        self.assertEqual(result["status"], "INCONCLUSIVE", result)
        self.assertLess(result["marker_match_score"], 0.8)
        self.assertLess(result["observation_coverage"], 0.8)

    def test_complementary_erasures_need_two_distinct_cores(self):
        rate = 44100
        hop = rate // 10
        write_carrier(self.source, 30 * rate, rate)
        self.assertEqual(watermark_audio(self.source, self.output)["status"], "success")
        clean, _ = sf.read(self.source)
        marked, _ = sf.read(self.output)
        clip = clean.copy()
        for frame, residue in enumerate((0, 2)):
            start = frame * 128 * hop
            stop = start + 64 * hop
            isolated = clean.copy()
            isolated[start:stop] = marked[start:stop]
            # Erase 4 of 16 sync symbols and 12 of 48 marker symbols; use
            # different positions in each frame. Remove the extension evidence.
            for symbol in range(residue, 64, 4):
                section = slice(start + symbol * hop, start + (symbol + 1) * hop)
                isolated[section] = clean[section]
            clip[start:stop] = isolated[start:stop]
            sf.write(self.clip, isolated, rate)
            one = detect_audio_watermark(self.clip)
            self.assertEqual(one["status"], "INCONCLUSIVE", one)
            self.assertLess(one["marker"]["matches"], 39)
        sf.write(self.clip, clip, rate)
        both = detect_audio_watermark(self.clip)
        self.assertEqual(both["status"], "MARKER_DETECTED", both)
        self.assertEqual(both["strong_cores_found"], 0)
        self.assertEqual(both["extension_blocks_found"], 0)
        evidence = both["repeated_core_evidence"]
        first, second = evidence["offsets"]
        self.assertAlmostEqual(second - first, 12.8, delta=0.1)
        self.assertGreaterEqual(evidence["sync"]["matches"], 12)
        self.assertGreaterEqual(evidence["marker"]["matches"], 39)
        recovered = both["cleaned_sequence"]
        self.assertEqual(recovered["offsets_seconds"], evidence["offsets"])
        self.assertEqual(recovered["sync"] + recovered["marker"], SYNC + MARKER)

    def test_quieter_mark_with_bursts_and_off_grid_crop(self):
        """Only the watermark is attenuated. Each hop also contains a transient."""
        for rate in (44100, 48000):
            with self.subTest(rate=rate):
                hop = rate // 10
                rng = np.random.default_rng(rate)
                source = 0.12 * np.sin(2 * np.pi * 220 * np.arange(42 * rate) / rate)
                source += rng.normal(0, 0.0006, source.size)
                # The noisy portion moves within each hop. An unweighted
                # measurement of the whole hop will often favor the noise.
                samples = source.reshape(-1, hop)
                for row in samples:
                    start = rng.integers(hop // 5, 3 * hop // 5)
                    row[start:start + hop // 5] += rng.normal(0, 0.1, hop // 5)
                sf.write(self.source, source, rate, subtype="PCM_24")
                self.output.unlink(missing_ok=True)
                self.assertEqual(watermark_audio(self.source, self.output)["status"], "success")
                clean, _ = sf.read(self.source)
                marked, _ = sf.read(self.output)
                quiet = clean + (marked - clean) * 10 ** (-15 / 20)
                start = 11 * rate + 137
                stop = start + 30 * rate
                sf.write(self.clip, clean[start:stop], rate, subtype="PCM_24")
                self.assertNotEqual(detect_audio_watermark(self.clip)["status"], "MARKER_DETECTED")
                sf.write(self.clip, quiet[start:stop], rate, subtype="PCM_24")
                report = detect_audio_watermark(self.clip)
                self.assertEqual(report["status"], "MARKER_DETECTED", report)
                self.assertEqual(report["detection_threshold_profile"], "fh-v1-trial-2")
                self.assertGreaterEqual(report["marker"]["matches"], 39)
                self.assertAlmostEqual(report["candidate_offsets"][0], 12.8 - start / rate, delta=0.04)

    def test_sync_phase_separates_competing_tones_after_a_crop(self):
        rate = 48000
        hop = rate // 10
        write_carrier(self.source, 42 * rate, rate)
        self.assertEqual(watermark_audio(self.source, self.output)["status"], "success")
        marked, _ = sf.read(self.output)
        # Half the marker hops contain a second carrier of the same amplitude,
        # shifted 90 degrees out of phase. Only sync reveals the crop phase.
        times = np.arange(hop) / rate
        for core in (128, 256):
            for index in range(0, 48, 2):
                rival = (int(MARKER[index]) + 3) % 8
                start = (core + 16 + index) * hop
                marked[start:start + hop] += 10 ** (-45 / 20) * np.cos(
                    2 * np.pi * (3000 + 600 * rival) * times
                )
        start = 11 * rate + 137
        sf.write(self.clip, marked[start:start + 30 * rate], rate)
        result = detect_audio_watermark(self.clip)
        self.assertEqual(result["status"], "MARKER_DETECTED", result)
        self.assertEqual(result["cleaned_sequence"]["marker"], MARKER)

    def test_cleaned_sequence_preserves_conflicts_and_missing_symbols(self):
        rate = 48000
        hop = rate // 10
        write_carrier(self.source, 30 * rate, rate)
        self.assertEqual(watermark_audio(self.source, self.output)["status"], "success")
        marked, _ = sf.read(self.output)
        # Both cores miss one symbol and carry the same incorrect symbol.
        # Another symbol disagrees between otherwise valid cores.
        for offset in (0, 128):
            marked[(offset + 20) * hop:(offset + 21) * hop] = 0
            marked[(offset + 30) * hop:(offset + 31) * hop] = marked[3 * hop:4 * hop]
        marked[32 * hop:33 * hop] = marked[2 * hop:3 * hop]
        sf.write(self.clip, marked, rate)
        report = detect_audio_watermark(self.clip)
        self.assertEqual(report["status"], "MARKER_DETECTED", report)
        recovered = report["cleaned_sequence"]
        self.assertEqual(len(recovered["offsets_seconds"]), 2)
        expected = list(SYNC + MARKER)
        expected[20], expected[30], expected[32] = "?", SYNC[3], "?"
        self.assertEqual(recovered["sync"] + recovered["marker"], "".join(expected))
        self.assertEqual(report["extension"]["symbols"], FIRST_EXTENSION)

    def test_sync_alone_cannot_reconstruct_a_marker(self):
        rate = 44100
        hop = rate // 10
        write_carrier(self.source, 30 * rate, rate)
        self.assertEqual(watermark_audio(self.source, self.output)["status"], "success")
        data, _ = sf.read(self.output)
        # Retain genuine sync tones and permute the marker order. This also
        # preserves its spectrum and the phase of each transferred hop.
        for start in (0, 128):
            marker = data[(start + 16) * hop:(start + 64) * hop].reshape(48, hop)
            marker[:] = marker[::-1].copy()
        sf.write(self.clip, data, rate)
        result = detect_audio_watermark(self.clip)
        self.assertEqual(result["status"], "INCONCLUSIVE", result)
        self.assertIsNone(result["cleaned_sequence"])

    def test_conflicting_extension_order_is_inconclusive(self):
        rate = 44100
        frame = 128 * (rate // 10)
        write_carrier(self.source, 103 * rate, rate)
        result = watermark_audio(self.source, self.output)
        self.assertEqual(result["extension_symbol_count"], 256)
        # Adjacent extension blocks E3 and E1 violate every supported cycle.
        with sf.SoundFile(self.output) as stream:
            stream.seek(3 * frame)
            block3 = stream.read(frame)
            stream.seek(frame)
            rest = stream.read(30 * rate - frame)
        sf.write(self.clip, np.concatenate((block3, rest)), rate)
        result = detect_audio_watermark(self.clip)
        self.assertEqual(result["status"], "INCONCLUSIVE", result)
        self.assertEqual(result["extension_blocks_found"], 2)
        self.assertIsNone(result["inferred_length_class"])

    @unittest.skipUnless(os.getenv("ECE30861_LONG_AUDIO_TESTS") == "1",
                         "set ECE30861_LONG_AUDIO_TESTS=1 to exercise full-length files")
    def test_long_encodes_and_post_cap_signal(self):
        rate = 44100
        for seconds, extra in ((600, -1), (600, 0), (600, 1), (1200, 0), (3600, 0)):
            with self.subTest(seconds=seconds, extra=extra):
                frames = seconds * rate + extra
                write_carrier(self.source, frames, rate)
                self.output.unlink(missing_ok=True)
                tracemalloc.start()
                try:
                    result = watermark_audio(self.source, self.output)
                    _, peak = tracemalloc.get_traced_memory()
                finally:
                    tracemalloc.stop()
                self.assertEqual(result["status"], "success", result)
                self.assertLess(peak, 160 * 1024 * 1024)
                self.assertEqual(sf.info(self.output).frames, frames)
                self.assertAlmostEqual(result["design_duration_seconds"], min(600, frames / rate))
                self.assertEqual(result["extension_symbol_count"], 1024)
                self.assertEqual(result["cycle_symbol_count"], 2048)
                self.assertEqual(result["complete_cycles_embedded"], (frames // (rate // 10)) // 2048)
                if seconds > 600:
                    start = (seconds - 31) * rate + rate // 7
                    copy_clip(self.output, self.clip, start, 30 * rate)
                    late = detect_audio_watermark(self.clip)
                    self.assertEqual(late["status"], "MARKER_DETECTED", late)
                    self.assertEqual(late["analyzed_duration_seconds"], 30)
                    cycle = build_cycle(1024)
                    with sf.SoundFile(self.output) as stream:
                        for hop in (6000, 6144, seconds * 10 - 1):
                            self.assertEqual(observed_symbol(stream, hop), cycle[hop % 2048])
                if seconds == 1200:
                    tracemalloc.start()
                    try:
                        full = detect_audio_watermark(self.output)
                        _, peak = tracemalloc.get_traced_memory()
                    finally:
                        tracemalloc.stop()
                    self.assertEqual(full["status"], "MARKER_DETECTED", full)
                    self.assertEqual(full["inferred_length_class"], 1024)
                    self.assertLess(peak, 160 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
