"""Descriptive diagnostics, deliberately not a gameplay fitness function."""
from collections import Counter, defaultdict

from .accounting import World


class Diagnostics(World):
    def __init__(self, spec, initial, *, reversal_window=14):
        super().__init__(spec)
        self.window = reversal_window
        self.changes = Counter()
        self.reversals = Counter()
        self.previous = {}
        self.idle = Counter()
        self.longest_idle = Counter()
        self.actions = defaultdict(Counter)
        self.last = None
        self.min_population = None
        self.max_hungry = 0
        self.max_gini = 0.0
        self.flows = Counter()
        self.initial_population = None
        self.lifecycle_durations = defaultdict(list)
        self.lifecycle_charges = defaultdict(Counter)
        self.intelligence_opportunities = Counter()

    def change(self, kind, key, old, new, day):
        if old == new:
            return
        self.changes[kind] += 1
        prev = self.previous.get((kind, key))
        if prev and prev[0] == new and day - prev[1] <= self.window:
            self.reversals[kind] += 1
        self.previous[(kind, key)] = (old, day)

    def step(self, event):
        before, after = event.before, event.after
        get = self.get
        a, action = event.command.actor, event.command.name
        day = int(get(before, "day"))
        role = get(before, "role", a)
        # Reset the reversal sequence on actual cargo purchase/sale, not on
        # arrival at a supplier. Count only redirections of the same cargo.
        if event.outcome in ("purchased", "sold"):
            self.previous.pop(("cargo_redirection", a), None)
        if action == "redirect_cargo":
            self.change("cargo_redirection", a, get(before, "market_goal", a),
                        get(after, "market_goal", a), day)
        self.actions[role][action] += 1
        idle = action in ("rest", "camp")
        self.idle[a] = self.idle[a] + 1 if idle else 0
        self.longest_idle[a] = max(self.longest_idle[a], self.idle[a])
        fields = (
            ("market_goal", "Agent"), ("military_goal", "Agent"),
            ("military_order", "Agent"), ("mandate", "Agent"),
            ("council_goal", "Faction"), ("endorsement", "Faction"),
            ("control", "Settlement"), ("recognition", "Settlement"),
            ("market_restricted", "Settlement"),
        )
        for field, typ in fields:
            i, decl = self.fields[field]
            old, new = before.values[i], after.values[i]
            if old is new or old == new:
                continue
            for key, x, y in zip(self.spec.types[typ], old, new):
                self.change(field, key, self.spec.decode(decl.returns, x),
                            self.spec.decode(decl.returns, y), day)
        if action == "offer_commission":
            faction = get(before, "allegiance", a)
            target = get(before, "council_goal", faction)
            seen = int(get(before, "fort_report_day", a))
            self.intelligence_opportunities["commission_offers"] += 1
            if (get(before, "fort_report_target", a) == target and
                    get(before, "fort_report", a) != "unknown" and day // 7 - seen // 7 <= 1):
                self.intelligence_opportunities["offers_with_recent_target_report"] += 1
        old = None if get(before, "crown_vacant") else get(before, "sovereign")
        new = None if get(after, "crown_vacant") else get(after, "sovereign")
        self.change("sovereignty", "crown", old, new, day)

    def sample(self, row):
        population = row["civilians"] + row["military"] + row.get("displaced", 0)
        if self.initial_population is None:
            self.initial_population = population
            self.min_population = population
        self.min_population = min(self.min_population, population)
        self.max_hungry = max(self.max_hungry, row["hungry_towns"])
        self.max_gini = max(self.max_gini, row["money_gini"])
        self.flows.update(row["flows"])
        self.last = row

    def episode(self, row):
        key = (row["kind"], row["status"])
        self.lifecycle_durations[key].append(row["duration_days"])
        self.lifecycle_charges[key].update(
            {k: row[k] for k in ("actor_activations", "grain_consumed",
                                  "money_received", "money_spent", "target_changes")})

    def summary(self):
        population = self.last["civilians"] + self.last["military"] + self.last.get("displaced", 0)
        lifecycle = {}
        for (kind, status), durations in sorted(self.lifecycle_durations.items()):
            ordered = sorted(durations)
            n = len(ordered)
            median = (ordered[(n - 1) // 2] + ordered[n // 2]) / 2
            lifecycle.setdefault(kind, {})[status] = dict(
                count=n, median_days=median, max_days=max(ordered),
                **self.lifecycle_charges[kind, status])
        return dict(initial_population=self.initial_population,
                    final_population=population, minimum_population=self.min_population,
                    final_civilians=self.last["civilians"], final_military=self.last["military"],
                    final_displaced=self.last.get("displaced", 0),
                    same_cargo_reversals=self.reversals["cargo_redirection"],
                    max_hungry_towns=self.max_hungry, max_money_gini=self.max_gini,
                    reversal_window_days=self.window,
                    changes=dict(self.changes), reversals=dict(self.reversals),
                    longest_idle_activations=dict(self.longest_idle.most_common(20)),
                    actions_by_role={r: dict(c) for r, c in self.actions.items()},
                    cumulative_flows=dict(self.flows), lifecycles=lifecycle,
                    final_reports=self.last["reports"],
                    intelligence_opportunities=dict(self.intelligence_opportunities))
