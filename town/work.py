"""What people can do in a day, and what the day then does to them."""
from dataclasses import dataclass, replace

from town.world import (FOOD_NEEDED_PER_DAY, FULL_HEALTH, MAX_FIELDS, STORE, Law, Person, Town, add_items)

FARM_WEATHER = {"clear": 0, "rain": 1, "storm": -4, "frost": -3, "drought": -3}
STORM_HARM, FROST_HARM = 3, 2
FIELD_COST, SHELTER_COST, SHELTER_COST_BUILDER = 3, 7, 4
FOOD_THAT_KEEPS, STORE_FOOD_THAT_KEEPS = 20, 40
TOOL_BREAKS, STORM_BREAKS_SHELTER = 1 / 12, 1 / 5


@dataclass(frozen=True)
class Work:
    kind: str
    target: str | None = None

    def label(self, by: str) -> str:
        """What this job is called by the person doing it."""
        own = self.target == by
        return {"shelter": "build your own shelter" if own else f"build a shelter for {self.target}",
                "heal": "heal yourself" if own else f"heal {self.target}"}.get(self.kind, self.kind)

    def told(self, by: str) -> str:
        """The same job, told about them."""
        return self.label(by).replace("your own", "their own").replace("yourself", "themself")


REST = Work("rest")


@dataclass(frozen=True)
class DayReport:
    """What happened to one person, in numbers the page and the diary can both use."""
    name: str
    did: str
    ate: int = 0
    hunger_harm: int = 0
    weather_harm: int = 0
    health: int = 0
    change: int = 0
    died: bool = False

    def text(self) -> str:
        meal = "ate well" if self.ate == FOOD_NEEDED_PER_DAY else "ate only half a meal" if self.ate else "had nothing to eat"
        hurt = ", was hurt by the weather" if self.weather_harm else ""
        return f"{self.name} {self.did}, {meal}{hurt}. Health {self.health} of {FULL_HEALTH} ({self.change:+d})."


def makes(person: Person, kind: str, town: Town, weather: str) -> int:
    """How much one day of this work brings in."""
    tool = 1 if person.items.get("tools", 0) else 0
    if kind == "farm":
        return max(0, (6 if person.job == "farmer" else 3) + town.fields + tool + FARM_WEATHER[weather])
    if kind == "forage":
        return (4 if person.job == "hunter" else 2) - (1 if weather in ("storm", "frost") else 0)
    if kind == "cut timber":
        return (4 if person.job == "builder" else 2) + tool - (1 if weather == "storm" else 0)
    if kind == "gather herbs":
        return max(0, (3 if person.job == "healer" else 1) - (1 if weather == "frost" else 0))
    if kind == "make tools":
        return 2 if person.job == "builder" else 1
    if kind == "heal":
        return 4 if person.job == "healer" else 2
    raise ValueError(f"no such work: {kind}")


PRODUCT = {"farm": "food", "forage": "food", "cut timber": "timber", "gather herbs": "herbs", "make tools": "tools"}


def shelter_cost(person: Person) -> int:
    return SHELTER_COST_BUILDER if person.job == "builder" else SHELTER_COST


def possible_work(person: Person, town: Town, weather: str) -> dict:
    """Every job this person could really do today: {label: (Work, what it gives)}."""
    timber, herbs = person.items.get("timber", 0), person.items.get("herbs", 0)
    jobs = [(Work(kind), f"about {makes(person, kind, town, weather)} {PRODUCT[kind]}")
            for kind in ("farm", "forage", "cut timber", "gather herbs")]
    if timber >= 1:
        jobs.append((Work("make tools"), f"uses 1 timber, gives {makes(person, 'make tools', town, weather)} tools"))
    if timber >= FIELD_COST and town.fields < MAX_FIELDS:
        jobs.append((Work("improve the fields"), f"uses {FIELD_COST} timber, all farming gives 1 more food a day forever"))
    if timber >= shelter_cost(person):
        jobs += [(Work("shelter", p.name), f"uses {shelter_cost(person)} timber, protects {p.name} from storms")
                 for p in town.people if not p.shelter]
    if herbs >= 1:
        jobs += [(Work("heal", p.name), f"uses 1 herb, gives {p.name} {makes(person, 'heal', town, weather)} health")
                 for p in town.people if p.health < FULL_HEALTH]
    jobs.append((REST, "gives you 1 extra health"))
    if weather == "frost" and town.store.get("timber", 0) < len(town.people):
        uses = {"make tools": 1, "improve the fields": FIELD_COST, "shelter": shelter_cost(person)}
        jobs = [(work, gives + "; DANGER: leaves you no timber of your own to burn in tonight's frost"
                 if work.kind in uses and timber - uses[work.kind] < 1 else gives) for work, gives in jobs]
    return {work.label(person.name): (work, gives) for work, gives in jobs}


def _do_work(town: Town, works: dict, weather: str, luck) -> tuple:
    """Apply everyone's work. Returns the town, what each person did, and healing received."""
    did, healing = {}, {}
    for name in town.names():
        person, work = town.person(name), works.get(name)
        if work is None:
            did[name] = "did no work"
            continue
        allowed = possible_work(person, town, weather)
        if work.label(name) not in allowed:
            did[name] = f"could not {work.told(name)} after all, and rested"
            work = REST
        change, note = {}, ""
        if work.kind in PRODUCT:
            amount = makes(person, work.kind, town, weather)
            change = {PRODUCT[work.kind]: amount}
            note = f"chose to {work.told(name)} and got {amount} {PRODUCT[work.kind]}"
            if work.kind == "make tools":
                change = {**change, "timber": -1}
            elif work.kind in ("farm", "cut timber") and person.items.get("tools", 0) and luck() < TOOL_BREAKS:
                change = {**change, "tools": -1}
                note += ", but a tool broke"
        elif work.kind == "improve the fields":
            change, town = {"timber": -FIELD_COST}, replace(town, fields=town.fields + 1)
        elif work.kind == "shelter":
            change = {"timber": -shelter_cost(person)}
            town = town.with_person(replace(town.person(work.target), shelter=True))
        elif work.kind == "heal":
            change = {"herbs": -1}
            healing = {**healing, work.target: healing.get(work.target, 0) + makes(person, "heal", town, weather)}
        elif work.kind == "rest":
            healing = {**healing, name: healing.get(name, 0) + 1}
        person = town.person(name)
        town = town.with_person(replace(person, items=add_items(person.items, change)))
        did.setdefault(name, note or f"chose to {work.told(name)}")
    return town, did, healing


def _collect(town: Town, law: Law) -> tuple:
    """Take the shares the law asks for, never touching today's meal or the last timber."""
    given = {}
    for person in town.people:
        gift = {"food": min(law.food_share, max(0, person.items.get("food", 0) - FOOD_NEEDED_PER_DAY)),
                "timber": min(law.timber_share, max(0, person.items.get("timber", 0) - 1))}
        if any(gift.values()):
            given[person.name] = gift
            taken = {k: -n for k, n in gift.items()}
            town = town.with_person(replace(person, items=add_items(person.items, taken),
                                            given=person.given + sum(gift.values())))
            town = replace(town, store=add_items(town.store, gift))
    return town, given


def _may_use_store(town: Town) -> list:
    return [p for p in town.people if town.law.store_for == "anyone" or p.given]


def store_queue(town: Town, weather: str, works: dict, luck) -> tuple:
    """Who will need the store tonight, looking ahead without changing anything. Returns ({name: food needed}, food there)."""
    town, _, _ = _do_work(town, works, weather, luck)
    town, _ = _collect(town, town.law)
    needs = {p.name: FOOD_NEEDED_PER_DAY - p.items.get("food", 0) for p in _may_use_store(town)}
    return {name: need for name, need in needs.items() if need > 0}, town.store.get("food", 0)


def _use(town: Town, item: str, need: int, first: tuple = ()) -> tuple:
    """Everyone uses their own, then anyone the storekeeper put `first` gets a full share from the store, in order.
    After that the weakest are served, one piece at a time."""
    used = {}
    for person in town.people:
        used[person.name] = min(need, person.items.get(item, 0))
        town = town.with_person(replace(person, items=add_items(person.items, {item: -used[person.name]})))
    allowed = sorted(_may_use_store(town), key=lambda p: p.health)
    for name in first:
        if any(p.name == name for p in allowed):
            portion = min(need - used[name], town.store.get(item, 0))
            used[name] += portion
            town = replace(town, store=add_items(town.store, {item: -portion}))
    for _ in range(need):
        for person in allowed:
            if used[person.name] < need and town.store.get(item, 0):
                used[person.name] += 1
                town = replace(town, store=add_items(town.store, {item: -1}))
    return town, used


def _spoil(town: Town) -> Town:
    """Big heaps of food rot a little each night, so nobody can hoard for ever."""
    def rot(items, keeps):
        return add_items(items, {"food": -((max(0, items.get("food", 0) - keeps) + 3) // 4)})
    return replace(town, store=rot(town.store, STORE_FOOD_THAT_KEEPS),
                   people=tuple(replace(p, items=rot(p.items, FOOD_THAT_KEEPS)) for p in town.people))


def live_day(town: Town, weather: str, works: dict, luck, first: tuple = ()) -> tuple:
    """Work, share, eat, face the weather. `luck()` gives numbers from 0 to 1. `first` eat first from the store. Returns (town, reports, gifts)."""
    start = {p.name: p.health for p in town.people}
    town, did, healing = _do_work(town, works, weather, luck)
    town, given = _collect(town, town.law)
    town, ate = _use(town, "food", FOOD_NEEDED_PER_DAY, first)
    burned = {}
    if weather == "frost":
        town, burned = _use(town, "timber", 1)
    reports, alive = [], []
    for person in town.people:
        name = person.name
        hunger = FOOD_NEEDED_PER_DAY - ate[name]
        harm = STORM_HARM if weather == "storm" and not person.shelter else 0
        harm += FROST_HARM if weather == "frost" and not burned[name] else 0
        mending = 0 if hunger or harm else 1
        health = max(0, min(FULL_HEALTH, person.health - hunger - harm + mending + healing.get(name, 0)))
        lost = person.shelter and weather == "storm" and luck() < STORM_BREAKS_SHELTER
        note = did[name] + (", and the storm broke their shelter" if lost else "")
        reports.append(DayReport(name, note, ate[name], hunger, harm, health, health - start[name], health == 0))
        if health:
            alive.append(replace(person, health=health, shelter=person.shelter and not lost))
        else:
            town = replace(town, store=add_items(town.store, person.items))
            cause = "hunger and the weather" if hunger and harm else "hunger" if hunger else f"the {weather}" if harm else "weakness"
            town = replace(town, dead=(*town.dead, (name, person.job, town.day, cause)))
    return _spoil(replace(town, people=tuple(alive))), reports, given


def trade(town: Town, giver: str, taker: str, give: dict, get: dict) -> Town:
    """Swap items. Raises ValueError if either side does not have what was promised."""
    if any(n < 0 for n in (*give.values(), *get.values())):
        raise ValueError("amounts cannot be negative")
    def minus(items):
        return {k: -n for k, n in items.items()}
    person = town.person(giver)
    if taker == STORE:
        if any(get.values()):
            raise ValueError("the common store only takes gifts")
        town = town.with_person(replace(person, items=add_items(person.items, minus(give)),
                                        given=person.given + sum(give.values())))
        return replace(town, store=add_items(town.store, give))
    other = town.person(taker)
    if other is None or giver == taker:
        raise ValueError("there is nobody to trade with")
    paid = replace(person, items=add_items(add_items(person.items, minus(give)), get))
    return town.with_person(paid).with_person(
        replace(other, items=add_items(add_items(other.items, minus(get)), give)))
