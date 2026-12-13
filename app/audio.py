import json
import subprocess

import numpy as np
import soundfile as sf

from .config import JobError, MAX_SECONDS, SAMPLE_RATE, STEMS

INPUT_OPTIONS = [
    "-protocol_whitelist",
    "file,pipe",
    "-format_whitelist",
    "mp3,wav,flac,mov",
]


def media(args, timeout=90):
    return subprocess.run(args, capture_output=True, check=True, timeout=timeout).stdout


def decode(source, target):
    try:
        meta = json.loads(
            media(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    *INPUT_OPTIONS,
                    "-select_streams",
                    "a:0",
                    "-show_entries",
                    "stream=codec_type,channels:format=duration",
                    "-of",
                    "json",
                    str(source),
                ],
                15,
            )
        )
        streams = meta.get("streams", [])
        if not streams or not 1 <= streams[0].get("channels", 0) <= 8:
            raise JobError("FORMAT")
        duration = meta.get("format", {}).get("duration")
        if duration and float(duration) > MAX_SECONDS + 0.1:
            raise JobError("TOO_LONG")
        media(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                *INPUT_OPTIONS,
                "-i",
                str(source),
                "-map",
                "0:a:0",
                "-t",
                str(MAX_SECONDS + 0.1),
                "-ac",
                "2",
                "-ar",
                str(SAMPLE_RATE),
                "-c:a",
                "pcm_f32le",
                str(target),
            ]
        )
        info = sf.info(target)
        if info.frames < 1:
            raise JobError("FORMAT")
        if info.frames > SAMPLE_RATE * MAX_SECONDS:
            raise JobError("TOO_LONG")
        return info.frames
    except (subprocess.SubprocessError, ValueError, RuntimeError) as exc:
        raise JobError("FORMAT") from exc


def export(tracks, frames, target):
    peak = 1.0
    for name in STEMS:
        with sf.SoundFile(tracks[name]) as sound:
            if not (
                frames <= sound.frames <= frames + (-frames) % 1024
                and sound.channels == 2
                and sound.samplerate == SAMPLE_RATE
            ):
                raise ValueError("Stem dimensions do not match the decoded input")
            for block in sound.blocks(blocksize=65536, dtype="float32"):
                amplitude = float(np.max(np.abs(block)))
                if not np.isfinite(amplitude):
                    raise ValueError("Non-finite stem")
                peak = max(peak, amplitude)
    for name in STEMS:
        wav = target / (name + ".wav")
        with (
            sf.SoundFile(tracks[name]) as source,
            sf.SoundFile(wav, "w", SAMPLE_RATE, 2, subtype="PCM_16") as dest,
        ):
            remaining = frames
            while remaining:
                block = source.read(min(65536, remaining), dtype="float32")
                dest.write(block / peak)
                remaining -= len(block)
        media(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(wav),
                "-c:a",
                "libmp3lame",
                "-b:a",
                "128k",
                str(target / (name + ".mp3")),
            ]
        )
