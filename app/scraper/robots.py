"""A small robots.txt matcher that understands `*` and `$`. Pure code.

Python's urllib.robotparser treats `Disallow: /*?*mtl_*` as a literal path, so it would
let the scraper fetch pages montreal.ca forbids. This follows RFC 9309 (the rules Google
uses): the most specific user-agent group applies, the longest matching rule wins, and
Allow wins a tie.
"""

import re
from dataclasses import dataclass, field
from typing import Self
from urllib.parse import urlsplit


@dataclass(frozen=True)
class _Rule:
    allow: bool
    pattern: str

    def matches(self, target: str) -> bool:
        anchored = self.pattern.endswith("$")
        body = self.pattern[:-1] if anchored else self.pattern
        regex = ".*".join(re.escape(part) for part in body.split("*"))
        return re.match(regex + ("$" if anchored else ""), target) is not None


@dataclass
class RobotsRules:
    # user-agent token (lowercase) -> its rules. "*" is the default group.
    groups: dict[str, list[_Rule]] = field(default_factory=dict)

    @classmethod
    def allow_all(cls) -> Self:
        return cls()

    @classmethod
    def parse(cls, text: str) -> Self:
        rules = cls()
        agents: list[str] = []
        reading_agents = False
        for raw_line in text.splitlines():
            line = raw_line.split("#", 1)[0].strip()
            key, separator, value = line.partition(":")
            if not separator:
                continue
            key, value = key.strip().lower(), value.strip()
            if key == "user-agent":
                if not reading_agents:  # a new group starts
                    agents = []
                agents.append(value.lower())
                rules.groups.setdefault(value.lower(), [])
                reading_agents = True
            elif key in ("allow", "disallow"):
                reading_agents = False
                if value:  # an empty Disallow means "nothing is disallowed"
                    for agent in agents:
                        rules.groups[agent].append(_Rule(allow=key == "allow", pattern=value))
        return rules

    def allows(self, user_agent: str, url: str) -> bool:
        parts = urlsplit(url)
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        matching = [rule for rule in self._rules_for(user_agent) if rule.matches(target)]
        if not matching:
            return True
        # Longest pattern wins; on a tie, Allow (True) sorts above Disallow.
        best = max(matching, key=lambda rule: (len(rule.pattern), rule.allow))
        return best.allow

    def _rules_for(self, user_agent: str) -> list[_Rule]:
        # "PoolMyFinger/0.1 (+https://...)" is matched by its product name, "poolmyfinger".
        product = user_agent.split("/", 1)[0].strip().lower()
        specific = [agent for agent in self.groups if agent != "*" and agent in product]
        if specific:
            return self.groups[max(specific, key=len)]
        return self.groups.get("*", [])
