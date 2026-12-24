"""Homes, children and old age. The agents are never told these rules: they only see what happens.

Ten days are one year of life. Only adults (18 or older) are townspeople, so only adults can ever share a home.
Children are not agents: they do not speak, work or vote, they eat a little, and they never come to harm.
"""
from dataclasses import replace

from town.world import ADULT, DAYS_PER_YEAR, MOST_PEOPLE, SMALLEST_TOWN, Child, Person, Town, bury

EVENINGS_TO_SHARE_A_HOME = 3
CHANCE_OF_A_CHILD, HEALTHY = 1 / 6, 6
OLD, RISK_PER_YEAR = 70, 0.02


def _ancestors(town: Town, name: str) -> set:
    found, waiting = set(), [name]
    while waiting:
        one = waiting.pop()
        if one not in found:
            found.add(one)
            waiting += town.lineage.get(one, ())
    return found


def related(town: Town, a: str, b: str) -> bool:
    return bool(_ancestors(town, a) & _ancestors(town, b))


def partner_of(town: Town, name: str) -> str | None:
    """The person they share a home with, if both still live here."""
    person = town.person(name)
    return person.partner if person and person.partner in town.names() else None


def homes(town: Town) -> list:
    return [(p.name, p.partner) for p in town.people if partner_of(town, p.name) and p.name < p.partner]


def spend_evening(town: Town, picks: dict) -> tuple:
    """`picks` is {name: who they want to be with}. An evening counts if both chose each other.
    Returns (town, [pairs who did], [(a, b, those left behind)] for new homes)."""
    pairs = [(a, b) for a, b in picks.items() if a < b and picks.get(b) == a and {a, b} <= set(town.names())]
    new = []
    for a, b in pairs:
        key = f"{a}|{b}"
        town = replace(town, evenings={**town.evenings, key: town.evenings.get(key, 0) + 1})
        if town.evenings[key] < EVENINGS_TO_SHARE_A_HOME or partner_of(town, a) == b or related(town, a, b):
            continue
        left = [old for old in (partner_of(town, a), partner_of(town, b)) if old]
        for old in left:
            town = town.with_person(replace(town.person(old), partner=""))
        town = town.with_person(replace(town.person(a), partner=b))
        town = town.with_person(replace(town.person(b), partner=a))
        new.append((a, b, left))
    return town, pairs, new


def children_born(town: Town, pairs: list, luck, new_name) -> tuple:
    """A healthy couple who spent the evening together may have a child, if they have none under 1. `new_name(town)` returns (name, next number)."""
    born = []
    for a, b in pairs:
        adults = max(SMALLEST_TOWN, len(town.people) + len(town.coming))
        room = adults + len(town.children) < MOST_PEOPLE
        healthy = min(town.person(a).health, town.person(b).health) >= HEALTHY
        baby = any({a, b} & set(c.parents) and c.age(town.day) < 1 for c in town.children)
        if partner_of(town, a) == b and healthy and room and not baby and luck.random() < CHANCE_OF_A_CHILD:
            name, number = new_name(town)
            child = Child(name, town.day, (a, b), luck.choice([town.person(a).job, town.person(b).job]))
            town = replace(town, children=(*town.children, child), newcomers=number,
                           lineage={**town.lineage, name: (a, b)})
            born.append(child)
    return town, born


def grown_up(town: Town, day: int) -> tuple:
    """Children who are now adults. Returns (town without them, [children])."""
    adults = [c for c in town.children if c.age(day) >= ADULT]
    return replace(town, children=tuple(c for c in town.children if c not in adults)), adults


def dies_of_age(person: Person, day: int, luck) -> bool:
    """The risk comes once a year, on the day they turn a year older."""
    if (day - person.arrived) % DAYS_PER_YEAR:
        return False
    return luck.random() < max(0, person.age(day) - OLD + 1) * RISK_PER_YEAR


def grow_old(town: Town, luck) -> tuple:
    """Some of the very old die in their sleep. Returns (town, [people])."""
    died = [p for p in town.people if dies_of_age(p, town.day, luck)]
    for person in died:
        town = bury(town, person, "old age")
    return town, died
