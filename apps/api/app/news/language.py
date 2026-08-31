"""Language detection is pluggable. Default: script heuristics, English tokenization."""

from __future__ import annotations

import re
from collections.abc import Callable

DetectFn = Callable[[str], str]

_ARABIC = re.compile(r"[\u0600-\u06FF]")
_CYRILLIC = re.compile(r"[\u0400-\u04FF]")
_PERSIAN_EXTRA = re.compile(r"[\u06A9\u06AF\u067E\u0686\u0698]")  # ک گ پ چ ژ
_CJK = re.compile(r"[\u4E00-\u9FFF]")
_TOKEN = re.compile(r"[A-Za-z0-9_]+|[\u0600-\u06FF]+|[\u0400-\u04FF]+", re.UNICODE)

EN_STOP = frozenset(
    "a an the and or of to for in on at by from with as is was are were be been "
    "this that it its their his her not no after over into about than then".split()
)


def detect_language(text: str) -> str:
    if not text:
        return "und"
    if _PERSIAN_EXTRA.search(text) or (_ARABIC.search(text) and _PERSIAN_EXTRA.search(text)):
        return "fa"
    if _ARABIC.search(text):
        return "ar"
    if _CYRILLIC.search(text):
        return "ru"
    if _CJK.search(text):
        return "zh"
    return "en"


_DETECT: DetectFn = detect_language


def set_language_detector(fn: DetectFn) -> None:
    global _DETECT
    _DETECT = fn


def language_of(text: str) -> str:
    return _DETECT(text)


def tokenize(text: str, lang: str | None = None) -> list[str]:
    raw = (text or "").lower()
    lang = lang or language_of(raw)
    toks = [t for t in _TOKEN.findall(raw) if t]
    if lang == "en":
        toks = [t for t in toks if t not in EN_STOP and len(t) > 1]
    return toks


def normalize_title(text: str) -> str:
    return " ".join(tokenize(text))
