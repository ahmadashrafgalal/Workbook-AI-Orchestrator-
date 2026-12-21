"""Text normalisation for lexical (keyword) search, tuned for Arabic + English business documents.

The same function runs on indexed text and on queries, so both sides meet in the same form:

* Arabic orthographic variants are unified (أ/إ/آ → ا, ى → ي, ة → ه), diacritics and tatweel removed.
* Clitic prefixes that the Postgres Arabic stemmer misses (وال، بال، كال، فال، لل) get a stripped twin token.
* Codes such as ``E-1042`` or ``ORB-REG-2024`` get joined (``e1042``) and numeric (``1042``) twins, because the
  Postgres parser splits them into ``e`` and ``-1042``.
"""

from __future__ import annotations

import re
import unicodedata

_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_ALEF = re.compile(r"[إأآٱ]")
_CODE = re.compile(r"\b[A-Za-z]{1,10}(?:[-_/][A-Za-z0-9]{1,10})+\b")
_ARABIC_WORD = re.compile(r"[ء-ي]{4,}")
_PREFIXES = ("وال", "بال", "كال", "فال", "لل")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# Words that carry no search signal in questions (MSA, Egyptian colloquial, English).
STOPWORDS = frozenset(
    [
        "في",
        "من",
        "الى",
        "إلى",
        "على",
        "عن",
        "مع",
        "هو",
        "هي",
        "هم",
        "هن",
        "انا",
        "أنا",
        "انت",
        "أنت",
        "احنا",
        "نحن",
        "ده",
        "دي",
        "دا",
        "دى",
        "ذلك",
        "تلك",
        "هذا",
        "هذه",
        "هذي",
        "اللي",
        "الذي",
        "التي",
        "الذين",
        "ما",
        "ماذا",
        "ايه",
        "إيه",
        "اية",
        "ايش",
        "ازاي",
        "إزاي",
        "كيف",
        "كام",
        "كم",
        "متى",
        "امتى",
        "إمتى",
        "فين",
        "اين",
        "أين",
        "ليه",
        "لماذا",
        "هل",
        "لو",
        "اذا",
        "إذا",
        "ان",
        "أن",
        "إن",
        "او",
        "أو",
        "ولا",
        "و",
        "ف",
        "ثم",
        "بس",
        "لكن",
        "يعني",
        "عايز",
        "عاوز",
        "عايزه",
        "عاوزه",
        "محتاج",
        "محتاجه",
        "ممكن",
        "يمكن",
        "اقدر",
        "أقدر",
        "نقدر",
        "بيقول",
        "تقول",
        "يقول",
        "قال",
        "قولي",
        "قولى",
        "ليا",
        "لي",
        "لينا",
        "ليه",
        "لك",
        "ليك",
        "عندي",
        "عندى",
        "عندنا",
        "عنده",
        "بتاع",
        "بتاعة",
        "بتاعه",
        "بتاعت",
        "كده",
        "كدا",
        "كذا",
        "اعرف",
        "أعرف",
        "عرفني",
        "عرفنى",
        "بالنسبة",
        "كان",
        "كانت",
        "يكون",
        "تكون",
        "يتم",
        "تم",
        "ايضا",
        "أيضا",
        "كل",
        "بعض",
        "غير",
        "جدا",
        "جدًا",
        "عشان",
        "علشان",
        "لان",
        "لأن",
        "the",
        "a",
        "an",
        "of",
        "to",
        "in",
        "on",
        "for",
        "and",
        "or",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "do",
        "does",
        "did",
        "what",
        "which",
        "who",
        "whom",
        "how",
        "when",
        "where",
        "why",
        "can",
        "could",
        "should",
        "would",
        "will",
        "i",
        "me",
        "my",
        "we",
        "our",
        "you",
        "your",
        "it",
        "its",
        "this",
        "that",
        "these",
        "those",
        "there",
        "with",
        "about",
        "from",
        "by",
        "as",
        "at",
        "tell",
        "please",
        "any",
        "much",
        "many",
        "get",
        "got",
        "does",
        "have",
        "has",
        "had",
        "need",
        "want",
        "know",
        "say",
        "says",
        "said",
        "into",
        "than",
        "then",
    ]
)


def normalize(text: str) -> str:
    """Canonical form shared by documents and queries (lower-case, unified Arabic letters)."""
    text = unicodedata.normalize("NFKC", text or "").translate(_ARABIC_DIGITS)
    text = _DIACRITICS.sub("", text)
    text = _ALEF.sub("ا", text).replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    return text.lower()


def _twins(text: str) -> list[str]:
    extra: list[str] = []
    for code in _CODE.findall(text):
        parts = re.split(r"[-_/]", code)
        extra.append("".join(parts))
        extra.extend(p for p in parts if p.isdigit())
    for word in _ARABIC_WORD.findall(text):
        for prefix in _PREFIXES:
            if word.startswith(prefix) and len(word) - len(prefix) >= 3:
                extra.append(("ال" if prefix != "لل" else "") + word[len(prefix) :])
                break
    return extra


def index_text(*parts: str) -> str:
    """Text stored in the lexical index for one chunk."""
    text = normalize(" \n".join(p for p in parts if p))
    twins = _twins(text)
    return f"{text}\n{' '.join(twins)}" if twins else text


def query_terms(query: str) -> str:
    """The searchable words of a question: normalised, stop-words removed, code/prefix twins added."""
    text = normalize(query)
    words = [w for w in re.findall(r"[\w\-/]+", text) if w not in STOPWORDS and (len(w) > 1 or w.isdigit())]
    base = " ".join(words)
    return " ".join([base, *_twins(base)]).strip()
