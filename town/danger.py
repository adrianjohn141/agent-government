"""Who could die soon. Works it out by playing the next two days with nobody working or helping."""
from dataclasses import dataclass, replace

from town.government import holder
from town.work import USES_TIMBER, live_day
from town.world import FOOD_NEEDED_PER_DAY, FULL_HEALTH, Town

DAYS_AHEAD = 2
PLENTY = 99                  # coins: others may earn or get enough today to buy the store empty


@dataclass(frozen=True)
class Danger:
    name: str
    health: int
    today: bool
    hunger: bool
    weather: str | None

    def text(self) -> str:
        why = [*(["not enough food"] if self.hunger else []), *([f"the {self.weather}"] if self.weather else [])]
        helps = [*([f"{FOOD_NEEDED_PER_DAY} food a day, or coins to buy it"] if self.hunger else []),
                 *({"storm": ["a shelter"], "frost": ["1 timber to burn"]}.get(self.weather, [])), "healing"]
        when = "TODAY" if self.today else "by tomorrow"
        return (f"{self.name} could die {when} if nothing changes. Health {self.health} of {FULL_HEALTH}. "
                f"Cause: {' and '.join(why) or 'weakness'}. What would help: {', '.join(helps)}.")


def _forecast(town: Town, weather: str, first: tuple = (), works: dict | None = None) -> list:
    dangers, hungry, hurt, future = [], set(), set(), town
    for ahead in range(DAYS_AHEAD):
        future, reports, _ = live_day(future, weather, works or {} if ahead == 0 else {}, lambda: 1.0, first)
        for report in reports:
            if report.hunger_harm:
                hungry.add(report.name)
            if report.weather_harm:
                hurt.add(report.name)
            if report.died:
                dangers.append(Danger(report.name, town.person(report.name).health, ahead == 0,
                                      report.name in hungry, weather if report.name in hurt else None))
    return dangers


def _worst_case(town: Town, weather: str, name: str) -> Town:
    """The town if everyone else's choices today go badly for this person."""
    others = len(town.people) - 1
    people = tuple(p if p.name == name else replace(
        p, given=max(p.given, 1),       # one gift, or the law's share, gives them a right to the store
        items={**p.items, "coins": p.items.get("coins", 0) + PLENTY, **({"timber": 0} if weather == "frost" else {})}) for p in town.people)
    if weather == "frost":              # they may use up their own timber, then burn the store's
        town = replace(town, store={**town.store, "timber": max(0, town.store.get("timber", 0) - others)})
    return replace(town, people=people)


def find_dangers(town: Town, weather: str, works: dict | None = None) -> list:
    """Uses only today's weather. Tomorrow's may be the clerk's secret, so it must not shape a public warning.

    Each person is judged by the worst that others could do to them. A storekeeper may serve anyone last, so with one
    in charge each person is judged as if they were last in line. `works` is what people have chosen so far today: a job
    that uses up someone's own timber can kill them in a frost. What a job might earn never hides a danger."""
    keeper, found = holder(town, "storekeeper") is not None, []
    for name in town.names():
        first = tuple(n for n in town.names() if n != name) if keeper else ()
        mine = (works or {}).get(name)
        plans = [{}] + ([{name: mine}] if mine and mine.kind in USES_TIMBER else [])
        dangers = [danger for plan in plans for danger in _forecast(_worst_case(town, weather, name), weather, first, plan)
                   if danger.name == name]
        found += sorted(dangers, key=lambda d: not d.today)[:1]
    return found
