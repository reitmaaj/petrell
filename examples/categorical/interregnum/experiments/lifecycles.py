"""Trace actual commitments, not ratios of unrelated action counters.

Each episode has a distinct identity. Open episodes at the horizon are
right-censored; neither an unfinished mission nor a superseded policy is
automatically a failure. Expenditure in overlapping episodes is not additive.
"""
from collections import Counter

from .accounting import World


class Lifecycles(World):
    def __init__(self, spec, initial, emit):
        super().__init__(spec)
        self.emit = emit
        self.open = {}
        self.serial = 0
        self.counts = Counter()
        self.companies = spec.types["Formation"]
        self.councils = tuple(self.get(initial, "council_of", f)
                              for f in spec.types["Faction"])
        for a in spec.types["Agent"]:
            self.sync_agent(initial, a, None)
        for s in spec.types["Settlement"]:
            self.sync_town(initial, s, None)
        for f in spec.types["Faction"]:
            for g in spec.types["Faction"]:
                if f != g:
                    self.sync_offer(initial, f, g, None)
        self.sync_crown(initial, None)

    def start(self, key, state, target, stage, *, event=None):
        self.serial += 1
        self.open[key] = dict(id=self.serial, kind=key[0], actor=key[1],
                              target=target, stage=stage, initial_target=target, initial_stage=stage,
                              started_day=int(self.get(state, "day")),
                              started_revision=state.revision,
                              origin="initial" if event is None else event.command.name,
                              actor_activations=0, grain_consumed=0,
                              money_received=0, money_spent=0,
                              target_changes=0, actions={}, milestones=[])

    def close(self, key, state, status, reason):
        row = self.open.pop(key)
        row.update(ended_day=int(self.get(state, "day")),
                   ended_revision=state.revision, status=status, reason=reason)
        row["duration_days"] = row["ended_day"] - row["started_day"]
        self.counts[(row["kind"], status)] += 1
        self.emit(row)

    def update(self, key, state, target, stage, event, *, active=True,
               end="ended", retarget=False):
        reason = event.outcome if event else "initial"
        row = self.open.get(key)
        if row and (not active or (row["target"] != target and not retarget)):
            self.close(key, state, end if not active else "superseded", reason)
            row = None
        if not active:
            return
        if row is None:
            self.start(key, state, target, stage, event=event)
            row = self.open[key]
        elif row["target"] != target:
            row["target_changes"] += 1
            row["milestones"].append(dict(revision=state.revision,
                                          day=int(self.get(state, "day")),
                                          target=target, previous_target=row["target"]))
            row["target"] = target
        if row["stage"] != stage:
            row["stage"] = stage
            row["milestones"].append(dict(revision=state.revision,
                                          day=int(self.get(state, "day")), stage=stage))

    def sync_agent(self, state, a, event):
        get = self.get
        out = event.outcome if event else ""
        if get(state, "merchant", a):
            mission = get(state, "mission", a)
            self.update(("trade", a), state, get(state, "market_goal", a), mission,
                        event, active=mission != "idle", retarget=True,
                        end="fulfilled" if out == "sold" else "abandoned" if
                        out == "supply_abandoned" else "ended")
        if a in self.companies:
            requested = get(state, "recon_requested", a)
            order = get(state, "military_order", a)
            target = get(state, "recon_goal", a)
            stage = "requested"
            if order == "recon":
                stage = "accepted"
                if (get(state, "fort_report_target", a) == target and
                        get(state, "fort_report", a) != "unknown" and
                        not get(state, "dispatch_sent", a)):
                    stage = "report_ready"
            self.update(("recon", a), state, target, stage, event, active=requested,
                        end={"dispatch_sent": "fulfilled", "recon_cancelled": "cancelled",
                             "recon_abandoned": "abandoned",
                             "withdrawal_ordered": "abandoned"}.get(out, "ended"))
            commission = get(state, "commission", a)
            self.update(("commission", a), state, get(state, "commission_goal", a),
                        commission, event, active=commission != "none",
                        end={"commission_fulfilled": "fulfilled", "commission_defaulted": "failed",
                             "commission_cancelled": "cancelled",
                             "commission_released": "released"}.get(out, "ended"))
            target = get(state, "military_goal", a)
            side, controller = get(state, "allegiance", a), get(state, "control", target)
            hostile = not get(state, "pact", side, controller)
            campaign = order == "assault" and hostile
            end = ("fulfilled" if controller == side else "released" if not hostile
                   else "abandoned")
            self.update(("campaign", a), state, target, "assault", event,
                        active=campaign, end=end)
        if a in self.councils:
            faction = get(state, "allegiance", a)
            for kind, field, args in (
                    ("mandate", "mandate", (a,)),
                    ("council_goal", "council_goal", (faction,)),
                    ("endorsement", "endorsement", (faction,))):
                self.update((kind, a), state, get(state, field, *args), "held", event)

    def sync_town(self, state, s, event):
        controller, recognized = (self.get(state, k, s) for k in ("control", "recognition"))
        self.update(("recognition", self.get(state, "settlement_agent", s)), state, controller, "disputed", event,
                    active=controller != recognized, end="resolved")

    def sync_offer(self, state, f, g, event):
        get = self.get
        key = ("peace_offer", get(state, "council_of", f), g)
        self.update(key, state, g, "offered", event,
                    active=get(state, "peace_offer", f, g),
                    end="fulfilled" if get(state, "pact", f, g) else "withdrawn")

    def sync_crown(self, state, event):
        self.update(("sovereignty", "crown"), state, self.get(state, "sovereign"),
                    "seated", event, active=not self.get(state, "crown_vacant"),
                    end="vacated")

    def changed(self, before, after, name):
        i, field = self.fields[name]
        old, new = before.values[i], after.values[i]
        if old is new:
            return ()
        return tuple(self.spec.decode(field.args[0], j)
                     for j, (x, y) in enumerate(zip(old, new)) if x != y)

    def step(self, event):
        before, after = event.before, event.after
        a, action = event.command.actor, event.command.name
        get = self.get
        # Charge ending actions to the old episode, not to the subsequent
        # policy. Starting actions are charged below to newly opened episodes.
        old_keys = set(self.open)

        def charge(row):
            row["actor_activations"] += 1
            row["actions"][action] = row["actions"].get(action, 0) + 1
            delta = int(get(after, "money", a)) - int(get(before, "money", a))
            row["money_received"] += max(0, delta)
            row["money_spent"] += max(0, -delta)
            if a in self.companies:
                row["grain_consumed"] += int(get(after, "military_consumed", a))

        for key, row in self.open.items():
            if key[1] == a:
                charge(row)

        affected = {a}
        for field in ("recon_requested", "recon_goal", "commission", "commission_goal"):
            affected.update(self.changed(before, after, field))
        # Control and diplomacy can terminate another company's campaign.
        if (self.changed(before, after, "control") or
                before.values[self.fields["pact"][0]] != after.values[self.fields["pact"][0]]):
            affected.update(self.companies)
        for actor in sorted(affected):
            self.sync_agent(after, actor, event)
        for s in sorted(set(self.changed(before, after, "control")) |
                        set(self.changed(before, after, "recognition"))):
            self.sync_town(after, s, event)
        if action in ("offer_peace", "accept_peace", "retract_peace"):
            f = get(before, "allegiance", a)
            g = dict(event.command.arguments)["g"]
            self.sync_offer(after, f, g, event)
            self.sync_offer(after, g, f, event)
        if action in ("seat_sovereign", "vacate_crown"):
            self.sync_crown(after, event)
        for key, row in self.open.items():
            if key[1] == a and key not in old_keys:
                # A switch between two episodes of the same kind belongs
                # only to the old episode, rather than counting it twice.
                # New kinds (e.g. accepted mission) own their opening action.
                charge(row)

    def finish(self, state, *, reason="horizon"):
        for key in list(self.open):
            self.close(key, state, "unresolved", reason)
        summary = {}
        for (kind, status), count in sorted(self.counts.items()):
            summary.setdefault(kind, {})[status] = count
        return summary
