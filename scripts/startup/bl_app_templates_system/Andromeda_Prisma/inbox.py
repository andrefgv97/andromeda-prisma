# SPDX-License-Identifier: GPL-3.0-or-later
"""An in-memory inbox. Approval exists only on the human side of the bridge."""

import copy
import secrets
import time
from collections import OrderedDict
from dataclasses import dataclass, field

from . import engine
from .schema import Invalid


@dataclass
class Proposal:
    receipt: str
    client: str
    scene: str
    plan: dict
    status: str = "pending"
    when: float = field(default_factory=time.monotonic)
    result: dict = field(default_factory=dict)

    def report(self):
        return {
            "id": self.receipt,
            "state": self.status,
            "title": self.plan["title"],
            "scene": self.scene,
            "steps": len(self.plan["steps"]),
            **self.result,
        }


class Inbox:
    MAX_PENDING = 12
    MAX_HISTORY = 48

    def __init__(self):
        self.items = OrderedDict()
        self.current = ""
        self.generation = 0

    def clear(self):
        self.items.clear()
        self.current = ""
        self.generation += 1

    def pending(self):
        return [p for p in self.items.values() if p.status == "pending"]

    def active(self):
        item = self.items.get(self.current)
        if item and item.status == "pending":
            return item
        return next(iter(self.pending()), None)

    def get(self, receipt):
        if receipt not in self.items:
            raise Invalid("No se encontró el recibo en esta sesión.")
        return self.items[receipt]

    def submit(self, scene, plan, client="Prisma"):
        for p in self.pending():
            if p.client == client and p.plan == plan:
                return p
        if len(self.pending()) >= self.MAX_PENDING:
            raise Invalid("La bandeja está llena. Revisa o descarta propuestas.")
        engine.preflight(scene, plan)
        item = Proposal(secrets.token_hex(12), client, scene.name, copy.deepcopy(plan))
        self.items[item.receipt] = item
        if not self.current or self.get(self.current).status != "pending":
            self.current = item.receipt
        self.generation += 1
        return item

    def finish(self, proposal, status):
        proposal.status = status
        self.generation += 1
        history = [id_ for id_, item in self.items.items() if item.status != "pending"]
        for receipt in history[: -self.MAX_HISTORY]:
            del self.items[receipt]
        self.current = ""
        active = self.active()
        if active:
            self.current = active.receipt

    def decide(self, scene, receipt, accept):
        proposal = self.get(receipt)
        if proposal.status != "pending":
            raise Invalid("Esta propuesta ya se resolvió.")
        if accept:
            take = engine.make_take(scene, proposal.plan, origin=proposal.client)
            proposal.result = {"take": take.scene, "names": take.names, "created": take.objects}
        self.finish(proposal, "accepted" if accept else "rejected")
        return proposal

    def cancel(self, receipt, client):
        proposal = self.get(receipt)
        if proposal.client != client or proposal.status != "pending":
            raise Invalid("Solo puedes retirar una propuesta propia pendiente.")
        self.finish(proposal, "withdrawn")
        return proposal
