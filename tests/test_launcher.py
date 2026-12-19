"""Launcher checks that never sign in to LCR. Fake files only."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
COMMAND = REPO_ROOT / "Run Primary Birthdays.command"
BAT = REPO_ROOT / "Run Primary Birthdays.bat"
PLACEHOLDER_ENV = (
    "LCR_USERNAME=your@email.com\n"
    "LCR_PASSWORD=your-church-account-password\n"
    "LCR_UNIT=123456\n"
)
FILLED_FAKE_ENV = (
    "LCR_USERNAME=fake-leader@example.com\n"
    "LCR_PASSWORD=fake-password-not-real\n"
    "LCR_UNIT=999999\n"
)


def _copy_launcher_tree(tmp_path: Path, *, include_requirements: bool = True) -> Path:
    work = tmp_path / "primary-birthdays"
    work.mkdir()
    shutil.copy2(COMMAND, work / COMMAND.name)
    (work / COMMAND.name).chmod(0o755)
    shutil.copy2(REPO_ROOT / ".env.example", work / ".env.example")
    if include_requirements:
        shutil.copy2(REPO_ROOT / "requirements.txt", work / "requirements.txt")
    stub = work / "main.py"
    stub.write_text(
        "from pathlib import Path\n"
        "Path('MAIN_PY_RAN').write_text('ran', encoding='utf-8')\n"
        "raise SystemExit('launcher should have stopped before main.py')\n",
        encoding="utf-8",
    )
    return work


def _run_command(work: Path, *, cwd: Path | None = None, timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(work / COMMAND.name)],
        cwd=str(cwd or work.parent),
        input="\n",
        capture_output=True,
        text=True,
        timeout=timeout,
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )


def test_command_file_is_executable_with_lf_endings():
    mode = COMMAND.stat().st_mode
    assert mode & stat.S_IXUSR
    data = COMMAND.read_bytes()
    assert b"\r\n" not in data
    assert data.startswith(b"#!/bin/bash\n")


def test_bat_file_uses_crlf_endings():
    data = BAT.read_bytes()
    assert b"\r\n" in data
    assert b"\n" in data.replace(b"\r\n", b"") or data.endswith(b"\r\n")
    assert b"\r\n" == data[data.index(b"\n") - 1 : data.index(b"\n") + 1]


def test_missing_env_is_copied_and_launcher_stops_before_login(tmp_path: Path):
    work = _copy_launcher_tree(tmp_path, include_requirements=False)
    # Skip first-run installs: pretend the virtualenv already exists and is ready.
    venv_bin = work / ".venv" / "bin"
    venv_bin.mkdir(parents=True)
    python = shutil.which("python3")
    assert python
    fake_python = venv_bin / "python"
    fake_python.write_text(
        "#!/bin/bash\n"
        'if [ "$1" = "-c" ]; then exit 0; fi\n'
        'echo "venv python should not run main.py" >&2\n'
        "exit 99\n",
        encoding="utf-8",
    )
    fake_python.chmod(0o755)

    result = _run_command(work)

    assert result.returncode == 1
    assert (work / ".env").is_file()
    copied = (work / ".env").read_text(encoding="utf-8")
    assert "your@email.com" in copied
    combined = result.stdout + result.stderr
    assert "Church Account" in combined
    assert "LCR_USERNAME" in combined
    assert "LCR_PASSWORD" in combined
    assert "LCR_UNIT" in combined
    assert "Press any key to close this window." in combined
    assert not (work / "MAIN_PY_RAN").exists()
    assert "venv python should not run main.py" not in combined


def test_placeholder_env_stops_before_login(tmp_path: Path):
    work = _copy_launcher_tree(tmp_path, include_requirements=False)
    (work / ".env").write_text(PLACEHOLDER_ENV, encoding="utf-8")
    venv_bin = work / ".venv" / "bin"
    venv_bin.mkdir(parents=True)
    fake_python = venv_bin / "python"
    fake_python.write_text(
        "#!/bin/bash\n"
        'if [ "$1" = "-c" ]; then exit 0; fi\n'
        'echo "venv python should not run main.py" >&2\n'
        "exit 99\n",
        encoding="utf-8",
    )
    fake_python.chmod(0o755)

    result = _run_command(work, cwd=tmp_path)

    assert result.returncode == 1
    combined = result.stdout + result.stderr
    assert "your@email.com" in combined
    assert "Press any key to close this window." in combined
    assert not (work / "MAIN_PY_RAN").exists()


def test_launcher_cds_into_its_own_folder(tmp_path: Path):
    work = _copy_launcher_tree(tmp_path, include_requirements=False)
    (work / ".env").write_text(PLACEHOLDER_ENV, encoding="utf-8")
    venv_bin = work / ".venv" / "bin"
    venv_bin.mkdir(parents=True)
    fake_python = venv_bin / "python"
    fake_python.write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")
    fake_python.chmod(0o755)

    other = tmp_path / "elsewhere"
    other.mkdir()
    result = _run_command(work, cwd=other)

    assert result.returncode == 1
    assert (work / ".env").read_text(encoding="utf-8") == PLACEHOLDER_ENV
    assert not (other / ".env").exists()
    assert "Press any key to close this window." in (result.stdout + result.stderr)


@pytest.mark.skipif(shutil.which("python3") is None, reason="python3 is required")
def test_first_run_creates_venv_and_stops_before_login(tmp_path: Path):
    work = _copy_launcher_tree(tmp_path, include_requirements=True)
    assert not (work / ".venv").exists()
    assert not (work / ".env").exists()

    result = _run_command(work, timeout=180)

    combined = result.stdout + result.stderr
    assert result.returncode == 1, combined
    assert (work / ".venv" / "bin" / "python").exists()
    assert (work / ".env").is_file()
    assert "Church Account" in combined
    assert "Press any key to close this window." in combined
    assert not (work / "MAIN_PY_RAN").exists()
    # Fake filled credentials are unused; this path must stop on placeholders.
    assert "fake-leader@example.com" not in combined


def test_filled_fake_env_is_not_treated_as_placeholder(tmp_path: Path):
    """A non-placeholder .env should get past the setup message.

    The stub main.py still prevents any LCR sign-in.
    """
    work = _copy_launcher_tree(tmp_path, include_requirements=False)
    (work / ".env").write_text(FILLED_FAKE_ENV, encoding="utf-8")
    venv_bin = work / ".venv" / "bin"
    venv_bin.mkdir(parents=True)
    fake_python = venv_bin / "python"
    fake_python.write_text(
        "#!/bin/bash\n"
        'if [ "$1" = "-c" ]; then exit 0; fi\n'
        'if [ -n "$1" ] && [ "$(basename "$1")" = "main.py" ]; then\n'
        '  echo ran > MAIN_PY_RAN\n'
        "  exit 1\n"
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    fake_python.chmod(0o755)

    result = _run_command(work)
    combined = result.stdout + result.stderr

    # Chrome may or may not be present; either way main.py is a stub and
    # placeholder text must not be treated as still needing setup.
    assert "replace your@email.com" not in combined
    if (work / "MAIN_PY_RAN").exists():
        assert result.returncode == 1
        assert "Press any key to close this window." in combined
    else:
        # Stopped at the Chrome check on a machine without Chrome.
        assert "Chrome" in combined
        assert result.returncode == 1
