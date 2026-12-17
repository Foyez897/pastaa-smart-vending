# Pasta'a Smart Vending: AI + IoT to Cut Food Waste

**An AI demand forecast, IoT rules and a smart-offer engine for a robotic pasta vending machine, tested in a day-by-day simulation and modelled as an executable BPMN process.**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-gradient%20boosting-F7931E?logo=scikitlearn&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-NumPy-150458?logo=pandas&logoColor=white)
![Camunda](https://img.shields.io/badge/Camunda%208-BPMN%202.0-FC5D0D)
![Status](https://img.shields.io/badge/status-research%20prototype-informational)

> Technical part of a thesis on AI- and IoT-enabled smart food vending (CRAVIX), built around a real machine: **Autobite's Pasta'a** (Belgium). Machine facts come from Autobite's founder; customer demand is simulated because the first units launch in 2027.

![Waste reduction results](docs/images/waste_reduction.png)

---

## At a glance

| | |
|---|---|
| **Problem** | A hot-meal vending machine stores sauces in 5–20 L bags that expire in weeks. Slow sauces in big bags are thrown away. |
| **Solution** | Forecast demand per sauce with ML, use IoT expiry and temperature data, choose bag sizes with AI, and promote surplus sauce on screen only when it makes money. |
| **How it was tested** | A day-by-day machine simulator: 2 sites × 4 shelf lives × 2 bag sets × 5 scenarios = **80 runs**, plus **8 food-safety runs**. |
| **Result** | **22–90% less sauce waste** where waste is high, **lost sales cut from 3–4% to 1–2%**, **0 unsafe meals** after a fridge fault (vs 69–217). |
| **My role** | Everything technical: data design, simulator, ML model, offer algorithm, experiments, diagrams, BPMN process, Camunda deployment. |

## Key results

Test period September–December 2026 (122 days), the model never sees it during training.

| Measure | Normal machine | Smart machine |
|---|---|---|
| Forecast error (WAPE), busy / quiet site | 35.6% / 49.2% (same weekday last week) | **27.8% / 37.9%** (ML model, ~22% better) |
| Sauce waste in the 7 high-waste cases | 434–2,610 kg | **103–596 kg** (22–90% less) |
| Lost sales (customer finds meal sold out) | 3.2–4.1% | **0.8–2.0%** (with the ML forecast) |
| Unsafe meals sold after a fridge fault | 69–217 | **0** |
| Gross profit change per site | baseline | **+€0.9k to +€16.5k** |

**Main insight:** the strongest lever is not discounting. Letting the AI **choose the bag size** per sauce removes most waste at the source, and a free "Pasta of the day" highlight beat price discounts in every base-case run.

Where it does *not* help is reported too: at a busy site with long shelf life, nothing expires, and the smart machine wastes ~8% more sauce by swapping bags early, but still earns more because fewer customers leave empty-handed.

## How the system works

![Project framework](diagrams/6_project_framework.png)

A daily cycle of four steps. Each step adds one kind of intelligence, and each can be switched on or off in the simulation:

1. **IoT data collection**: stock per bag, expiry dates, fridge temperature, orders, taps on sold-out meals.
2. **Forecast inputs from APIs**: sales history + weather forecast + holiday and event calendar.
3. **AI demand forecast**: kg of each sauce needed over the next 2 days (the gap between service visits).
4. **Restock + last-minute offer**: a pick list for the operator (which bags to swap, which size) and an on-screen offer for sauce that would otherwise expire.

### Scenarios: same machine, more intelligence each time

| Scenario | Adds | Decision rule |
|---|---|---|
| **A** Normal machine | nothing | Swap by past average; remove bags a visit early |
| **B** + AI forecast | ML model | Swap by 2-day forecast |
| **C** + IoT | exact expiry, temperature | Keep bag until exact expiry; block instantly on fridge fault |
| **D** + Smart offers | offer engine | Highlight or 10/20/30% off, **only if expected profit rises** |
| **D+bags** | AI bag sizing | AI picks a 5, 10 or 20 L bag per sauce |

Every scenario sees the same customers, demand and random seed, so any difference comes from the decision logic alone.

## The ML model

`HistGradientBoostingRegressor` (scikit-learn), one global model for all 8 sauces.

- **Target**: sauce demand (kg) per sauce, summed over the next 2 days.
- **Features**: weekday, weekend, holiday, event, *forecast* temperature and rain (not actual weather, to avoid look-ahead), sauce ID (categorical), lag-7, rolling 7- and 28-day means.
- **Validation**: time-based split (train Jan–Aug, test Sep–Dec), never shuffled; compared with a seasonal-naive baseline ("same weekday last week").
- **Why gradient boosting**: learns interactions (weekday × event × sauce) without hand-written formulas; one model shares learning across sauces (cross-learning, as used by essentially all top methods in the M5 retail forecasting competition); trains in seconds; explainable via feature importance.
- **Alternatives evaluated**: ARIMA/SARIMAX, Prophet, Poisson/negative-binomial GLM, random forest, LightGBM/XGBoost (drop-in upgrade, shown in the notebook), LSTM/Transformers (rejected: one machine's year of data is too small).

## The smart-offer algorithm

For each bag: `surplus = sauce left − forecast use before expiry`. If surplus > 0, the engine tries a highlight alone and highlight + 10/20/30% off, and runs an offer only when the estimated gain is positive:

```
gain = new buyers × (offer price − pasta & cheese cost)
     + switching buyers × (offer price − other sauce price + sauce cost saved)
     − usual buyers × (full price − offer price)
```

The price never drops below ingredient cost. The response assumptions (15% highlight lift, price elasticity 2, 50% of extra buyers switching from another sauce) are tested in a sensitivity analysis.

## BPMN process, deployed in Camunda 8

The daily cycle is modelled as an executable **BPMN 2.0** process: 1 pool, 5 lanes (Customer, Machine, Cloud AI platform, External APIs, Operator), service tasks with job types, a parallel split, and an exclusive gateway driven by the `leftoverRisk` variable. It deploys to Camunda 8 and runs in Operate.

![BPMN process overview](diagrams/5_bpmn_process_overview.png)

<details>
<summary>Process instance running in Camunda Operate</summary>

![Camunda Operate](docs/images/camunda_operate_run.png)

Start variables used for testing:

```json
{ "site": "Quiet", "sauce": "Bolognese", "sauceLeftKg": 4.2,
  "daysToExpiry": 2, "forecastKg": 1.8, "leftoverRisk": true }
```
</details>

## Simulated dataset

No Pasta'a unit has sold a meal yet, so demand is simulated with documented assumptions: one unit at a Munich train station, 365 days × 8 sauces × 4 sizes = **11,680 rows**, about 86 meals a day.

- Real inputs: Autobite portion weights and bag sizes, 13 Bavarian public holidays, Oktoberfest dates, German wholesale sauce price.
- Assumptions (labelled): weekday pattern, weather effects, sauce mix, size mix.
- Noise: negative-binomial draws per sauce, then a multinomial split into sizes.

![Daily demand](docs/images/daily_demand.png)

## Quick start

```bash
git clone https://github.com/Foyez897/pastaa-smart-vending.git
cd pastaa-smart-vending
pip install -r requirements.txt

python src/run_experiments.py      # 88 simulation runs -> results/ (about 10 s)
python src/build_dataset.py        # regenerate the dataset -> data/
jupyter notebook notebooks/pastaa_walkthrough.ipynb
```

All runs use fixed seeds, so the results are reproducible exactly. A built-in mass-balance check confirms that sauce bought = sold + wasted + left in the machine for every run.

## Repository structure

```
pastaa-smart-vending/
├── src/
│   ├── pastaa_sim.py          # engine: demand, features, ML forecaster, offer engine, day-by-day simulator
│   ├── run_experiments.py     # runs all 88 cases, writes results/
│   └── build_dataset.py       # builds the documented demand dataset, writes data/
├── notebooks/
│   └── pastaa_walkthrough.ipynb   # 6-step walkthrough: demand → economics → model → scenarios → sensitivity
├── data/                      # simulated demand CSV + 6-sheet Excel (sources and assumptions)
├── results/                   # result CSVs, forecast accuracy, charts
├── bpmn/                      # executable BPMN 2.0 process (Camunda 8)
├── diagrams/                  # architecture, code-flow and process diagrams (+ draw.io source, generators)
└── docs/images/               # images used in this README
```

## Tech stack

Python 3.11 · pandas · NumPy · scikit-learn · Matplotlib · Jupyter · BPMN 2.0 · Camunda 8 (Web Modeler, Operate) · Mermaid · draw.io · Lucidchart

## Skills demonstrated

- **Machine learning for time series**: feature engineering, time-based validation, baseline comparison, model selection with trade-offs.
- **Simulation and experiment design**: discrete daily simulation, controlled scenarios, sensitivity analysis, reproducibility checks.
- **Decision algorithms**: profit-aware offer engine and AI bag sizing on top of a forecast.
- **Business process modelling**: BPMN 2.0 with lanes, gateways and service tasks, deployed and tested in Camunda 8.
- **Working with a real company**: requirements and machine data gathered directly from Autobite's founder.
- **Communication**: documented assumptions, honest limits, diagrams for technical and business readers.

## Limitations and next steps

- Demand is simulated; the model must be retrained on real Pasta'a sales (first units roll out in 2027).
- 7 of 8 sauce costs and the sauce mix are assumptions; offer response is assumed, so A/B testing on a real unit is the next step.
- The BPMN service tasks are completed manually in testing; the next step is job workers that call the weather API and the model.
- The dataset generator and the simulator create demand separately; they should share one source.

## Context and credits

- **Author**: Foyez Ahammed (technical design and implementation).
- **Thesis**: Ibrahim Abrar Billah, OTH Amberg-Weiden, Weiden Business School: business analysis of AI- and IoT-enabled smart food vending (CRAVIX).
- **Reference machine**: Autobite BV, Pasta'a. Machine facts from Stefaan Vanhaecke (personal communication, Nov 2026); Autobite and Pasta'a named with permission. This project is not affiliated with Autobite.
