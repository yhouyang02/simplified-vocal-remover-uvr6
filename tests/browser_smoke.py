"""Run against a live SVR installation. Set SVR_TEST_AUDIO to an authorized WAV file."""

import json
import os
import shutil
from pathlib import Path
import tempfile
import time
import wave

from playwright.sync_api import sync_playwright


def main():
    source = Path(os.environ["SVR_TEST_AUDIO"])
    url = os.environ.get("SVR_TEST_URL", "http://127.0.0.1:5173")
    executable = os.environ.get("SVR_CHROMIUM") or None
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=executable, args=["--no-sandbox"])
        ctx = browser.new_context(
            viewport={"width": 390, "height": 844},
            locale="zh-CN",
            accept_downloads=True,
        )
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(url)
        assert page.title().startswith("声呜")
        page.get_by_role("button", name="使用指南").click()
        page.get_by_role("button", name="关闭").click()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_role("button", name="English", exact=True).click()
        page.reload()
        page.get_by_role("button", name="Choose audio").wait_for()
        with page.expect_file_chooser() as picker:
            page.get_by_role("button", name="Choose audio").click()
        started = time.monotonic()
        upload_path = Path(tmp) / "测试.wav"
        shutil.copyfile(source, upload_path)
        picker.value.set_files(str(upload_path))
        page.wait_for_function("localStorage.getItem('svr-job') !== null")
        jid = page.evaluate("localStorage.getItem('svr-job')")
        state_url = url + "/api/jobs/" + jid
        stages = []
        max_seen = 0
        for i in range(600):
            data = ctx.request.get(state_url).json()
            stage = data.get("state")
            if not stages or stage != stages[-1]:
                stages.append(stage)
            if stage == "separating":
                max_seen = max(max_seen, data["progress"])
            if i == 4:
                page.get_by_role("button", name="中文", exact=True).click()
                page.reload()
                assert page.evaluate("localStorage.getItem('svr-job')") == jid
            if stage == "done":
                break
            if stage == "failed" or data.get("code"):
                raise AssertionError(data)
            page.wait_for_timeout(1000)
        else:
            raise AssertionError("Job timed out")
        page.get_by_role("button", name="中文", exact=True).click()
        page.get_by_text("两条音轨已就绪").wait_for()
        audios = page.locator("audio")
        assert audios.count() == 2
        audios.nth(0).evaluate("(a)=>a.play()")
        page.wait_for_timeout(1300)
        audios.nth(1).evaluate("(a)=>a.play()")
        assert audios.nth(0).evaluate("(a)=>a.paused")
        assert audios.nth(1).evaluate("(a)=>a.currentTime") > 0.5
        page.get_by_role("button", name="English", exact=True).click()
        assert not audios.nth(1).evaluate("(a)=>a.paused")
        for stem, label in (
            ("vocals", "Download vocals"),
            ("instrumental", "Download instrumental"),
        ):
            with page.expect_download() as event:
                page.get_by_role("link", name=label).click()
            download = event.value
            assert download.suggested_filename == "测试-" + stem + ".wav", (
                download.suggested_filename
            )
            target = Path(tmp) / (stem + ".wav")
            download.save_as(target)
            with wave.open(str(target)) as audio, wave.open(str(source)) as orig:
                assert (
                    audio.getframerate() == 44100
                    and audio.getnchannels() == 2
                    and audio.getsampwidth() == 2
                )
                assert audio.getnframes() == round(
                    orig.getnframes() * 44100 / orig.getframerate()
                )
        assert not errors, errors
        print(
            json.dumps(
                {
                    "job": jid,
                    "seconds": round(time.monotonic() - started, 2),
                    "stages": stages,
                    "max_polled_inference_progress": max_seen,
                    "browser_errors": errors,
                }
            )
        )
        ctx.close()
        desktop = browser.new_context(
            viewport={"width": 1440, "height": 900}, locale="en-US"
        )
        tab = desktop.new_page()
        tab.goto(url)
        tab.locator(".dropzone").evaluate("""(el)=>{
            const dt=new DataTransfer();dt.items.add(new File(["bad"],"notes.txt"));
            el.dispatchEvent(new DragEvent("drop",{bubbles:true,dataTransfer:dt}));
        }""")
        tab.get_by_role("alert").get_by_text(
            "Choose a supported audio file."
        ).wait_for()
        assert desktop.request.get(state_url).status == 404
        browser.close()


if __name__ == "__main__":
    main()
