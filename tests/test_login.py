"""Sign-in selector tests. Fake drivers only — no Chrome and no Church Account login."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from selenium.webdriver.chrome.options import Options

from primary_birthdays.compat import python_requirement_message
from primary_birthdays.login import (
    LcrLoginError,
    _perform,
    exception_text,
    headless_requested,
    manual_login_timeout,
    sign_in,
)
from primary_birthdays.selenium_fix import _set_headless

PASSWORD = "s3cret-value"
IDENTIFIER = "input[name='identifier']"
WEBAUTHN = "input[autocomplete='username webauthn']"
EXACT_USERNAME = "input[autocomplete='username']"
PASSCODE = "input[name='credentials.passcode']"
SAVE = "#okta-sign-in button[data-se='save']"
IDP_URL = "https://id.churchofjesuschrist.org/oauth2/default/v1/authorize"
LCR_URL = "https://lcr.churchofjesuschrist.org/"


class FakeElement:
    def __init__(self, driver=None, on_click=None):
        self.driver = driver
        self.on_click = on_click
        self.value = ""
        self.clicked = False

    def is_displayed(self):
        return True

    def clear(self):
        self.value = ""

    def send_keys(self, text):
        self.value += text

    def click(self):
        self.clicked = True
        if self.on_click:
            self.on_click(self.driver)


class CookieJar:
    def __init__(self):
        self.values = []

    def set(self, name, value):
        self.values.append((name, value))


class FakeDriver:
    def __init__(self, fields, url, title="Sign In - The Church of Jesus Christ"):
        self.fields = fields
        self.current_url = url
        self.title = title
        self.cookies = [{"name": "sid", "value": "fake-cookie"}]
        self.visits = []

    def get(self, url):
        self.visits.append(url)

    def find_elements(self, _by, value):
        element = self.fields.get(value)
        if element is None:
            return []
        return [element]

    def get_cookies(self):
        return list(self.cookies)


def _api(driver):
    return SimpleNamespace(driver=driver, session=SimpleNamespace(cookies=CookieJar()))


def _noop_relaunch(api, *, headless: bool):
    raise AssertionError("relaunch should not be called")


def test_exception_text_replaces_empty_selenium_message():
    class TimeoutLike(Exception):
        def __str__(self):
            return "Message: \nStacktrace:\n0 chromedriver 123\n"

    assert exception_text(TimeoutLike()) == (
        "TimeoutLike with no details from the browser driver"
    )
    assert "chromedriver" not in exception_text(TimeoutLike())
    assert exception_text(RuntimeError(f"bad {PASSWORD}"), PASSWORD) == "bad [redacted]"


def test_username_timeout_names_the_step_and_selectors():
    driver = FakeDriver(fields={}, url=IDP_URL)
    with pytest.raises(LcrLoginError) as caught:
        _perform(
            _api(driver),
            "ada@example.com",
            PASSWORD,
            assisted=False,
            field_timeout=0,
            signed_in_timeout=0,
            settle_seconds=0,
            poll_interval=0,
        )
    message = str(caught.value)
    assert "step 'username'" in message
    assert IDENTIFIER in message
    assert "username webauthn" in message
    assert "Sign In - The Church of Jesus Christ" in message
    assert "id.churchofjesuschrist.org" in message
    assert PASSWORD not in message
    assert "LCR_HEADLESS=0" in message


def test_okta_identifier_and_passcode_fields_sign_in():
    driver = FakeDriver(fields={}, url=IDP_URL)
    username = FakeElement()
    password = FakeElement()
    button = FakeElement(driver=driver, on_click=_advance_okta_form)

    def fields_for(value):
        if value == IDENTIFIER and driver.phase == "username":
            return username
        if value == PASSCODE and driver.phase == "password":
            return password
        if value == SAVE:
            return button
        return None

    driver.phase = "username"
    driver.find_elements = lambda _by, value: [fields_for(value)] if fields_for(value) else []

    api = _api(driver)
    _perform(
        api,
        "ada@example.com",
        PASSWORD,
        assisted=False,
        field_timeout=0,
        signed_in_timeout=0,
        settle_seconds=0,
        poll_interval=0,
    )

    assert username.value == "ada@example.com"
    assert password.value == PASSWORD
    assert driver.current_url == LCR_URL
    assert api.session.cookies.values == [("sid", "fake-cookie")]


def _advance_okta_form(driver):
    if driver.phase == "username":
        driver.phase = "password"
    elif driver.phase == "password":
        driver.phase = "done"
        driver.current_url = LCR_URL
        driver.fields = {}


def test_username_webauthn_autocomplete_is_accepted():
    """Regression: autocomplete='username webauthn' is not an exact 'username' match."""
    driver = FakeDriver(fields={}, url=IDP_URL)
    username = FakeElement()
    password = FakeElement()
    button = FakeElement(driver=driver, on_click=_advance_okta_form)
    driver.phase = "username"

    def fields_for(value):
        if value == WEBAUTHN and driver.phase == "username":
            return username
        if value == PASSCODE and driver.phase == "password":
            return password
        if value == SAVE:
            return button
        return None

    driver.find_elements = lambda _by, value: [fields_for(value)] if fields_for(value) else []
    _perform(
        _api(driver),
        "ada@example.com",
        PASSWORD,
        assisted=False,
        field_timeout=0,
        signed_in_timeout=0,
        settle_seconds=0,
        poll_interval=0,
    )
    assert username.value == "ada@example.com"
    assert password.value == PASSWORD


def test_legacy_exact_username_autocomplete_still_works():
    driver = FakeDriver(fields={}, url=IDP_URL)
    username = FakeElement()
    password = FakeElement()
    button = FakeElement(driver=driver, on_click=_advance_okta_form)
    driver.phase = "username"

    def fields_for(value):
        if value == EXACT_USERNAME and driver.phase == "username":
            return username
        if value == PASSCODE and driver.phase == "password":
            return password
        if value == SAVE:
            return button
        return None

    driver.find_elements = lambda _by, value: [fields_for(value)] if fields_for(value) else []
    _perform(
        _api(driver),
        "ada@example.com",
        PASSWORD,
        assisted=False,
        field_timeout=0,
        signed_in_timeout=0,
        settle_seconds=0,
        poll_interval=0,
    )
    assert username.value == "ada@example.com"


def test_headless_failure_opens_a_visible_window():
    hidden = FakeDriver(fields={}, url=IDP_URL)
    visible = FakeDriver(fields={}, url=LCR_URL)
    api = _api(hidden)
    launched = []

    def relaunch(target, *, headless: bool):
        launched.append(headless)
        target.driver = visible

    sign_in(
        api,
        "ada@example.com",
        PASSWORD,
        headless=True,
        relaunch=relaunch,
        field_timeout=0,
        manual_timeout=0,
        settle_seconds=0,
        poll_interval=0,
    )
    assert launched == [False]
    assert api.driver is visible
    assert api.session.cookies.values == [("sid", "fake-cookie")]
    assert PASSWORD not in " ".join(str(item) for item in launched)


def test_headless_driver_crash_opens_a_visible_window():
    class DeadDriver(FakeDriver):
        def find_elements(self, _by, value):
            raise RuntimeError("Message: \nStacktrace:\n0 chromedriver 123\n")

    hidden = DeadDriver(fields={}, url=IDP_URL)
    visible = FakeDriver(fields={}, url=LCR_URL)
    api = _api(hidden)

    def relaunch(target, *, headless: bool):
        assert headless is False
        target.driver = visible

    sign_in(
        api,
        "ada@example.com",
        PASSWORD,
        headless=True,
        relaunch=relaunch,
        field_timeout=0,
        manual_timeout=0,
        settle_seconds=0,
        poll_interval=0,
    )
    assert api.driver is visible
    assert api.session.cookies.values == [("sid", "fake-cookie")]


def test_visible_failure_does_not_relaunch(caplog):
    driver = FakeDriver(fields={}, url=IDP_URL)
    api = _api(driver)
    with pytest.raises(LcrLoginError, match="LCR home page after sign-in"):
        sign_in(
            api,
            "ada@example.com",
            PASSWORD,
            headless=False,
            relaunch=_noop_relaunch,
            field_timeout=0,
            manual_timeout=0,
            settle_seconds=0,
            poll_interval=0,
        )
    assert PASSWORD not in caplog.text


def test_headless_flag_and_manual_timeout():
    assert headless_requested({"LCR_HEADLESS": "0"}) is False
    assert headless_requested({"LCR_HEADLESS": "false"}) is False
    assert headless_requested({"LCR_HEADLESS": "1"}) is True
    assert headless_requested({}) is True
    assert manual_login_timeout({"LCR_MANUAL_LOGIN_TIMEOUT": "90"}) == 90
    assert manual_login_timeout({"LCR_MANUAL_LOGIN_TIMEOUT": "nope"}) == 300
    assert manual_login_timeout({"LCR_MANUAL_LOGIN_TIMEOUT": "5"}) == 30


def test_set_headless_removes_library_default():
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    _set_headless(options, False)
    assert "--headless=new" not in options.arguments
    assert "--no-sandbox" in options.arguments
    _set_headless(options, True)
    assert "--headless=new" in options.arguments


def test_python_39_is_supported_and_older_is_rejected():
    assert python_requirement_message((3, 9, 0)) is None
    assert python_requirement_message((3, 12, 3)) is None
    message = python_requirement_message((3, 8, 18))
    assert message is not None
    assert "3.9" in message
    assert "3.8.18" in message
