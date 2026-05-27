import os
import pwd
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOGIN_HOME = Path(pwd.getpwuid(os.getuid()).pw_dir)


def run_script_help(script_name: str, fake_home: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["HOME"] = str(fake_home)
    return subprocess.run(
        [str(ROOT / "scripts" / script_name), "--help"],
        cwd=ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )


def test_boss_installer_default_profile_uses_login_home_when_home_is_sandboxed(tmp_path):
    fake_home = tmp_path / "sandboxed-hermes-home"
    fake_home.mkdir()

    result = run_script_help("install-boss-mac.sh", fake_home)

    assert result.returncode == 0
    assert f"default: {LOGIN_HOME / '.hermes-gjarvis-boss'}" in result.stdout
    assert str(fake_home / ".hermes-gjarvis-boss") not in result.stdout


def test_gjarvis_doctor_default_profile_uses_login_home_when_home_is_sandboxed(tmp_path):
    fake_home = tmp_path / "sandboxed-hermes-home"
    fake_home.mkdir()

    result = run_script_help("gjarvis-doctor.sh", fake_home)

    assert result.returncode == 0
    assert f"default: {LOGIN_HOME / '.hermes-gjarvis-boss'}" in result.stdout
    assert str(fake_home / ".hermes-gjarvis-boss") not in result.stdout
