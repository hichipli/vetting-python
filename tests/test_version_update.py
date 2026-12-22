"""Keep the release helper from rewriting tool compatibility settings."""

import runpy
from pathlib import Path


def test_bump_only_package_version(tmp_path):
    root = Path(__file__).resolve().parents[1]
    update = runpy.run_path(str(root / "scripts/update_version.py"))["update_version_in_file"]
    path = tmp_path / "pyproject.toml"
    original = (root / path.name).read_text(encoding="utf-8")
    path.write_text(original, encoding="utf-8")
    from vetting_python import __version__
    update(path, __version__, "9.9.9")
    assert path.read_text(encoding="utf-8") == original.replace(
        f'\nversion = "{__version__}"', '\nversion = "9.9.9"')
