"""Phone numbers typed on a phone, made comparable.

Visitors type numbers every way there is: Arabic-Indic digits from an Arabic keyboard,
spaces and dashes, 010…, +20 10…, 0020 10…, 20 10…. All of them become one international
form, +<country><number>, so the same person scanning twice is the same row.

A number without a country code is read as Egyptian, because that is who scans the code.
An Egyptian number must be a real mobile (+20 10/11/12/15 + 8 digits) or landline; any
other country is accepted on length alone (E.164: at most 15 digits)."""

import re

# Arabic-Indic (U+0660…) and Eastern Arabic-Indic / Persian (U+06F0…) digits.
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_EGYPT = re.compile(r"^\+20(1[0125]\d{8}|[2-9]\d{7,8})$")
_ANY = re.compile(r"^\+[1-9]\d{7,14}$")


def normalise_phone(raw: str) -> str | None:
    """The international form of `raw`, or None when it is not a phone number."""
    text = raw.translate(_DIGITS).strip()
    if re.search(r"[^\d\s()+\-.]", text) or text.count("+") > 1 or "+" in text.lstrip("+"):
        return None
    digits = re.sub(r"\D", "", text)
    if text.startswith("+"):
        number = "+" + digits
    elif digits.startswith("00"):
        number = "+" + digits[2:]
    elif digits.startswith("20") and len(digits) in (11, 12):  # 20 10…, the + left off
        number = "+" + digits
    elif digits.startswith("0"):
        number = "+20" + digits[1:]
    elif len(digits) == 10 and digits.startswith("1"):  # 10… without the leading 0
        number = "+20" + digits
    else:
        return None
    if number.startswith("+20"):
        return number if _EGYPT.match(number) else None
    return number if _ANY.match(number) else None
