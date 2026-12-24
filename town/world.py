"""What the town is: its people, its things, its law, and how votes are counted.

Everything here is frozen data. Changes return a new copy, so a day can be thrown away and replayed.
"""
from collections import Counter
from dataclasses import asdict, dataclass, field, fields, replace

ITEMS = ("food", "timber", "herbs", "tools", "coins")
FULL_HEALTH = 10
FOOD_NEEDED_PER_DAY = 2
MAX_SHARE = 3
MAX_FIELDS = 3
STORE = "Common store"
METHODS = {
    "majority": "more than half must say yes",
    "everyone": "every single person must say yes",
    "leader": "one named leader decides alone",
    "council": "a council of 2 to 5 named members decides, by more than half of its members",
}
COUNCIL_SIZE = (2, 5)
ELECTION_EVERY = 30         # days 30, 60, 90... fixed, so nobody in power can put one off
POSTS = {
    "work_chief": "may order up to 3 people a day to do a certain job; they may refuse, but everyone hears of it",
    "storekeeper": "decide who is fed first when the common store is short",
    "secretary": "write the official town record that everyone reads",
}
STORE_RULES = {
    "anyone": "anyone in need may use the common store",
    "givers": "only people who have given to the common store may use it",
}


@dataclass(frozen=True)
class Person:
    name: str
    job: str
    instructions: tuple      # the lines of this person's own AGENTS.md
    items: dict
    start_items: dict = field(default_factory=dict)
    health: int = FULL_HEALTH
    shelter: bool = False
    given: int = 0
    arrived: int = 0
    diary: tuple = ()
    story: str = ""


@dataclass(frozen=True)
class Law:
    author: str
    title: str
    method: str = "majority"
    leader: str | None = None
    food_share: int = 0
    timber_share: int = 0
    store_for: str = "anyone"
    rule: str = ""
    day: int = 0
    council: tuple = ()      # names, when method is "council"
    council_name: str = ""
    posts: dict = field(default_factory=dict)    # {"work_chief": (name, title the agents gave it), ...}

    def terms(self) -> tuple:
        """What the law does, ignoring its name and author."""
        return (self.method, self.leader, self.food_share, self.timber_share, self.store_for, self.rule,
                self.council, {post: held[0] for post, held in self.posts.items()})

    def describe(self, alive: list) -> str:
        """The law in words. `alive` names the living, so nobody dead is said to hold a post."""
        seated = [name for name in self.council if name in alive]
        empty = len(self.council) - len(seated)
        members = ", ".join(seated) + (f"; empty seats: {empty}" if empty else "")
        how = (f"{self.leader} is leader and decides alone" if self.method == "leader" else
               f"{self.council_name} ({members}) decides, by more than half of its members"
               if self.method == "council" else METHODS[self.method])
        held = [f"{name} is {title} and may {what.removeprefix('may ')}" if name in alive else f"The post of {title} is empty"
                for post, what in POSTS.items() if post in self.posts for name, title in [self.posts[post]]]
        offices = f" {'. '.join(held)}." if held else ""
        extra = f' Promise: "{self.rule}"' if self.rule else ""
        return (f"To change the law, {how}. Each person gives up to {self.food_share} food and "
                f"{self.timber_share} timber a day to the common store. {STORE_RULES[self.store_for].capitalize()}.{offices}{extra}")


NO_LAW = Law("nobody", "No law yet")


@dataclass(frozen=True)
class Town:
    people: tuple
    store: dict = field(default_factory=lambda: dict.fromkeys(ITEMS, 0))
    day: int = 0
    law: Law = NO_LAW
    fields: int = 0
    weather: str = "clear"
    planned: tuple = ()      # ((day, weather), ...) chosen by the clerk. Townspeople must never be told.
    coming: tuple = ()       # ((day, job, name), ...) newcomers called by the clerk. Also secret.
    dead: tuple = ()         # ((name, job, day, cause), ...)
    topics: tuple = ()
    newcomers: int = 0
    chronicle: str = ""      # the official town record, in the secretary's words
    chronicle_by: str = ""
    chronicle_day: int = 0
    kept_on: int = 0         # the last day the town voted to keep the people in power
    voted_on: int = 0        # the last election day that is over
    seed: int = 1

    def names(self) -> list:
        return [p.name for p in self.people]

    def person(self, name):
        return next((p for p in self.people if p.name == name), None)

    def with_person(self, changed):
        return replace(self, people=tuple(changed if p.name == changed.name else p for p in self.people))


def add_items(items: dict, extra: dict) -> dict:
    total = {k: items.get(k, 0) + extra.get(k, 0) for k in {**items, **extra}}
    if min(total.values(), default=0) < 0:
        raise ValueError(f"nobody can own less than nothing: {total}")
    return total


def tidy(text) -> str:
    """One line, with no double quotes, so nothing an agent wrote can end its own quotation and pass for a fact."""
    return " ".join(str(text).replace('"', "'").split())


def make_law(author: str, reply: dict, names: list, day: int) -> Law:
    """Turn an agent's proposal into a law, or raise ValueError saying what is wrong."""
    title, rule = (tidy(reply.get(key, "")) for key in ("title", "rule"))
    method, leader, store_for = reply.get("method"), reply.get("leader"), reply.get("store_for")
    if not title:
        raise ValueError("the plan needs a title")
    if method not in METHODS or store_for not in STORE_RULES:
        raise ValueError("method or store_for is not one of the choices")
    for key in ("food_share", "timber_share"):
        if type(reply.get(key)) is not int or not 0 <= reply[key] <= MAX_SHARE:
            raise ValueError(f"{key} must be a whole number from 0 to {MAX_SHARE}")
    if method == "leader" and leader not in names:
        raise ValueError(f"method is leader, so leader must be one of {names}")
    return Law(author, title[:60], method, leader if method == "leader" else None, reply["food_share"],
               reply["timber_share"], store_for, "" if rule.lower() in ("none", "no", "") else rule[:200], day)


def voting_method(town: Town) -> str:
    """The method in force. If the leader, or the whole council, has died, the town falls back to a majority vote."""
    if town.law.method == "leader" and town.law.leader not in town.names():
        return "majority"
    if town.law.method == "council" and not deciders(town):
        return "majority"
    return town.law.method


def deciders(town: Town) -> list:
    """The living council members, in the order they sit."""
    return [name for name in town.law.council if name in town.names()]


def count_approvals(ballots: dict, plan_count: int) -> list:
    for voter, answers in ballots.items():
        if len(answers) != plan_count:
            raise ValueError(f"{voter} did not vote on every plan")
    return [sum(1 for answers in ballots.values() if answers[i]) for i in range(plan_count)]


def leading_plans(approvals: list, voters: int, method: str) -> list:
    """Plans with enough yes votes that share the top score. Two or more means a tie."""
    needed = voters if method == "everyone" else voters // 2 + 1
    top = max(approvals, default=0)
    return [i for i, yes in enumerate(approvals) if yes == top] if voters and top >= needed else []


def runoff_winner(picks: dict) -> int | None:
    if not picks:
        return None
    plan, votes = Counter(picks.values()).most_common(1)[0]
    return plan if votes * 2 > len(picks) else None


def town_to_dict(town: Town) -> dict:
    return asdict(town)


def _known(cls, data: dict) -> dict:
    names = {f.name for f in fields(cls)}
    return {k: v for k, v in data.items() if k in names}


def town_from_dict(data: dict) -> Town:
    people = tuple(Person(**{**_known(Person, p), "diary": tuple(p.get("diary", ())),
                       "instructions": tuple(p["instructions"])}) for p in data["people"])
    pairs = {key: tuple(tuple(x) if isinstance(x, list) else x for x in data.get(key, ()))
             for key in ("planned", "coming", "dead", "topics")}
    law = _known(Law, data["law"])
    law = Law(**{**law, "council": tuple(law.get("council", ())),
                 "posts": {post: tuple(held) for post, held in law.get("posts", {}).items()}})
    return Town(**{**_known(Town, data), **pairs, "people": people, "law": law})
