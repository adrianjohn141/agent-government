"""Harvest costs and collective investment. Project durability is in days."""

from town.mind import shift
from town.weather import day_luck

STOCK = {"farm": "soil", "forage": "wildlife", "cut timber": "forest", "gather herbs": "water"}
PROJECTS = {
    "irrigation": "farm",
    "granary": "farm",
    "school": "teaching",
    "workshop": "make tools",
    "bank": "management",
    "preservation": "gather herbs",
    "reinforcement": "shelter",
}


def available(town, person):
    if not town.society:
        return []
    jobs = [("restore " + key, "replenishes the resource by 20") for key in town.society["resources"]]
    if person.items.get("timber", 0) >= 2:
        for project, skill in PROJECTS.items():
            if project in town.society["projects"]:
                jobs.append(("maintain " + project, "2 timber, extends life by 40 days"))
            elif project in town.society["discoveries"]:
                jobs.append(("build " + project, "2 timber, lasts 60 days"))
            else:
                jobs.append(("research " + project, f"2 timber, experiment improves with {skill} skill"))
    return jobs


def execute(town, person, kind):
    from copy import deepcopy
    from dataclasses import replace

    s = deepcopy({k: v for k, v in town.society.items() if k in ("projects", "discoveries", "resources")})
    verb, key = kind.split()
    if verb == "restore":
        shift(s["resources"], **{key: 20})
        note = "restored " + key
    elif verb == "research":
        skill = town.society["minds"][person.name]["skills"][PROJECTS[key]]
        success = day_luck(town.seed, town.day, kind + person.name).randrange(100) < 40 + skill // 2
        if success:
            s["discoveries"][key] = dict(day=town.day, by=person.name)
        note = ("discovered " if success else "failed to discover ") + key
    else:
        s["projects"][key] = min(120, s["projects"].get(key, 20) + 40)
        note = verb + " " + key
    return replace(town, society={**town.society, **s}), note, {} if verb == "restore" else {"timber": -2}


def adjust(town, person, kind, base):
    s = town.society
    if not s or base <= 0:
        return base
    m = s["minds"].get(person.name)
    if not m:
        return base
    projects = s["projects"]
    bonus = m["skills"][kind] // 45
    if kind in STOCK:
        stock = s["resources"][STOCK[kind]]
        bonus -= (stock < 45) + (stock < 20)
    if kind == "farm":
        bonus += int(person.name in s["land"]) + int("irrigation" in projects)
        bonus -= int(s["resources"]["water"] < 25 and "irrigation" not in projects)
    if kind == "make tools":
        bonus += int("workshop" in projects)
    if kind in STOCK and any(v == "cooperate" and person.name in k.split("|") for k, v in s["alliances"].items()):
        bonus += 1
    return max(0, base + bonus - int(m["needs"].get("energy", 100) < 15))


def cycle(town, reports, works):
    s = town.society
    stock = s["resources"]
    shift(stock, soil=3, forest=2, wildlife=3, water={"drought": -12, "rain": 16, "flood": 20}.get(town.weather, 3))
    for r in reports:
        kind = works[r.name].kind
        if kind in STOCK and r.produced:
            shift(stock, **{STOCK[kind]: -4})
            if kind == "farm":
                shift(stock, water=-1 if "irrigation" in s["projects"] else -2)
    for k in list(s["projects"]):
        s["projects"][k] -= 4 if town.weather in ("storm", "flood") else 1
        if s["projects"][k] <= 0:
            del s["projects"][k]
