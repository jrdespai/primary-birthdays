"""Church Account sign-in that survives Okta widget markup changes.

lcr-api-2 0.10.0 (the latest release) waits for an input whose autocomplete
attribute is exactly ``username``, then for ``input#password-input`` and
``#button-primary``. The live sign-in page at id.churchofjesuschrist.org is
Okta Sign-In Widget 7.40.4. That widget names the first field ``identifier``
and, when Chrome offers passkeys, sets autocomplete to ``username webauthn``.
The password field is ``input[name='credentials.passcode']``, and the button
is ``button[data-se='save']``. An exact autocomplete match never appears, so
WebDriverWait raises TimeoutException. Selenium's string for that exception
is only ``Message:`` plus a chromedriver stack, which is the empty error seen
after the log line "Entering username".

This module tries the current Okta selectors and the older ones. If a headless
session cannot finish (form change, bot check, or a verification code), it
opens a visible Chrome window so the person can complete sign-in.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Any, Callable
from urllib.parse import urlparse

from selenium.webdriver.common.by import By

_LOGGER = logging.getLogger(__name__)

LCR_START_URL = "https://lcr.churchofjesuschrist.org"

# Current Okta widget first, then the selectors lcr-api-2 0.10.0 still uses.
USERNAME_LOCATORS = (
    (By.CSS_SELECTOR, "input[name='identifier']"),
    (By.CSS_SELECTOR, "input[autocomplete='username webauthn']"),
    (By.CSS_SELECTOR, "input[autocomplete='username']"),
    (By.CSS_SELECTOR, "input[autocomplete*='username']"),
    (By.CSS_SELECTOR, "input[data-form-type='username']"),
    (By.CSS_SELECTOR, "input#okta-signin-username"),
    (By.CSS_SELECTOR, "input[name='username']"),
)
PASSWORD_LOCATORS = (
    (By.CSS_SELECTOR, "input[name='credentials.passcode']"),
    (By.CSS_SELECTOR, "input[type='password']"),
    (By.CSS_SELECTOR, "input#password-input"),
    (By.CSS_SELECTOR, "input[autocomplete='current-password']"),
    (By.CSS_SELECTOR, "input[data-form-type='password']"),
    (By.CSS_SELECTOR, "input.password-with-toggle"),
)
SUBMIT_LOCATORS = (
    (By.CSS_SELECTOR, "#okta-sign-in button[data-se='save']"),
    (By.CSS_SELECTOR, "button[data-se='save']"),
    (By.CSS_SELECTOR, "#okta-sign-in button[type='submit']"),
    (By.CSS_SELECTOR, "button[type='submit']"),
    (By.CSS_SELECTOR, "#okta-sign-in input[type='submit']"),
    (By.ID, "button-primary"),
    (By.CSS_SELECTOR, "button.button-primary"),
)
SIGNED_IN_LOCATORS = (
    (By.CSS_SELECTOR, "platform-header.PFshowHeader"),
    (By.CSS_SELECTOR, "platform-header"),
)

Locator = tuple[str, str]
Relaunch = Callable[..., None]


class LcrLoginError(Exception):
    """Church Account sign-in did not finish."""


def headless_requested(environ: dict[str, str] | None = None) -> bool:
    """True unless LCR_HEADLESS is 0/false/no/off."""
    env = os.environ if environ is None else environ
    raw = env.get("LCR_HEADLESS", "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def manual_login_timeout(environ: dict[str, str] | None = None) -> int:
    """Seconds to wait while a person finishes a visible sign-in. Default 300."""
    env = os.environ if environ is None else environ
    raw = env.get("LCR_MANUAL_LOGIN_TIMEOUT", "300").strip()
    try:
        value = int(raw)
    except ValueError:
        return 300
    return max(30, value)


def exception_text(exc: BaseException, *secrets: str) -> str:
    """A single-line error that stays useful when Selenium's message is empty."""
    raw = str(exc)
    head, separator, _stack = raw.partition("Stacktrace:")
    text = " ".join(head.split())
    if separator and text.lower() in {"", "message:", "message"}:
        text = f"{type(exc).__name__} with no details from the browser driver"
    elif text.lower() in {"", "message:", "message"}:
        text = f"{type(exc).__name__} with no details from the browser driver"
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[redacted]")
    return text


def sign_in(
    api: Any,
    username: str,
    password: str,
    *,
    headless: bool,
    relaunch: Relaunch,
    field_timeout: float = 20,
    manual_timeout: float | None = None,
    settle_seconds: float = 2,
    poll_interval: float = 0.25,
) -> None:
    """Sign in with the driver already attached to ``api``.

    A failed headless attempt opens a visible window (via ``relaunch``) so a
    verification prompt can be completed by hand. ``relaunch(api, headless=...)``
    replaces ``api.driver``.
    """
    if manual_timeout is None:
        manual_timeout = float(manual_login_timeout())

    try:
        _perform(
            api,
            username,
            password,
            assisted=not headless,
            field_timeout=field_timeout,
            signed_in_timeout=manual_timeout if not headless else max(field_timeout, 25),
            settle_seconds=settle_seconds,
            poll_interval=poll_interval,
        )
    except Exception as exc:
        login_error = (
            exc
            if isinstance(exc, LcrLoginError)
            else LcrLoginError(
                "Chrome failed during Church Account sign-in. "
                + exception_text(exc, username, password)
            )
        )
        if not headless:
            if isinstance(exc, LcrLoginError):
                raise
            raise login_error from exc
        _LOGGER.warning("%s", exception_text(login_error, username, password))
        _LOGGER.warning(
            "Headless sign-in stopped before LCR loaded. Opening a visible "
            "Chrome window so you can finish sign-in, including a verification "
            "code if one is requested."
        )
        relaunch(api, headless=False)
        _perform(
            api,
            username,
            password,
            assisted=True,
            field_timeout=field_timeout,
            signed_in_timeout=manual_timeout,
            settle_seconds=settle_seconds,
            poll_interval=poll_interval,
        )


def _perform(
    api: Any,
    username: str,
    password: str,
    *,
    assisted: bool,
    field_timeout: float,
    signed_in_timeout: float,
    settle_seconds: float,
    poll_interval: float,
) -> None:
    driver = api.driver
    _LOGGER.info("Logging in")
    try:
        driver.get(LCR_START_URL)
    except Exception as exc:
        raise LcrLoginError(
            "Chrome could not open the Church Account sign-in page. "
            + exception_text(exc, username, password)
        ) from exc

    if assisted:
        _LOGGER.info(
            "A Chrome window is open for Church Account sign-in. "
            "Complete any verification prompt in that window. "
            "Waiting up to %d seconds.",
            int(signed_in_timeout),
        )

    if _looks_signed_in(driver):
        _finish(api, settle_seconds)
        return

    if _try_fill(driver, USERNAME_LOCATORS, username, "username", field_timeout, poll_interval):
        _try_submit(driver, field_timeout=5, poll_interval=poll_interval)
    elif not assisted:
        raise LcrLoginError(_step_timeout("username", USERNAME_LOCATORS, driver))
    else:
        _LOGGER.info(
            "Could not find the username field automatically. Continue in the Chrome window."
        )

    if _looks_signed_in(driver):
        _finish(api, settle_seconds)
        return

    if _try_fill(driver, PASSWORD_LOCATORS, password, "password", field_timeout, poll_interval):
        _try_submit(driver, field_timeout=5, poll_interval=poll_interval)
    elif not assisted:
        raise LcrLoginError(
            _step_timeout(
                "password",
                PASSWORD_LOCATORS,
                driver,
                extra=(
                    "The username step completed, but the password field did not appear. "
                    "The account may be asking for a verification code instead."
                ),
            )
        )
    else:
        _LOGGER.info(
            "Could not find the password field automatically. Continue in the Chrome window."
        )

    if not _wait_signed_in(
        driver,
        signed_in_timeout if assisted else max(field_timeout, 25),
        poll_interval,
        assisted=assisted,
    ):
        extra = (
            "The Chrome window was still on the Church Account page when the wait ended. "
            "Finish that prompt and run the same command again, or raise LCR_MANUAL_LOGIN_TIMEOUT."
            if assisted
            else (
                "The account may be waiting for a verification code, or the username "
                "or password was not accepted."
            )
        )
        raise LcrLoginError(
            _step_timeout("LCR home page after sign-in", SIGNED_IN_LOCATORS, driver, extra=extra)
        )
    _finish(api, settle_seconds)


def _finish(api: Any, settle_seconds: float) -> None:
    _LOGGER.info("Successfully logged in, getting cookies")
    if settle_seconds:
        time.sleep(settle_seconds)
    _copy_cookies(api)


def _try_fill(driver: Any, locators: tuple[Locator, ...], value: str, step: str, timeout: float, poll_interval: float) -> bool:
    found = _wait_for_any(driver, locators, timeout, poll_interval)
    if not found:
        return False
    element, locator = found
    _LOGGER.info("Entering %s (matched %s)", step, locator[1])
    try:
        element.clear()
    except Exception:
        pass
    try:
        element.send_keys(value)
    except Exception as exc:
        raise LcrLoginError(
            f"Church Account sign-in found the {step} field ({locator[1]}) but could not type into it. "
            + exception_text(exc, value)
        ) from exc
    return True


def _try_submit(driver: Any, *, field_timeout: float, poll_interval: float) -> bool:
    found = _wait_for_any(driver, SUBMIT_LOCATORS, field_timeout, poll_interval)
    if not found:
        _LOGGER.info("Could not find the sign-in button automatically.")
        return False
    element, locator = found
    _LOGGER.info("Clicking sign-in button (matched %s)", locator[1])
    _click(driver, element)
    return True


def _click(driver: Any, element: Any) -> None:
    try:
        element.click()
    except Exception:
        execute = getattr(driver, "execute_script", None)
        if execute is None:
            raise
        execute("arguments[0].click();", element)


def _wait_for_any(driver: Any, locators: tuple[Locator, ...], timeout: float, poll_interval: float):
    if timeout <= 0:
        return _find_now(driver, locators)
    deadline = time.monotonic() + timeout
    while True:
        found = _find_now(driver, locators)
        if found:
            return found
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        time.sleep(min(poll_interval, remaining))


def _wait_signed_in(driver: Any, timeout: float, poll_interval: float, *, assisted: bool) -> bool:
    if timeout <= 0:
        return _looks_signed_in(driver)
    deadline = time.monotonic() + timeout
    next_log = time.monotonic() + 30
    while True:
        if _looks_signed_in(driver):
            return True
        now = time.monotonic()
        if now >= deadline:
            return False
        if assisted and now >= next_log:
            _LOGGER.info(
                "Still waiting for LCR (%d seconds left). Complete the Church Account window if it is asking for a code.",
                int(deadline - now),
            )
            next_log = now + 30
        time.sleep(min(poll_interval, deadline - now))


def _find_now(driver: Any, locators: tuple[Locator, ...]):
    for by, value in locators:
        for element in _displayed(driver, by, value):
            return element, (by, value)
    return None


def _displayed(driver: Any, by: str, value: str) -> list[Any]:
    elements = driver.find_elements(by, value)
    visible = []
    for element in elements:
        try:
            if element.is_displayed():
                visible.append(element)
        except Exception:
            continue
    return visible


def _looks_signed_in(driver: Any) -> bool:
    url = _safe_url(driver)
    if _on_identity_provider(url):
        return False
    if not _on_lcr_app(url):
        return False
    if _find_now(driver, USERNAME_LOCATORS) or _find_now(driver, PASSWORD_LOCATORS):
        return False
    return True


def _on_identity_provider(url: str) -> bool:
    host = urlparse(url).netloc.lower()
    return "id.churchofjesuschrist.org" in host or host.endswith(".okta.com")


def _on_lcr_app(url: str) -> bool:
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    if not host.startswith("lcr.churchofjesuschrist.org"):
        return False
    if (parsed.path or "/").startswith("/api/auth/"):
        return False
    return True


def _step_timeout(step: str, locators: tuple[Locator, ...], driver: Any, extra: str = "") -> str:
    selectors = ", ".join(value for _by, value in locators)
    parts = [
        f"Church Account sign-in timed out at step '{step}'.",
        f"Looked for: {selectors}.",
        f"Page title: {_safe_title(driver) or '(unavailable)'}.",
        f"URL: {_safe_url(driver) or '(unavailable)'}.",
    ]
    if extra:
        parts.append(extra)
    parts.append("Set LCR_HEADLESS=0 and run the same command to sign in from a visible Chrome window.")
    return " ".join(parts)


def _safe_url(driver: Any) -> str:
    try:
        return str(getattr(driver, "current_url", "") or "")
    except Exception:
        return ""


def _safe_title(driver: Any) -> str:
    try:
        return str(getattr(driver, "title", "") or "")
    except Exception:
        return ""


def _copy_cookies(api: Any) -> None:
    for cookie in api.driver.get_cookies():
        api.session.cookies.set(cookie["name"], cookie["value"])
