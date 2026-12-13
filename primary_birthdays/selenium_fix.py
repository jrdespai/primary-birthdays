"""Fix lcr-api-2 ChromeDriver resolution on macOS/local dev."""

from __future__ import annotations

import os
import shutil

import requests
from selenium import webdriver
from selenium.webdriver.chrome.service import Service

import lcr

from primary_birthdays.login import headless_requested, manual_login_timeout, sign_in

MACOS_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
_patched = False
_LAMBDA_ONLY_CHROME_ARGS = ("--single-process",)


def _sanitize_chrome_options(options) -> None:
    """Drop Lambda-only flags that crash desktop Chrome."""
    for arg in _LAMBDA_ONLY_CHROME_ARGS:
        while arg in options.arguments:
            options.arguments.remove(arg)


def _set_headless(options, headless: bool) -> None:
    """lcr.build_chrome_options always adds --headless=new. Honor LCR_HEADLESS."""
    for arg in list(options.arguments):
        if arg == "--headless" or str(arg).startswith("--headless="):
            options.arguments.remove(arg)
    if headless:
        options.add_argument("--headless=new")


def _chromedriver_candidates() -> list[str]:
    return [
        os.environ.get("CHROMEDRIVER_PATH", ""),
        "/usr/local/bin/chromedriver",
        "/usr/bin/chromedriver",
        shutil.which("chromedriver") or "",
    ]


def _resolve_existing_chromedriver() -> str | None:
    for path in _chromedriver_candidates():
        if path and os.path.isfile(path):
            return path
    return None


def _ensure_chrome_binary_env() -> str | None:
    configured = os.environ.get("CHROME_BIN", "").strip()
    if configured and os.path.isfile(configured):
        return configured
    if os.path.isfile(MACOS_CHROME):
        os.environ["CHROME_BIN"] = MACOS_CHROME
        return MACOS_CHROME
    return None


def create_chrome(*, headless: bool):
    """Start Chrome. ``headless=False`` shows a window for manual sign-in or MFA."""
    chrome_bin = _ensure_chrome_binary_env()
    driver_path = _resolve_existing_chromedriver()
    lcr_fallback = lcr.get_chromedriver_path()
    use_selenium_manager = not driver_path or lcr_fallback == "chromedriver"

    options = lcr.build_chrome_options()
    _sanitize_chrome_options(options)
    _set_headless(options, headless)
    options.set_capability("goog:loggingPrefs", {"performance": "ALL"})
    if chrome_bin and not options.binary_location:
        options.binary_location = chrome_bin

    if use_selenium_manager:
        service = Service()
    else:
        service = Service(driver_path)

    driver = webdriver.Chrome(service=service, options=options)
    try:
        driver.set_page_load_timeout(60)
    except Exception:
        pass
    return driver


def _replace_driver(api, *, headless: bool) -> None:
    old = getattr(api, "driver", None)
    api.driver = None
    if old is not None:
        try:
            old.quit()
        except Exception:
            pass
    api.driver = create_chrome(headless=headless)


def apply_lcr_selenium_fix() -> None:
    """Patch lcr.API to use Selenium Manager and a more tolerant Church Account login."""
    global _patched
    if _patched:
        return
    _patched = True

    def patched_init(self, username, password, unit_number, beta=False):
        self.driver = create_chrome(headless=headless_requested())
        self.unit_number = unit_number
        self.session = requests.Session()
        self.beta = beta
        self.host = lcr.BETA_HOST if beta else lcr.HOST
        self._login(username, password)

    def patched_login(self, username, password):
        sign_in(
            self,
            username,
            password,
            headless=headless_requested(),
            relaunch=_replace_driver,
            manual_timeout=manual_login_timeout(),
        )

    lcr.API.__init__ = patched_init
    lcr.API._login = patched_login
