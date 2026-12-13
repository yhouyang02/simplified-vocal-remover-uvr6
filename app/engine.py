import hashlib
import os
from pathlib import Path

MODELS = {
    "mdx-hq5": (
        "MDX_Net_Models/UVR-MDX-NET-Inst_HQ_5.onnx",
        "811cb24095d865763752310848b7ec86aeede0626cb05749ab35350e46897000",
    ),
    "vr-baseline": (
        "VR_Models/vr6_baseline_tsurumeso.pth",
        "b5d129068077e3a5415d3f833ecca598a383bc406201df990d3f9fd23412710b",
    ),
}


class Engine:
    def __init__(self, cfg):
        from uvr6.inference.model_cache import ModelCache
        from uvr6.models.metadata import MetadataTables
        from uvr6.models.registry import ModelRegistry
        from uvr6.paths import AppPaths
        from uvr6 import constants as c
        import torch

        path, checksum = MODELS[cfg.model]
        weights = cfg.models / path
        with weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != checksum:
                raise ValueError("Model checksum mismatch")
        torch.set_num_threads(int(os.getenv("SVR_THREADS", "2")))
        self.paths = AppPaths(models_dir=cfg.models, user_data_dir=cfg.data / "uvr")
        self.paths.ensure_dirs()
        self.registry = ModelRegistry(self.paths)
        self.metadata = MetadataTables(self.paths)
        self.cache = ModelCache()
        self.mdx = cfg.model == "mdx-hq5"
        self.method = c.MDX_ARCH_TYPE if self.mdx else c.VR_ARCH_PM
        arch = c.MDX_ARCH_TYPE if self.mdx else c.VR_ARCH_TYPE
        self.model = self.registry.find(arch, weights.stem).display_name

    def separate(self, mix, out, progress):
        from uvr6.inference.job import SeparationJob
        from uvr6.inference.pipeline import run_separation
        from uvr6.inference.progress import ProgressReporter
        from uvr6.settings import Settings

        class Reporter(ProgressReporter):
            def on_progress(self, value):
                progress(int(min(99, value)))

        s = Settings()
        s.is_gpu_conversion = False
        s.is_use_onnx_runtime = True
        s.save_format = "WAV"
        s.wav_type_set = "32-bit Float"
        s.export_path = str(out)
        if self.mdx:
            s.mdx_net_model = self.model
        else:
            s.vr_model = self.model
        out.mkdir()
        # The VR baseline's inverse STFT returns a whole number of 1024-sample hops.
        # Pad before inference so the original tail is separated, then crop the padding.
        import soundfile as sf
        import numpy as np

        frames = sf.info(mix).frames
        padding = (-frames) % 1024 if not self.mdx else 0
        if padding:
            padded = out / "padded-input.wav"
            with (
                sf.SoundFile(mix) as source,
                sf.SoundFile(
                    padded, "w", source.samplerate, source.channels, subtype="FLOAT"
                ) as dest,
            ):
                for block in source.blocks(blocksize=65536, dtype="float32"):
                    dest.write(block)
                dest.write(np.zeros((padding, source.channels), dtype="float32"))
            mix = padded
        job = SeparationJob(
            settings=s,
            input_paths=[str(mix)],
            process_method=self.method,
            keep_alternates=False,
        )
        result = run_separation(
            job,
            self.paths,
            self.registry,
            self.metadata,
            Reporter(),
            model_cache=self.cache,
        )
        if not result.ok:
            raise RuntimeError("Upstream separation failed") from result.error
        tracks = {
            x.stem.lower(): Path(x.path) for x in result.outputs.outputs if not x.group
        }
        if set(tracks) != {"vocals", "instrumental"}:
            raise ValueError("Missing or unexpected stem labels")
        if any(sf.info(path).frames != frames + padding for path in tracks.values()):
            raise ValueError("Unexpected synthesis length")
        return tracks
