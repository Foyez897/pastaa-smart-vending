"""Build a 12-month simulated demand dataset for an Autobite Pasta'a unit
at a Munich train station (thesis test bed). All demand and weather values are
SIMULATED. Portion weights are from Autobite (Vanhaecke, pers. comm., 27 Nov 2026).
"""
import numpy as np
import pandas as pd
from datetime import date
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data"   # outputs go to data/
OUT.mkdir(exist_ok=True)

rng = np.random.default_rng(42)
START, END = "2026-01-01", "2026-12-31"
days = pd.date_range(START, END, freq="D")

# --- Calendar: Bavarian public holidays 2026 (Munich) ---
holidays = {
    "2026-01-01": "Neujahr", "2026-01-06": "Heilige Drei Koenige",
    "2026-04-03": "Karfreitag", "2026-04-06": "Ostermontag",
    "2026-05-01": "Tag der Arbeit", "2026-05-14": "Christi Himmelfahrt",
    "2026-05-25": "Pfingstmontag", "2026-06-04": "Fronleichnam",
    "2026-08-15": "Mariae Himmelfahrt", "2026-10-03": "Tag der Deutschen Einheit",
    "2026-11-01": "Allerheiligen", "2026-12-25": "1. Weihnachtstag",
    "2026-12-26": "2. Weihnachtstag",
}
oktoberfest = pd.date_range("2026-09-19", "2026-10-04")

# Random local events (~2 per month) on any weekday, outside Oktoberfest
cand = [d for d in days if d not in oktoberfest]
event_days = set(pd.DatetimeIndex(rng.choice(cand, size=24, replace=False)))

# --- Simulated weather (Munich-like monthly means) ---
t_mean = {1: 0, 2: 1, 3: 5, 4: 9, 5: 14, 6: 17, 7: 19, 8: 19, 9: 15, 10: 10, 11: 4, 12: 1}
cal = []
for d in days:
    temp = round(t_mean[d.month] + rng.normal(0, 3.5), 1)
    precip = round(float(rng.exponential(4.0)) if rng.random() < 0.45 else 0.0, 1)
    ds = d.strftime("%Y-%m-%d")
    is_hol = ds in holidays
    if d in oktoberfest:
        ev, ev_name = 1, "Oktoberfest"
    elif d in event_days:
        ev, ev_name = 1, "Local event"
    else:
        ev, ev_name = 0, ""
    cal.append(dict(
        date=ds, weekday=d.day_name(), weekend=int(d.weekday() >= 5),
        public_holiday=int(is_hol), holiday_name=holidays.get(ds, ""),
        local_event=ev, event_name=ev_name,
        temperature_c=temp, precipitation_mm=precip,
        rainy_day=int(precip >= 1.0),  # consistent rule: >= 1 mm
    ))
cal = pd.DataFrame(cal)

# --- Menu: 8 sauces (working list from autobite.be dish images; confirm with Autobite) ---
sauces = pd.DataFrame([
    # sauce, popularity group, share, bag L, medium price EUR, sauce cost EUR/kg, cost basis
    ("Bolognese",     "popular", 0.22, 20, 9.90, 6.00, "E: German gastro bulk Bolognese 5.86-6.29 EUR/kg net (Menueplan 2 kg bag; Gastro-Genius), Nov 2026"),
    ("Carbonara",     "popular", 0.16, 20, 10.50, 6.50, "A: cream/egg/bacon sauce, set near Bolognese"),
    ("Arrabbiata",    "popular", 0.14, 20, 8.50, 3.50, "A: tomato-based, cheaper"),
    ("4 Cheeses",     "popular", 0.13, 20, 10.50, 8.00, "A: cheese-based, higher"),
    ("Napolitana",    "medium",  0.10, 10, 8.50, 3.50, "A: tomato-based"),
    ("Pesto",         "medium",  0.10, 10, 9.20, 10.00, "A: basil/pine nut/oil, highest"),
    ("Funghi",        "slow",    0.08,  5, 10.50, 6.50, "A: cream/mushroom"),
    ("Curry Chicken", "slow",    0.07,  5, 10.90, 7.00, "A: chicken/cream"),
], columns=["sauce", "popularity_group", "demand_share", "bag_size_l",
            "price_medium_eur", "sauce_cost_eur_per_kg", "cost_source"])
assert abs(sauces.demand_share.sum() - 1) < 1e-9

# --- Portion sizes (Autobite Bolognese, exact) ---
sizes = pd.DataFrame([
    ("Small", 162, 120, 15, -1.50, 0.15),
    ("Medium", 203, 150, 15, 0.00, 0.45),
    ("Large", 243, 180, 15, 1.50, 0.30),
    ("XL", 275, 216, 15, 2.50, 0.10),
], columns=["size", "pasta_g", "sauce_g", "cheese_g", "price_offset_eur", "size_share"])

PASTA_COST, CHEESE_COST = 4.50, 15.00   # EUR/kg, assumptions [A]

# --- Demand model (true customer demand, before any stock-outs) ---
BASE = 85.0  # mean meals/day on a normal weekday [A]
rows = []
for _, c in cal.iterrows():
    m = BASE
    m *= {0: 1.00, 1: 0.97, 2: 1.00, 3: 1.03, 4: 1.12, 5: 0.80, 6: 0.70}[pd.Timestamp(c.date).weekday()]
    if c.public_holiday: m *= 0.75
    if c.event_name == "Oktoberfest": m *= 1.35
    elif c.local_event: m *= 1.25
    m *= 1 + 0.012 * (10 - c.temperature_c)          # colder -> more hot meals
    if c.rainy_day: m *= 1.06
    m_day = m
    for _, s in sauces.iterrows():
        lam = m_day * s.demand_share
        # negative binomial (gamma-Poisson) for realistic day-to-day noise
        k = 8.0
        dem = rng.poisson(rng.gamma(k, lam / k))
        split = rng.multinomial(dem, sizes.size_share.values)
        for (_, z), q in zip(sizes.iterrows(), split):
            rows.append(dict(
                date=c.date, sauce=s.sauce, size=z["size"],
                selling_price_eur=round(s.price_medium_eur + z.price_offset_eur, 2),
                customer_demand_portions=int(q),
            ))
dem = pd.DataFrame(rows)
data = cal.merge(dem, on="date")

# --- Ingredient requirement per row (for checking stock) ---
data = data.merge(sizes[["size", "pasta_g", "sauce_g", "cheese_g"]], on="size")
for col in ["pasta_g", "sauce_g", "cheese_g"]:
    data[col.replace("_g", "_required_kg")] = (data[col] * data.customer_demand_portions / 1000).round(3)
data = data.drop(columns=["pasta_g", "sauce_g", "cheese_g"])
data["data_type"] = "SIMULATED"
data = data.sort_values(["date", "sauce", "size"]).reset_index(drop=True)
order = {"Small": 0, "Medium": 1, "Large": 2, "XL": 3}
data = data.sort_values(["date", "sauce", "size"], key=lambda s: s.map(order) if s.name == "size" else s).reset_index(drop=True)

# --- Recipe / BOM and unit costs ---
bom = sauces[["sauce"]].merge(sizes, how="cross")
bom = bom.merge(sauces[["sauce", "sauce_cost_eur_per_kg", "price_medium_eur"]], on="sauce")
bom["ingredient_cost_eur"] = (bom.pasta_g / 1000 * PASTA_COST + bom.sauce_g / 1000 * bom.sauce_cost_eur_per_kg
                              + bom.cheese_g / 1000 * CHEESE_COST).round(2)
bom["selling_price_eur"] = (bom.price_medium_eur + bom.price_offset_eur).round(2)
bom["food_cost_pct"] = (100 * bom.ingredient_cost_eur / bom.selling_price_eur).round(1)
bom["min_offer_price_eur"] = bom.ingredient_cost_eur  # rule: never below ingredient cost
bom = bom[["sauce", "size", "pasta_g", "sauce_g", "cheese_g", "ingredient_cost_eur",
           "selling_price_eur", "food_cost_pct", "min_offer_price_eur"]]

sauce_cfg = sauces.copy()
sauce_cfg["density_kg_per_l"] = 1.0
sauce_cfg["bag_capacity_kg"] = sauce_cfg.bag_size_l * sauce_cfg.density_kg_per_l
sauce_cfg["portions_per_bag_medium"] = (sauce_cfg.bag_capacity_kg * 1000 / 150).round(0).astype(int)
sauce_cfg["opened_shelf_life_days_base"] = 42
sauce_cfg["shelf_life_test_cases_days"] = "14 / 28 / 42"

unit_costs = pd.DataFrame([
    ("Fresh pasta", PASTA_COST, "A: fresh egg pasta, wholesale; dry pasta at METRO approx. 1.30-2.14 EUR/kg (supermarktcheck.de), fresh priced higher"),
    ("Cheese (grated hard cheese)", CHEESE_COST, "A: grana/parmesan-type, wholesale estimate"),
    ("Bolognese sauce", 6.00, "E: 5.86-6.29 EUR/kg net, German gastro bulk (Menueplan 2 kg bag 13.42 EUR incl. 7% VAT; Gastro-Genius 6.29 EUR/kg net), accessed 27 Nov 2026"),
], columns=["ingredient", "cost_eur_per_kg", "source"])

readme = pd.DataFrame([
    ("Purpose", "12-month demand test bed for an Autobite Pasta'a unit at a Munich train station."),
    ("Data status", "Customer demand and weather are SIMULATED, not observed. Replace with real data when available."),
    ("Real inputs", "Portion weights (Bolognese, 4 sizes): Autobite / Vanhaecke, pers. comm., 27 Nov 2026. Bavarian public holidays 2026 and Oktoberfest dates (19 Sep - 4 Oct 2026) are real calendar facts."),
    ("Period", f"{START} to {END} ({len(days)} days)."),
    ("Grain", "Meal_Demand: one row per day x sauce x size. Demand is TRUE customer demand before stock-outs."),
    ("What is NOT in here", "Sales, stock, lost sales, waste and promotions. These are OUTPUTS of the simulation and differ by scenario A-D."),
    ("Menu", "8 sauces as working list from autobite.be dish images; sauce-to-pasta ratio set to Bolognese for all (Autobite: other sauces differ slightly)."),
    ("Key assumptions [A]", "Base 85 meals/weekday; weekday factors; holiday -25%; event +25%; Oktoberfest +35%; colder +1.2%/degC below 10 degC; rain +6%; size mix S15/M45/L30/XL10; bag sizes 20/10/5 L; density 1 kg/L; prices by size +/- offsets."),
    ("Rainy day rule", "rainy_day = 1 if precipitation_mm >= 1.0"),
    ("Random seed", "42 (reproducible)"),
], columns=["item", "description"])

# --- Write outputs ---
data.to_csv(OUT / "pastaa_demand_2026_simulated.csv", index=False)
with pd.ExcelWriter(OUT / "pastaa_simulation_inputs_2026.xlsx") as xw:
    readme.to_excel(xw, "README", index=False)
    data.to_excel(xw, "Meal_Demand", index=False)
    cal.to_excel(xw, "Calendar_Weather", index=False)
    bom.to_excel(xw, "Recipe_BOM_Costs", index=False)
    sauce_cfg.to_excel(xw, "Sauce_Config", index=False)
    unit_costs.to_excel(xw, "Ingredient_Unit_Costs", index=False)

# --- Checks ---
daily = data.groupby("date").customer_demand_portions.sum()
print("rows", len(data), "| meals/day mean", round(daily.mean(), 1), "min", daily.min(), "max", daily.max())
print("per 2 days mean", round(daily.mean() * 2), "vs capacity ~300")
print(data.groupby("weekday").customer_demand_portions.sum().div(52).round(0))
print("holidays", cal.public_holiday.sum(), "| event days", cal.local_event.sum(),
      "| events by weekday", cal[cal.local_event == 1].weekday.value_counts().to_dict())
s = data.groupby("sauce").sauce_required_kg.sum() / 365
print("sauce kg/day:\n", (s.round(2)))
cfg = sauce_cfg.set_index("sauce")
print("days to empty one bag:\n", (cfg.bag_capacity_kg / s).round(1))
print(bom[bom["size"] == "Medium"].to_string(index=False))
