import subprocess
import base64
import concurrent.futures
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from app.api import create_app
from app.audio import decode
from app.config import Config, JobError, SAMPLE_RATE
from app.jobs import Jobs
from app.storage import signed_post
from app.worker import Worker


class TestEngine:
    def separate(self, source, out, progress):
        samples, sr = sf.read(source)
        out.mkdir()
        tracks = {}
        for name, portion in (("vocals", 0.4), ("instrumental", 0.6)):
            path = out / (name + ".wav")
            sf.write(path, samples * portion, sr, subtype="FLOAT")
            tracks[name] = path
        progress(73)
        return tracks


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cfg = Config(self.root, self.root, "mdx-hq5", "local", False)
        self.app = create_app(self.cfg)
        self.client = TestClient(self.app)
        self.jobs = Jobs(self.root)
        self.input = self.root / "tone.wav"
        wave = np.sin(np.arange(4410) * 0.063) * 0.2
        sf.write(self.input, np.column_stack((wave, wave)), SAMPLE_RATE)
        self.payload = self.input.read_bytes()

    def create(self, name="测试.wav"):
        return self.client.post(
            "/api/jobs", json={"filename": name, "size": len(self.payload)}
        )

    def queued(self):
        result = self.create().json()
        self.assertEqual(
            self.client.put(result["upload"]["url"], content=self.payload).status_code,
            204,
        )
        path = "/api/jobs/" + result["id"]
        self.assertEqual(self.client.post(path + "/submit").status_code, 200)
        return path

    def test_complete_and_private_downloads(self):
        path = self.queued()
        self.assertEqual(self.client.post(path + "/submit").status_code, 200)
        self.assertEqual(self.client.get(path + "/files/vocals").status_code, 409)
        worker = Worker(self.cfg, TestEngine())
        worker.process(self.jobs.claim())
        self.assertEqual(self.client.get(path).json()["state"], "done")
        for stem in ("vocals", "instrumental"):
            for use in ("preview", "download"):
                url = f"{path}/files/{stem}?use={use}&lang=zh"
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertIn(
                    "attachment" if use == "download" else "inline",
                    response.headers["content-disposition"],
                )
                self.assertEqual(
                    self.client.get(url, headers={"Range": "bytes=0-7"}).status_code,
                    206,
                )
                self.assertEqual(TestClient(self.app).get(url).status_code, 404)
        self.assertFalse(
            (self.root / "objects" / path.split("/")[-1] / "input").exists()
        )
        with self.jobs.connect(True) as db:
            db.execute("UPDATE jobs SET expires=0")
        self.assertEqual(self.client.get(path).status_code, 410)
        worker.cleanup()
        self.assertEqual(list((self.root / "objects").iterdir()), [])

    def test_limits_and_object_immutability(self):
        self.assertEqual(self.create("bad.txt").status_code, 400)
        self.assertEqual(
            self.client.post(
                "/api/jobs", json={"filename": "a.wav", "size": 100000001}
            ).status_code,
            422,
        )
        result = self.create().json()
        self.assertEqual(self.create().status_code, 429)
        self.assertEqual(
            self.client.post("/api/jobs/" + result["id"] + "/submit").status_code, 409
        )
        url = result["upload"]["url"]
        self.assertEqual(self.client.put(url, content=b"bad").status_code, 400)
        self.assertEqual(
            self.client.put(url, content=self.payload + b"x").status_code, 413
        )
        self.assertEqual(self.client.put(url, content=self.payload).status_code, 204)
        self.assertEqual(self.client.put(url, content=self.payload).status_code, 409)
        self.client.delete("/api/jobs/" + result["id"])
        self.assertEqual(self.create().status_code, 201)

    def test_claim_recovery_rejects_old_attempt(self):
        self.queued()
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            claims = list(pool.map(lambda _: self.jobs.claim(), range(2)))
        self.assertEqual(sum(bool(job) for job in claims), 1)
        old = next(j for j in claims if j)
        with self.jobs.connect(True) as db:
            db.execute("UPDATE jobs SET lease=0")
        new = self.jobs.claim()
        self.assertEqual(new["attempt"], 2)
        self.assertFalse(self.jobs.update(old, "done", 100))
        self.assertTrue(self.jobs.update(new, "done", 100))

    def test_corrupt_and_overlong(self):
        self.payload = b"invalid media"
        path = self.queued()
        Worker(self.cfg, TestEngine()).process(self.jobs.claim())
        self.assertEqual(self.client.get(path).json()["error"], "FORMAT")
        with patch("app.audio.MAX_SECONDS", 0.05), self.assertRaises(JobError) as error:
            decode(self.input, self.root / "decoded.wav")
        self.assertEqual(error.exception.code, "TOO_LONG")

    def test_retry_transient_failure(self):
        path = self.queued()
        worker = Worker(self.cfg, TestEngine())
        with (
            patch.object(
                worker.engine, "separate", side_effect=RuntimeError("test failure")
            ),
            self.assertLogs("svr.worker", level="ERROR"),
        ):
            worker.process(self.jobs.claim())
        self.assertEqual(self.client.get(path).json()["state"], "queued")
        worker.process(self.jobs.claim())
        self.assertEqual(self.client.get(path).json()["state"], "done")

    def test_supported_formats_and_mono_resampling(self):
        for ext, codec in (
            ("wav", "pcm_s16le"),
            ("mp3", "libmp3lame"),
            ("flac", "flac"),
            ("m4a", "aac"),
        ):
            with self.subTest(ext=ext):
                source = self.root / ("fixture." + ext)
                subprocess.run(
                    [
                        "ffmpeg",
                        "-loglevel",
                        "error",
                        "-i",
                        str(self.input),
                        "-ar",
                        "22050",
                        "-ac",
                        "1",
                        "-c:a",
                        codec,
                        str(source),
                    ],
                    check=True,
                )
                target = self.root / ("decoded-" + ext + ".wav")
                frames = decode(source, target)
                info = sf.info(target)
                self.assertEqual((info.samplerate, info.channels), (44100, 2))
                self.assertGreater(frames, 0)

    def test_cleanup_releases_abandoned_upload(self):
        result = self.create().json()
        jid = result["id"]
        self.client.put(result["upload"]["url"], content=self.payload)
        self.client.delete("/api/jobs/" + jid)
        Worker(self.cfg, TestEngine()).cleanup()
        self.assertFalse((self.root / "objects" / jid).exists())

    def test_signed_upload_policy(self):
        from oss2.credentials import Credentials

        fields = signed_post(
            Credentials("id", "key", "token"),
            "cn-hangzhou",
            "bucket",
            "abc/input",
            123,
            datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        policy = json.loads(base64.b64decode(fields["policy"]))
        self.assertIn(["content-length-range", 123, 123], policy["conditions"])
        self.assertIn({"x-oss-forbid-overwrite": "true"}, policy["conditions"])
        self.assertIn({"key": "abc/input"}, policy["conditions"])
        self.assertEqual(fields["x-oss-security-token"], "token")
        self.assertEqual(len(fields["x-oss-signature"]), 64)


if __name__ == "__main__":
    unittest.main()
