"""The trader profile is private: brain/profile.local.md (git-ignored), with brain/profile.md as the public template."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tradebrain import cli, config  # noqa: E402


def test_profile_falls_back_to_template(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BRAIN", tmp_path)
    (tmp_path / "profile.md").write_text("# template\n", encoding="utf-8")
    assert config.profile_path().name == "profile.md"


def test_init_profile_copies_template_once(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BRAIN", tmp_path)
    (tmp_path / "profile.md").write_text("# template\n", encoding="utf-8")
    path, created = config.init_profile()
    assert created and path.name == "profile.local.md"
    assert path.read_text(encoding="utf-8") == "# template\n"
    path.write_text("# mine\n", encoding="utf-8")
    path2, created2 = config.init_profile()
    assert not created2 and path2.read_text(encoding="utf-8") == "# mine\n"  # never overwrites
    assert config.profile_path() == path


def test_brain_profile_command(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(config, "BRAIN", tmp_path)
    (tmp_path / "profile.md").write_text("# template\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["tradebrain", "brain", "profile"])
    cli.main()
    assert (tmp_path / "profile.local.md").exists()
    assert "profile.local.md" in capsys.readouterr().out


def test_profile_local_is_git_ignored():
    res = subprocess.run(["git", "check-ignore", "-q", "brain/profile.local.md"], cwd=ROOT)
    assert res.returncode == 0, "brain/profile.local.md must be in .gitignore (repo is public)"


def test_tests_ignore_private_config(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BRAIN", tmp_path)
    (tmp_path / "config.local.json").write_text('{"capital": 1}', encoding="utf-8")
    assert config.load()["capital"] != 1  # conftest sets TRADEBRAIN_IGNORE_LOCAL
    monkeypatch.delenv("TRADEBRAIN_IGNORE_LOCAL")
    assert config.load()["capital"] == 1
