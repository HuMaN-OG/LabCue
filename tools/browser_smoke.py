"""End-to-end Playwright verification and visual screenshot capture for LabCue Studio."""
import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def run_smoke(base_url: str, shot_dir: Path, test_upload: bool = True, axe_path=None, disposable_data=None):
    shot_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=os.getenv("LABCUE_CHROMIUM") or None,
            headless=True,
            args=["--no-sandbox"],
        )
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on(
            "console",
            lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None,
        )

        # 1. Landing Page (Desktop Dark + Light)
        page.goto(base_url, wait_until="networkidle")
        page.get_by_role("heading", name="Make every visual moment accessible.").wait_for(timeout=15000)
        page.screenshot(path=str(shot_dir / "01-landing-dark.png"), full_page=True)

        # Check horizontal overflow on desktop landing
        overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
        assert not overflow, "Horizontal overflow on desktop landing"

        # Toggle Light Theme briefly for screenshot then back to Dark
        page.get_by_role("button", name="Switch to light theme").click()
        page.wait_for_timeout(150)
        page.screenshot(path=str(shot_dir / "02-landing-light.png"), full_page=True)
        page.get_by_role("button", name="Switch to dark theme").click()

        # 2. Try Demo -> Studio
        page.get_by_role("button", name="Try Worked Example").click()
        page.get_by_role("heading", name="Cue Inspector").wait_for(timeout=20000)
        page.wait_for_timeout(800)  # allow waveform + strip fetch
        page.screenshot(path=str(shot_dir / "03-studio-desktop.png"), full_page=False)

        # The studio, including its own scroll container, must fit narrow windows.
        for width in (320, 390, 768, 1024, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            page.wait_for_timeout(180)
            assert page.locator("main").evaluate("el => el.scrollWidth <= el.clientWidth + 1"), width
            if width < 1024:
                assert page.locator("video").bounding_box()["width"] >= width - 35
            if width == 390:
                page.screenshot(path=str(shot_dir / "12-studio-mobile.png"))
                page.get_by_role("button", name="Expand navigation sidebar").click()
                page.get_by_role("button", name="Collapse navigation sidebar").click()

        # 3. Play original video briefly
        play_btn = page.get_by_role("button", name="Play video")
        play_btn.click()
        page.wait_for_timeout(500)
        pause_btn = page.get_by_role("button", name="Pause video")
        if pause_btn.count():
            pause_btn.click()

        page.get_by_role("button", name="Search cues").click()
        search = page.get_by_role("searchbox")
        search.fill("unmatched phrase")
        page.get_by_role("button", name="Clear filters").click()
        search.fill("attention")
        assert page.get_by_text("1 found", exact=True).is_visible()
        search.press("Escape")

        # 4. Select cue, edit description, approve, save review
        editor = page.locator("#cue-desc-editor")
        editor.wait_for(timeout=10000)
        editor.fill("The Needs review filter narrows the table to two stations.")
        page.get_by_role("button", name="Approve", exact=True).click()
        page.locator("summary").filter(has_text="Instructor Transcript").click()
        transcript = page.get_by_label("Transcript segment 1", exact=True)
        transcript.fill("Isolate the entries that need review.")
        # A structural edit must commit both edits first, then capture new evidence.
        page.get_by_role("button", name="Add Cue", exact=True).click()
        page.get_by_placeholder("Optional description", exact=False).fill("A survey table fills the screen.")
        with page.expect_response(lambda r: r.request.method == "POST" and "/cues?revision=" in r.url) as created:
            page.get_by_role("button", name="Capture & Create Cue").click()
        assert created.value.ok, created.value.status
        project = created.value.json()
        assert len(project["cues"]) == 4 and project["phrases"][0]["edited"]
        assert any(c["review_status"] == "approved" and "stations" in c["text"] for c in project["cues"])
        page.get_by_text("4 total", exact=False).first.wait_for()
        page.set_viewport_size({"width": 1440, "height": 1024})
        page.get_by_label("Cue timestamp in seconds").scroll_into_view_if_needed()
        page.screenshot(path=str(shot_dir / "11-review-transcript.png"))
        page.set_viewport_size({"width": 1440, "height": 900})

        # A line too late for an in-video gap must stay available in the player.
        page.get_by_role("button", name="#4 ·").click()
        page.get_by_label("Cue timestamp in seconds").fill("23")
        editor.fill("A download confirmation appears.")
        page.get_by_role("button", name="Approve", exact=True).click()
        page.get_by_role("checkbox", name="Fit short pauses").check()

        # Invalid review must keep the editor open and abort render before submission.
        starts = []
        page.on("request", lambda r: starts.append(r.url) if r.url.endswith("/render-async") else None)
        transcript.fill(" ")
        with page.expect_response(lambda r: r.request.method == "PUT" and r.url.endswith("/review")) as invalid:
            page.get_by_role("button", name="Generate Video").click()
        assert invalid.value.status == 422
        page.get_by_role("alert").filter(has_text="transcript segment").wait_for()
        page.wait_for_timeout(250)
        assert not starts and transcript.input_value() == " "
        errors[:] = [e for e in errors if not ("Failed to load resource" in e and "422" in e)]
        transcript.fill("Isolate the entries that need review.")
        with page.expect_response(lambda r: r.request.method == "PUT" and r.url.endswith("/review")) as saved:
            page.get_by_role("button", name="Save Review").click()
        assert saved.value.ok
        page.wait_for_function("document.querySelector('[role=status]')?.textContent?.includes('Review saved')")

        # 5. Preview narration
        page.get_by_role("button", name="Preview", exact=True).click()
        page.wait_for_function("document.querySelector('[role=status]')?.textContent?.includes('Preview ready')", timeout=30000)

        # 6. Generate described video
        page.get_by_role("button", name="Generate Video").click()
        page.get_by_role("button", name="With Descriptions").wait_for(state="visible", timeout=60000)
        page.wait_for_function(
            "document.querySelector('[role=status]')?.textContent?.includes('Described video export ready')",
            timeout=60000,
        )
        page.get_by_role("button", name="With Descriptions").click()
        page.wait_for_timeout(400)
        page.screenshot(path=str(shot_dir / "04-studio-described.png"), full_page=False)

        # 7. Export Centre
        page.get_by_role("button", name="View Exports").click()
        page.get_by_role("heading", name="Export Centre", exact=False).wait_for(timeout=10000)
        assert page.locator("a[download]").count() == 8, "Expected 8 export artifacts"
        assert len(starts) == 1
        with tempfile.TemporaryDirectory() as tmp:
            downloaded = set()
            for link in page.locator("a[download]").all():
                with page.expect_download() as artifact:
                    link.click()
                name = Path(artifact.value.suggested_filename).name
                dest = Path(tmp) / name
                artifact.value.save_as(dest)
                assert dest.stat().st_size > 0, name
                downloaded.add(name)
            assert len(downloaded) == 8
            for name in ("captions.vtt", "captions.srt", "transcript.txt"):
                assert "Isolate the entries that need review." in (Path(tmp) / name).read_text("utf8")
            assert (Path(tmp) / "description-track.wav").read_bytes()[:4] == b"RIFF"
            assert (Path(tmp) / "described.mp4").read_bytes()[4:8] == b"ftyp"
            assert json.loads((Path(tmp) / "review.json").read_text("utf8"))["transcript"][0]["edited"]
        pause_option = page.get_by_role("checkbox", name="Pause to read missed descriptions")
        pause_option.check()
        page.locator("video").evaluate("v => {v.currentTime=22.6; return v.play()}")
        page.get_by_text("Reading cue #4", exact=False).wait_for(timeout=10000)
        assert page.locator("video").evaluate("v => v.paused")
        page.screenshot(path=str(shot_dir / "13-paused-description.png"))
        page.wait_for_function("!document.querySelector('video').paused", timeout=15000)
        page.locator("video").evaluate("v => v.pause()")
        page.get_by_role("button", name="Original", exact=True).click()
        assert not pause_option.count()
        page.get_by_role("button", name="Play cue 4 at 00:23.0 in Original").click()
        page.wait_for_function("document.querySelector('video').currentTime >= 22")
        page.locator("video").evaluate("v => v.pause()")
        page.get_by_role("button", name="Described", exact=True).click()
        assert not page.get_by_role("button", name="Play cue 4 at").count()
        page.get_by_role("button", name="Play cue 1 at").wait_for()
        page.screenshot(path=str(shot_dir / "05-exports.png"), full_page=True)

        # The longer version must use the saved audio and keep all original links.
        if axe_path:
            from accessibility import check_copy
            page.evaluate(Path(axe_path).read_text(encoding="utf8"))
            check_copy(page, "Create extended copy")
        page.get_by_role("button", name="Create extended copy").click()
        page.get_by_role("button", name="Extended", exact=True).click(timeout=60000)
        assert not pause_option.count()
        assert len(starts) == 1
        assert page.locator("a[download]").count() == 11
        assert page.locator("video track").get_attribute("src").endswith("/extended/extended.vtt")
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("extended.mp4", "extended.vtt", "timing.json"):
                with page.expect_download() as artifact:
                    page.locator(f'a[download="{name}"]').click()
                assert artifact.value.suggested_filename == name
                artifact.value.save_as(Path(tmp) / name)
            timing = json.loads((Path(tmp) / "timing.json").read_text("utf8"))
            assert timing["standard_lines"] == 1 and timing["extended_lines"] == 2
            assert (Path(tmp) / "extended.mp4").read_bytes()[4:8] == b"ftyp"
            assert "A download confirmation appears." in (Path(tmp) / "extended.vtt").read_text("utf8")
        hold, = timing["holds"]
        assert hold["id"] == 4
        jump = page.get_by_role("button", name="Play cue 4 at")
        jump.focus()
        jump.press("Enter")
        page.wait_for_function("""start => {
          const video = document.querySelector('video');
          return !video.paused && video.currentTime >= start - 1 && video.currentTime < start;
        }""", arg=hold["start"], timeout=5000)
        page.wait_for_function("document.querySelector('button[aria-current=true]')?.ariaLabel?.startsWith('Play cue 4')")
        page.wait_for_function("document.querySelector('video').currentTime > 24")
        page.locator("video").evaluate("v => v.pause()")
        assert page.locator("video").evaluate("v => v.currentTime") < hold["end"]
        page.set_viewport_size({"width": 1440, "height": 1130})
        page.locator("main").evaluate("e => e.scrollTop=0")
        page.wait_for_timeout(300)
        page.screenshot(path=str(shot_dir / "16-narration-review.png"))
        page.set_viewport_size({"width": 1440, "height": 900})

        if axe_path:
            check_copy(page, "Completed extended copy")
            print("Extended export passed 4 additional axe scans and 10 width checks.")
        # 8. Refresh & Reopen from Project Library
        page.reload(wait_until="networkidle")
        page.get_by_role("button", name="Launch Studio").first.click()
        page.get_by_role("heading", name="Project Library").wait_for(timeout=10000)
        page.screenshot(path=str(shot_dir / "06-projects.png"), full_page=True)
        page.get_by_role("button", name="Open", exact=True).first.click()
        page.get_by_role("heading", name="Cue Inspector").wait_for(timeout=15000)

        page.locator("summary").filter(has_text="Instructor Transcript").click()
        assert page.get_by_label("Transcript segment 1", exact=True).input_value() == "Isolate the entries that need review."

        page.get_by_role("button", name="View Exports").click()
        page.get_by_role("link", name="Extended MP4", exact=True).wait_for()
        assert page.locator("a[download]").count() == 11

        # Exercise damage only inside this script's temporary project, never --url.
        if disposable_data is not None:
            version = disposable_data / project["job"] / timing["version"]
            vtt = version / "extended" / "extended.vtt"
            assert vtt.resolve().is_relative_to(disposable_data.resolve())
            vtt.write_text("WEBVTT\n\n", "utf8")
            page.reload(wait_until="networkidle")
            page.get_by_role("button", name="Launch Studio").first.click()
            page.get_by_role("button", name="Open", exact=True).first.click()
            page.get_by_role("button", name="View Exports").click()
            repair = page.get_by_role("button", name="Rebuild extended copy")
            repair.wait_for()
            assert page.locator("a[download]").count() == 8
            assert not page.get_by_role("button", name="Extended", exact=True).count()
            if axe_path:
                page.evaluate(Path(axe_path).read_text(encoding="utf8"))
                check_copy(page, "Repair extended copy")
                print("Recovery passed 2 additional axe scans and 5 width checks.")
            page.screenshot(path=str(shot_dir / "17-repair-export.png"))
            repair.click()
            page.get_by_role("link", name="Extended MP4", exact=True).wait_for(timeout=60000)
            assert len(starts) == 1 and page.locator("a[download]").count() == 11
            assert "A download confirmation appears." in vtt.read_text("utf8")
            assert (version / "extended" / "timing.json").is_file()

        # 9. Upload a different/sample video in Import view
        if test_upload:
            page.get_by_role("button", name="Import Video").click()
            page.get_by_role("heading", name="Import & Analyze Video").wait_for(timeout=10000)
            page.locator("input[type='file']").set_input_files(str(ROOT / "demo/source.mp4"))
            page.get_by_role("button", name="Start Analysis").click()
            page.get_by_role("heading", name="Cue Inspector").wait_for(timeout=60000)

            # Generate a tiny operator replacement and inspect the evidence
            # in the actual editor. The detector does not consume the label.
            sys.path.insert(0, str(ROOT))
            from benchmark import controls

            with tempfile.TemporaryDirectory() as sample:
                controls.generate(Path(sample), "operator")
                page.get_by_role("button", name="Import Video").click()
                pick = page.locator("input[type='file']")
                pick.set_input_files({"name": "empty.mp4", "mimeType": "video/mp4", "buffer": b""})
                page.get_by_role("button", name="Start Analysis").click()
                page.get_by_role("alert").filter(has_text="empty").wait_for()
                pick.set_input_files(str(Path(sample) / "raw.mp4"))
                page.get_by_label("Project title").fill("Code review · comparison operator")
                page.get_by_role("button", name="Start Analysis").click()
                page.get_by_role("heading", name="Cue Inspector").wait_for(timeout=60000)
                page.get_by_role("button", name="Uncertain", exact=False).click()
                page.get_by_role("button", name="#1 ·").click()
                page.get_by_role("button", name="Zoom to change").click()
                page.get_by_text("Limited evidence", exact=False).wait_for()
                page.get_by_role("button", name="Show full frames").scroll_into_view_if_needed()
                page.wait_for_timeout(400)
                page.screenshot(path=str(shot_dir / "14-local-edit.png"))

        # 10. Azure Dashboard, Evaluation, Settings
        page.get_by_role("button", name="AI Services").click()
        page.get_by_role("heading", name="Azure AI Services", exact=False).wait_for(timeout=10000)
        page.screenshot(path=str(shot_dir / "07-azure.png"), full_page=True)

        page.get_by_role("button", name="Evaluation").click()
        page.get_by_role("heading", name="Evaluation & Engineering Insights").wait_for(timeout=10000)
        page.get_by_text("Inspect mismatches", exact=True).click()
        assert page.locator("details[open]").count() > 0
        page.screenshot(path=str(shot_dir / "08-evaluation.png"), full_page=True)

        page.get_by_role("button", name="Settings").click()
        page.get_by_role("heading", name="Settings & Accessibility").wait_for(timeout=10000)

        # 11. Tablet & Mobile responsive checks
        page.set_viewport_size({"width": 768, "height": 1024})
        page.goto(base_url, wait_until="networkidle")
        page.wait_for_timeout(250)
        assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth"), "Overflow at 768px"
        page.screenshot(path=str(shot_dir / "09-landing-tablet.png"), full_page=True)

        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(250)
        assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth"), "Overflow at 390px"
        page.screenshot(path=str(shot_dir / "10-landing-mobile.png"), full_page=True)

        # Basic accessibility checks: landmark regions, alt text, button accessible names
        a11y = page.evaluate(
            """() => {
                const imgsMissingAlt = [...document.querySelectorAll('img')].filter(i => !i.hasAttribute('alt')).length;
                const btnsNoName = [...document.querySelectorAll('button')].filter(b => !b.innerText.trim() && !b.getAttribute('aria-label')).length;
                const h1Count = document.querySelectorAll('h1').length;
                return { imgsMissingAlt, btnsNoName, h1Count };
            }"""
        )
        assert a11y["imgsMissingAlt"] == 0, f"Images missing alt: {a11y}"
        assert a11y["btnsNoName"] == 0, f"Buttons missing accessible name: {a11y}"
        assert a11y["h1Count"] == 1, f"Expected 1 h1, got {a11y}"

        assert not errors, f"Console/page errors detected: {errors}"
        if axe_path:
            from accessibility import check_views
            check_views(browser, base_url, axe_path)
        browser.close()
        print(f"Browser E2E & visual checks passed cleanly. Screenshots saved in {shot_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="")
    parser.add_argument("--screenshots", default=str(ROOT / "docs/screenshots"))
    parser.add_argument("--skip-upload", action="store_true")
    parser.add_argument("--axe", type=Path, help="Trusted local axe.min.js for optional accessibility scans")
    args = parser.parse_args()

    if args.url and args.axe:
        parser.error("Run --axe on the built-in disposable server without --url")
    if args.url:
        run_smoke(args.url, Path(args.screenshots), test_upload=not args.skip_upload)
    else:
        with tempfile.TemporaryDirectory() as td:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            server = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(port)],
                cwd=ROOT,
                env={**os.environ, "LABCUE_DATA_DIR": td, "LABCUE_CLOUD_CONSENT": "no"},
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                for _ in range(40):
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=1):
                            break
                    except OSError:
                        time.sleep(0.25)
                run_smoke(f"http://127.0.0.1:{port}", Path(args.screenshots), test_upload=not args.skip_upload,
                          axe_path=args.axe, disposable_data=Path(td))
            finally:
                server.terminate()
                server.wait(timeout=10)
