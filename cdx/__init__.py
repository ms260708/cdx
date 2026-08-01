"""cdx - enhanced cd with auto-mkdir for absolute/~/ paths.

Usage (shell function, add to .zshrc/.bashrc):
    cdx() {
        local __cdx_target
        __cdx_target="$(command cdx "$@")" && {
            [[ "${1:-}" == "-" ]] && echo "$__cdx_target"
            builtin cd "$__cdx_target"
        }
    }

Design notes:
    - auto_create_policy() controls WHICH paths get auto-create behavior.
      Currently only absolute (/...) and home-relative (~/...) paths.
      Expand later to cover relative paths via a config flag.
    - AUTO_THRESHOLD controls how many missing levels are auto-created
      without asking. Levels beyond this trigger a y/N prompt.
    - Existence check: a target counts as existing if it's on disk OR
      zoxide has a match for it (`zoxide query -l` returns non-empty).
      zoxide only returns dirs that still exist on disk, so this mostly
      prevents auto-creating near-duplicates of dirs zoxide knows.
"""

import os
import subprocess
import sys
from pathlib import Path

# ── configurable knobs ──────────────────────────────────────────────

# Missing ≤ this many levels → auto-create silently.
AUTO_THRESHOLD = 2

# Whether relative paths should also get auto-create behavior.
# Flip to True (or wire to a config file/env var) to enable.
AUTO_CREATE_RELATIVE = False


# ── core logic ──────────────────────────────────────────────────────

def _home() -> str:
    return os.environ.get("HOME", "")


def _oldpwd() -> str:
    return os.environ.get("OLDPWD", "")


def _pwd() -> str:
    return os.environ.get("PWD", os.getcwd())


def _zoxide_known(target: str) -> bool:
    """True if zoxide has a match for *target*.

    `zoxide query -l` always exits 0, so existence is judged purely by
    whether stdout is empty. Note zoxide only returns dirs that still
    exist on disk (stale DB entries are filtered out). Returns False
    when zoxide is missing or errors out, so cdx degrades to plain
    filesystem behavior.
    """
    if not target:
        # an empty query matches everything in zoxide's database
        return False
    try:
        result = subprocess.run(
            ["zoxide", "query", "-l", "--", target],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return bool(result.stdout.strip())


def resolve_target(arg: str) -> str:
    """Turn a single cd-style argument into an absolute path."""
    if not arg or arg == "~":
        return _home()

    if arg == "-":
        return _oldpwd()

    # Expand ~ → $HOME
    if arg.startswith("~/"):
        arg = os.path.expanduser(arg)

    # Already absolute
    if arg.startswith("/"):
        return os.path.normpath(arg)

    # Relative
    return os.path.normpath(os.path.join(_pwd(), arg))


def should_auto_create(original_arg: str) -> bool:
    """Decide whether *original_arg* is eligible for auto-mkdir.

    Override or extend this function (or flip AUTO_CREATE_RELATIVE)
    to enable auto-create for relative paths in the future.
    """
    if original_arg.startswith("/") or original_arg.startswith("~"):
        return True
    if AUTO_CREATE_RELATIVE:
        # resolve to absolute, then apply the same logic
        resolved = resolve_target(original_arg)
        return resolved.startswith("/")
    return False


def find_deepest_existing(target: str) -> tuple[str, int]:
    """Return (deepest_existing_parent, count_of_missing_levels).

    Returns ("", 0) when even the root doesn't exist (shouldn't happen
    on a real filesystem but defensive).
    """
    path = Path(target)
    missing: list[str] = []
    current = path

    while current != current.parent:          # walk up to root
        if current.is_dir():
            return str(current), len(missing)
        missing.append(current.name)
        current = current.parent

    # current is now root "/"
    if current.is_dir():
        return str(current), len(missing)

    return "", 0


def mkdir_and_confirm(target: str, missing_count: int) -> bool:
    """Create missing directories, possibly with user confirmation.

    Returns True on success, False if user declined (or on error).
    """
    if missing_count <= AUTO_THRESHOLD:
        # Auto-create silently
        try:
            os.makedirs(target, exist_ok=True)
            return True
        except OSError as exc:
            print(f"cdx: cannot create directory: {exc}", file=sys.stderr)
            return False

    # > threshold → ask
    existing_parent, _ = find_deepest_existing(target)
    print(f"cdx: {target} does not exist", file=sys.stderr)
    print(f"  Existing parent: {existing_parent}", file=sys.stderr)
    sys.stderr.write(f"  Missing {missing_count} levels. Create? [y/N] ")
    sys.stderr.flush()
    try:
        answer = sys.stdin.readline().strip().lower()
    except (EOFError, KeyboardInterrupt):
        print(file=sys.stderr)
        return False

    if answer not in ("y", "yes"):
        return False

    try:
        os.makedirs(target, exist_ok=True)
        return True
    except OSError as exc:
        print(f"cdx: cannot create directory: {exc}", file=sys.stderr)
        return False


# ── entry point ──────────────────────────────────────────────────────

def main() -> None:
    args = sys.argv[1:]

    if len(args) > 1:
        print("cdx: too many arguments", file=sys.stderr)
        sys.exit(1)

    original_arg = args[0] if args else ""
    target = resolve_target(original_arg)

    # ── path exists (on disk or known to zoxide) → done ──
    if os.path.isdir(target) or _zoxide_known(target):
        print(target)
        return

    # ── path does not exist ──
    if not should_auto_create(original_arg):
        # Behave like plain cd: just error out
        print(f"cdx: no such file or directory: {target}", file=sys.stderr)
        sys.exit(1)

    # Eligible for auto-create
    existing_parent, missing_count = find_deepest_existing(target)

    if not existing_parent or missing_count == 0:
        print(f"cdx: no such file or directory: {target}", file=sys.stderr)
        sys.exit(1)

    if mkdir_and_confirm(target, missing_count):
        print(target)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
