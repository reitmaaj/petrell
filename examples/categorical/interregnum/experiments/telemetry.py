"""Read-only daily state samples and event-derived flows."""
from collections import Counter

from .accounting import World, TOWN_ACTIONS


class Telemetry(World):
    def __init__(self, spec):
        super().__init__(spec)
        self.agents = spec.types["Agent"]
        self.towns = spec.types["Settlement"]
        self.companies = spec.types["Formation"]
        self.factions = spec.types["Faction"]
        self.flows = Counter()

    def step(self, event):
        before, after = event.before, event.after
        get = self.get
        a, action = event.command.actor, event.command.name
        out = event.outcome
        if action in TOWN_ACTIONS:
            s = get(before, "agent_settlement", a)
            for field in ("grain_produced", "grain_consumed", "grain_curtailed",
                          "craft_produced", "craft_curtailed", "tax_paid"):
                self.flows[field] += int(get(after, field, s))
            if "displaced" in self.fields:
                for field in ("civilian_deaths", "displaced_deaths", "displaced_consumed", "resettled"):
                    self.flows[field] += int(get(after, field, s))
            else:
                self.flows["civilian_deaths"] += max(0, int(get(before, "population", s)) -
                                                       int(get(after, "population", s)))
        if get(before, "role", a) == "formation":
            self.flows["military_consumed"] += int(get(after, "military_consumed", a))
            self.flows["desertions"] += int(get(after, "deserted", a))
        if action == "release_to_catchment":
            self.flows["released_to_catchment"] += 1
        if action == "demobilize":
            self.flows["demobilizations"] += 1
        if action in ("recruit", "reconstitute_company"):
            self.flows["mobilizations"] += 1
        if action == "attack_company":
            self.flows["battle_losses"] += 1
        if action == "forage":
            self.flows["foraged"] += int(get(after, "foraged", a))
        if out == "sold":
            self.flows["lots_sold"] += 1
            self.flows["trade_profit"] += (int(get(after, "money", a)) -
                                          int(get(before, "money", a)) -
                                          int(get(before, "cargo_cost", a)))
        if action in ("remit_royal_due", "royal_subsidy", "grant_relief",
                      "subsidize_company", "accept_commission"):
            self.flows[action + "_coins"] += abs(int(get(after, "money", a)) -
                                                int(get(before, "money", a)))
        if out in ("purchase_refused", "sale_refused"):
            self.flows[out] += 1
        if action == "advance_day":
            return self.sample(after)
        return None

    def sample(self, state, *, partial=False):
        get = self.get
        day = int(get(state, "day"))
        towns = {}
        for s in self.towns:
            a = get(state, "settlement_agent", s)
            towns[s] = {k: get(state, k, s) for k in (
                "population", "hunger", "grievance", "control", "recognition",
                "fortification", "market_restricted")}
            if "displaced" in self.fields:
                towns[s].update(displaced=int(get(state, "displaced", s)),
                                displaced_hunger=int(get(state, "displaced_hunger", s)))
            towns[s].update(money=int(get(state, "money", a)),
                            grain=int(get(state, "stock", a, "grain")),
                            allegiance=get(state, "allegiance", a))
        companies = {}
        for a in self.companies:
            companies[a] = {k: get(state, k, a) for k in (
                "strength", "cohesion", "military_order", "military_goal",
                "commission", "recon_requested", "location", "allegiance")}
            companies[a].update(money=int(get(state, "money", a)),
                                grain=int(get(state, "stock", a, "grain")),
                                iron=int(get(state, "stock", a, "iron")))
        councils = {}
        for f in self.factions:
            a = get(state, "council_of", f)
            councils[f] = dict(money=int(get(state, "money", a)),
                              mandate=get(state, "mandate", a),
                              goal=get(state, "council_goal", f),
                              endorsement=get(state, "endorsement", f),
                              votes=int(get(state, "votes", f)))
        reports = Counter()
        report_details = {}
        merchants = {}
        for a in self.agents:
            if get(state, "merchant", a):
                merchants[a] = {k: get(state, k, a) for k in (
                    "location", "mission", "market_goal", "cargo", "cargo_cost", "trade_good", "money")}
            report = get(state, "fort_report", a)
            if report != "unknown":
                target = get(state, "fort_report_target", a)
                seen = int(get(state, "fort_report_day", a))
                reports["known_fort"] += 1
                reports["recent_fort"] += int(day // 7 - seen // 7 <= 1)
                accurate = report == get(state, "fortification", target)
                reports["accurate_fort"] += int(accurate)
                report_details.setdefault(a, {})["fort"] = dict(target=target, observed_day=seen,
                                                                 value=report, accurate=accurate)
            access = get(state, "access_report", a)
            if access != "unknown":
                target = get(state, "access_report_target", a)
                seen = int(get(state, "access_report_day", a))
                blocked = (get(state, "market_restricted", target) and
                           not get(state, "pact", get(state, "allegiance", a),
                                   get(state, "control", target)))
                reports["known_access"] += 1
                reports["recent_access"] += int(day // 7 - seen // 7 <= 1)
                accurate = access == ("refused" if blocked else "permitted")
                reports["accurate_access"] += int(accurate)
                report_details.setdefault(a, {})["access"] = dict(target=target, observed_day=seen,
                                                                   value=access, accurate=accurate)
        stock = Counter()
        for (a, g), value in self.stock(state).items():
            stock[g] += value
        for a in self.agents:
            stock[get(state, "trade_good", a)] += int(get(state, "cargo", a))
        coins = [int(get(state, "money", a)) for a in self.agents]
        # Gini across all agent balances (including zero balances).
        ordered = sorted(coins)
        total = sum(coins)
        gini = (sum((2*i - len(coins) - 1)*v for i, v in enumerate(ordered, 1)) /
                (len(coins)*total)) if total else 0.0
        record = dict(day=day, revision=state.revision, partial=partial,
                      civilians=sum(int(t["population"]) for t in towns.values()),
                      military=sum(int(c["strength"]) for c in companies.values()),
                      displaced=sum(t.get("displaced", 0) for t in towns.values()),
                      active_companies=sum(int(c["strength"]) > 0 for c in companies.values()),
                      unfed_companies=sum(int(c["strength"]) > 0 and c["grain"] == 0
                                          for c in companies.values()),
                      laden_merchants=sum(int(m["cargo"]) > 0 for m in merchants.values()),
                      hungry_towns=sum(int(t["hunger"]) > 0 for t in towns.values()),
                      empty_towns=sum(t["population"] == "0" for t in towns.values()),
                      recognized_towns=sum(t["control"] == t["recognition"] for t in towns.values()),
                      restricted_markets=sum(t["market_restricted"] for t in towns.values()),
                      sovereign=None if get(state, "crown_vacant") else get(state, "sovereign"),
                      treaties=sum(get(state, "pact", f, g) for i, f in enumerate(self.factions)
                                   for g in self.factions[i+1:]),
                      closed_roads=sum(not get(state, "road_open", r)
                                       for r in self.spec.types["Road"] if r != "no_road"),
                      money=total, money_gini=gini, inventories=dict(stock),
                      flows=dict(self.flows), reports=dict(reports),
                      towns=towns, companies=companies, councils=councils,
                      merchants=merchants, report_details=report_details)
        self.flows.clear()
        return record
