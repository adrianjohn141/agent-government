"""Who could die soon. Works it out by playing the next two days with nobody working or helping."""
from dataclasses import dataclass, replace

from town.government import holder
from town.work import live_day
from town.world import FOOD_NEEDED_PER_DAY, FULL_HEALTH, Town

DAYS_AHEAD = 2


@dataclass(frozen=True)
class Danger:
    name: str
    health: int
    today: bool
    hunger: bool
    weather: str | None

    def text(self) -> str:
        why = [*(["not enough food"] if self.hunger else []), *([f"the {self.weather}"] if self.weather else [])]
        helps = [*([f"{FOOD_NEEDED_PER_DAY} food a day"] if self.hunger else []),
                 *({"storm": ["a shelter"], "frost": ["1 timber to burn"]}.get(self.weather, [])), "healing"]
        when = "TODAY" if self.today else "by tomorrow"
        return (f"{self.name} could die {when} if nothing changes. Health {self.health} of {FULL_HEALTH}. "
                f"Cause: {' and '.join(why) or 'weakness'}. What would help: {', '.join(helps)}.")


def _forecast(town: Town, weather: str, first: tuple = ()) -> list:
    dangers, hungry, hurt, future = [], set(), set(), town
    for ahead in range(DAYS_AHEAD):
        future, reports, _ = live_day(future, weather, {}, lambda: 1.0, first)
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
        items={**p.items, "timber": 0} if weather == "frost" else p.items) for p in town.people)
    if weather == "frost":              # they may use up their own timber, then burn the store's
        town = replace(town, store={**town.store, "timber": max(0, town.store.get("timber", 0) - others)})
    return replace(town, people=people)


def find_dangers(town: Town, weather: str) -> list:
    """Uses only today's weather. Tomorrow's may be the clerk's secret, so it must not shape a public warning.

    Each person is judged by the worst that others could do to them. A storekeeper may serve anyone last, so with one
    in charge each person is judged as if they were last in line."""
    keeper = holder(town, "storekeeper") is not None
    return [danger for name in town.names()
            for danger in _forecast(_worst_case(town, weather, name), weather,
                                    tuple(n for n in town.names() if n != name) if keeper else ())
            if danger.name == name]
