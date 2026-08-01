# cdx

Enhanced `cd` with auto-mkdir for absolute (`/...`) and home-relative (`~/...`) paths.

When the target doesn't exist, `cdx` auto-creates the missing directories:

- missing ≤ `AUTO_THRESHOLD` (default `2`) levels → created silently
- more than that → prompts `y/N`

A target counts as "existing" when it's on disk **or** zoxide has a match for
it (`zoxide query -l` returns non-empty; zoxide only returns directories that
still exist on disk). So `cdx` won't auto-create a near-duplicate of a
directory zoxide already knows — the shell's `cd` to the literal path fails
instead. If zoxide isn't installed, cdx falls back to plain filesystem checks.

Relative paths are **not** auto-created by default (flip `AUTO_CREATE_RELATIVE`
in `cdx/__init__.py` to enable).

## Install

```bash
uv tool install .
```

## Shell wrapper

`cdx` only resolves/prints the target (and mkdirs it) — it can't change your
shell's cwd by itself. Add this function to `~/.zshrc` / `~/.bashrc`:

```bash
cdx() {
    local __cdx_target
    __cdx_target="$(command cdx "$@")" && {
        [[ "${1:-}" == "-" ]] && echo "$__cdx_target"
        builtin cd "$__cdx_target"
    }
}
```

Then `cdx ~/foo/bar` works like `cd`, but creates missing directories on the way.
