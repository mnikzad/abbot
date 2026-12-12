import sys
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

AUTH_BLOCKERS = ("/login", "/uas/login", "/authwall", "/checkpoint", "/challenge")


def is_authenticated_url(url: str) -> bool:
    return bool(url) and not any(part in url for part in AUTH_BLOCKERS)


def build_launch_kwargs(profile_dir: str, chromium_bin: str) -> dict[str, object]:
    launch_kwargs: dict[str, object] = {
        "user_data_dir": profile_dir,
        "headless": True,
        "args": ["--no-sandbox"],
    }
    if chromium_bin and Path(chromium_bin).exists():
        launch_kwargs["executable_path"] = chromium_bin
    return launch_kwargs


def check_session(page, check_url: str, login_url: str) -> int:
    print("Checking current LinkedIn session...")
    page.goto(check_url, wait_until="domcontentloaded")
    page.wait_for_timeout(3000)
    if is_authenticated_url(page.url):
        print(f"Profile is already authenticated (current URL: {page.url}).")
        print("Run with --fresh if you want to clear the profile and sign in again.")
        return 0

    print(f"Not logged in (redirected to: {page.url}). Opening {login_url}...")
    page.goto(login_url, wait_until="domcontentloaded")

    email_box = page.get_by_role("textbox", name="Email or phone")
    pass_box = page.get_by_role("textbox", name="Password")

    for _ in range(5):
        page.wait_for_timeout(2000)
        if is_authenticated_url(page.url):
            print(f"Profile is already authenticated (current URL: {page.url}).")
            return 0
        if (
            email_box.count() == 1
            and email_box.is_visible()
            and pass_box.count() == 1
            and pass_box.is_visible()
        ):
            return 10

    print(f"Error: could not locate Email or Password fields on {page.url}.", file=sys.stderr)
    print(page.locator("body").aria_snapshot(), file=sys.stderr)
    return 1


def perform_login(page, profile_dir: str, login_url: str, max_wait: int) -> int:
    email_val = sys.stdin.readline().rstrip("\r\n")
    pass_val = sys.stdin.readline().rstrip("\r\n")

    page.goto(login_url, wait_until="domcontentloaded")
    page.wait_for_timeout(1500)

    if is_authenticated_url(page.url):
        print(f"LinkedIn login succeeded! (URL: {page.url})")
        return 0

    email_box = page.get_by_role("textbox", name="Email or phone")
    pass_box = page.get_by_role("textbox", name="Password")
    email_box.wait_for(state="visible", timeout=10_000)
    pass_box.wait_for(state="visible", timeout=10_000)

    email_box.fill(email_val)
    pass_box.fill(pass_val)

    sign_in_btn = page.get_by_role("button", name="Sign in", exact=True)
    try:
        sign_in_btn.click(timeout=5_000)
    except PlaywrightTimeoutError:
        pass_box.press("Enter")

    print(f"Waiting for login / 2FA approval (up to {max_wait}s)...", flush=True)
    elapsed = 0
    notified = False
    while elapsed < max_wait:
        page.wait_for_timeout(3000)
        elapsed += 3
        if is_authenticated_url(page.url):
            print(f"\nLinkedIn login succeeded! (URL: {page.url})")
            print(f"Profile saved to {profile_dir!r} in container.")
            page.wait_for_timeout(1500)
            return 0
        if not notified:
            print(
                "If LinkedIn sent a notification to your phone/app, approve it now",
                end="",
                flush=True,
            )
            notified = True
        print(".", end="", flush=True)

    print(f"\nError: login did not complete within {max_wait}s (current URL: {page.url}).", file=sys.stderr)
    print(page.locator("body").aria_snapshot(), file=sys.stderr)
    return 1


def main() -> int:
    mode, profile_dir, chromium_bin, check_url, login_url, max_wait_str = sys.argv[1:7]
    launch_kwargs = build_launch_kwargs(profile_dir, chromium_bin)

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(**launch_kwargs)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            if mode == "check":
                return check_session(page, check_url, login_url)
            if mode == "login":
                return perform_login(page, profile_dir, login_url, int(max_wait_str))
            print(f"Unknown mode: {mode}", file=sys.stderr)
            return 1
        finally:
            ctx.close()


sys.exit(main())
