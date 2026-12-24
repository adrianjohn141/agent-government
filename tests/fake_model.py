"""A stand-in for the model. Answers every question with a valid default, or with what a test asks for."""
from town.brain import BadReply


class FakeModel:
    def __init__(self, **special):
        self.special, self.seen = special, []      # special: {field name: value or function(role, prompt)}

    def __call__(self, role, prompt, fields, check=lambda r: r):
        self.seen.append((role, prompt))
        reply = {name: self._answer(name, kind, role, prompt) for name, kind in fields.items()}
        try:
            return check(reply)
        except ValueError as error:
            raise BadReply(str(error)) from error

    def _answer(self, name, kind, role, prompt):
        if name in self.special:
            value = self.special[name]
            return value(role, prompt) if callable(value) else value
        if "enum" in kind:
            return "no" if "no" in kind["enum"] else kind["enum"][0]
        return kind.get("minimum", 0) if kind["type"] == "integer" else f"some {name} {len(self.seen)}"


def is_townsperson(role):
    return role.startswith("You are ") and "Your own AGENTS.md" in role


def speaker(role):
    return role.removeprefix("You are ").split(",")[0]
