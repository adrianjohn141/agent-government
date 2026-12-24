"""Who could die soon. Works it out by playing the next two days with nobody working or helping."""
from dataclasses import dataclass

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


def find_dangers(town: Town, weather: str) -> list:
    """Uses only today's weather. Tomorrow's may be the clerk's secret, so it must not shape a public warning."""
    dangers, hungry, hurt, future = [], set(), set(), town
    for ahead in range(DAYS_AHEAD):
        future, reports, _ = live_day(future, weather, {}, lambda: 1.0)
        for report in reports:
            if report.hunger_harm:
                hungry.add(report.name)
            if report.weather_harm:
                hurt.add(report.name)
            if report.died:
                dangers.append(Danger(report.name, town.person(report.name).health, ahead == 0,
                                      report.name in hungry, weather if report.name in hurt else None))
    return dangers
