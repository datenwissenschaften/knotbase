"""Extract a small, safe visual layout snapshot from a rendered page."""

from __future__ import annotations

import re


_COLOR_RE = re.compile(r"#[0-9a-f]{3,8}\b|rgba?\([^)]*\)", re.IGNORECASE)
_FONT_RE = re.compile(r"^[a-zA-Z0-9 ,.'\"_-]{1,180}$")
_RADIUS_RE = re.compile(r"^[0-9]+(?:\.[0-9]+)?(?:px|rem|em|%)$")


def _normalize_color(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    if value.startswith("#"):
        value = value.lower()
        if len(value) in (4, 5):
            value = "#" + "".join(char * 2 for char in value[1:])
        if len(value) == 9 and value[-2:] != "ff":
            return None
        return value[:7] if len(value) == 9 else value
    match = re.fullmatch(
        r"rgba?\(\s*(\d+)\s*(?:,\s*|\s+)(\d+)\s*(?:,\s*|\s+)(\d+)"
        r"(?:\s*(?:,|/)\s*([\d.]+%?))?\s*\)",
        value,
        re.IGNORECASE,
    )
    if not match:
        return None
    alpha = match.group(4)
    if alpha:
        alpha_value = float(alpha[:-1]) / 100 if alpha.endswith("%") else float(alpha)
        # A translucent color cannot safely describe the widget's opaque theme.
        if not 0 <= alpha_value <= 1 or alpha_value < 1:
            return None
    channels = [max(0, min(255, int(match.group(index)))) for index in range(1, 4)]
    return "#" + "".join(f"{channel:02x}" for channel in channels)


def _blocks(css: str) -> list[tuple[str, str]]:
    return [(match.group(1).strip().lower(), match.group(2)) for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", css)]


def _declarations(body: str) -> dict[str, str]:
    return {
        name.lower(): value.strip()
        for name, value in re.findall(r"([a-z][a-z-]*)\s*:\s*([^;]+)", body, re.IGNORECASE)
    }


def _property(blocks: list[tuple[str, str]], selectors: str, name: str) -> str | None:
    selector_re = re.compile(selectors, re.IGNORECASE)
    for selector, body in blocks:
        if selector_re.search(selector):
            value = _declarations(body).get(name)
            if value:
                return value
    return None


def _property_values(blocks: list[tuple[str, str]], selectors: str, name: str) -> list[str]:
    selector_re = re.compile(selectors, re.IGNORECASE)
    values = []
    for selector, body in blocks:
        if not selector_re.search(selector):
            continue
        value = _declarations(body).get(name)
        if value:
            values.append(value)
    return values


def _color_values(blocks: list[tuple[str, str]], selectors: str, names: tuple[str, ...]) -> list[str]:
    colors = []
    for name in names:
        for value in _property_values(blocks, selectors, name):
            match = _COLOR_RE.search(value)
            color = _normalize_color(match.group(0) if match else value)
            if color and color not in colors:
                colors.append(color)
    return colors


def _color_property(blocks: list[tuple[str, str]], selectors: str, names: tuple[str, ...]) -> str | None:
    return next(iter(_color_values(blocks, selectors, names)), None)


def _color_luminance(color: str) -> float:
    channels = [int(channel, 16) / 255 for channel in re.findall(r"..", color[1:])]
    channels = [channel / 12.92 if channel <= 0.03928 else ((channel + 0.055) / 1.055) ** 2.4 for channel in channels]
    return sum(channel * weight for channel, weight in zip(channels, (0.2126, 0.7152, 0.0722)))


def _contrast_ratio(first: str, second: str) -> float:
    brightest = max(_color_luminance(first), _color_luminance(second))
    darkest = min(_color_luminance(first), _color_luminance(second))
    return (brightest + 0.05) / (darkest + 0.05)


def _usable_accent(candidates: list[str], background: str | None) -> str | None:
    for candidate in candidates:
        if not background or _contrast_ratio(candidate, background) >= 1.5:
            return candidate
    return None


def normalize_layout(values: object) -> dict[str, str]:
    """Keep only the small, safe visual snapshot accepted by the widget."""
    if not isinstance(values, dict):
        return {}

    layout = {}
    for key, value in values.items():
        if not isinstance(value, str) or not value.strip():
            continue
        value = value.strip()
        if key in ("backgroundColor", "textColor", "accentColor"):
            match = _COLOR_RE.search(value)
            color = _normalize_color(match.group(0) if match else value)
            if color:
                layout[key] = color
        elif key == "fontFamily" and _FONT_RE.fullmatch(value):
            layout[key] = value
        elif key == "borderRadius":
            radius = value.split()[0]
            if _RADIUS_RE.fullmatch(radius):
                layout[key] = radius
    return layout


def extract_layout(html: str) -> dict[str, str]:
    """Return only layout values safe to send to the public widget."""
    if not isinstance(html, str) or not html:
        return {}

    styles = " ".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.IGNORECASE | re.DOTALL))
    inline_styles = " ".join(match[1] for match in re.findall(r"\bstyle\s*=\s*(['\"])(.*?)\1", html, re.IGNORECASE | re.DOTALL))
    css = f"{styles} {inline_styles}"
    blocks = _blocks(css)
    variables = dict(re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;]+)", css, re.IGNORECASE))

    background = _color_property(blocks, r"(?:^|[ ,])(?:html|body|:root)(?:$|[ ,:#.])", ("background-color", "background"))
    text = _color_property(blocks, r"(?:^|[ ,])(?:html|body|:root)(?:$|[ ,:#.])", ("color",))
    # background and text are pulled from independent CSS rules (e.g. a dark-mode override
    # only touching one of them), so the pair isn't guaranteed to be legible together —
    # drop text rather than risk shipping white-on-white to the widget.
    if background and text and _contrast_ratio(background, text) < 2.5:
        text = None
    variable_accents = []
    for key, value in variables.items():
        if not re.search(r"(?:primary|brand|accent|main).*?(?:color)?$", key):
            continue
        match = _COLOR_RE.search(value)
        color = _normalize_color(match.group(0) if match else value)
        if color and color not in variable_accents:
            variable_accents.append(color)
    control_selector = r"(?:button|a|\.btn|\.button|\[class[^]]*(?:btn|button))"
    control_backgrounds = _color_values(blocks, control_selector, ("background-color", "background"))
    control_colors = _color_values(blocks, control_selector, ("color",))
    accent = _usable_accent(variable_accents, background)
    accent = accent or _usable_accent(control_backgrounds, background)
    accent = accent or _usable_accent(control_colors, background)
    font_family = _property(blocks, r"(?:^|[ ,])(?:html|body|:root)(?:$|[ ,:#.])", "font-family")
    if not font_family or not _FONT_RE.fullmatch(font_family.strip()):
        font_family = None
    border_radius = _property(blocks, r"(?:button|input|textarea|\.btn|\.button|\.card|\.container)", "border-radius")
    if border_radius:
        border_radius = border_radius.split()[0]
        if not _RADIUS_RE.fullmatch(border_radius):
            border_radius = None

    return normalize_layout({
        "backgroundColor": background,
        "textColor": text,
        "accentColor": accent,
        "fontFamily": font_family.strip() if font_family else None,
        "borderRadius": border_radius,
    })
