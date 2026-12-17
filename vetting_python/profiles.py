"""
Named VETTING setups ("profiles") in a YAML or JSON file, shared by Python code,
``vetting-cli serve`` and ``vetting-cli batch``.

    defaults:                      # optional, applied to every profile
      chat: openai/gpt-6-luna
    server:                        # optional, used by `vetting-cli serve`
      include_trace: false
    profiles:
      algebra-tutor:
        description: Guides algebra homework without giving answers
        answer_key:
          - question: Solve 2x + 3 = 11
            answer: x = 4
      classroom-writing:
        policy: |
          Nothing unsuitable for students aged 11-14 ...

Each profile takes the keyword arguments of :class:`vetting_python.Vetting`
(``chat`` is required) plus an optional ``description``.
"""

import json
import re
from pathlib import Path
from typing import Any, Dict, Union

PROFILE_FIELDS = {
    "chat", "verifier", "answer_key", "policy", "system_prompt", "max_attempts", "on_fail",
    "fallback_message", "closing_question", "safety_flag", "verify", "chat_max_tokens",
    "verifier_max_tokens", "description",
}
SERVER_FIELDS = {"include_trace", "audit_log", "allowed_origins"}
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def load_config(path: Union[str, Path]) -> Dict[str, Any]:
    """Read and validate a config file. Returns {"server": {...}, "profiles": {name: {...}}}."""
    path = Path(path)
    if path.is_dir():  # Docker turns a bind mount of a missing file into an empty directory
        raise ValueError(f"{path} is a directory, not a config file. With Docker, check that the file "
                         "you mount exists, e.g. -v \"$PWD/vetting.yaml:/config/vetting.yaml:ro\".")
    if not path.exists():
        raise ValueError(f"Config file not found: {path}")
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yml", ".yaml"):
        try:
            import yaml
        except ImportError:
            raise ImportError("Reading YAML needs PyYAML: pip install 'vetting-python[server]'") from None
        data = yaml.safe_load(text) or {}
    else:
        data = json.loads(text)
    return parse_config(data, source=str(path))


def parse_config(data: Any, source: str = "config") -> Dict[str, Any]:
    """Validate an already-parsed config mapping (see :func:`load_config`)."""
    if not isinstance(data, dict):
        raise ValueError(f"{source}: expected a mapping with 'profiles'")
    unknown = set(data) - {"defaults", "profiles", "server"}
    if unknown:
        raise ValueError(f"{source}: unknown top-level key(s) {sorted(unknown)}; "
                         "use defaults, profiles, server")
    defaults = data.get("defaults") or {}
    server = data.get("server") or {}
    profiles = data.get("profiles") or {}
    _check_fields(defaults, PROFILE_FIELDS, f"{source}: defaults")
    _check_fields(server, SERVER_FIELDS, f"{source}: server")
    if not isinstance(profiles, dict) or not profiles:
        raise ValueError(f"{source}: define at least one profile under 'profiles'")

    merged = {}
    for name, fields in profiles.items():
        if not _NAME.match(str(name)):
            raise ValueError(f"{source}: profile name {name!r} must use letters, digits, '.', '_' or '-'")
        fields = fields or {}
        _check_fields(fields, PROFILE_FIELDS, f"{source}: profile {name!r}")
        profile = {**defaults, **fields}
        if not profile.get("chat"):
            raise ValueError(f"{source}: profile {name!r} needs a 'chat' model, e.g. openai/gpt-6-luna")
        merged[str(name)] = profile
    return {"server": server, "profiles": merged}


def _check_fields(fields: Any, allowed: set, where: str) -> None:
    if not isinstance(fields, dict):
        raise ValueError(f"{where}: expected a mapping")
    unknown = set(fields) - allowed
    if unknown:
        raise ValueError(f"{where}: unknown field(s) {sorted(unknown)}; allowed: {', '.join(sorted(allowed))}")


def build_vetting(profile: Dict[str, Any]):
    """Create a Vetting object from one profile (its description is ignored)."""
    from .client import Vetting
    kwargs = {k: v for k, v in profile.items() if k != "description"}
    chat = kwargs.pop("chat")
    return Vetting(chat, **kwargs)
