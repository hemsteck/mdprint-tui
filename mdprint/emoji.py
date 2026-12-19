"""A compact offline GitHub emoji-shortcode map for print output."""
from __future__ import annotations

import re

SHORTCODES = {
    "smile": "😄", "smiley": "😃", "grin": "😁", "joy": "😂", "rofl": "🤣",
    "wink": "😉", "blush": "😊", "heart_eyes": "😍", "sunglasses": "😎",
    "thinking": "🤔", "neutral_face": "😐", "slight_smile": "🙂", "sob": "😭",
    "cry": "😢", "angry": "😠", "confused": "😕", "yum": "😋", "sleeping": "😴",
    "heart": "❤️", "broken_heart": "💔", "thumbsup": "👍", "+1": "👍",
    "thumbsdown": "👎", "-1": "👎", "wave": "👋", "clap": "👏", "pray": "🙏",
    "muscle": "💪", "ok_hand": "👌", "v": "✌️", "crossed_fingers": "🤞",
    "point_right": "👉", "point_left": "👈", "point_up": "☝️", "point_down": "👇",
    "eyes": "👀", "fire": "🔥", "star": "⭐", "sparkles": "✨", "zap": "⚡",
    "sunny": "☀️", "cloud": "☁️", "umbrella": "☔", "snowflake": "❄️",
    "warning": "⚠️", "white_check_mark": "✅", "x": "❌", "heavy_check_mark": "✔️",
    "question": "❓", "exclamation": "❗", "heavy_plus_sign": "➕",
    "heavy_minus_sign": "➖", "bulb": "💡", "memo": "📝", "book": "📖",
    "books": "📚", "link": "🔗", "lock": "🔒", "unlock": "🔓", "key": "🔑",
    "mag": "🔍", "tada": "🎉", "rocket": "🚀", "bug": "🐛", "wrench": "🔧",
    "hammer": "🔨", "gear": "⚙️", "package": "📦", "calendar": "📆", "clock1": "🕐",
    "email": "✉️", "phone": "📞", "computer": "💻", "file_folder": "📁",
    "open_file_folder": "📂", "pushpin": "📌", "paperclip": "📎", "scissors": "✂️",
    "pencil": "✏️", "bar_chart": "📊", "chart_with_upwards_trend": "📈",
    "coffee": "☕", "pizza": "🍕", "checkered_flag": "🏁", "arrow_right": "➡️",
    "arrow_left": "⬅️", "arrow_up": "⬆️", "arrow_down": "⬇️", "information_source": "ℹ️",
    "recycle": "♻️", "construction": "🚧", "test_tube": "🧪", "dna": "🧬",
    "microscope": "🔬", "telescope": "🔭", "wastebasket": "🗑️", "speech_balloon": "💬",
}

_SHORTCODE = r":([a-z0-9_+\-]+):"


def lookup(name: str) -> str | None:
    return SHORTCODES.get(str(name).lower())


def emoji_plugin(parser, stats) -> None:
    """Register an inline rule so shortcodes inside code spans/fences stay literal."""
    pattern = re.compile(_SHORTCODE, re.IGNORECASE)

    def rule(state, silent: bool):
        match = pattern.match(state.src, state.pos)
        if not match:
            return False
        # longest match first: a longer known name may share a prefix
        glyph = lookup(match.group(1))
        if glyph is None:
            return False
        if not silent:
            token = state.push("mdp_emoji", "", 0)
            token.content = glyph
        state.pos = match.end()
        if not silent:
            stats.emojis += 1
        return True

    def render(_self, tokens, idx, _options, _env):
        return tokens[idx].content

    parser.inline.ruler.before("link", "mdp_emoji", rule)
    parser.add_render_rule("mdp_emoji", render)
