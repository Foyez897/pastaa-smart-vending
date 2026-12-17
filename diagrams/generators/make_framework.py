"""One-frame framework diagram of the whole Pasta'a project (system, software, experiment, results, outputs).
Writes pastaa_framework.svg / .png (rsvg-convert) / .drawio from one layout spec."""
from xml.sax.saxutils import escape
import html, subprocess

W, H = 1600, 1010
INK, QUIET, EDGE = "#2C2C2A", "#5F5E5A", "#888780"
ST = {  # fill, stroke, title colour, sub colour
    "plain": ("#F8F7F3", "#888780", INK, QUIET),
    "iot": ("#EEEDFE", "#534AB7", INK, QUIET),
    "api": ("#E1F5EE", "#0F6E56", INK, QUIET),
    "ai": ("#E6F1FB", "#185FA5", INK, QUIET),
    "offer": ("#FAEEDA", "#BA7517", INK, QUIET),
    "code": ("#FFFFFF", "#534AB7", "#3C3489", QUIET),
    "gap": ("#FFFFFF", "#888780", INK, QUIET),          # dashed: not connected
    "result": ("#FFFFFF", "#2C2C2A", INK, QUIET),
    "out": ("#2C2C2A", "#2C2C2A", "#FFFFFF", "#D3D1C7"),
}
C = [190, 540, 890, 1240]          # 4 column x positions, each 320 wide
CW = 320
BANDS = [  # title lines, y0, y1
    (["Inputs"], 80, 180),
    (["Smart vending", "system", "(what we design)"], 220, 330),
    (["Software", "prototype", "(how we test it)"], 370, 550),
    (["Experiment"], 590, 700),
    (["Key results"], 740, 850),
    (["Outputs"], 890, 990),
]
GAPS = [(180, "describes the system"), (330, "built as software"), (550, "runs"),
        (700, "produces"), (850, "written up in")]

# (x, y, w, h, title, sub, style, badge)
B = [
    (C[0], 98, CW, 64, "Autobite Pasta'a facts", "portion grams, 8 sauces, 5-20 L bags, 2-day visits", "plain", None),
    (C[1], 98, CW, 64, "Market prices", "sauce, pasta, cheese cost per kg", "plain", None),
    (C[2], 98, CW, 64, "Calendar + weather", "Bavarian holidays, Oktoberfest, events, forecast", "api", None),
    (C[3], 98, CW, 64, "Assumptions", "meals/day, size mix, offer response", "plain", None),

    (C[0], 240, CW, 70, "IoT data collection", "stock, expiry, fridge temp, orders, sold-out taps", "iot", 1),
    (C[1], 240, CW, 70, "Forecast inputs from APIs", "sales history + weather + calendar", "api", 2),
    (C[2], 240, CW, 70, "AI demand forecast", "next 2 days, per sauce (gradient boosting)", "ai", 3),
    (C[3], 240, CW, 70, "Restock + last-minute offer", "pick list for operator; offer only if it pays", "offer", 4),

    (C[0], 388, CW, 64, "build_pastaa_dataset.py", "documented demand dataset for Ibrahim", "code", None),
    (C[1], 388, CW * 2 + 30, 64, "pastaa_sim.py  (the engine)", "make_demand  ->  AI forecaster  ->  simulate(): the machine, day by day", "code", None),
    (C[3], 388, CW, 64, "Config", "shelf life, bag sizes, safety factor, elasticity", "plain", None),
    (C[0], 472, CW, 60, "Data Set folder", "CSV + xlsx (separate copy, not read by the engine)", "gap", None),
    (C[1], 472, CW, 60, "run_experiments.py", "88 runs -> result CSVs + charts", "code", None),
    (C[2], 472, CW, 60, "pastaa_walkthrough.ipynb", "step-by-step demo of the engine", "code", None),
    (C[3], 472, CW, 60, "Diagrams", "make_diagrams.py, make_bpmn.py", "code", None),

    (190, 610, 190, 70, "A  Normal machine", "past average, fixed bags", "plain", None),
    (396, 610, 190, 70, "B  + AI forecast", "swap bags by forecast", "ai", None),
    (602, 610, 190, 70, "C  + IoT", "exact expiry, auto-block", "iot", None),
    (808, 610, 190, 70, "D  + Smart offers", "highlight or discount", "offer", None),
    (1014, 610, 196, 70, "D+bags", "+ AI chooses bag size", "offer", None),
    (C[3], 610, CW, 70, "Test cases", "2 sites x 4 shelf lives x 2 bag sets|= 80 runs + food-safety test", "plain", None),

    (C[0], 760, CW, 70, "Forecast 22% more accurate", "than 'same weekday last week'", "result", None),
    (C[1], 760, CW, 70, "Waste down 22-90%", "where waste is large (short shelf life, big bags)", "result", None),
    (C[2], 760, CW, 70, "Lost sales halved, 0 unsafe meals", "AI forecast + IoT blocking", "result", None),
    (C[3], 760, CW, 70, "Highlight pays, discounts rarely", "AI bag sizing is the strongest lever", "result", None),

    (C[0], 908, CW * 2 + 30, 64, "Design doc  (Foyez: technical work)", "architecture, AI model, decision rules, simulation, results", "out", None),
    (C[2], 908, CW * 2 + 30, 64, "Ibrahim's thesis  (business analysis)", "waste cost, profit, lost sales, feasibility for CRAVIX / Autobite", "out", None),
]
# in-band arrows (x1, y1, x2, y2)
A = [(510, 275, 540, 275), (860, 275, 890, 275), (1210, 275, 1240, 275),       # step chain
     (350, 452, 350, 472), (700, 452, 700, 472), (1050, 452, 1050, 472),        # code -> artefacts
     (1240, 420, 1210, 420)]                                                    # config -> engine
FOOT = "Simulated demand and weather; machine facts from Autobite (Vanhaecke, pers. comm., Nov 2026). Badges 1-4 = the four steps of the smart system."


def lines_of(sub):
    return [s for s in sub.split("|")] if sub else []


def svg():
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="Helvetica, Arial, sans-serif">',
         '<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
         f'<path d="M0 0L10 5L0 10z" fill="{EDGE}"/></marker>'
         '<marker id="big" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto">'
         f'<path d="M0 0L10 5L0 10z" fill="{INK}"/></marker></defs>',
         f'<rect width="{W}" height="{H}" fill="white"/>',
         f'<text x="20" y="36" font-size="24" font-weight="bold" fill="{INK}">Pasta\'a smart vending: project framework on one page</text>',
         f'<text x="20" y="60" font-size="14" fill="{QUIET}">{escape(FOOT)}</text>']
    for title, y0, y1 in BANDS:
        o.append(f'<rect x="20" y="{y0}" width="{W - 40}" height="{y1 - y0}" rx="10" fill="#FBFAF7" stroke="#D3D1C7"/>')
        o.append(f'<rect x="20" y="{y0}" width="150" height="{y1 - y0}" rx="10" fill="#F1EFE8" stroke="#D3D1C7"/>')
        for j, t in enumerate(title):
            ty = (y0 + y1) / 2 + (j - (len(title) - 1) / 2) * 17 + 5
            fw = "bold" if j == 0 or len(title) < 3 or j < 2 else "normal"
            col = INK if fw == "bold" else QUIET
            o.append(f'<text x="95" y="{ty}" text-anchor="middle" font-size="{14 if fw == "bold" else 12}" font-weight="{fw}" fill="{col}">{escape(t)}</text>')
    for y, lab in GAPS:   # band-to-band arrows
        o.append(f'<line x1="875" y1="{y + 4}" x2="875" y2="{y + 36}" stroke="{INK}" stroke-width="2.5" marker-end="url(#big)"/>')
        o.append(f'<text x="890" y="{y + 25}" font-size="13" font-style="italic" fill="{QUIET}">{escape(lab)}</text>')
    for x1, y1, x2, y2 in A:
        o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{EDGE}" stroke-width="1.5" marker-end="url(#ar)"/>')
    for x, y, w, h, t, sub, st, badge in B:
        fill, stroke, tc, sc = ST[st]
        dash = ' stroke-dasharray="6 4"' if st == "gap" else ""
        o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="{fill}" stroke="{stroke}" stroke-width="1.5"{dash}/>')
        ls = [t] + lines_of(sub)
        top = y + h / 2 - (len(ls) - 1) * 9 + 5
        for j, line in enumerate(ls):
            fw = ' font-weight="bold"' if j == 0 else ""
            o.append(f'<text x="{x + w / 2}" y="{top + j * 19}" text-anchor="middle" font-size="{14 if j == 0 else 12}"{fw} fill="{tc if j == 0 else sc}">{escape(line)}</text>')
        if badge:
            o.append(f'<circle cx="{x}" cy="{y}" r="12" fill="{INK}"/><text x="{x}" y="{y + 5}" text-anchor="middle" font-size="13" font-weight="bold" fill="white">{badge}</text>')
    o.append("</svg>")
    return "\n".join(o)


def drawio():
    c = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
    n = [0]
    def v(val, st, x, y, w, h):
        n[0] += 1
        c.append(f'<mxCell id="v{n[0]}" value="{html.escape(val, quote=True)}" style="{st}" vertex="1" parent="1">'
                 f'<mxGeometry x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" as="geometry"/></mxCell>')
    def e(x1, y1, x2, y2, st, lab=""):
        n[0] += 1
        c.append(f'<mxCell id="e{n[0]}" value="{escape(lab)}" style="{st}" edge="1" parent="1"><mxGeometry relative="1" as="geometry">'
                 f'<mxPoint x="{x1}" y="{y1}" as="sourcePoint"/><mxPoint x="{x2}" y="{y2}" as="targetPoint"/></mxGeometry></mxCell>')
    v("<b>Pasta'a smart vending: project framework on one page</b>", "text;html=1;fontSize=22;align=left;", 20, 14, 900, 30)
    v(FOOT, "text;html=1;fontSize=13;align=left;fontColor=#5F5E5A;", 20, 46, 1300, 22)
    for title, y0, y1 in BANDS:
        v("", "rounded=1;arcSize=4;html=1;fillColor=#FBFAF7;strokeColor=#D3D1C7;", 20, y0, W - 40, y1 - y0)
        v("<b>" + "<br>".join(title) + "</b>", "rounded=1;arcSize=6;html=1;fillColor=#F1EFE8;strokeColor=#D3D1C7;fontSize=13;", 20, y0, 150, y1 - y0)
    for y, lab in GAPS:
        e(875, y + 4, 875, y + 36, "html=1;endArrow=block;endFill=1;strokeWidth=2.5;strokeColor=#2C2C2A;fontStyle=2;fontColor=#5F5E5A;labelPosition=right;align=left;", lab)
    for x1, y1, x2, y2 in A:
        e(x1, y1, x2, y2, f"html=1;endArrow=block;endFill=1;strokeColor={EDGE};")
    for x, y, w, h, t, sub, st, badge in B:
        fill, stroke, tc, sc = ST[st]
        dash = "dashed=1;" if st == "gap" else ""
        lab = f"<b>{('(' + str(badge) + ') ') if badge else ''}{html.escape(t)}</b>" + (f"<br><font color='{sc}'>{html.escape(sub).replace('|', '<br>')}</font>" if sub else "")
        v(lab, f"rounded=1;whiteSpace=wrap;html=1;arcSize=12;fillColor={fill};strokeColor={stroke};fontColor={tc};fontSize=13;{dash}", x, y, w, h)
    return ('<mxfile host="app.diagrams.net"><diagram id="framework" name="Framework"><mxGraphModel dx="1600" dy="1010" grid="1" gridSize="10" '
            'guides="1" connect="1" arrows="1" page="1" pageScale="1" pageWidth="1654" pageHeight="1169" math="0" shadow="0">'
            f'<root>{"".join(c)}</root></mxGraphModel></diagram></mxfile>')


open("pastaa_framework.svg", "w").write(svg())
open("pastaa_framework.drawio", "w").write(drawio())
subprocess.run(["rsvg-convert", "-z", "1.5", "-o", "pastaa_framework.png", "pastaa_framework.svg"], check=True)
print("done")
