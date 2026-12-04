"""Read-only inspector: keep screenshot/hierarchy coherent across Android transitions."""
from dataclasses import dataclass
import time
from PIL import ImageChops


def same_frame(a, b):
    return a is not None and b is not None and a.size == b.size and ImageChops.difference(a, b).getbbox() is None


@dataclass
class Capture:
    image: object
    hierarchy: object
    timestamp: float
    note: str = ''


def inspect_snapshot(device):
    before = device.screen()
    hierarchy = device.tree(inspector=True)
    after = device.screen()
    stable = same_frame(before, after)
    return Capture(after, hierarchy if stable else None, time.monotonic(), '' if stable else 'Ecrã mudou durante a leitura; a repetir hierarquia.')


def preferred_hit(hits):
    # hits() already sorts by area/depth. A child ID takes precedence over an
    # unrelated broad clickable ancestor; a parent ID is used when the child lacks one.
    return next((n for n in hits if n.attrs.get('resource-id')),hits[0] if hits else None)
