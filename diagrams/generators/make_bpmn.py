"""One BPMN-style strategic process map of the Pasta'a smart vending system.
Writes pastaa_bpmn_overview.svg, .png (via rsvg-convert) and .drawio from one layout spec."""
from xml.sax.saxutils import escape
import html, subprocess

W, H = 1600, 880
X0, LABEL_W = 20, 120
LANES = [  # name lines, y top, height
    (["Customer"], 80, 130),
    (["Pasta'a", "machine"], 210, 150),
    (["Cloud AI", "platform"], 360, 180),
    (["External", "APIs"], 540, 120),
    (["Operator"], 660, 120),
]
POOL_BOTTOM = 780

INK, QUIET, EDGE = "#2C2C2A", "#5F5E5A", "#888780"
FILL = {"task": ("#F8F7F3", "#888780"), "accent": ("#E6F1FB", "#185FA5"), "offer": ("#FAEEDA", "#BA7517"),
        "iot": ("#EEEDFE", "#534AB7"), "api": ("#E1F5EE", "#0F6E56")}

# id: (type, cx, cy, w, h, title, sub, style, badge)
E = {
    "cs":  ("start", 185, 145, 0, 0, "Customer arrives", "", None, None),
    "cu0": ("task", 340, 145, 190, 56, "Orders a meal", "on the touchscreen", "task", None),
    "ms":  ("timer", 185, 285, 0, 0, "Every day", "", None, None),
    "m1":  ("task", 340, 285, 210, 74, "Sensors + touchscreen", "collect stock, expiry, fridge temp,|orders, sold-out taps", "iot", 1),
    "c1":  ("task", 340, 450, 190, 64, "Store data", "sales history, stock, expiry", "task", None),
    "a1":  ("task", 545, 600, 150, 50, "Weather forecast API", "", "api", 2),
    "a2":  ("task", 735, 600, 184, 50, "Holiday + event calendar", "", "api", 2),
    "c2":  ("task", 640, 450, 210, 64, "Build model inputs", "sales history + weather + calendar", "task", 2),
    "c3":  ("task", 890, 450, 190, 64, "AI model forecasts demand", "next 2 days, per sauce", "accent", 3),
    "p1":  ("par", 1040, 450, 0, 0, "", "", None, None),
    "g2":  ("xor", 1160, 450, 0, 0, "Sauce left > forecast use", "before expiry?", None, None),
    "ne":  ("end", 1160, 515, 0, 0, "Normal menu", "", None, None),
    "c5":  ("task", 1350, 450, 210, 64, "Choose last-minute offer", "highlight or 10-30% off, only if it pays", "offer", 4),
    "m3":  ("task", 1350, 285, 210, 56, "Shows the offer on screen", "\"Pasta of the day\"", "offer", 4),
    "cu1": ("task", 1350, 145, 190, 56, "Sees offer, buys meal", "", "task", None),
    "ce":  ("end", 1478, 145, 0, 0, "Food sold,", "not wasted", None, None),
    "op1": ("task", 1040, 720, 210, 60, "Restocks at next visit", "AI pick list: bags to swap, bag size", "task", None),
    "oe":  ("end", 1205, 720, 0, 0, "Machine", "restocked", None, None),
}
# (from, to, kind, label)  kind: seq = sequence flow, msg = message/data flow
F = [
    ("cs", "cu0", "seq", ""), ("cu0", "m1", "msg", "order"), ("ms", "m1", "seq", ""),
    ("m1", "c1", "msg", "IoT + sales data"), ("c1", "c2", "seq", ""), ("a1", "c2", "msg", ""), ("a2", "c2", "msg", ""),
    ("c2", "c3", "seq", ""), ("c3", "p1", "seq", ""), ("p1", "g2", "seq", ""), ("g2", "c5", "seq", "yes"),
    ("g2", "ne", "seq", "no"), ("p1", "op1", "msg", "pick list"), ("op1", "oe", "seq", ""),
    ("c5", "m3", "msg", "offer"), ("m3", "cu1", "msg", ""), ("cu1", "ce", "seq", ""),
]
R_EV, GW = 14, 28   # event radius, gateway half-diagonal


def bounds(k):
    t, cx, cy, w, h, *_ = E[k]
    if t in ("start", "end", "timer"):
        return cx - R_EV, cy - R_EV, cx + R_EV, cy + R_EV
    if t in ("xor", "par"):
        return cx - GW, cy - GW, cx + GW, cy + GW
    return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2


def ports(a, b):
    ax0, ay0, ax1, ay1 = bounds(a)
    bx0, by0, bx1, by1 = bounds(b)
    acx, acy, bcx, bcy = E[a][1], E[a][2], E[b][1], E[b][2]
    if abs(acy - bcy) < 1:                      # same row: horizontal
        return (ax1, acy, bx0, bcy) if bcx > acx else (ax0, acy, bx1, bcy)
    x = bcx if bx0 <= acx <= bx1 or ax0 <= bcx <= ax1 else acx
    if ax0 <= bcx <= ax1:
        x = bcx
    if bx0 <= acx <= bx1:
        x = acx
    return (x, ay1, x, by0) if bcy > acy else (x, ay0, x, by1)


def svg():
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
         f'font-family="Helvetica, Arial, sans-serif">',
         '<defs><marker id="seq" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
         f'<path d="M0 0L10 5L0 10z" fill="{EDGE}"/></marker>'
         '<marker id="msg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto">'
         f'<path d="M1 1L9 5L1 9" fill="none" stroke="{EDGE}" stroke-width="1.5"/></marker>'
         '<marker id="msgstart" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6">'
         f'<circle cx="5" cy="5" r="3.5" fill="white" stroke="{EDGE}" stroke-width="1.5"/></marker></defs>',
         f'<rect width="{W}" height="{H}" fill="white"/>',
         f'<text x="{X0}" y="34" font-size="22" font-weight="bold" fill="{INK}">Pasta\'a smart vending: from data to a last-minute offer</text>',
         f'<text x="{X0}" y="58" font-size="14" fill="{QUIET}">The machine collects data, the cloud forecasts demand with weather and calendar APIs, '
         f'and unsold sauce is offered before it expires</text>']
    # pool + lanes
    o.append(f'<rect x="{X0}" y="80" width="{W - 2 * X0}" height="{POOL_BOTTOM - 80}" fill="none" stroke="{QUIET}" stroke-width="1.2"/>')
    for i, (name, y, h) in enumerate(LANES):
        shade = "#FBFAF7" if i % 2 == 0 else "#FFFFFF"
        o.append(f'<rect x="{X0 + LABEL_W}" y="{y}" width="{W - 2 * X0 - LABEL_W}" height="{h}" fill="{shade}" stroke="{EDGE}" stroke-width="0.6"/>')
        o.append(f'<rect x="{X0}" y="{y}" width="{LABEL_W}" height="{h}" fill="#F1EFE8" stroke="{EDGE}" stroke-width="0.6"/>')
        for j, line in enumerate(name):
            ty = y + h / 2 + (j - (len(name) - 1) / 2) * 18 + 5
            o.append(f'<text x="{X0 + LABEL_W / 2}" y="{ty}" text-anchor="middle" font-size="14" font-weight="bold" fill="{INK}">{escape(line)}</text>')
    # flows (under shapes)
    for a, b, kind, lab in F:
        x1, y1, x2, y2 = ports(a, b)
        dash = ' stroke-dasharray="6 4"' if kind == "msg" else ""
        mk = 'marker-end="url(#msg)" marker-start="url(#msgstart)"' if kind == "msg" else 'marker-end="url(#seq)"'
        o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{EDGE}" stroke-width="1.4"{dash} {mk}/>')
        if lab:
            if abs(y1 - y2) < 1:
                o.append(f'<text x="{(x1 + x2) / 2}" y="{y1 - 8}" text-anchor="middle" font-size="12" fill="{QUIET}">{escape(lab)}</text>')
            else:
                o.append(f'<text x="{x1 + 8}" y="{(y1 + y2) / 2 + 4}" font-size="12" fill="{QUIET}">{escape(lab)}</text>')
    # shapes
    for k, (t, cx, cy, w, h, title, sub, style, badge) in E.items():
        if t in ("start", "timer", "end"):
            sw = 3 if t == "end" else 1.5
            o.append(f'<circle cx="{cx}" cy="{cy}" r="{R_EV}" fill="white" stroke="{INK}" stroke-width="{sw}"/>')
            if t == "timer":
                o.append(f'<circle cx="{cx}" cy="{cy}" r="9" fill="none" stroke="{INK}" stroke-width="1"/>'
                         f'<path d="M{cx} {cy - 6}V{cy}L{cx + 4} {cy + 3}" fill="none" stroke="{INK}" stroke-width="1"/>')
            if t == "end":   # label to the right
                o.append(f'<text x="{cx + 22}" y="{cy - (3 if sub else -4)}" font-size="12" fill="{INK}">{escape(title)}</text>')
                if sub:
                    o.append(f'<text x="{cx + 22}" y="{cy + 12}" font-size="12" fill="{INK}">{escape(sub)}</text>')
            else:
                o.append(f'<text x="{cx}" y="{cy + 32}" text-anchor="middle" font-size="12" fill="{INK}">{escape(title)}</text>')
        elif t in ("xor", "par"):
            o.append(f'<polygon points="{cx - GW},{cy} {cx},{cy - GW} {cx + GW},{cy} {cx},{cy + GW}" fill="white" stroke="{INK}" stroke-width="1.5"/>')
            if t == "xor":
                o.append(f'<path d="M{cx - 8} {cy - 8}L{cx + 8} {cy + 8}M{cx + 8} {cy - 8}L{cx - 8} {cy + 8}" stroke="{INK}" stroke-width="2.5"/>')
                o.append(f'<text x="{cx}" y="{cy - GW - 24}" text-anchor="middle" font-size="12" fill="{INK}">{escape(title)}</text>')
                o.append(f'<text x="{cx}" y="{cy - GW - 9}" text-anchor="middle" font-size="12" fill="{INK}">{escape(sub)}</text>')
            else:
                o.append(f'<path d="M{cx - 11} {cy}H{cx + 11}M{cx} {cy - 11}V{cy + 11}" stroke="{INK}" stroke-width="2.5"/>')
        else:
            fill, stroke = FILL[style]
            x, y = cx - w / 2, cy - h / 2
            o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>')
            lines = [title] + (sub.split("|") if sub else [])
            top = cy - (len(lines) - 1) * 8 + 5
            for j, line in enumerate(lines):
                fw = ' font-weight="bold"' if j == 0 else ""
                col = INK if j == 0 else QUIET
                o.append(f'<text x="{cx}" y="{top + j * 16}" text-anchor="middle" font-size="{13 if j == 0 else 11.5}"{fw} fill="{col}">{escape(line)}</text>')
            if badge:
                o.append(f'<circle cx="{x}" cy="{y}" r="11" fill="{INK}"/>'
                         f'<text x="{x}" y="{y + 4.5}" text-anchor="middle" font-size="12" font-weight="bold" fill="white">{badge}</text>')
    # legend
    ly = 812
    o.append(f'<text x="{X0}" y="{ly}" font-size="13" font-weight="bold" fill="{INK}">Steps</text>')
    steps = ["IoT data collection", "Forecast inputs from APIs", "AI demand forecast", "Last-minute offer"]
    for i, s in enumerate(steps):
        x = X0 + 70 + i * 220
        o.append(f'<circle cx="{x}" cy="{ly - 4}" r="10" fill="{INK}"/><text x="{x}" y="{ly}" text-anchor="middle" font-size="12" font-weight="bold" fill="white">{i + 1}</text>'
                 f'<text x="{x + 16}" y="{ly}" font-size="13" fill="{INK}">{s}</text>')
    ly2 = 850
    o.append(f'<text x="{X0}" y="{ly2}" font-size="13" font-weight="bold" fill="{INK}">Symbols</text>')
    sx = X0 + 80
    o.append(f'<circle cx="{sx}" cy="{ly2 - 4}" r="8" fill="white" stroke="{INK}" stroke-width="1.5"/><text x="{sx + 14}" y="{ly2}" font-size="12" fill="{INK}">start</text>')
    sx += 70
    o.append(f'<circle cx="{sx}" cy="{ly2 - 4}" r="8" fill="white" stroke="{INK}" stroke-width="3"/><text x="{sx + 14}" y="{ly2}" font-size="12" fill="{INK}">end</text>')
    sx += 64
    o.append(f'<polygon points="{sx - 9},{ly2 - 4} {sx},{ly2 - 13} {sx + 9},{ly2 - 4} {sx},{ly2 + 5}" fill="white" stroke="{INK}"/>'
             f'<text x="{sx + 14}" y="{ly2}" font-size="12" fill="{INK}">decision (X) / both paths at once (+)</text>')
    sx += 270
    o.append(f'<line x1="{sx}" y1="{ly2 - 4}" x2="{sx + 40}" y2="{ly2 - 4}" stroke="{EDGE}" stroke-width="1.4" marker-end="url(#seq)"/>'
             f'<text x="{sx + 48}" y="{ly2}" font-size="12" fill="{INK}">next step</text>')
    sx += 140
    o.append(f'<line x1="{sx}" y1="{ly2 - 4}" x2="{sx + 40}" y2="{ly2 - 4}" stroke="{EDGE}" stroke-width="1.4" stroke-dasharray="6 4" marker-end="url(#msg)" marker-start="url(#msgstart)"/>'
             f'<text x="{sx + 48}" y="{ly2}" font-size="12" fill="{INK}">data or message sent</text>')
    sx += 200
    for style, name in (("iot", "machine / IoT"), ("api", "external API"), ("accent", "AI model"), ("offer", "offer")):
        f_, s_ = FILL[style]
        o.append(f'<rect x="{sx}" y="{ly2 - 13}" width="18" height="14" rx="3" fill="{f_}" stroke="{s_}"/>'
                 f'<text x="{sx + 24}" y="{ly2}" font-size="12" fill="{INK}">{name}</text>')
        sx += 24 + len(name) * 7 + 20
    o.append("</svg>")
    return "\n".join(o)


def drawio():
    c = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
    def v(i, val, st, x, y, w, h):
        c.append(f'<mxCell id="{i}" value="{html.escape(val, quote=True)}" style="{st}" vertex="1" parent="1">'
                 f'<mxGeometry x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" as="geometry"/></mxCell>')
    v("title", "<b>Pasta'a smart vending: from data to a last-minute offer</b>", "text;html=1;fontSize=20;align=left;", X0, 14, 900, 30)
    for i, (name, y, h) in enumerate(LANES):
        v(f"lane{i}", "", f"rounded=0;html=1;fillColor={'#FBFAF7' if i % 2 == 0 else '#FFFFFF'};strokeColor={EDGE};", X0 + LABEL_W, y, W - 2 * X0 - LABEL_W, h)
        v(f"lanel{i}", "<b>" + "<br>".join(name) + "</b>", f"rounded=0;html=1;fillColor=#F1EFE8;strokeColor={EDGE};fontSize=14;", X0, y, LABEL_W, h)
    for k, (t, cx, cy, w, h, title, sub, style, badge) in E.items():
        if t in ("start", "timer", "end"):
            outline = {"start": "standard", "timer": "standard", "end": "end"}[t]
            sym = "timer" if t == "timer" else "general"
            lab = title + ("<br>" + sub if sub else "")
            pos = "labelPosition=right;verticalLabelPosition=middle;align=left;" if t == "end" else "labelPosition=center;verticalLabelPosition=bottom;verticalAlign=top;"
            v(k, lab, f"shape=mxgraph.bpmn.event;html=1;outline={outline};symbol={sym};perimeter=ellipsePerimeter;{pos}fontSize=12;", cx - R_EV, cy - R_EV, 2 * R_EV, 2 * R_EV)
        elif t in ("xor", "par"):
            gw = "exclusive" if t == "xor" else "parallel"
            lab = (title + "<br>" + sub) if title else ""
            v(k, lab, f"shape=mxgraph.bpmn.gateway2;html=1;gwType={gw};perimeter=rhombusPerimeter;labelPosition=center;verticalLabelPosition=top;verticalAlign=bottom;fontSize=12;", cx - GW, cy - GW, 2 * GW, 2 * GW)
        else:
            fill, stroke = FILL[style]
            lab = f"<b>{('(' + str(badge) + ') ') if badge else ''}{html.escape(title)}</b>" + ("<br><font color='#5F5E5A'>" + html.escape(sub.replace('|', ' ')) + "</font>" if sub else "")
            v(k, lab, f"rounded=1;whiteSpace=wrap;html=1;arcSize=14;fillColor={fill};strokeColor={stroke};fontSize=12;", cx - w / 2, cy - h / 2, w, h)
    for n, (a, b, kind, lab) in enumerate(F):
        st = ("edgeStyle=orthogonalEdgeStyle;html=1;dashed=1;endArrow=open;endFill=0;startArrow=oval;startFill=0;" if kind == "msg"
              else "edgeStyle=orthogonalEdgeStyle;html=1;endArrow=block;endFill=1;") + f"strokeColor={EDGE};fontSize=11;"
        c.append(f'<mxCell id="f{n}" value="{escape(lab)}" style="{st}" edge="1" parent="1" source="{a}" target="{b}">'
                 f'<mxGeometry relative="1" as="geometry"/></mxCell>')
    v("legend", "<b>Steps:</b> (1) IoT data collection &nbsp; (2) Forecast inputs from APIs &nbsp; (3) AI demand forecast &nbsp; (4) Last-minute offer"
      "<br><b>Symbols:</b> thin circle = start, thick circle = end, X diamond = decision, + diamond = both paths at once, solid arrow = next step, dashed arrow = data or message sent",
      "text;html=1;fontSize=12;align=left;verticalAlign=top;", X0, 795, 1300, 50)
    return ('<mxfile host="app.diagrams.net"><diagram id="bpmn" name="Process overview"><mxGraphModel dx="1600" dy="900" grid="1" '
            'gridSize="10" guides="1" connect="1" arrows="1" page="1" pageScale="1" pageWidth="1654" pageHeight="1169" '
            f'math="0" shadow="0"><root>{"".join(c)}</root></mxGraphModel></diagram></mxfile>')


open("pastaa_bpmn_overview.svg", "w").write(svg())
open("pastaa_bpmn_overview.drawio", "w").write(drawio())
subprocess.run(["rsvg-convert", "-z", "1.5", "-o", "pastaa_bpmn_overview.png", "pastaa_bpmn_overview.svg"], check=True)
print("done")
