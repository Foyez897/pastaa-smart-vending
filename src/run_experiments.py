"""Run all test cases and write results + charts."""
import itertools
from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pastaa_sim import (make_calendar, make_demand, sauce_kg, train_forecaster, simulate,
                        Config, SAUCES, SIZES)

OUT = Path(__file__).resolve().parent.parent / "results"   # all outputs go to results/
(OUT / "figures").mkdir(parents=True, exist_ok=True)

SITES = {"Busy station (~85/day)": (85, 101), "Quiet site (~30/day)": (30, 202)}
SHELF = [7, 14, 28, 42]
BAGS = {"Autobite mix 20/10/5 L": "config", "All 20 L bags": "all20"}
SCEN = ["A", "B", "C", "D", "D+bags"]   # D+bags = D plus AI bag-size choice
TRAIN_END = 243                    # 1 Sep 2026: train Jan-Aug, simulate Sep-Dec (122 days)
END = 365
EXCURSIONS = (270, 330)            # two fridge temperature excursions in the test period

cal = make_calendar()
rows, safety_rows, fc_metrics = [], [], {}
for site, (base, seed) in SITES.items():
    D = make_demand(cal, base, seed)
    kg = sauce_kg(D)
    fc, m = train_forecaster(cal, kg, TRAIN_END)
    fc_metrics[site] = m
    for shelf, (bag_name, bag_pol), sc in itertools.product(SHELF, BAGS.items(), SCEN):
        cfg = Config(scenario=sc[0], shelf_days=shelf, bag_policy=bag_pol, ai_bag_sizing=(sc == "D+bags"))
        r = simulate(D, kg, fc, TRAIN_END, END, cfg)
        r.update(site=site, shelf_days=shelf, bags=bag_name, scenario=sc)
        rows.append(r)
    # Separate food-safety test: two fridge temperature excursions
    for sc in ["A", "B", "C", "D"]:
        cfg = Config(scenario=sc, shelf_days=42, bag_policy="config", excursion_days=EXCURSIONS)
        r = simulate(D, kg, fc, TRAIN_END, END, cfg)
        r.update(site=site, scenario=sc)
        safety_rows.append(r)

safety = pd.DataFrame(safety_rows)
safety[["site", "scenario", "w_sauce_temp", "unsafe_sold", "lost", "gross_profit_eur"]].round(1).to_csv(
    OUT / "results_food_safety.csv", index=False)
print(safety[["site", "scenario", "w_sauce_temp", "unsafe_sold", "lost", "gross_profit_eur"]].round(1).to_string(index=False))

res = pd.DataFrame(rows)
res["lost_pct"] = 100 * res.lost / res.demand
res.to_csv(OUT / "results_all_runs.csv", index=False)
json.dump(fc_metrics, open(OUT / "forecast_accuracy.json", "w"), indent=2)

# Summary table for the thesis
cols = ["site", "bags", "shelf_days", "scenario", "waste_kg", "waste_eur", "w_sauce_expiry",
        "w_sauce_changeover", "w_sauce_temp", "waste_rate_sauce_pct", "lost", "lost_pct",
        "revenue", "discount_eur", "gross_profit_eur", "unsafe_sold", "offer_portions"]
summ = res[cols].round(2)
summ.to_csv(OUT / "results_summary.csv", index=False)

# Reduction vs A within each case
def red(g):
    a = g[g.scenario == "A"].iloc[0]
    g = g.copy()
    g["waste_reduction_vs_A_pct"] = np.where(a.waste_kg > 0, 100 * (a.waste_kg - g.waste_kg) / a.waste_kg, 0)
    g["profit_change_vs_A_eur"] = g.gross_profit_eur - a.gross_profit_eur
    return g
red_tab = pd.concat([red(g) for _, g in res.groupby(["site", "bags", "shelf_days"], sort=False)])
red_tab[cols + ["waste_reduction_vs_A_pct", "profit_change_vs_A_eur"]].round(2).to_csv(OUT / "results_vs_A.csv", index=False)

# ---------------- charts ----------------
colors = {"A": "#9aa0a6", "B": "#5b8def", "C": "#2bb3a3", "D": "#f29d38", "D+bags": "#8e5bd6"}
for bag_name in BAGS:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=False)
    for ax, site in zip(axes, SITES):
        sub = res[(res.site == site) & (res.bags == bag_name)]
        x = np.arange(len(SHELF)); w = 0.16
        for i, sc in enumerate(SCEN):
            v = sub[sub.scenario == sc].set_index("shelf_days").loc[SHELF, "waste_kg"]
            ax.bar(x + (i - 2) * w, v, w, label=sc, color=colors[sc])
        ax.set_xticks(x, [f"{s} days" for s in SHELF])
        ax.set_title(site, fontsize=10)
        ax.set_xlabel("Opened sauce-bag shelf life")
        ax.set_ylabel("Food waste, Sep-Dec (kg)")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(title="Scenario", frameon=False)
    fig.suptitle(f"Food waste by scenario - {bag_name} (simulated)", fontsize=11)
    fig.tight_layout()
    fig.savefig(OUT / "figures" / f"chart_waste_{BAGS[bag_name]}.png", dpi=160)
    plt.close(fig)

print(json.dumps(fc_metrics, indent=1))
pd.set_option("display.width", 250)
show = red_tab[["site", "bags", "shelf_days", "scenario", "waste_kg", "w_sauce_expiry", "w_sauce_changeover",
                "lost_pct", "gross_profit_eur", "discount_eur", "offer_days",
                "waste_reduction_vs_A_pct", "profit_change_vs_A_eur"]].round(1)
show["site"] = show.site.str[:5]; show["bags"] = show.bags.str[:6]
print(show.to_string(index=False))
