"""Shared filtering rules for match tables."""
import math
import unicodedata


def search_key(value):
    normalized = unicodedata.normalize("NFKD", (value or "").casefold())
    return "".join(c for c in normalized if not unicodedata.combining(c)).replace("ı", "i")


def odds_range(minimum, maximum):
    def parse(value):
        value = value.strip().replace(",", ".")
        if not value:
            return None
        number = float(value)
        if not math.isfinite(number) or number < 1:
            raise ValueError
        return number

    low, high = parse(minimum), parse(maximum)
    if low is not None and high is not None and low > high:
        raise ValueError
    return low, high
