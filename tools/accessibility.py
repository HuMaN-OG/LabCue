"""Optional axe-core and layout checks against a disposable local server."""

from pathlib import Path


def violations(page):
    return page.evaluate("""async () => (await axe.run(document, {
          runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}
        })).violations.map(v => [v.id, v.nodes.map(node => node.target)])""")


def check_copy(page, label):
    for width in (320, 390, 768, 1024, 1440):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(150)
        assert page.evaluate("""() => [document.documentElement, document.body,
            document.querySelector('main'), document.querySelector('section[aria-label="Extended copy"]')]
            .every(el => el && el.scrollWidth <= el.clientWidth + 1)"""), (label, width)
        if width in (390, 1440):
            issues = violations(page)
            assert not issues, (label, width, issues)


def check_views(browser, base_url, axe_path):
    if not base_url.startswith("http://127.0.0.1:"):
        raise ValueError("Use a disposable local server for accessibility checks.")
    page = browser.new_page(
        viewport={"width": 1440, "height": 900}, reduced_motion="reduce"
    )
    page.set_default_timeout(12000)
    page.goto(base_url, wait_until="networkidle")
    page.evaluate(Path(axe_path).read_text(encoding="utf8"))
    failures = []
    scans = 0

    def scan(label):
        nonlocal scans
        issues = violations(page)
        if issues:
            failures.append((label, issues))
        scans += 1

    def check(screen):
        for width in (320, 390, 768, 1024, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            page.wait_for_timeout(150)
            overflow = page.evaluate("""() => [document.documentElement, document.body,
              document.querySelector('main')].some(el => el && el.scrollWidth > el.clientWidth + 1)""")
            if overflow:
                failures.append((screen, width, "horizontal overflow"))
            if width == 390:
                scan(screen + " mobile")
        scan(screen + " desktop")
        page.get_by_role("button", name="Switch to light theme").click()
        page.wait_for_timeout(300)
        scan(screen + " light")
        page.get_by_role("button", name="Switch to dark theme").click()
        page.wait_for_timeout(300)

    check("Landing")
    page.get_by_role("button", name="Try Worked Example").click()
    page.get_by_role("heading", name="Cue Inspector").wait_for()
    page.locator("summary").filter(has_text="Instructor Transcript").click()
    check("Studio")
    page.get_by_role("button", name="Approve", exact=True).click()
    page.get_by_role("button", name="Generate Video").click()
    page.get_by_role("button", name="With Descriptions").wait_for(timeout=60000)
    for screen in (
        "Exports",
        "Projects",
        "Import Video",
        "AI Services",
        "Evaluation",
        "Settings",
    ):
        page.get_by_role("navigation").get_by_role(
            "button", name=screen, exact=True
        ).click()
        page.wait_for_timeout(450)
        check(screen)
    page.close()
    assert not failures, failures
    print(f"Passed {scans} automated axe scans and 40 screen-width checks.")
