"""Generate Mermaid (.mmd) and draw.io (.drawio) flow diagrams for the Pasta'a project files.
Each diagram is defined once (nodes + edges) and written to both formats."""
from xml.sax.saxutils import escape
import html

# kind -> (mermaid class, drawio fill, drawio stroke)
KINDS = {
    "io":    ("io",    "#F1EFE8", "#5F5E5A"),   # files in / out
    "step":  ("step",  "#EEEDFE", "#534AB7"),   # code step
    "ai":    ("ai",    "#E6F1FB", "#185FA5"),   # AI model
    "rule":  ("rule",  "#E1F5EE", "#0F6E56"),   # decision rule / scenario logic
    "check": ("check", "#FAEEDA", "#854F0B"),   # checks, notes
}

D = {}

D["1_build_pastaa_dataset"] = dict(
    title="build_pastaa_dataset.py - builds the simulated demand dataset",
    nodes=[
        ("seed", "Settings<br/>seed 42, dates 2026-01-01 to 2026-12-31", "step"),
        ("cal", "Calendar<br/>13 Bavarian holidays, Oktoberfest,<br/>24 random event days", "step"),
        ("wx", "Simulated weather<br/>monthly mean temp + noise,<br/>45% rain chance; rainy if >= 1 mm", "step"),
        ("menu", "Menu: 8 sauces<br/>demand share, bag size 20/10/5 L,<br/>price, cost per kg + source", "step"),
        ("sizes", "Portion sizes S/M/L/XL<br/>Autobite gram weights,<br/>price offsets, size mix", "step"),
        ("dem", "Demand model per day<br/>85 meals x weekday x holiday x event<br/>x temperature x rain", "step"),
        ("draw", "Per sauce: negative-binomial draw<br/>then split into sizes (multinomial)", "step"),
        ("merge", "Join calendar + demand,<br/>add pasta/sauce/cheese kg needed", "step"),
        ("bom", "Recipe_BOM_Costs<br/>ingredient cost, food cost %,<br/>minimum offer price", "step"),
        ("cfg", "Sauce_Config<br/>bag kg, portions per bag,<br/>shelf life 42 (tests 14/28)", "step"),
        ("docs", "README + Ingredient_Unit_Costs<br/>sources and assumptions", "step"),
        ("csv", "pastaa_demand_2026_simulated.csv<br/>11,680 rows: day x sauce x size", "io"),
        ("xlsx", "pastaa_simulation_inputs_2026.xlsx<br/>6 sheets", "io"),
        ("chk", "Printed checks<br/>meals/day, weekday totals,<br/>days to empty each bag", "check"),
    ],
    edges=[("seed", "cal"), ("seed", "wx"), ("cal", "dem"), ("wx", "dem"), ("menu", "draw"), ("sizes", "draw"),
           ("dem", "draw"), ("draw", "merge"), ("sizes", "merge"), ("merge", "csv"), ("merge", "xlsx"),
           ("menu", "bom"), ("sizes", "bom"), ("menu", "cfg"), ("bom", "xlsx"), ("cfg", "xlsx"), ("docs", "xlsx"),
           ("merge", "chk")],
)

D["2_pastaa_sim"] = dict(
    title="pastaa_sim.py - demand, AI forecast and machine simulator",
    nodes=[
        ("ref", "Reference data<br/>SIZES (Autobite grams), SAUCES,<br/>bag sizes, 2-day visits, 300 meals", "io"),
        ("mcal", "make_calendar()<br/>holidays, events, weather<br/>+ weather-API forecast with error", "step"),
        ("mdem", "make_demand(base, seed)<br/>true demand: day x sauce x size", "step"),
        ("skg", "sauce_kg()<br/>sauce kg demanded per day and sauce", "step"),
        ("feat", "build_features()<br/>weekday, holiday, event, forecast weather,<br/>sauce, lag7, roll7, roll28", "ai"),
        ("train", "train_forecaster()<br/>HistGradientBoosting, train Jan-Aug,<br/>test Sep-Dec, vs same-weekday baseline", "ai"),
        ("fc", "Forecaster<br/>two_day(t) and rate(t) per sauce<br/>+ accuracy metrics", "ai"),
        ("cfg", "Config<br/>scenario A/B/C/D, shelf_days, bag_policy,<br/>elasticity, highlight, ai_bag_sizing", "io"),
        ("sim", "simulate()  one loop per day, Sep-Dec", "step"),
        ("exc", "Temperature excursion?<br/>IoT: block + discard now<br/>no IoT: unsafe until next visit", "rule"),
        ("visit", "Visit day (every 2 days)<br/>restock pasta; per sauce bag:", "rule"),
        ("exp", "Expiry rule<br/>A/B: remove if expires by next visit<br/>C/D: keep until exact expiry", "rule"),
        ("swap", "Swap rule<br/>left < 2-day need x 1.2?<br/>A: past average  B-D: AI forecast", "rule"),
        ("bag", "open_bag()<br/>fixed size, or AI size (D+bags)", "rule"),
        ("offer", "offer_engine()  scenario D<br/>surplus > 0? test highlight / 10-30% off,<br/>pick best positive gain", "rule"),
        ("serve", "Serve customers per sauce and size<br/>while sauce and pasta last;<br/>count sold, lost, revenue, discount", "step"),
        ("kpi", "KPIs<br/>waste kg and EUR by cause, lost sales,<br/>revenue, gross profit, unsafe meals", "io"),
        ("main", "__main__ quick demo<br/>(prints one case when run directly)", "check"),
    ],
    edges=[("ref", "mdem"), ("mcal", "mdem"), ("mdem", "skg"), ("skg", "feat"), ("mcal", "feat"), ("feat", "train"),
           ("train", "fc"), ("fc", "sim"), ("cfg", "sim"), ("mdem", "sim"), ("sim", "exc"), ("exc", "visit"),
           ("visit", "exp"), ("exp", "swap"), ("swap", "bag"), ("bag", "offer"), ("offer", "serve"),
           ("serve", "kpi"), ("kpi", "main")],
    back=[("serve", "sim", "next day")],
)

D["3_run_experiments"] = dict(
    title="run_experiments.py - runs every test case and writes results",
    nodes=[
        ("set", "Settings<br/>2 sites (85 and 30 meals/day), shelf 7/14/28/42,<br/>bags mix or all 20 L, scenarios A-D + D+bags", "io"),
        ("cal", "make_calendar()", "step"),
        ("site", "For each site<br/>make_demand -> sauce_kg -> train_forecaster", "ai"),
        ("loop", "Main loop: 4 shelf x 2 bags x 5 scenarios<br/>= 40 runs per site, 80 total", "step"),
        ("safe", "Food-safety loop<br/>A-D with 2 fridge excursions,<br/>shelf 42, Autobite mix", "rule"),
        ("simc", "simulate(D, kg, fc, Sep-Dec, Config)", "step"),
        ("red", "Compare with scenario A<br/>waste reduction %, profit change EUR", "step"),
        ("o1", "results_all_runs.csv", "io"),
        ("o2", "results_summary.csv", "io"),
        ("o3", "results_vs_A.csv", "io"),
        ("o4", "results_food_safety.csv", "io"),
        ("o5", "forecast_accuracy.json", "io"),
        ("o6", "chart_waste_config.png<br/>chart_waste_all20.png", "io"),
    ],
    edges=[("set", "cal"), ("cal", "site"), ("site", "loop"), ("site", "safe"), ("loop", "simc"), ("safe", "simc"),
           ("simc", "o1"), ("simc", "o2"), ("simc", "red"), ("red", "o3"), ("safe", "o4"), ("site", "o5"), ("simc", "o6")],
)

D["4_pastaa_walkthrough_notebook"] = dict(
    title="pastaa_walkthrough.ipynb - step-by-step notebook",
    nodes=[
        ("c0", "Imports<br/>from pastaa_sim import ...;<br/>TRAIN_END 243, END 365", "step"),
        ("c1", "1. Simulated demand<br/>busy (85/day) and quiet (30/day);<br/>plot daily meals", "step"),
        ("c2", "2. Unit economics<br/>ingredient cost per portion table", "step"),
        ("c3", "3. Train the AI forecast<br/>accuracy vs same-weekday baseline", "ai"),
        ("c3b", "Optional: swap in LightGBM", "check"),
        ("c4", "4. One case, all scenarios<br/>A, B, C, D, D+bags at 14 days, all 20 L", "rule"),
        ("c5", "5. All test cases<br/>runs run_experiments.py,<br/>shows 14-day rows", "step"),
        ("c6", "6. Offer sensitivity<br/>elasticity 2/4/6 x highlight 0/15/30%", "rule"),
        ("out", "Tables and charts<br/>for the thesis", "io"),
    ],
    edges=[("c0", "c1"), ("c1", "c2"), ("c2", "c3"), ("c3", "c3b"), ("c3", "c4"), ("c4", "c5"), ("c5", "c6"),
           ("c6", "out")],
)


def mermaid(spec):
    lines = [f"---\ntitle: {spec['title']}\n---", "flowchart TD"]
    for nid, label, kind in spec["nodes"]:
        lines.append(f'    {nid}["{label}"]:::{KINDS[kind][0]}')
    for a, b in spec["edges"]:
        lines.append(f"    {a} --> {b}")
    for a, b, lab in spec.get("back", []):
        lines.append(f"    {a} -. {lab} .-> {b}")
    for k, (cls, fill, stroke) in KINDS.items():
        lines.append(f"    classDef {cls} fill:{fill},stroke:{stroke},color:#2C2C2A")
    return "\n".join(lines) + "\n"


def layers(spec):
    ids = [n[0] for n in spec["nodes"]]
    depth = {i: 0 for i in ids}
    for _ in ids:                       # longest-path layering (graphs are acyclic)
        for a, b in spec["edges"]:
            depth[b] = max(depth[b], depth[a] + 1)
    rows = {}
    for i in ids:
        rows.setdefault(depth[i], []).append(i)
    return rows


def drawio_page(spec, page_id):
    W, H, GX, GY = 260, 78, 40, 70
    rows = layers(spec)
    maxw = max(len(v) for v in rows.values())
    total_w = maxw * W + (maxw - 1) * GX
    pos = {}
    for r, ids in rows.items():
        row_w = len(ids) * W + (len(ids) - 1) * GX
        x0 = 40 + (total_w - row_w) / 2
        for i, nid in enumerate(ids):
            pos[nid] = (x0 + i * (W + GX), 90 + r * (H + GY))
    cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>',
             f'<mxCell id="title" value="{escape(spec["title"])}" style="text;html=1;fontSize=16;fontStyle=1;align=left;" '
             f'vertex="1" parent="1"><mxGeometry x="40" y="30" width="{max(total_w, 600)}" height="30" as="geometry"/></mxCell>']
    for nid, label, kind in spec["nodes"]:
        _, fill, stroke = KINDS[kind]
        x, y = pos[nid]
        val = html.escape(label, quote=True)
        style = (f"rounded=1;whiteSpace=wrap;html=1;arcSize=12;fillColor={fill};strokeColor={stroke};"
                 f"fontColor=#2C2C2A;fontSize=12;")
        cells.append(f'<mxCell id="{page_id}_{nid}" value="{val}" style="{style}" vertex="1" parent="1">'
                     f'<mxGeometry x="{x:.0f}" y="{y:.0f}" width="{W}" height="{H}" as="geometry"/></mxCell>')
    for k, (a, b) in enumerate(spec["edges"]):
        style = "edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=block;endFill=1;strokeColor=#888780;"
        cells.append(f'<mxCell id="{page_id}_e{k}" style="{style}" edge="1" parent="1" '
                     f'source="{page_id}_{a}" target="{page_id}_{b}"><mxGeometry relative="1" as="geometry"/></mxCell>')
    for k, (a, b, lab) in enumerate(spec.get("back", [])):
        style = "edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;dashed=1;endArrow=block;endFill=1;strokeColor=#534AB7;exitX=1;exitY=0.5;entryX=1;entryY=0.5;"
        cells.append(f'<mxCell id="{page_id}_b{k}" value="{escape(lab)}" style="{style}" edge="1" parent="1" '
                     f'source="{page_id}_{a}" target="{page_id}_{b}"><mxGeometry relative="1" as="geometry"/></mxCell>')
    name = escape(spec["title"].split(" - ")[0])
    return (f'<diagram id="{page_id}" name="{name}"><mxGraphModel dx="1200" dy="800" grid="1" gridSize="10" '
            f'guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="1400" '
            f'pageHeight="1600" math="0" shadow="0"><root>{"".join(cells)}</root></mxGraphModel></diagram>')


pages = []
for key, spec in D.items():
    open(f"{key}.mmd", "w").write(mermaid(spec))
    one = f'<mxfile host="app.diagrams.net">{drawio_page(spec, key[:1] + "p")}</mxfile>'
    open(f"{key}.drawio", "w").write(one)
    pages.append(drawio_page(spec, key[:1] + "p"))
open("pastaa_all_diagrams.drawio", "w").write(f'<mxfile host="app.diagrams.net">{"".join(pages)}</mxfile>')
print("written:", list(D))
