"""Pasta'a smart vending simulation (thesis prototype).

Machine reference: Autobite Pasta'a (Vanhaecke, pers. comm., 20 and 27 Nov 2026).
All customer demand and weather values are SIMULATED.

Scenarios (only the "intelligence" differs; same demand, menu, bags, prices):
  A  Normal machine   fixed swap threshold from past average, fixed bag sizes,
                      manual expiry check at visits, no sensors, fixed prices
  B  A + AI forecast  swap threshold and bag size from the AI 2-day forecast
  C  B + IoT          exact expiry and temperature tracking, auto-blocking, FEFO
  D  C + smart offers promote + discount a sauce that will not be used up in time
"""
from __future__ import annotations

from dataclasses import dataclass, field
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

# --------------------------------------------------------------------------
# 1. Reference data (Autobite + market prices + assumptions)
# --------------------------------------------------------------------------
SIZES = pd.DataFrame([
    ("Small", 162, 120, 15, -1.50, 0.15),
    ("Medium", 203, 150, 15, 0.00, 0.45),
    ("Large", 243, 180, 15, 1.50, 0.30),
    ("XL", 275, 216, 15, 2.50, 0.10),
], columns=["size", "pasta_g", "sauce_g", "cheese_g", "price_offset_eur", "size_share"])

SAUCES = pd.DataFrame([
    ("Bolognese", "popular", 0.22, 20, 9.90, 6.00),
    ("Carbonara", "popular", 0.16, 20, 10.50, 6.50),
    ("Arrabbiata", "popular", 0.14, 20, 8.50, 3.50),
    ("4 Cheeses", "popular", 0.13, 20, 10.50, 8.00),
    ("Napolitana", "medium", 0.10, 10, 8.50, 3.50),
    ("Pesto", "medium", 0.10, 10, 9.20, 10.00),
    ("Funghi", "slow", 0.08, 5, 10.50, 6.50),
    ("Curry Chicken", "slow", 0.07, 5, 10.90, 7.00),
], columns=["sauce", "group", "share", "bag_l", "price_m", "cost_kg"])

PASTA_COST_KG, CHEESE_COST_KG = 4.50, 15.00
PASTA_SHELF_DAYS = 35            # Autobite: 4-6 weeks, vacuum sealed
BAG_SIZES_L = (5, 10, 20)        # Autobite: 5-20 L
DENSITY = 1.0                    # kg per litre [A]
VISIT_EVERY = 2                  # Autobite: visit roughly every 2 days
CAPACITY_MEALS = 300             # Autobite
PASTA_CAP_KG = CAPACITY_MEALS * 0.22

HOLIDAYS_2026 = ["2026-01-01", "2026-01-06", "2026-04-03", "2026-04-06", "2026-05-01",
                 "2026-05-14", "2026-05-25", "2026-06-04", "2026-08-15", "2026-10-03",
                 "2026-11-01", "2026-12-25", "2026-12-26"]
OKTOBERFEST = pd.date_range("2026-09-19", "2026-10-04")


# --------------------------------------------------------------------------
# 2. Simulated demand (same calendar/weather for every site, seed-fixed)
# --------------------------------------------------------------------------
def make_calendar(seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    days = pd.date_range("2026-01-01", "2026-12-31")
    t_mean = {1: 0, 2: 1, 3: 5, 4: 9, 5: 14, 6: 17, 7: 19, 8: 19, 9: 15, 10: 10, 11: 4, 12: 1}
    cand = [d for d in days if d not in OKTOBERFEST]
    events = set(pd.DatetimeIndex(rng.choice(cand, size=24, replace=False)))
    rows = []
    for d in days:
        temp = round(t_mean[d.month] + rng.normal(0, 3.5), 1)
        precip = round(float(rng.exponential(4.0)) if rng.random() < 0.45 else 0.0, 1)
        okt = d in OKTOBERFEST
        rows.append(dict(date=d, dow=d.weekday(), weekend=int(d.weekday() >= 5),
                         holiday=int(d.strftime("%Y-%m-%d") in HOLIDAYS_2026),
                         event=int(okt or d in events), oktoberfest=int(okt),
                         temp=temp, precip=precip, rainy=int(precip >= 1.0)))
    cal = pd.DataFrame(rows)
    # "Weather API forecast" seen by the AI: truth + forecast error
    cal["temp_fc"] = (cal.temp + rng.normal(0, 1.5, len(cal))).round(1)
    cal["precip_fc"] = np.clip(cal.precip + rng.normal(0, 1.0, len(cal)), 0, None).round(1)
    cal["rainy_fc"] = (cal.precip_fc >= 1.0).astype(int)
    return cal


def make_demand(cal: pd.DataFrame, base: float, seed: int) -> np.ndarray:
    """True customer demand, shape (days, sauces, sizes), portions."""
    rng = np.random.default_rng(seed)
    wd = np.array([1.00, 0.97, 1.00, 1.03, 1.12, 0.80, 0.70])
    m = base * wd[cal.dow.values]
    m *= np.where(cal.holiday == 1, 0.75, 1.0)
    m *= np.where(cal.oktoberfest == 1, 1.35, np.where(cal.event == 1, 1.25, 1.0))
    m *= 1 + 0.012 * (10 - cal.temp.values)
    m *= np.where(cal.rainy == 1, 1.06, 1.0)
    D = np.zeros((len(cal), len(SAUCES), len(SIZES)), dtype=int)
    for i in range(len(cal)):
        for j, sh in enumerate(SAUCES.share):
            lam = m[i] * sh
            q = rng.poisson(rng.gamma(8.0, lam / 8.0))
            D[i, j] = rng.multinomial(q, SIZES.size_share.values)
    return D


def sauce_kg(D: np.ndarray) -> np.ndarray:
    """Sauce kg demanded per day and sauce, shape (days, sauces)."""
    return (D * SIZES.sauce_g.values).sum(axis=2) / 1000.0


# --------------------------------------------------------------------------
# 3. The AI model: 2-day sauce demand forecast (gradient boosting)
# --------------------------------------------------------------------------
FEATURES = ["dow", "weekend", "holiday", "event", "temp_fc", "precip_fc", "rainy_fc",
            "sauce_id", "lag7", "roll7", "roll28"]


def build_features(cal: pd.DataFrame, kg: np.ndarray) -> pd.DataFrame:
    """One row per (day, sauce). Lags end 2 days before the target day so the
    same features work for both days of a 2-day forecast made at a visit."""
    n, s = kg.shape
    rows = []
    for j in range(s):
        series = pd.Series(kg[:, j])
        lag7 = series.shift(7)
        roll7 = series.shift(2).rolling(7).mean()
        roll28 = series.shift(2).rolling(28).mean()
        f = cal[["date", "dow", "weekend", "holiday", "event", "temp_fc", "precip_fc", "rainy_fc"]].copy()
        f["sauce_id"] = j
        f["lag7"], f["roll7"], f["roll28"] = lag7.values, roll7.values, roll28.values
        f["y"] = kg[:, j]
        f["day"] = np.arange(n)
        rows.append(f)
    return pd.concat(rows, ignore_index=True)


@dataclass
class Forecaster:
    model: HistGradientBoostingRegressor
    daily_pred: np.ndarray          # (days, sauces) kg, predictions for every day
    baseline: np.ndarray            # same-weekday-last-week (lag7)

    def two_day(self, t: int) -> np.ndarray:
        return self.daily_pred[t] + self.daily_pred[min(t + 1, len(self.daily_pred) - 1)]

    def rate(self, t: int) -> np.ndarray:
        return self.two_day(t) / 2.0


def train_forecaster(cal: pd.DataFrame, kg: np.ndarray, train_end_day: int) -> tuple[Forecaster, dict]:
    df = build_features(cal, kg).dropna()
    tr, te = df[df.day < train_end_day], df[df.day >= train_end_day]
    model = HistGradientBoostingRegressor(max_iter=400, learning_rate=0.04, max_leaf_nodes=15,
                                          l2_regularization=1.0, categorical_features=[FEATURES.index("sauce_id")],
                                          random_state=0)
    model.fit(tr[FEATURES], tr.y)
    allf = build_features(cal, kg)
    pred = np.full(kg.shape, np.nan)
    ok = allf.dropna(subset=FEATURES)
    pred[ok.day.values, ok.sauce_id.values] = np.clip(model.predict(ok[FEATURES]), 0, None)
    pred = np.where(np.isnan(pred), kg.mean(axis=0), pred)
    base = np.vstack([kg[:7], kg[:-7]])  # lag7

    # accuracy on the test period, 2-day sums at visit days
    days = range(train_end_day, len(kg) - 1, VISIT_EVERY)
    y2 = np.array([kg[t] + kg[t + 1] for t in days])
    m2 = np.array([pred[t] + pred[t + 1] for t in days])
    b2 = np.array([base[t] + base[t + 1] for t in days])
    metrics = dict(
        mae_model_kg=float(np.abs(y2 - m2).mean()), mae_baseline_kg=float(np.abs(y2 - b2).mean()),
        wape_model_pct=float(100 * np.abs(y2 - m2).sum() / y2.sum()),
        wape_baseline_pct=float(100 * np.abs(y2 - b2).sum() / y2.sum()),
    )
    imp = None
    return Forecaster(model, pred, base), metrics


# --------------------------------------------------------------------------
# 4. Machine simulator
# --------------------------------------------------------------------------
@dataclass
class Bag:
    size_kg: float
    remaining: float
    opened: int
    expiry: int          # first day the bag may NOT be used


@dataclass
class Config:
    scenario: str                     # "A" | "B" | "C" | "D"
    shelf_days: int = 42              # opened-bag usable life
    bag_policy: str = "config"        # "config" (20/10/5 L) | "all20"
    safety: float = 1.2               # same safety factor for A and B-D
    elasticity: float = 2.0           # +% demand per % discount [A]
    switch_share: float = 0.5         # share of extra offer demand taken from other sauces [A]
    excursion_days: tuple = ()        # day indices with a fridge temperature excursion
    waste_value_eur_kg: float = 0.0   # optional disposal/sustainability value of avoided waste [A]
    highlight_uplift: float = 0.15    # demand uplift from front-of-menu placement alone [A]
    ai_bag_sizing: bool = False       # extra lever: AI chooses bag size per sauce (5/10/20 L)
    seed: int = 7


@dataclass
class Result:
    log: list = field(default_factory=list)


def ingredient_cost_per_portion() -> np.ndarray:
    """(sauces, sizes) EUR."""
    return (SIZES.pasta_g.values[None, :] / 1000 * PASTA_COST_KG
            + SIZES.sauce_g.values[None, :] / 1000 * SAUCES.cost_kg.values[:, None]
            + SIZES.cheese_g.values[None, :] / 1000 * CHEESE_COST_KG)


def prices() -> np.ndarray:
    return SAUCES.price_m.values[:, None] + SIZES.price_offset_eur.values[None, :]


def offer_engine(bags, rate_kg: np.ndarray, t: int, cfg: "Config", k: dict) -> np.ndarray:
    """Smart offer rule (scenario D). For each sauce bag:
    1. surplus = remaining kg - forecast kg until expiry (IoT: remaining + expiry; AI: rate)
    2. if surplus > 0, try: front-of-menu highlight only, or highlight + 10/20/30 % off,
       and estimate the gain over the days left:
       saved sauce (would be wasted) + margin from new customers
       - discount given to customers who would have paid full price
       - margin lost on customers who switch from another sauce
    3. choose the discount with the highest positive gain; otherwise no offer.
    Price never goes below ingredient cost (enforced at sale)."""
    S = len(SAUCES)
    disc = np.full(S, -1.0)
    avg_g = (SIZES.sauce_g * SIZES.size_share).sum() / 1000         # kg sauce per portion
    p_avg = prices() @ SIZES.size_share.values                      # avg price per sauce
    ic = ingredient_cost_per_portion() @ SIZES.size_share.values     # avg ingredient cost
    sauce_part = SAUCES.cost_kg.values * avg_g
    other_part = ic - sauce_part                                    # pasta + cheese
    p_other = p_avg.mean()
    for j, b in enumerate(bags):
        if b is None:
            continue
        days_left = b.expiry - t
        if days_left <= 0:
            continue
        surplus = b.remaining - rate_kg[j] * days_left
        if surplus <= 0:
            continue
        base_portions = rate_kg[j] / avg_g * days_left
        best, best_gain = -1.0, 0.0          # -1 = no offer; 0.0 = highlight only
        for dsc in (0.0, 0.10, 0.20, 0.30):
            uplift = cfg.highlight_uplift + cfg.elasticity * dsc
            extra = min(base_portions * uplift, surplus / avg_g)
            new, switched = extra * (1 - cfg.switch_share), extra * cfg.switch_share
            p_off = max(p_avg[j] * (1 - dsc), ic[j])
            # surplus sauce is already paid for (sunk), so it is "free" for extra meals
            gain = (new * (p_off - other_part[j])                     # margin from new customers
                    + switched * (p_off - p_other + sauce_part.mean())  # switchers: pay less, save other sauce
                    - base_portions * (p_avg[j] - p_off)              # discount to full-price buyers
                    + cfg.waste_value_eur_kg * extra * avg_g)         # optional value per kg not wasted
            if gain > best_gain:
                best, best_gain = dsc, gain
        disc[j] = best
    return disc   # -1 none, 0 highlight only, >0 highlight + discount


def simulate(D: np.ndarray, kg_hist: np.ndarray, fc: Forecaster, start: int, end: int, cfg: Config) -> dict:
    rng = np.random.default_rng(cfg.seed)
    S, Z = len(SAUCES), len(SIZES)
    sc = cfg.scenario
    smart = sc in ("B", "C", "D")
    iot = sc in ("C", "D")
    offers = sc == "D"
    price = prices()
    icost = ingredient_cost_per_portion()
    sauce_g = SIZES.sauce_g.values / 1000
    pasta_g = SIZES.pasta_g.values / 1000
    cheese_g = SIZES.cheese_g.values / 1000

    # Operator "experience" for scenario A: average 2-day need from the training period
    fixed_2day = 2 * kg_hist[:start].mean(axis=0)
    fixed_pasta_2day = 2 * (D[:start] * pasta_g).sum(axis=(1, 2)).mean()

    def choose_bag_kg(j: int, t: int) -> float:
        if not (smart and cfg.ai_bag_sizing):
            return (20 if cfg.bag_policy == "all20" else SAUCES.bag_l[j]) * DENSITY
        # B-D: largest bag expected to be used up within its opened shelf life
        need = fc.rate(t)[j] * cfg.shelf_days * 0.9
        ok = [b for b in BAG_SIZES_L if b * DENSITY <= need]
        return (max(ok) if ok else min(BAG_SIZES_L)) * DENSITY

    # state
    bags = [None] * S
    pasta = []                        # list of [kg, expiry_day] (FIFO = FEFO here)
    k = dict(sauce_bought_kg=0.0, sauce_bought_eur=0.0, pasta_bought_kg=0.0, pasta_bought_eur=0.0,
             w_sauce_expiry=0.0, w_sauce_changeover=0.0, w_sauce_temp=0.0,
             w_pasta_expiry=0.0, w_pasta_temp=0.0,
             w_sauce_expiry_eur=0.0, w_sauce_changeover_eur=0.0, w_sauce_temp_eur=0.0,
             w_pasta_eur=0.0, sold=0, demand=0, lost=0, revenue=0.0, cheese_eur=0.0,
             discount_eur=0.0, offer_portions=0, offer_days=0, unsafe_sold=0, bags_opened=0)
    spoiled_until_visit = False       # A/B: excursion not detected until next visit
    blocked_today = False

    def open_bag(j, t):
        kgsz = choose_bag_kg(j, t)
        bags[j] = Bag(kgsz, kgsz, t, t + cfg.shelf_days)
        k["sauce_bought_kg"] += kgsz
        k["sauce_bought_eur"] += kgsz * SAUCES.cost_kg[j]
        k["bags_opened"] += 1

    def discard(j, reason):
        b = bags[j]
        if b is not None and b.remaining > 1e-9:
            k[f"w_sauce_{reason}"] += b.remaining
            k[f"w_sauce_{reason}_eur"] += b.remaining * SAUCES.cost_kg[j]
        bags[j] = None

    def restock_pasta(t, target):
        have = sum(p[0] for p in pasta)
        add = max(0.0, min(target, PASTA_CAP_KG) - have)
        if add > 0:
            pasta.append([add, t + PASTA_SHELF_DAYS])
            k["pasta_bought_kg"] += add
            k["pasta_bought_eur"] += add * PASTA_COST_KG

    for t in range(start, end):
        # ---------- temperature excursion ----------
        blocked_today = False
        if t in cfg.excursion_days:
            if iot:
                # sensor alert: block sauce section now, discard, emergency restock tomorrow
                for j in range(S):
                    discard(j, "temp")
                blocked_today = True
            else:
                spoiled_until_visit = True     # nobody knows; keeps selling

        visit = (t - start) % VISIT_EVERY == 0
        if iot and (t - 1) in cfg.excursion_days:
            visit = True                       # emergency visit after alert

        # ---------- service visit ----------
        if visit:
            if spoiled_until_visit:            # A/B: excursion found at visit (log check)
                for j in range(S):
                    discard(j, "temp")
                spoiled_until_visit = False
            # pasta: remove expired, restock
            for p in pasta:
                if p[1] <= t + (0 if iot else VISIT_EVERY):
                    k["w_pasta_expiry"] += p[0]; k["w_pasta_eur"] += p[0] * PASTA_COST_KG; p[0] = 0
            pasta[:] = [p for p in pasta if p[0] > 1e-9]
            pasta_need = (fc.two_day(t).sum() / sauce_g.mean() * pasta_g.mean()) if smart else fixed_pasta_2day
            restock_pasta(t, pasta_need * cfg.safety)
            need2 = fc.two_day(t) * cfg.safety if smart else fixed_2day * cfg.safety
            for j in range(S):
                b = bags[j]
                if b is None:
                    open_bag(j, t); continue
                # Without IoT nothing stops sales of an expired bag between visits, so
                # staff must remove any bag that expires by the next visit (conservative).
                # With IoT the machine blocks the bag at the exact expiry moment, so a bag
                # can stay in as long as it covers the whole interval.
                if not iot and b.expiry <= t + VISIT_EVERY:
                    discard(j, "expiry"); open_bag(j, t); continue
                if iot and b.expiry < t + VISIT_EVERY:
                    discard(j, "expiry"); open_bag(j, t); continue
                if b.remaining < need2[j]:
                    discard(j, "changeover"); open_bag(j, t)

        # ---------- smart offers (D) ----------
        disc = np.full(S, -1.0)          # -1 no offer, 0 highlight, >0 discount
        if offers:
            disc = offer_engine(bags, fc.rate(t), t, cfg, k)
            k["offer_days"] += int((disc >= 0).sum())
        on = disc >= 0

        # ---------- demand of the day ----------
        d = D[t].astype(float).copy()
        k["demand"] += int(D[t].sum())
        if on.any():
            extra_total = 0.0
            for j in np.where(on)[0]:
                extra = d[j].sum() * (cfg.highlight_uplift + cfg.elasticity * disc[j])
                d[j] += extra * SIZES.size_share.values
                extra_total += extra * cfg.switch_share
            others = np.where(~on)[0]
            if len(others) and d[others].sum() > 0:
                take = min(extra_total, d[others].sum())
                d[others] *= 1 - take / d[others].sum()
        d = np.floor(d + rng.random(d.shape)).astype(int)   # stochastic rounding

        if blocked_today:
            k["lost"] += int(d.sum())
            continue

        for j in range(S):
            b = bags[j]
            for z in range(Z):
                q = d[j, z]
                q_orig = D[t, j, z]
                if q == 0:
                    continue
                usable = b is not None and b.expiry > t
                n_sauce = int(b.remaining // sauce_g[z]) if usable else 0
                have_pasta = sum(p[0] for p in pasta if p[1] > t or not iot)
                n_pasta = int(have_pasta // pasta_g[z])
                n = min(q, n_sauce, n_pasta)
                if not iot and b is not None and b.expiry <= t:
                    n = 0          # (manual rule removes these at visits; safety net)
                if n > 0:
                    b.remaining -= n * sauce_g[z]
                    k["sold_sauce_kg"] = k.get("sold_sauce_kg", 0.0) + n * sauce_g[z]
                    need = n * pasta_g[z]
                    for p in pasta:
                        take = min(p[0], need); p[0] -= take; need -= take
                        if need <= 1e-12: break
                    pasta[:] = [p for p in pasta if p[0] > 1e-9]
                    p_eff = max(price[j, z] * (1 - disc[j]), icost[j, z]) if disc[j] > 0 else price[j, z]
                    k["revenue"] += n * p_eff
                    k["discount_eur"] += n * (price[j, z] - p_eff)
                    k["offer_portions"] += n if on[j] else 0
                    k["cheese_eur"] += n * cheese_g[z] * CHEESE_COST_KG
                    k["sold"] += n
                    if spoiled_until_visit:
                        k["unsafe_sold"] += n
                # Lost sales count real customers only: offer-induced extra demand that
                # cannot be served is not a lost sale.
                k["lost"] += max(0, min(q, q_orig) - n) if on[j] else q - n

    # closing stock (still usable) is carried over, not a cost of this period
    close_sauce_eur = sum(b.remaining * SAUCES.cost_kg[j] for j, b in enumerate(bags) if b is not None)
    close_sauce_kg = sum(b.remaining for b in bags if b is not None)
    close_pasta_kg = sum(p[0] for p in pasta)
    k["close_sauce_kg"], k["close_pasta_kg"] = close_sauce_kg, close_pasta_kg
    cogs = (k["sauce_bought_eur"] - close_sauce_eur + k["pasta_bought_eur"] - close_pasta_kg * PASTA_COST_KG
            + k["cheese_eur"])
    k["cogs_eur"] = cogs
    k["gross_profit_eur"] = k["revenue"] - cogs
    k["waste_sauce_kg"] = k["w_sauce_expiry"] + k["w_sauce_changeover"] + k["w_sauce_temp"]
    k["waste_pasta_kg"] = k["w_pasta_expiry"] + k["w_pasta_temp"]
    k["waste_kg"] = k["waste_sauce_kg"] + k["waste_pasta_kg"]
    k["waste_eur"] = (k["w_sauce_expiry_eur"] + k["w_sauce_changeover_eur"] + k["w_sauce_temp_eur"]
                      + k["w_pasta_eur"])
    k["waste_rate_sauce_pct"] = 100 * k["waste_sauce_kg"] / max(k["sauce_bought_kg"], 1e-9)
    # mass balance check for sauce
    used_sauce = k["sauce_bought_kg"] - k["waste_sauce_kg"] - close_sauce_kg
    k["sauce_used_kg"] = used_sauce
    return k


# --------------------------------------------------------------------------
# 5. Quick demo when run directly (full study: python run_experiments.py)
# --------------------------------------------------------------------------
if __name__ == "__main__":
    TRAIN_END, END = 243, 365          # train Jan-Aug, simulate Sep-Dec
    cal = make_calendar()
    D = make_demand(cal, base=85, seed=101)
    kg = sauce_kg(D)
    fc, m = train_forecaster(cal, kg, TRAIN_END)
    print("Quick demo: busy station (~85 meals/day), opened-bag shelf life 14 days, Sep-Dec 2026")
    print(f"AI forecast WAPE {m['wape_model_pct']:.1f}% vs baseline {m['wape_baseline_pct']:.1f}%\n")
    rows = []
    for sc in ("A", "B", "C", "D"):
        r = simulate(D, kg, fc, TRAIN_END, END, Config(scenario=sc, shelf_days=14))
        rows.append(dict(scenario=sc, waste_kg=r["waste_kg"], waste_eur=r["waste_eur"],
                         sold=r["sold"], lost_pct=100 * r["lost"] / max(r["demand"], 1),
                         gross_profit_eur=r["gross_profit_eur"]))
    print(pd.DataFrame(rows).round(1).to_string(index=False))
    print("\nFull study (80 cases, CSVs and charts): python run_experiments.py")
