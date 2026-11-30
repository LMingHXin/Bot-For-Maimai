from dataclasses import dataclass, field

from . import constantdata


@dataclass
class Player:
    user_id: str
    role: str
    general: str = ""
    health: int = 0
    max_health: int = 0
    skill: list = field(default_factory=list)
    equipment: dict = field(default_factory=dict)
    hand: list = field(default_factory=list)
    delayed: list = field(default_factory=list)
    alive: bool = True
    IS_CARDING: bool = False

    def select(self, name):
        data = constantdata.generals[name]
        self.general = name
        self.max_health = data["health"]
        self.health = self.max_health
        self.skill = list(data["skills"])

    def change_health(self, amount):
        self.health = min(self.max_health, self.health + amount)
        return "DYING" if self.health <= 0 else "ALIVE"
