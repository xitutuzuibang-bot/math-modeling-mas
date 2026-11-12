"""Shared sRGB palette and figure encoding checks (not an accessibility audit)."""
import math
import re


def interpolate_rgb(anchors, t):
    if len(anchors) < 2 or not isinstance(t, (int, float)) or not math.isfinite(t) or not 0 <= t <= 1:
        raise ValueError('at least two anchors and finite t in [0,1] required')
    if any(not isinstance(c, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', c) for c in anchors):
        raise ValueError('anchors must be #RRGGBB')
    x = t * (len(anchors) - 1)
    i = min(int(x), len(anchors) - 2)
    f = x - i
    a, b = ([int(c[j:j+2], 16) / 255 for j in (1, 3, 5)] for c in anchors[i:i+2])
    return [u + f * (v-u) for u, v in zip(a, b)]


def build_palette(anchors, size=256):
    if not isinstance(size, int) or isinstance(size, bool) or size < 2:
        raise ValueError('size must be an integer >= 2')
    return [interpolate_rgb(anchors, j / (size - 1)) for j in range(size)]


def check_figure_palette(manifest, palette):
    errors = []
    figures = manifest.get('figures', [manifest])
    groups = {}
    for n, f in enumerate(figures):
        label = f.get('id', str(n))
        def err(message): errors.append(f'{label}: {message}')
        for key in ('palette_id', 'norm', 'vmin', 'vmax', 'center', 'missing_encoding', 'encoding_kind'):
            if key not in f: err(f'missing {key}')
        lo, hi = f.get('vmin'), f.get('vmax')
        numeric = all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in (lo, hi))
        if not numeric or lo >= hi: err('invalid color limits')
        missing = str(f.get('missing_encoding', '')).strip().lower()
        if missing in ('', 'zero', '0', 'none', 'black', '#000000'): err('missing values must be distinct from zero')
        kind = f.get('encoding_kind')
        if numeric and lo < 0:
            center = f.get('center')
            centered = kind == 'diverging' and isinstance(center, (int, float)) and math.isfinite(center) and lo < center < hi and center == 0
            absolute = kind == 'absolute' and 'absolute' in str(f.get('quantity', '')).lower()
            if not (centered or absolute): err('signed values require zero-centered diverging encoding or explicitly labeled absolute quantity')
        if kind == 'categorical':
            colors = f.get('line_colors', [])
            for c in colors:
                try:
                    rgb = [int(c[j:j+2], 16)/255 for j in (1,3,5)] if re.fullmatch(r'#[0-9a-fA-F]{6}', c) else []
                    lum = sum(w*(v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4) for v,w in zip(rgb,(.2126,.7152,.0722))) if rgb else 0
                except (TypeError, ValueError): lum = 0
                if lum > .5 and not f.get('redundant_encoding'): err('light categorical line needs an alternative encoding')
        group = f.get('comparison_group')
        if group:
            signature = (f.get('norm'), lo, hi, f.get('center'), f.get('units'), f.get('palette_id'))
            if group in groups and groups[group] != signature: err('comparison limits, units or mapping differ')
            groups[group] = signature
    return {'passed': not errors, 'errors': errors, 'accessibility_certified': False}
