"""Conservative ASR-only validation on the unchanged prepared PCM timeline.

A text pattern is never evidence of hallucination. Require independent absence
of speech plus very quiet PCM, or quiet background AND low decoder confidence.
Abstain near detected speech and on invalid/missing acoustic evidence.
"""
from __future__ import annotations
from bisect import bisect_right
import math


SAMPLE_RATE = 16000
SPEECH_MARGIN = .25
AUDIO_MARGIN = .15
ASR_VALIDATION_REVISION = 1


def _finite(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (ValueError, TypeError, OverflowError):
        return None


def decoder_evidence(segment):
    # Private to the worker; never saved in user cues or used for manual SRT.
    return (_finite(getattr(segment, "no_speech_prob", None)),
            _finite(getattr(segment, "avg_logprob", None)))


class SpeechEvidence:
    def __init__(self, samples, speech, start, end):
        self.samples = samples
        self.start, self.end = start, end
        duration = len(samples) / SAMPLE_RATE
        if not (0 <= start < end <= duration + .00001):
            raise ValueError("Invalid acoustic validation bounds")
        intervals = []
        for a, b in speech:
            if not (math.isfinite(a) and math.isfinite(b) and start-.001 <= a < b <= end+.001):
                raise ValueError("Invalid VAD interval")
            intervals.append((max(start, a-SPEECH_MARGIN), min(end, b+SPEECH_MARGIN)))
        self.starts, self.ends = [], []
        for a, b in sorted(intervals):
            if self.ends and a <= self.ends[-1]:
                self.ends[-1] = max(self.ends[-1], b)
            else:
                self.starts.append(a)
                self.ends.append(b)

    def unsupported(self, a, b, evidence, words):
        # If a word is close to any detected speech, preserve it, even at
        # low confidence. Short/quiet speech and timestamp errors are possible.
        if not (math.isfinite(a) and math.isfinite(b) and self.start-.001 <= a < b <= self.end+.001):
            return False
        i = bisect_right(self.ends, a)
        if i < len(self.starts) and self.starts[i] < b:
            return False

        # Also inspect neighboring samples. Never use audio level alone on
        # a compressed or synthesized timeline, or infer silence from empty PCM.
        left = max(round(self.start*SAMPLE_RATE), round((a-AUDIO_MARGIN)*SAMPLE_RATE))
        right = min(round(self.end*SAMPLE_RATE), round((b+AUDIO_MARGIN)*SAMPLE_RATE))
        region = self.samples[left:right]
        if not region.size:
            return False
        import numpy as np  # worker only; do not preload NumPy for the web server
        peak = max(abs(float(region.min())), abs(float(region.max())))
        rms = float(np.sqrt(np.mean(region*region)))
        if not (math.isfinite(peak) and math.isfinite(rms)):
            return False
        # A silent interval may have arbitrarily confident hallucinations.
        # Absolute limits are deliberately small and measured after ASR gain.
        if peak <= .0015 and rms <= .0006:
            return True

        # Noisy pauses: only remove when independent VAD, level, and the
        # recognizer all agree. Missing confidence is not low confidence.
        no_speech, logprob = evidence
        # Whisper can be confident in invented text even while its independent
        # no-speech score is high. Require a sustained near-silent span in
        # that case; a louder or short, quiet utterance is not enough.
        if (no_speech is not None and .85 <= no_speech <= 1 and b-a >= .4 and
                peak <= .018 and rms <= .003):
            return True
        if not (no_speech is not None and .65 <= no_speech <= 1 and
                logprob is not None and logprob <= -.85 and
                peak <= .085 and rms <= .015):
            return False
        if not words:
            return True  # segment-level confidence is available
        probs = [_finite(w.get("probability")) for w in words]
        return all(p is not None and 0 <= p <= 1 for p in probs) and sum(probs)/len(probs) < .55


def validate_speech(cues, acoustic):
    """Return original cues or a precise edge trim, dropping only strong cases.

    Never retime supported words or rewrite their text. A mixed cue can lose
    a contiguous, independently unsupported prefix/suffix of >=2 aligned
    words, but uncertain internal/unaligned text remains for Review.
    """
    cleaned = []
    removed = trimmed = 0
    for c in cues:
        evidence = c.get("_decoder_evidence", (None, None))
        words = c.get("words", [])
        if acoustic.unsupported(c["start"], c["end"], evidence, words):
            removed += 1
            continue
        if (len(words) >= 3 and not any(w.get("estimated") for w in words) and c["text"].split() == [w["text"] for w in words] and
                c["start"] <= words[0]["start"] < words[-1]["end"] <= c["end"] and
                all(w["start"] < w["end"] and (i == 0 or words[i-1]["end"] <= w["start"])
                    for i, w in enumerate(words))):
            def rejected(w):
                return acoustic.unsupported(w["start"], w["end"], evidence, [w])

            first, last = 0, len(words)
            while first < last and rejected(words[first]):
                first += 1
            while last > first and rejected(words[last-1]):
                last -= 1

            def safe_edge(lo, hi):
                edge = words[lo:hi]
                return (len(edge) >= 2 and edge[-1]["end"]-edge[0]["start"] >= .35 and
                        acoustic.unsupported(edge[0]["start"], edge[-1]["end"], evidence, edge))
            # Never empty a cue by independently trimming noisy word edges.
            if first < last:
                first = first if safe_edge(0, first) else 0
                last = last if safe_edge(last, len(words)) else len(words)
                if first or last != len(words):
                    kept = words[first:last]
                    trimmed += len(words)-len(kept)
                    c = {**c, "words": kept, "text": " ".join(w["text"] for w in kept),
                         "start": kept[0]["start"] if first else c["start"],
                         "end": kept[-1]["end"] if last != len(words) else c["end"]}
        cleaned.append(c)
    return cleaned, removed, trimmed
