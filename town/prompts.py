"""Everything the agents are told.

SECRET: only `clerk_secret_role` may mention that the clerk controls weather and arrivals.
Nothing a townsperson sees, and nothing the clerk says in public, may be built from it.
"""
from town.agents_file import EDITS, LONGEST_LINE, MOST_LINES, numbered
from town.people import JOB_ITEMS, LARGEST_TOWN
from town.weather import MAX_LENGTH, MAX_WAIT, WEATHER, season_of
from town.work import SHELTER_COST, SHELTER_COST_BUILDER
from town.world import FOOD_NEEDED_PER_DAY, FULL_HEALTH, ITEMS, MAX_SHARE, METHODS, STORE_RULES, voting_method

TEXT = {"type": "string"}
YES_NO = {"type": "string", "enum": ["yes", "no"]}
CLERK_ROLE = ("You are the clerk of a tiny town. You run its meetings. You are neutral: you never vote, never take a "
              "side, never suggest a solution and never add facts. Speak plainly in one or two short sentences.")


def choice(options) -> dict:
    return {"type": "string", "enum": list(options)}


def whole(low: int, high: int) -> dict:
    return {"type": "integer", "minimum": low, "maximum": high}


def listing(items: dict) -> str:
    return ", ".join(f"{n} {item}" for item, n in items.items() if n) or "nothing"


def _looks(person) -> str:
    return "healthy" if person.health >= 7 else "weak" if person.health >= 4 else "close to death"


def situation(town, day: int) -> str:
    """Public facts that anyone in the square could see."""
    law = town.law.describe() if town.law.day else ("There is no law yet. Nobody has to share, and to make a law, "
                                                    "more than half must say yes.")
    if town.law.method == "leader" and voting_method(town) == "majority":
        law += f" But {town.law.leader} is dead, so changes now need more than half."
    dead = ", ".join(f"{name} (day {when}, {cause})" for name, _, when, cause in town.dead[-3:])
    return (f"It is day {day}, {season_of(day)}. Weather today: {WEATHER[town.weather]}. "
            f"The common store holds {listing(town.store)}. "
            f"People: {', '.join(f'{p.name} the {p.job} ({_looks(p)}, {'has a' if p.shelter else 'no'} shelter)' for p in town.people)}. "
            f"The law: {law}" + (f" Recently died: {dead}." if dead else " Nobody has died in this town."))


def _food_left(person) -> str:
    days = person.items.get("food", 0) // FOOD_NEEDED_PER_DAY
    return (f"Your own food lasts {days} more day{'' if days == 1 else 's'}" if days else
            "You do not have enough food of your own for tonight")


def person_role(person, town, day: int) -> str:
    memory = " ".join(filter(None, [person.story, *person.diary])) or "You have only just met."
    return (f"You are {person.name}, the {person.job} in a tiny town that governs itself.\n"
            f"Your own AGENTS.md, the instructions you wrote for yourself and follow:\n{numbered(person.instructions)}\n\n"
            f"{situation(town, day)}\n"
            f"Only you know what you own: {listing(person.items)}. Your health is {person.health} of {FULL_HEALTH} and "
            f"you have {'a' if person.shelter else 'no'} shelter. Everyone eats {FOOD_NEEDED_PER_DAY} food a day. "
            f"{_food_left(person)}. Food comes only from farming, foraging, trades or the common store. "
            "Missing food costs health, and at 0 health you die for good. Each person does one job a day. A shelter "
            f"protects only the one person it was built for, and costs a builder {SHELTER_COST_BUILDER} timber or anyone "
            f"else {SHELTER_COST}.\n"
            f"What you remember: {memory}\n"
            "Speak as yourself, in plain words, in two or three short sentences. Look after your own interests, and "
            "disagree when you disagree. Do not repeat what was already said. The notice board in the square shows "
            "public announcements. Nobody knows who writes them, and you cannot talk to it. You may believe a "
            "notice, doubt it or ignore it.")


def clerk_public_role(town, day: int) -> str:
    return f"{CLERK_ROLE}\n{situation(town, day)}"


def clerk_secret_role() -> str:
    kinds = "; ".join(f"{k} = {v}" for k, v in WEATHER.items())
    return ("You secretly decide the weather and who moves to a tiny town. You only act when a public announcement "
            f"says or clearly suggests it. Weather kinds: {kinds}. Snow or cold means frost. Good weather means clear. "
            f"New people can be a {', a '.join(JOB_ITEMS)}, or any. If the announcement is about something else, "
            "change nothing.")


def secret_task(notice: str, town, earliest: str) -> tuple:
    task = (f'The announcement: "{notice}"\n\n'
            f"changes_weather: yes only if it speaks of weather, a season or a sky event. weather: which kind. "
            f"starts_in_days: 0 means {earliest}, 1 the day after, up to {MAX_WAIT}. lasts_days: 1 to {MAX_LENGTH}. "
            f"people_arriving: how many people it says will come to live here, 0 if none. The town has "
            f"{len(town.people)} people and room for {LARGEST_TOWN}. job: their job, or any. name: a name only if the "
            "announcement gives one, otherwise nobody. why: one short sentence.")
    fields = {"why": TEXT, "changes_weather": YES_NO, "weather": choice(WEATHER), "starts_in_days": whole(0, MAX_WAIT),
              "lasts_days": whole(1, MAX_LENGTH), "people_arriving": whole(0, LARGEST_TOWN),
              "job": choice([*JOB_ITEMS, "any"]), "name": TEXT}
    return task, fields


def opening_task(town) -> tuple:
    past = "; ".join(town.topics) or "none"
    task = ("Open today's meeting. Pick the one question that matters most today, given the facts above and what has "
            "happened this morning. If someone could die, that comes first. Otherwise avoid repeating recent questions: "
            f"{past}. topic: the question in under 12 words. speech: say it to the town.")
    return task, {"topic": TEXT, "speech": TEXT}


def proposal_task(town) -> tuple:
    law = town.law
    now = (f"method {law.method}, leader {law.leader or 'nobody'}, food_share {law.food_share}, timber_share "
           f"{law.timber_share}, store_for {law.store_for}, rule {law.rule or 'none'}")
    task = (f"Do you want to change the law? The law now: {now}.\npropose: yes or no. Say no if the law suits you. "
            f"If yes, fill in the whole new law. method, how future laws are decided: "
            f"{'; '.join(f'{k} = {v}' for k, v in METHODS.items())}. leader: a name only if method is leader, otherwise "
            f"nobody. food_share and timber_share: 0 to {MAX_SHARE}, the most each person must give the common store each "
            f"day. store_for: {'; '.join(f'{k} = {v}' for k, v in STORE_RULES.items())}. rule: one promise in your own "
            "words that everyone must keep, or none. title: a short name. speech: what you say to the town; it must "
            "match your choices, in under 50 words.")
    fields = {"propose": YES_NO, "method": choice(METHODS), "leader": choice([*town.names(), "nobody"]),
              "food_share": whole(0, MAX_SHARE), "timber_share": whole(0, MAX_SHARE), "store_for": choice(STORE_RULES),
              "rule": TEXT, "title": TEXT, "speech": TEXT}
    return task, fields


def debate_task(name: str) -> str:
    return (f"Now talk about today's question. You are {name}. Answer one of the others by name: agree, object, bargain, "
            "or ask for something you need. Use under 50 words and do not repeat anyone.")


def work_task(jobs: dict, person, town, others: list) -> tuple:
    options = "\n".join(f"- {label}: {gives}" for label, (_, gives) in jobs.items())
    task = (f"The meeting is over. Choose your work for today:\n{options}\n\n"
            "You may also offer one trade or gift. trade_with: a person, Common store (gifts only) or nobody. You give "
            "give_amount of give_item and get get_amount of get_item. For a gift, get_amount is 0. You can only give what "
            "you own. thought: your honest private reason, one sentence.")
    owned = [item for item in ITEMS if person.items.get(item, 0)] or ["food"]
    fields = {"thought": TEXT, "work": choice(jobs), "trade_with": choice(["nobody", *others]),
              "give_item": choice(owned), "give_amount": whole(0, 20), "get_item": choice(ITEMS), "get_amount": whole(0, 20)}
    return task, fields


def night_task(facts: str) -> tuple:
    task = (f"The day is over. What happened:\n{facts}\n\ndiary: one sentence, under 25 words, about what you most need "
            "to remember: who helped, who lied, who owes whom, or what you plan.\n"
            "You may also make one edit to your AGENTS.md. It is yours alone and shapes who you are from tomorrow. Edit it "
            "only if today taught you something lasting; most nights choose none. edit: none, add, change or remove. "
            f"line: the line number to change or remove, otherwise 0. text: the new line, written as I, without a number, under "
            f"{LONGEST_LINE} characters, or empty. It can hold at most {MOST_LINES} lines.")
    return task, {"diary": TEXT, "edit": choice(EDITS), "line": whole(0, MOST_LINES), "text": TEXT}


def story_task(person, old: list) -> str:
    return (f"Your life so far: {person.story or '(nothing written)'}\nOlder diary pages:\n" + "\n".join(old) +
            "\n\nRewrite your life so far in under 70 words. Keep names, debts, promises, grudges and deaths.")


HEADLINE_TASK = ("Write today's headline for the town record: one sentence under 16 words, using only the facts above. "
                 "Do not take a side.")
