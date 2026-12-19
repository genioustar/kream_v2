"""Kream·구매처의 사이즈 표기를 같은 키로 맞춘다. 순수 함수만 둔다."""
import re

ONE_SIZE_KEY = "ONE SIZE"

# 신발·숫자 사이즈. Kream 여성 접두사 W 는 떼고 숫자만 키로 쓴다. 220, 22.5, 95, 100 같은 표기를 받는다.
_NUMERIC_SIZE_RE = re.compile(r"^[Ww]?(\d{2,3}(?:\.5)?)(?![\d.])")
# 의류 문자 사이즈와 ONE SIZE. 뒤에 공백·괄호·줄 끝이 와야 해서 MEDIUM 같은 단어는 받지 않는다.
_LETTER_SIZE_RE = re.compile(
    r"^(XXXL|XXL|XL|XXS|XS|ONE\s*SIZE|[2-5]XL|S|M|L)(?=$|[\s(\[/])",
    re.IGNORECASE,
)
_WHITESPACE_RE = re.compile(r"\s+")


def normalize_size(raw: str | None) -> str | None:
    """사이즈 표기를 정규화 키로 바꾼다. 해석할 수 없으면 None.

    "W255"·"255" → "255", "250 (품절)"·"240\\n내일(화) 도착보장\\n4개 남음" → "250"·"240",
    "m"·"ONE SIZE" → "M"·"ONE SIZE". 첫 번째 비어 있지 않은 줄의 앞부분만 본다.
    """
    if not isinstance(raw, str):
        return None
    first_line = next((line.strip() for line in raw.splitlines() if line.strip()), "")
    if not first_line:
        return None
    numeric = _NUMERIC_SIZE_RE.match(first_line)
    if numeric:
        return numeric.group(1)
    letter = _LETTER_SIZE_RE.match(first_line)
    if letter is None:
        return None
    token = _WHITESPACE_RE.sub("", letter.group(1)).upper()
    return ONE_SIZE_KEY if token == "ONESIZE" else token
