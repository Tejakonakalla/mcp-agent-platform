"""Role-based tool permission engine. Default deny; enforced OUTSIDE the LLM."""
from __future__ import annotations

import json
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

ALLOW, APPROVAL, DENY = "allow", "approval", "deny"


@dataclass(frozen=True)
class Decision:
    effect: str
    reason: str


class PolicyEngine:
    def __init__(self, roles: dict):
        self.roles = roles

    @classmethod
    def from_file(cls, path: Path) -> "PolicyEngine":
        return cls(json.loads(Path(path).read_text())["roles"])

    @staticmethod
    def _match(patterns: list[str], tool: str) -> str | None:
        return next((p for p in patterns if fnmatchcase(tool, p)), None)

    def decide(self, role: str, tool: str) -> Decision:
        r = self.roles.get(role)
        if r is None:
            return Decision(DENY, f"unknown role '{role}'")
        if (p := self._match(r.get("deny", []), tool)):
            return Decision(DENY, f"explicitly denied by rule '{p}'")
        if (p := self._match(r.get("approval", []), tool)):
            return Decision(APPROVAL, f"requires human approval (rule '{p}')")
        if (p := self._match(r.get("allow", []), tool)):
            return Decision(ALLOW, f"allowed by rule '{p}'")
        return Decision(DENY, "no matching allow rule (default deny)")

    def can_approve(self, approver_role: str, tool: str, requester: str, approver: str) -> tuple[bool, str]:
        if requester == approver:
            return False, "separation of duties: you cannot approve your own request"
        r = self.roles.get(approver_role)
        if r is None or not self._match(r.get("can_approve", []), tool):
            return False, f"role '{approver_role}' may not approve '{tool}'"
        return True, "ok"
