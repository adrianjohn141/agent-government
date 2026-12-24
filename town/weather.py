"""Seasons and weather. The clerk may override nature; see `plan_weather`."""
import random
from dataclasses import replace

DAYS_PER_SEASON = 10
SEASONS = ("spring", "summer", "autumn", "winter")
WEATHER = {
    "clear": "clear and mild",
    "rain": "steady rain, good for crops",
    "storm": "a violent storm; anyone without a shelter gets hurt",
    "frost": "a hard frost; anyone who cannot burn 1 timber gets hurt, and crops barely grow",
    "drought": "a dry, scorching drought; crops barely grow",
    "flood": "a flood; the fields are under water and no crops grow at all",     # never by chance, only if the clerk calls it
}
ODDS = {
    "spring": {"clear": 5, "rain": 4, "storm": 1},
    "summer": {"clear": 6, "rain": 2, "drought": 3},
    "autumn": {"clear": 4, "rain": 3, "storm": 2, "frost": 1},
    "winter": {"clear": 4, "rain": 1, "storm": 1, "frost": 4},
}
CHANCE_IT_STAYS = 0.35
MAX_WAIT, MAX_LENGTH = 3, 10


def season_of(day: int) -> str:
    return SEASONS[(max(day, 1) - 1) // DAYS_PER_SEASON % len(SEASONS)]


def day_luck(town_seed: int, day: int, what: str = "") -> random.Random:
    """The same day always gets the same luck, so a replayed day is the same day. `what` gives a separate run of luck."""
    return random.Random(f"{town_seed}-{day}" + (f"-{what}" if what else ""))


def weather_for(town, day: int) -> str:
    planned = dict(town.planned)
    if day in planned:
        return planned[day]
    luck, odds = day_luck(town.seed, day), ODDS[season_of(day)]
    if day - 1 in planned:      # weather the clerk called for ends when it was meant to
        odds = {kind: n for kind, n in odds.items() if kind != planned[day - 1]}
    if town.weather in odds and luck.random() < CHANCE_IT_STAYS:
        return town.weather
    return luck.choices(list(odds), list(odds.values()))[0]


def plan_weather(town, weather: str, first_day: int, length: int):
    """The clerk's hidden choice. A newer plan replaces an older one on the same days."""
    if weather not in WEATHER:
        raise ValueError(f"unknown weather: {weather}")
    chosen = {first_day + i: weather for i in range(max(1, min(length, MAX_LENGTH)))}
    kept = {day: kind for day, kind in town.planned if day >= town.day}
    return replace(town, planned=tuple(sorted({**kept, **chosen}.items())))
