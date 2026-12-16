import re, sys
css = open(sys.argv[1]).read()
blocks = re.split(r':root\[data-theme="light"\]', css)
def parse(b): return dict(re.findall(r'--([\w-]+):\s*([^;]+);', b))
themes = {"dark": parse(blocks[0]), "light": parse(blocks[1])}
def rgb(v, base=None):
    v = v.strip()
    if v.startswith("#"): return tuple(int(v[i:i+2], 16) for i in (1, 3, 5))
    m = re.match(r"rgba\((\d+),\s*(\d+),\s*(\d+),\s*([\d.]+)\)", v); r, g, b, a = map(float, m.groups())
    return tuple(round(c*a + bc*(1-a)) for c, bc in zip((r, g, b), base))
def lum(c):
    def ch(x):
        x /= 255; return x/12.92 if x <= 0.03928 else ((x+0.055)/1.055)**2.4
    r, g, b = map(ch, c); return 0.2126*r + 0.7152*g + 0.0722*b
def cr(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True); return (la+0.05)/(lb+0.05)
worst = 99; rows = []
for name, t in themes.items():
    surf = {k: rgb(t[k]) for k in ("bg-canvas", "bg-surface", "bg-elevated", "bg-subtle", "bg-input", "bg-header")}
    for txt in ("text-primary", "text-secondary", "text-muted", "accent-fg"):
        for s, sv in surf.items():
            c = cr(rgb(t[txt]), sv); worst = min(worst, c); rows.append((name, txt, s, c))
    for st in ("pass", "warn", "fail", "info", "neutral", "accent"):
        for s in ("bg-surface", "bg-canvas", "bg-elevated"):
            bg = rgb(t[f"{st}-bg"], surf[s]); c = cr(rgb(t[f"{st}-fg"]), bg); worst = min(worst, c); rows.append((name, f"{st}-fg", f"{st}-bg/{s}", c))
    for ln in ("chart-line-primary", "chart-line-ref", "chart-line-energy", "chart-line-error", "chart-text"):
        c = cr(rgb(t[ln]), rgb(t["chart-paper"])); rows.append((name, ln, "chart-paper", c))
fails = [r for r in rows if r[3] < (3.0 if r[1].startswith("chart-line") else 4.5)]
for r in sorted(rows, key=lambda r: r[3])[:8]: print(f"{r[0]:5} {r[1]:22} on {r[2]:24} {r[3]:.2f}")
print("pairs:", len(rows), "below threshold:", fails)
