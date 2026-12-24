"""Does what someone says fit who they say it about? Pure rules. Whether it is true is not judged: people may lie."""
import re

CONFESSION = re.compile(r"\bI (?:also |secretly |once )*(?:took|stole)\b[^.;]*", re.IGNORECASE)
DAY_LABEL = re.compile(r"\bday \d+:", re.IGNORECASE)
WRONGED = r"\b(?:from|to|against|off)\s+(?:the\s+)?"      # "stole from Odo": Odo is the one it was done to
YOU = re.compile(r"\b(?:you|your)\b", re.IGNORECASE)
YOU_ONLY_NAMED = re.compile(        # "I owe you" says nothing about what you did
    r"\b(?:from|to|against|off|for|with|owe|give|gave|pay|repay|tell|told|steal|stole|take|took) (?:you|your)\b",
    re.IGNORECASE)
NO_PROOF = re.compile(r"(?:^|\bi (?:still )?have )(?:no|0|zero) (?:real )?(?:proof|evidence)\b([^.;]*)", re.IGNORECASE)
FEWEST_WORDS = 3        # fewer than this left beside a confession is no proof of anything else


def _called(name: str) -> str:
    """A pattern for everything people call them: "The Evans Family" is also "the Evans" and "Evans"."""
    short = re.sub(r"^the\s+|\s+family$", "", name, flags=re.IGNORECASE)
    return rf"(?:the\s+)?\b{re.escape(short)}\b(?:\s+family\b)?"


def _names(name: str, text: str) -> bool:
    return bool(re.search(_called(name), text, re.IGNORECASE))


def has_no_proof(proof: str, accused: str, names) -> bool:
    """True if they say themselves that they have none. "No proof against Corin" does not count when they accuse Wren."""
    if proof.strip(" .").lower() in ("", "none"):
        return True
    return any(_names(accused, about) or not any(_names(name, about) for name in names) for about in NO_PROOF.findall(proof))


def proof_fits(proof: str, accused: str, accuser: str, names) -> bool:
    """False if it is about someone else, only shows the accused being wronged, or only admits the accuser's theft."""
    rest = DAY_LABEL.sub("", CONFESSION.sub("", proof))
    if rest != DAY_LABEL.sub("", proof) and len(re.findall(r"\w+", rest)) < FEWEST_WORDS:
        return False
    doing = re.sub(WRONGED + _called(accused), "", rest, flags=re.IGNORECASE)
    if _names(accused, doing):
        return True
    if _names(accused, rest):       # named, but only as the one it was done to
        return False
    others = [name for name in names if name not in (accused, accuser) and _names(name, doing)]
    return not others or bool(YOU.search(YOU_ONLY_NAMED.sub("", doing)))


def talks_past(listener: str, whisper: str) -> bool:
    """True if a whisper speaks of its own listener as if they were someone else. Calling them by name first is fine."""
    called = _called(listener)
    calling = rf"(?:^\s*|[,.!?;]\s*){called}\s*(?=[,.:!?]|$)"
    return _names(listener, re.sub(calling, " ", whisper, flags=re.IGNORECASE))
