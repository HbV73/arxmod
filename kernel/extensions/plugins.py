"""Load only explicitly selected, trusted Python distributions."""

from importlib.metadata import entry_points

from kernel.modules.registry import Module


def installed(names: list[str]) -> list[Module]:
    if not names:
        return []
    entries = entry_points(group="arxmod.extensions")
    result = []
    for name in names:
        matches = [entry for entry in entries if entry.name == name]
        if len(matches) != 1:
            raise ValueError(f"Missing or ambiguous extension: {name}")
        spec = matches[0].load()
        if not isinstance(spec, Module) or spec.name != name:
            raise ValueError(f"Invalid extension: {name}")
        result.append(spec)
    return result
