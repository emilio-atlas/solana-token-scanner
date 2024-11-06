"""
Shared message formatting for Telegram chat bubbles.

- force_full_width: pad the final line so the bubble stretches edge-to-edge on mobile.
- full_width_divider: horizontal divider lines (— — — — —) padded to full width.
- code_html / code_markdown_v2: monospace wrappers for data (Market Cap, Liquidity, etc.).
"""

import re
from typing import Literal

# Padding: 20–25+ chars so the last line fills the bubble width on mobile.
# Telegram may collapse or trim trailing spaces in captions; Braille blank (\u2800) often survives.
FULL_WIDTH_PADDING_LENGTH = 22
# Use more padding for captions so the bubble visibly stretches edge-to-edge
CAPTION_PADDING_LENGTH = 38
CAPTION_DIVIDER_REPEAT = 12
PADDING_CHAR_NBSP = "\u00A0"   # Non-Breaking Space
PADDING_CHAR_BRAILLE = "\u2800"  # Braille Pattern Blank (invisible but takes width)

# Mobile-first: high-contrast divider between data points (visible on low brightness).
# Use • (bullet) instead of | so data doesn't bleed together on narrow screens.
MOBILE_DATA_DIVIDER = " • "

# Telegram caption hard limit (bytes/characters). Never exceed.
TELEGRAM_CAPTION_LIMIT = 1024
# Reserve: suffix "… @KeroScanner" + padding + closers we may add (</a></code></b></i> = 19)
CAPTION_TRUNCATE_RESERVE = (
    len("\n<i>… @KeroScanner</i>") + CAPTION_PADDING_LENGTH + 25  # 25 + 38 + 25 = 88
)


def force_full_width(
    text: str,
    padding_length: int = FULL_WIDTH_PADDING_LENGTH,
    char: Literal["nbsp", "braille"] = "nbsp",
) -> str:
    """
    Append padding to the end of the final line so the chat bubble stretches
    to maximum width on mobile (edge-to-edge).

    Uses Non-Breaking Spaces (\\u00A0) or Braille Blank (\\u2800) so the line
    doesn't wrap and the bubble expands horizontally.
    """
    if not text or not text.strip():
        return text
    pad_char = PADDING_CHAR_NBSP if char == "nbsp" else PADDING_CHAR_BRAILLE
    suffix = pad_char * padding_length
    # Only pad the last line (after the final newline)
    last_newline = text.rfind("\n")
    if last_newline == -1:
        return text.rstrip() + suffix
    return text[: last_newline + 1] + text[last_newline + 1 :].rstrip() + suffix


def full_width_divider(
    separator: str = "— ",
    repeat: int = 8,
    padding_length: int = FULL_WIDTH_PADDING_LENGTH,
    char: Literal["nbsp", "braille"] = "nbsp",
) -> str:
    """
    Return a horizontal anchor line (e.g. — — — — —) padded so it stretches
    from edge to edge on mobile. Use between sections for visual separation.
    """
    pad_char = PADDING_CHAR_NBSP if char == "nbsp" else PADDING_CHAR_BRAILLE
    line = (separator * repeat).rstrip()
    return line + pad_char * padding_length


def full_width_divider_caption() -> str:
    """Divider for photo captions: longer repeat + Braille padding so it stretches on mobile."""
    return full_width_divider(
        separator="— ",
        repeat=CAPTION_DIVIDER_REPEAT,
        padding_length=CAPTION_PADDING_LENGTH,
        char="braille",
    )


def force_full_width_caption(text: str) -> str:
    """Pad the final line of a caption so the bubble stretches; use Braille so Telegram keeps it."""
    return force_full_width(
        text,
        padding_length=CAPTION_PADDING_LENGTH,
        char="braille",
    )


def _close_unclosed_html_tags(html: str) -> str:
    """
    Append closing tags for any still-open tags in html.
    Used after truncation so Telegram never sees unclosed <i>, <b>, <code>, <a>.
    """
    stack: list[str] = []
    i = 0
    while i < len(html):
        if html[i] == "<":
            if i + 1 < len(html) and html[i + 1] == "/":
                # Closing tag: </tagname>
                end = html.find(">", i + 2)
                if end != -1:
                    tag = html[i + 2 : end].strip().split()[0]  # "a" from "</a>"
                    if stack and stack[-1] == tag:
                        stack.pop()
                    i = end + 1
                    continue
            else:
                # Opening tag: <tagname> or <a href="...">
                end = html.find(">", i + 1)
                if end != -1:
                    inner = html[i + 1 : end].strip()
                    tag = inner.split()[0] if inner else ""
                    if tag in ("b", "i", "code", "a"):
                        stack.append(tag)
                    i = end + 1
                    continue
        i += 1
    if not stack:
        return html
    # Close in reverse order (innermost first)
    closers = "".join(f"</{t}>" for t in reversed(stack))
    return html + closers


def truncate_caption_safe(
    text: str,
    max_total: int = TELEGRAM_CAPTION_LIMIT,
    reserve: int = CAPTION_TRUNCATE_RESERVE,
    suffix: str = "\n<i>… @KeroScanner</i>",
) -> str:
    """
    Truncate caption so it never exceeds Telegram's limit and never leaves unclosed HTML tags.
    Closes any open <i>, <b>, <code>, <a> after the cut so parse_entities never fails.
    """
    if not text or len(text) <= max_total - reserve:
        return text
    max_content = max_total - reserve
    if max_content <= 0:
        return suffix.strip()
    cut = text[: max_content + 1]
    last_gt = cut.rfind(">")
    if last_gt >= 0:
        truncated = text[: last_gt + 1]
    else:
        last_space = cut.rfind(" ")
        truncated = text[: last_space] if last_space >= 0 else text[:max_content]
    # Ensure no unclosed tags (truncation can cut after "<i>" and drop "</i>")
    truncated = _close_unclosed_html_tags(truncated)
    return truncated + suffix


def code_html(value: str) -> str:
    """
    Wrap a value in HTML <code> for monospace in Telegram (parse_mode=HTML).
    Escapes & < > so raw values are safe inside HTML.
    """
    if value is None:
        return "<code>—</code>"
    s = str(value)
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f"<code>{s}</code>"


def code_bold_html(value: str) -> str:
    """
    Wrap a value in <b><code>...</code></b> for mobile: monospace gray box + bold weight.
    Use for key numbers so they pop on small screens without relying on link color.
    """
    if value is None:
        return "<b><code>◐</code></b>"
    s = str(value)
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f"<b><code>{s}</code></b>"


def escape_html_attr(value: str) -> str:
    """Escape string for use inside HTML attribute (e.g. href)."""
    if not value:
        return ""
    s = str(value)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def escape_markdown_v2(text: str) -> str:
    """Escape special characters for Telegram MarkdownV2 (for use with backticks)."""
    if not text:
        return ""
    # MarkdownV2: _ * [ ] ( ) ~ ` > # + - = | { } . !
    return re.sub(r"([_*\[\]()~`>#+=|{}.!\-])", r"\\\1", str(text))


def code_markdown_v2(value: str) -> str:
    """
    Wrap a value in MarkdownV2 code (backticks) for monospace alignment.
    Use with parse_mode='MarkdownV2'. Escapes special chars inside the code block.
    """
    if value is None:
        return "`—`"
    return "`" + escape_markdown_v2(str(value)) + "`"
