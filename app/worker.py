import fcntl
import logging
import os
import signal
import tempfile
import threading
import time
from pathlib import Path

from .audio import decode, export
from .config import Config, JobError, STEMS
from .engine import Engine
from .jobs import Jobs
from .storage import storage

log = logging.getLogger("svr.worker")


class Worker:
    def __init__(self, cfg, engine=None):
        self.cfg = cfg
        self.jobs = Jobs(cfg.data)
        self.objects = storage(cfg)
        self.engine = engine if engine is not None else Engine(cfg)

    def process(self, job):
        jid = job["id"]
        stop = threading.Event()

        def heartbeat():
            while not stop.wait(15):
                if not self.jobs.update(job):
                    return

        thread = threading.Thread(target=heartbeat, daemon=True)
        thread.start()
        terminal = False
        started = time.monotonic()
        try:
            with tempfile.TemporaryDirectory(dir=self.cfg.data, prefix="work-") as tmp:
                work = Path(tmp)
                source = work / ("source" + Path(job["filename"]).suffix.lower())
                self.objects.fetch(jid + "/input", source, job["version"])
                if source.stat().st_size != job["size"]:
                    raise JobError("SIZE")
                mix = work / "mix.wav"
                frames = decode(source, mix)
                self.jobs.update(job, "separating")
                last = -1

                def progress(value):
                    nonlocal last
                    if value > last:
                        if not self.jobs.update(job, "separating", value):
                            raise RuntimeError("Job lease lost")
                        last = value

                tracks = self.engine.separate(mix, work / "raw", progress)
                self.jobs.update(job, "exporting", 99)
                export(tracks, frames, work)
                for stem in STEMS:
                    for ext in ("wav", "mp3"):
                        name = f"{stem}.{ext}"
                        self.objects.put(f"{jid}/a{job['attempt']}/{name}", work / name)
                terminal = self.jobs.update(job, "done", 100)
                log.info(
                    "Completed job=%s seconds=%.2f", jid, time.monotonic() - started
                )
        except JobError as exc:
            terminal = self.jobs.update(job, "failed", error=exc.code)
        except Exception:
            log.exception("Separation failed job=%s", jid)
            if job["attempt"] < 2:
                self.jobs.update(job, "queued")
            else:
                terminal = self.jobs.update(job, "failed", error="PROCESS_FAILED")
        finally:
            stop.set()
            thread.join()
            if terminal:
                self.objects.delete(jid + "/input")

    def cleanup(self):
        for job in self.jobs.cleanup_rows():
            self.objects.clear(job["id"])
            self.jobs.forget(job["id"])


def main():
    import shutil

    cfg = Config.load()
    cfg.data.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO)
    with (cfg.data / "worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for path in cfg.data.glob("work-*"):
            if path.is_dir():
                shutil.rmtree(path)
        worker = Worker(cfg)
        deadline = int(os.getenv("SVR_JOB_TIMEOUT", "1200"))
        while True:
            (cfg.data / "worker.pulse").touch()
            worker.cleanup()
            job = worker.jobs.claim()
            if job:
                # A hard timeout terminates even a stuck native inference call. The supervisor
                # restarts this process and the queue reclaims the expired attempt.
                signal.alarm(deadline)
                try:
                    worker.process(job)
                finally:
                    signal.alarm(0)
            else:
                time.sleep(1)


if __name__ == "__main__":
    main()
