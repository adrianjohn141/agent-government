"""The first three townspeople, and the newcomers who arrive when someone dies."""
from dataclasses import replace

from town.agents_file import folder_name
from town.weather import day_luck
from town.world import ITEMS, STORE, Person, Town, add_items

SMALLEST_TOWN, LARGEST_TOWN = 3, 8
RESERVED = ("Clerk", "Notice board", "Town", "nobody")
NAMES = ("Bram", "Isolde", "Corin", "Maren", "Alder", "Petra", "Joss", "Linnea", "Rufus", "Sable", "Edda", "Hollis",
         "Nim", "Greta", "Tobiah", "Yarrow", "Quill", "Dagny", "Fenn", "Oriel")
NATURES = ("cheerful, reckless, generous when watched", "quiet, calculating, never forgets a debt",
           "loud, loyal, quick to anger", "gentle, anxious, hates conflict", "curious, honest to a fault, nosy",
           "proud, lazy, very persuasive")
WANTS = ("to be respected and never go hungry again", "to own more than anyone else",
         "a fair town where rules apply to everyone", "to be left alone with as few rules as possible",
         "to lead, because the last town was led badly", "friends I can rely on")
JOB_ITEMS = {
    "farmer": {"food": 10, "coins": 2, "tools": 1},
    "builder": {"timber": 8, "food": 4, "coins": 4, "tools": 1},
    "healer": {"herbs": 6, "food": 4, "coins": 3},
    "hunter": {"food": 8, "timber": 2, "coins": 2},
}


def _person(name, job, nature, wants, items, day=0):
    full = add_items(dict.fromkeys(ITEMS, 0), items)
    lines = (f"I am {nature}.", f"I want {wants}.")
    return Person(name, job, lines, full, start_items=full, arrived=day)


def starting_town(seed: int = 1) -> Town:
    return Town(seed=seed, people=(
        _person("Tamsin", "farmer", "blunt, proud of hard work, slow to trust",
                "to keep control of the food I grow and get tools and timber in return",
                {"food": 12, "coins": 2, "tools": 1}),
        _person("Odo", "builder", "ambitious, charming, likes being in charge",
                "to eat without farming, and to have a real say because everyone needs shelter",
                {"timber": 10, "food": 6, "coins": 6, "tools": 2}),
        _person("Wren", "healer", "watchful, fair, stubborn about protecting the weak",
                "nobody to go hungry, and no one person to hold all the power",
                {"herbs": 8, "food": 6, "coins": 3}),
    ))


def call_newcomers(town: Town, count: int, job: str, name: str, day: int) -> tuple:
    """The clerk's hidden choice to bring people in. Returns (town, how many there was room for)."""
    room = LARGEST_TOWN - len(town.people) - len(town.coming)
    count = max(0, min(count, room))
    clean = " ".join("".join(c for c in name if c.isalpha() or c in " '-").split())[:20]
    wanted = tuple((day, job if job in JOB_ITEMS else "", clean if i == 0 else "") for i in range(count))
    return replace(town, coming=(*town.coming, *wanted)), count


def _free_name(town: Town, wished: str) -> tuple:
    """A name nobody has had before, so the living and the dead are never mixed up. Returns (name, next number)."""
    used = {folder_name(n).lower() for n in (STORE, *RESERVED, *town.names(), *(d[0] for d in town.dead))}
    if wished and folder_name(wished).lower() not in used:
        return wished, town.newcomers
    number = town.newcomers
    while True:
        turn, index = divmod(number, len(NAMES))
        name = NAMES[index] + (f" {turn + 1}" if turn else "")
        number += 1
        if folder_name(name).lower() not in used:
            return name, number


def _arrive(town: Town, day: int, job: str, wished: str, luck) -> tuple:
    name, number = _free_name(town, wished)
    have = [p.job for p in town.people]
    job = job or min(JOB_ITEMS, key=have.count)
    person = _person(name, job, luck.choice(NATURES), luck.choice(WANTS), JOB_ITEMS[job], day)
    return replace(town, people=(*town.people, person), newcomers=number), person


def welcome_newcomers(town: Town, day: int) -> tuple:
    """Bring in anyone who is due, then fill the town back up to three. Returns (town, [new people])."""
    new, luck = [], day_luck(town.seed, day)
    due = [c for c in town.coming if c[0] <= day]
    town = replace(town, coming=tuple(c for c in town.coming if c[0] > day))
    for _, job, wished in due:
        town, person = _arrive(town, day, job, wished, luck)
        new.append(person)
    while len(town.people) < SMALLEST_TOWN:
        town, person = _arrive(town, day, "", "", luck)
        new.append(person)
    return town, new
