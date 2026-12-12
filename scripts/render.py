import base64
import io
import json
import re
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

from fontTools import subset
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
FONTS = HERE / "fonts"
ICONS = json.loads((HERE / "icons.json").read_text())

W = 960

THEMES = {
    "dark": dict(
        bg="#0b0c0a", node="#171a12", node_hi="#23271a", stroke="#2c3120", text="#ecede7", muted_op=0.62,
        line="#4b5320", accent="#9aa560", packet="#ecede7", shadow="#000000", shadow_op=0.55, pill="#0b0c0a",
        fail="#e5484d",
    ),
    "light": dict(
        bg="#ecede7", node="#f6f6f1", node_hi="#ffffff", stroke="#cfd1c4", text="#0b0c0a", muted_op=0.66,
        line="#4b5320", accent="#4b5320", packet="#4b5320", shadow="#3a3d2e", shadow_op=0.18, pill="#ecede7",
        fail="#c62a2f",
    ),
}

DISPLAY = ("archivo-800-expanded.ttf", "A", 800)
SANS = ("geist-400.ttf", "G", 400)
SANS_BOLD = ("geist-500.ttf", "G", 600)
MONO = ("geist-mono-400.ttf", "M", 400)
MONO_BOLD = ("geist-mono-500.ttf", "M", 600)

CLASSES = (
    ".gs{font-family:G,'Segoe UI',Helvetica,Arial,sans-serif;font-weight:400}"
    ".gm{font-family:M,ui-monospace,'SFMono-Regular',Consolas,monospace;font-weight:400}"
    ".b{font-weight:600}"
    ".nm{font-family:A,'Arial Black',sans-serif;font-weight:800;letter-spacing:.5px}"
    ".in{animation:in .7s cubic-bezier(.2,.8,.2,1) both}"
    "@keyframes in{from{opacity:0;transform:translateY(6px)}}"
)
REDUCED = "@media (prefers-reduced-motion:reduce){*{animation:none!important}.pk,.beat{display:none}}"

NAME = "JOÃO VITOR SOUZA"
ROLE = "Desenvolvedor full stack na Horizon"
FOCUS = "backend, automação e infra self-hosted"
REPOS = ("dock_keeper", "dockkeeper_collector", "docdrift")


def esc(text):
    return escape(text, {'"': "&quot;"})


@lru_cache(maxsize=None)
def _metrics(file):
    font = TTFont(FONTS / file)
    return font.getBestCmap(), font["hmtx"].metrics, font["head"].unitsPerEm


def text_width(font, text, size):
    cmap, hmtx, upm = _metrics(font[0])
    return sum(hmtx[cmap.get(ord(c), cmap[ord("?")])][0] for c in text) * size / upm


@lru_cache(maxsize=None)
def _woff2(file, chars):
    options = subset.Options()
    options.flavor = "woff2"
    options.layout_features = ["kern", "liga", "calt"]
    options.hinting = False
    font = TTFont(FONTS / file)
    subsetter = subset.Subsetter(options)
    subsetter.populate(text=chars)
    subsetter.subset(font)
    buf = io.BytesIO()
    font.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


# O <img> do GitHub não carrega fonte externa: cada SVG leva só os glifos do próprio texto.
def font_css(text, fonts, display_text):
    def chars(t):
        return "".join(sorted(set(t + "0123456789")))

    return "".join(
        f"@font-face{{font-family:{family};font-weight:{weight};src:url(data:font/woff2;base64,"
        f"{_woff2(file, chars(display_text if family == 'A' else text))}) format('woff2')}}"
        for file, family, weight in fonts
    )


def visible_text(body):
    return re.sub(r"<[^>]+>", "", body).replace("&amp;", "&").replace("&lt;", "<").replace("&quot;", '"')


def document(width, height, label, body, fonts, extra_css="", defs="", display_text=""):
    css = font_css(visible_text(body), fonts, display_text) + CLASSES + extra_css + REDUCED
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
        f'viewBox="0 0 {width:.0f} {height:.0f}" role="img" aria-label="{esc(label)}">'
        f"<style>{css}</style><defs>{defs}</defs>{body}</svg>\n"
    )


# Sombra desenhada com dois retângulos: num SVG animado, um <filter> é recalculado a cada quadro e
# travava o README em celular intermediário.
def drop(x, y, w, h, rx, color, opacity, dy=8):
    return (
        f'<rect x="{x - 1:.1f}" y="{y + dy / 2:.1f}" width="{w + 2:.1f}" height="{h:.1f}" rx="{rx + 1:.1f}" '
        f'fill="{color}" fill-opacity="{opacity * 0.5:.2f}"/>'
        f'<rect x="{x - 3:.1f}" y="{y + dy:.1f}" width="{w + 6:.1f}" height="{h:.1f}" rx="{rx + 3:.1f}" '
        f'fill="{color}" fill-opacity="{opacity * 0.25:.2f}"/>'
    )


# As animações param depois disso: SVG parado não custa nada para o navegador.
PLAY_SECONDS = 12


def times(duration):
    return max(1, round(PLAY_SECONDS / duration))


def pill(t, x, y, label, size=11, font=MONO, stroke=None, color=None):
    w = text_width(font, label, size) + 16
    cls = "gm" if font[1] == "M" else "gs"
    return (
        f'<rect x="{x:.1f}" y="{y - size - 3:.1f}" width="{w:.1f}" height="{size + 9}" rx="{(size + 9) / 2}" '
        f'fill="{t["pill"]}" stroke="{stroke or t["stroke"]}"/>'
        f'<text x="{x + 8:.1f}" y="{y:.1f}" class="{cls}" font-size="{size}" fill="{color or t["text"]}">'
        f"{esc(label)}</text>"
    ), w


def since(iso, now):
    days = (now - datetime.fromisoformat(iso.replace("Z", "+00:00"))).days
    if days <= 0:
        return "hoje"
    if days == 1:
        return "ontem"
    if days < 60:
        return f"há {days} dias"
    return f"há {days // 30} meses"


def ci_summary(projects):
    with_ci = [p for p in projects.values() if p["ci"]]
    green = sum(p["ci"] == "success" for p in with_ci)
    return green, len(with_ci)


C1, C2, C3, CW = 32, 374, 716, 212
R1, R2, R3 = 148, 280, 412

NODES = {
    "hosts": dict(x=C1, y=R1, h=104, title="VPS monitoradas", icon="server",
                  lines=["Docker · NGINX · SSL", "agente no systemd"]),
    "collector": dict(x=C1, y=R2, h=104, title="dockkeeper_collector", mono=True, icon="radar",
                      lines=["inventário de rede"], repo="dockkeeper_collector"),
    "docdrift": dict(x=C1, y=R3, h=104, title="docdrift", mono=True, icon="doc",
                     lines=["links mortos no Markdown"], repo="docdrift"),
    "dk": dict(x=C2, y=R1, h=236, title="dock_keeper", mono=True, icon="core", hero=True,
               lines=["API em Go", "acesso por papel e por unidade"],
               chips=["regras a cada 30 s", "vigia de certificado SSL", "retenção e tendências"], repo="dock_keeper"),
    "ci": dict(x=C2, y=R3, h=104, title="GitHub Actions", icon="check",
               lines=["go test -race · vitest", "go vet · oxlint"]),
    "panel": dict(x=C3, y=R1, h=104, title="painel web", icon="window",
                  lines=["React 19 · Vite · Tailwind", "logs ao vivo"]),
    "alerts": dict(x=C3, y=R2, h=104, title="alertas", icon="bell",
                   lines=["Telegram · ntfy · webhook", "com repetição e espera"]),
    "db": dict(x=C3, y=R3, h=104, title="PostgreSQL", icon="db",
               lines=["migrações versionadas", "séries de métricas"]),
}

GLYPHS = {
    "server": '<rect x="1" y="1" width="16" height="6" rx="2"/><rect x="1" y="10" width="16" height="6" rx="2"/>'
              '<path d="M5 4h.01M5 13h.01" stroke-width="2"/>',
    "radar": '<circle cx="9" cy="9" r="7.5"/><circle cx="9" cy="9" r="3.5"/><path d="M9 9 14.3 3.7"/>',
    "doc": '<path d="M3 1.5h8l4 4v11H3z"/><path d="M11 1.5v4h4M6 10h6M6 13h4"/>',
    "core": '<rect x="2" y="2" width="14" height="14" rx="3"/><path d="M6 9h6M9 6v6"/>',
    "check": '<circle cx="9" cy="9" r="7.5"/><path d="m5.5 9.2 2.4 2.4 4.6-5"/>',
    "window": '<rect x="1" y="2" width="16" height="14" rx="2.5"/><path d="M1 6h16"/>',
    "bell": '<path d="M4 13V8.5a5 5 0 0 1 10 0V13l1.5 1.5h-13zM7.5 16.5h3"/>',
    "db": '<ellipse cx="9" cy="4" rx="6.5" ry="2.5"/><path d="M2.5 4v10c0 1.4 2.9 2.5 6.5 2.5s6.5-1.1 6.5-2.5V4'
          'M2.5 9c0 1.4 2.9 2.5 6.5 2.5s6.5-1.1 6.5-2.5"/>',
    "work": '<rect x="1.5" y="5" width="15" height="11" rx="2.5"/><path d="M6 5V3.5A1.5 1.5 0 0 1 7.5 2h3A1.5 1.5 0 '
            '0 1 12 3.5V5M1.5 10h15"/>',
    "bolt": '<path d="M10 1.5 3.5 10H9l-1 6.5L14.5 8H9z"/>',
    "branch": '<circle cx="4.5" cy="3.5" r="2"/><circle cx="4.5" cy="14.5" r="2"/><circle cx="13.5" cy="6" r="2"/>'
              '<path d="M4.5 5.5v7M13.5 8c0 3-4 3-8 5"/>',
    "linkedin": '<rect x="1" y="1" width="16" height="16" rx="3.5"/><path d="M5.5 8v5M5.5 5.2v.1M8.8 13V8m0 2.6c0-1.6 '
                '1-2.6 2.3-2.6s2.1.9 2.1 2.5V13"/>',
    "email": '<rect x="1" y="3" width="16" height="12" rx="2.5"/><path d="M1.8 4.2 9 9.6l7.2-5.4"/>',
}

LOGO = (
    '<path d="M100 12H179V206H100Z"/><path d="M12 172H89V215H190V80L264 244Q256 284 216 284H58Q12 284 12 238Z"/>'
    '<path d="M192 12H258L306 196L370 12H452L340 286H292L192 62Z"/>'
)


def glyph(name, x, y, color, width=1.5):
    return (
        f'<g transform="translate({x:.1f} {y:.1f})" fill="none" stroke="{color}" stroke-width="{width}" '
        f'stroke-linecap="round" stroke-linejoin="round">{GLYPHS[name]}</g>'
    )


def anchor(key, side, offset):
    n = NODES[key]
    return {
        "right": (n["x"] + CW, n["y"] + offset),
        "left": (n["x"], n["y"] + offset),
        "top": (n["x"] + offset, n["y"]),
        "bottom": (n["x"] + offset, n["y"] + n["h"]),
    }[side]


def curve(a, b):
    (x1, y1), (x2, y2) = a, b
    if x1 == x2:
        return f"M{x1} {y1} L{x2} {y2}", (x1, (y1 + y2) / 2)
    mx = (x1 + x2) / 2
    return f"M{x1} {y1} C{mx} {y1} {mx} {y2} {x2} {y2}", (mx, (y1 + y2) / 2)


# O rótulo diz o mecanismo; a duração da animação é só ritmo visual, não o intervalo real.
EDGES = [
    (anchor("hosts", "right", 40), anchor("dk", "left", 46), "push", 2.6, 0.0),
    (anchor("dk", "left", 78), anchor("hosts", "right", 72), "SSH", 3.2, 1.1),
    (anchor("collector", "right", 52), anchor("dk", "left", 160), "inventário", 3.6, 0.6),
    (anchor("docdrift", "right", 52), anchor("ci", "left", 52), "action", 2.8, 1.4),
    (anchor("ci", "top", 106), anchor("dk", "bottom", 106), "CI", 2.2, 0.3),
    (anchor("dk", "right", 52), anchor("panel", "left", 52), "SSE", 2.4, 0.2),
    (anchor("dk", "right", 132), anchor("alerts", "left", 52), "alerta", 3.0, 1.8),
    (anchor("dk", "right", 210), anchor("db", "left", 52), "SQL", 2.6, 0.9),
]


def node(t, n, projects, now):
    x, y, h = n["x"], n["y"], n["h"]
    repo = projects.get(n.get("repo"))
    edge = t["line"] if "repo" in n else t["stroke"]
    out = [
        drop(x, y, CW, h, 16, t["shadow"], t["shadow_op"], 10),
        f'<rect x="{x}" y="{y}" width="{CW}" height="{h}" rx="16" fill="{t["node"]}" stroke="{edge}" '
        f'stroke-width="{1.4 if repo else 1}"/>',
        f'<path d="M{x + 16} {y + 0.8}H{x + CW - 16}" stroke="{t["node_hi"]}" stroke-width="1.2"/>',
    ]
    if n.get("hero"):
        out.append(
            f'<rect class="beat" x="{x - 5}" y="{y - 5}" width="{CW + 10}" height="{h + 10}" rx="20" fill="none" '
            f'stroke="{t["accent"]}" stroke-width="1.2"/>'
        )
    out.append(glyph(n["icon"], x + 18, y + 19, t["accent"]))
    font = MONO_BOLD if n.get("mono") else SANS_BOLD
    size = 14 if n.get("mono") else 15
    while text_width(font, n["title"], size) > CW - 60:
        size -= 0.5
    cls = "gm" if n.get("mono") else "gs"
    out.append(f'<text x="{x + 46}" y="{y + 33}" class="{cls} b" font-size="{size}" fill="{t["text"]}">'
               f'{esc(n["title"])}</text>')
    ly = y + 60
    for line in n["lines"]:
        out.append(f'<text x="{x + 18}" y="{ly}" class="gs" font-size="12.5" fill="{t["text"]}" '
                   f'fill-opacity="{t["muted_op"]}">{esc(line)}</text>')
        ly += 19
    for chip in n.get("chips", []):
        ly += 8
        out.append(pill(t, x + 18, ly, chip)[0])
        ly += 15
    if repo:
        by = y + h - 18
        tag, tag_w = pill(t, x + 18, by, repo["release"] or "sem release", stroke=t["line"], color=t["accent"])
        cx = x + 18 + tag_w + 14
        state = {"success": ("CI verde", t["accent"]), "failure": ("CI falhou", t["fail"])}.get(
            repo["ci"], ("sem CI", t["stroke"]))
        out += [
            tag,
            f'<circle cx="{cx:.1f}" cy="{by - 4}" r="3.5" fill="{state[1]}"/>',
            f'<text x="{cx + 9:.1f}" y="{by}" class="gs" font-size="11.5" fill="{t["text"]}" '
            f'fill-opacity="{t["muted_op"]}">{state[0]} · {esc(since(repo["pushed_at"], now))}</text>',
        ]
    return "".join(out)


def hero(theme, projects, now):
    t = THEMES[theme]
    H = 548
    green, total = ci_summary(projects)
    status = f"{green}/{total} CI verde na main" if total else "CI sem dados"
    status_svg, status_w = pill(t, 0, 0, status, size=11.5, stroke=t["line"])
    lines, packets, labels = [], [], []
    for a, b, label, duration, delay in EDGES:
        d, (mx, my) = curve(a, b)
        lines.append(f'<path d="{d}" fill="none" stroke="{t["line"]}" stroke-width="1.5" opacity=".85"/>')
        timing = f"animation-duration:{duration}s;animation-delay:{delay}s;animation-iteration-count:{times(duration)}"
        packets.append(
            f'<path class="pk" d="{d}" pathLength="100" fill="none" stroke="{t["packet"]}" stroke-width="8" '
            f'stroke-opacity=".18" stroke-linecap="round" style="{timing}"/>'
            f'<path class="pk" d="{d}" pathLength="100" fill="none" stroke="{t["packet"]}" stroke-width="3" '
            f'stroke-linecap="round" style="{timing}"/>'
        )
        w = text_width(MONO, label, 10.5) + 16
        labels.append(
            f'<rect x="{mx - w / 2:.1f}" y="{my - 10:.1f}" width="{w:.1f}" height="20" rx="10" fill="{t["bg"]}" '
            f'stroke="{t["line"]}"/><text x="{mx:.1f}" y="{my + 3.8:.1f}" class="gm" font-size="10.5" '
            f'text-anchor="middle" fill="{t["accent"]}">{esc(label)}</text>'
        )
    body = (
        f'<rect width="{W}" height="{H}" rx="22" fill="{t["bg"]}"/>'
        f'<g class="in"><g transform="translate(32 40) scale(.135)" fill="{t["text"]}">{LOGO}</g>'
        f'<text x="108" y="66" class="nm" font-size="30" fill="{t["text"]}">{NAME}</text>'
        f'<text x="108" y="96" class="gs" font-size="15.5" fill="{t["text"]}">{ROLE}'
        f'<tspan fill="{t["accent"]}"> · {FOCUS}</tspan></text>'
        f'<g transform="translate({W - 32 - status_w:.1f} 62)">{status_svg}</g>'
        f'<circle class="live" cx="{W - 44 - status_w:.1f}" cy="57.5" r="4" fill="{t["accent"]}"/></g>'
        + "".join(lines) + "".join(packets)
        + "".join(node(t, n, projects, now) for n in NODES.values())
        + "".join(labels)
    )
    css = (
        ".pk{stroke-dasharray:5 95;opacity:0;animation-name:flow;animation-timing-function:linear}"
        "@keyframes flow{from{stroke-dashoffset:100;opacity:1}to{stroke-dashoffset:0;opacity:1}}"
        ".beat{opacity:0;transform-box:fill-box;transform-origin:center;"
        f"animation:beat 2.6s ease-out {times(2.6)}}}"
        "@keyframes beat{0%{opacity:.55}100%{opacity:0;transform:scale(1.015)}}"
        f".live{{animation:live 1.6s ease-in-out {times(1.6)}}}@keyframes live{{50%{{opacity:.25}}}}"
    )
    label = (
        f"{NAME.title()}, {ROLE}, {FOCUS}. Diagrama do DockKeeper: VPS monitoradas e o coletor enviam dados "
        f"para a API em Go, que grava no PostgreSQL, transmite logs ao painel por SSE e dispara alertas; "
        f"o GitHub Actions testa tudo na main. {status}."
    )
    return document(W, H, label, body, [DISPLAY, SANS, SANS_BOLD, MONO, MONO_BOLD], css, display_text=NAME)


def intro(theme, projects):
    t = THEMES[theme]
    green, total = ci_summary(projects)
    cards = [
        ("work", "Full stack na Horizon", "NestJS, TypeScript e agentes"),
        ("bolt", "De 4 horas para segundos", "relatórios na Veloci"),
        ("branch", "DockKeeper e docdrift",
         "código aberto, CI verde na main" if total and green == total else "código aberto, com CI na main"),
    ]
    gap = 14
    cw = (W - 64 - 2 * gap) / 3
    parts = []
    for i, (icon, title, sub) in enumerate(cards):
        x = 32 + i * (cw + gap)
        parts.append(
            f'<g class="in" style="animation-delay:{i * 0.08:.2f}s">'
            + drop(x, 16, cw, 84, 42, t["shadow"], t["shadow_op"], 6)
            + f'<rect x="{x:.1f}" y="16" width="{cw:.1f}" height="84" rx="42" fill="{t["node"]}" stroke="{t["stroke"]}"/>'
            f'<path d="M{x + 42:.1f} 16.8H{x + cw - 42:.1f}" stroke="{t["node_hi"]}" '
            f'stroke-width="1.2"/><circle cx="{x + 46:.1f}" cy="58" r="22" fill="{t["bg"]}" stroke="{t["line"]}"/>'
            + glyph(icon, x + 37, 49, t["accent"], 1.6)
            + f'<text x="{x + 80:.1f}" y="54" class="gs b" font-size="15" fill="{t["text"]}">{esc(title)}</text>'
            f'<text x="{x + 80:.1f}" y="75" class="gs" font-size="12.5" fill="{t["text"]}" '
            f'fill-opacity="{t["muted_op"]}">{esc(sub)}</text></g>'
        )
    label = "; ".join(f"{title}, {sub}" for _, title, sub in cards)
    return document(W, 122, label, "".join(parts), [SANS, SANS_BOLD])


# (camada, [(ícone, nome, onde uso)]) — o "onde uso" segue o currículo do vault.
STACK = [
    ("Linguagens", [("go", "Go", "DockKeeper, docdrift"), ("python", "Python", "relatórios e automação"),
                    ("typescript", "TypeScript", "Horizon, painéis"), ("postgresql", "SQL", "todo projeto")]),
    ("Backend", [("nestjs", "NestJS", "Horizon, ponto"), ("django", "Django", "relatórios web"),
                 ("celery", "Celery", "filas de relatório"), ("nodedotjs", "Node.js", "APIs internas")]),
    ("Frontend", [("react", "React", "painel do DockKeeper"), ("react", "React Native", "app de ponto"),
                  ("astro", "Astro", "página pessoal")]),
    ("Dados", [("postgresql", "PostgreSQL", "DockKeeper, ativos"), ("redis", "Redis", "em estudo")]),
    ("Infra e CI", [("docker", "Docker", "cluster de VPS"), ("nginx", "Nginx", "balanceamento"),
                    ("githubactions", "GitHub Actions", "deploy nó a nó"), ("linux", "Linux", "servidores"),
                    ("amazonaws", "AWS", "em estudo")]),
    ("Ferramentas", [("git", "Git", "todo dia"), ("obsidian", "Obsidian", "documentação"),
                     ("claude", "Claude Code", "apoio no código"), ("postman", "Postman", "teste de API")]),
]


def stack(theme):
    t = THEMES[theme]
    label_w, ph, gap, row_gap = 118, 32, 7, 12
    x0, max_x = 32 + label_w, W - 32
    parts, y = [], 92
    for layer, items in STACK:
        parts.append(f'<text x="32" y="{y + 21}" class="gs b" font-size="13.5" fill="{t["accent"]}">{esc(layer)}</text>')
        x, ry = x0, y
        for i, (icon, name, use) in enumerate(items):
            w = 39 + text_width(SANS_BOLD, name, 13.5) + 8 + text_width(SANS, use, 12) + 16
            if x + w > max_x:
                x, ry = x0, ry + ph + gap
            parts.append(
                f'<g class="in" style="animation-delay:{i * 0.06:.2f}s">'
                + drop(x, ry, w, ph, ph / 2, t["shadow"], t["shadow_op"], 5)
                + f'<rect x="{x:.1f}" y="{ry}" width="{w:.1f}" height="{ph}" rx="{ph / 2}" fill="{t["node"]}" '
                f'stroke="{t["stroke"]}"/>'
                f'<path d="M{x + ph / 2:.1f} {ry + 0.8}H{x + w - ph / 2:.1f}" stroke="{t["node_hi"]}"/>'
                f'<svg x="{x + 14:.1f}" y="{ry + 8}" width="16" height="16" viewBox="0 0 24 24">'
                f'<path d="{ICONS[icon]}" fill="{t["accent"]}"/></svg>'
                f'<text x="{x + 39:.1f}" y="{ry + 20.5}" font-size="13.5" fill="{t["text"]}">'
                f'<tspan class="gs b">{esc(name)}</tspan><tspan class="gs" dx="8" font-size="12" '
                f'fill-opacity="{t["muted_op"]}">{esc(use)}</tspan></text></g>'
            )
            x += w + gap
        y = ry + ph + row_gap
    height = y + 10
    body = (
        f'<rect width="{W}" height="{height}" rx="22" fill="{t["bg"]}"/>'
        f'<text x="32" y="58" class="nm" font-size="22" fill="{t["text"]}">STACK</text>'
        f'<text x="{W - 32}" y="58" class="gs" font-size="13" text-anchor="end" fill="{t["text"]}" '
        f'fill-opacity="{t["muted_op"]}">cada tecnologia com onde eu uso</text>' + "".join(parts)
    )
    label = "Stack por camada. " + " ".join(
        f"{layer}: " + ", ".join(f"{name} ({use})" for _, name, use in items) + "." for layer, items in STACK
    )
    return document(W, height, label, body, [DISPLAY, SANS, SANS_BOLD], display_text="STACK")


def fmt(n):
    return f"{n:,}".replace(",", ".")


def contribution_stats(calendar):
    days = [c for week in calendar["weeks"] for c in week]
    streak = longest = 0
    for count in days:
        streak = streak + 1 if count else 0
        longest = max(longest, streak)
    return {
        "total": sum(days),
        "private": calendar["private"],
        "active_days": sum(1 for c in days if c),
        "longest_streak": longest,
        "best_week": max(sum(week) for week in calendar["weeks"]),
    }


MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def contributions(theme, calendar):
    t = THEMES[theme]
    s = contribution_stats(calendar)
    stats = [
        (s["total"], "contribuições"),
        (s["private"], "em repositórios privados"),
        (s["active_days"], "dias com contribuição"),
        (s["longest_streak"], "dias seguidos, no recorde"),
        (s["best_week"], "na melhor semana"),
    ]
    col = (W - 64) / len(stats)
    parts = [
        f'<g class="in" style="animation-delay:{i * 0.07:.2f}s">'
        f'<text x="{32 + i * col:.1f}" y="132" class="nm" font-size="30" fill="{t["text"]}">{fmt(n)}</text>'
        f'<text x="{32 + i * col:.1f}" y="156" class="gs" font-size="13" fill="{t["text"]}" '
        f'fill-opacity="{t["muted_op"]}">{label}</text></g>'
        for i, (n, label) in enumerate(stats)
    ]
    weeks = [sum(w) for w in calendar["weeks"]]
    top, base, gap = 190, 330, 4
    bw = (W - 64 - (len(weeks) - 1) * gap) / len(weeks)
    peak = max(weeks) or 1
    for i, v in enumerate(weeks):
        h = max(3, (base - top) * v / peak)
        now = i == len(weeks) - 1
        parts.append(
            f'<rect class="bar{" now" if now else ""}" x="{32 + i * (bw + gap):.1f}" y="{base - h:.1f}" '
            f'width="{bw:.1f}" height="{h:.1f}" rx="{min(bw / 2, 4):.1f}" fill="{t["packet"] if now else t["accent"]}" '
            f'fill-opacity="{1 if now else 0.35 + 0.65 * v / peak:.2f}" style="animation-delay:{i * 0.015:.3f}s"/>'
        )
    start, seen = date.fromisoformat(calendar["start"]), None
    for i in range(len(weeks) - 2):
        month = (start + timedelta(weeks=i)).month
        if month != seen:
            seen = month
            parts.append(
                f'<text x="{32 + i * (bw + gap):.1f}" y="{base + 22}" class="gm" font-size="10.5" fill="{t["text"]}" '
                f'fill-opacity="{t["muted_op"]}">{MONTHS[month - 1]}</text>'
            )
    height = base + 44
    body = (
        f'<rect width="{W}" height="{height}" rx="22" fill="{t["bg"]}"/>'
        f'<text x="32" y="58" class="nm" font-size="22" fill="{t["text"]}">CONTRIBUIÇÕES</text>'
        f'<text x="{W - 32}" y="58" class="gs" font-size="13" text-anchor="end" fill="{t["text"]}" '
        f'fill-opacity="{t["muted_op"]}">últimos 12 meses · por semana</text>' + "".join(parts)
    )
    css = (
        ".bar{transform-box:fill-box;transform-origin:bottom;animation:grow .9s cubic-bezier(.2,.8,.2,1) both}"
        "@keyframes grow{from{transform:scaleY(0)}}"
        f".now{{animation:grow .9s cubic-bezier(.2,.8,.2,1) both,live 1.6s ease-in-out 1s {times(1.6) - 2}}}"
        "@keyframes live{50%{opacity:.35}}"
    )
    label = "Contribuições nos últimos 12 meses: " + ", ".join(f"{fmt(n)} {label}" for n, label in stats) + "."
    numbers = "".join(fmt(n) for n, _ in stats)
    return document(W, height, label, body, [DISPLAY, SANS], css, display_text="CONTRIBUIÇÕES" + numbers)


CERTS = [
    ("Cisco", "Linux Essentials", "set/2026"),
    ("Cisco", "Introduction to Modern AI", "set/2025"),
    ("AWS", "Technical Essentials", "out/2026"),
    ("Santander Tech+", "Back-End", "dez/2024"),
]


def certs(theme):
    t = THEMES[theme]
    widths = [
        30 + text_width(SANS_BOLD, org, 12.5) + 6 + text_width(SANS, name, 12.5) + 8
        + text_width(MONO, when, 11) + 16
        for org, name, when in CERTS
    ]
    gap = 10
    rows = [[0, 1, 2, 3]] if sum(widths) + gap * 3 <= W - 32 else [[0, 1], [2, 3]]
    parts = []
    for r, row in enumerate(rows):
        x = (W - sum(widths[i] for i in row) - gap * (len(row) - 1)) / 2
        y = 14 + 46 * r
        for i in row:
            org, name, when = CERTS[i]
            parts.append(
                drop(x, y, widths[i], 34, 17, t["shadow"], t["shadow_op"], 4)
                + f'<rect x="{x:.1f}" y="{y}" width="{widths[i]:.1f}" height="34" rx="17" fill="{t["node"]}" '
                f'stroke="{t["stroke"]}"/>'
                f'<path d="M{x + 12:.1f} {y + 17.5}l3.2 3.2 6-6.6" fill="none" stroke="{t["accent"]}" '
                f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
                f'<text x="{x + 30:.1f}" y="{y + 21.5}" font-size="12.5" fill="{t["text"]}">'
                f'<tspan class="gs b">{esc(org)}</tspan><tspan class="gs" dx="6">{esc(name)}</tspan>'
                f'<tspan class="gm" dx="8" fill="{t["accent"]}" font-size="11">{esc(when)}</tspan></text>'
            )
            x += widths[i] + gap
    label = "Certificações: " + "; ".join(f"{org} {name}, {when}" for org, name, when in CERTS) + "."
    return document(W, 18 + 46 * len(rows), label, "".join(parts), [SANS, SANS_BOLD, MONO])


def repo_button(theme, label):
    t = THEMES[theme]
    w = text_width(SANS_BOLD, label, 14.5) + 76
    body = (
        drop(8, 6, w, 40, 20, t["shadow"], t["shadow_op"], 5)
        + f'<rect x="8" y="6" width="{w:.1f}" height="40" rx="20" fill="{t["node"]}" stroke="{t["line"]}"/>'
        + glyph("branch", 24, 17, t["accent"], 1.6)
        + f'<text x="50" y="31" class="gs b" font-size="14.5" fill="{t["text"]}">{esc(label)}</text>'
        f'<path d="M{w - 14:.1f} 25.5l5-5m-4 0h4v4" fill="none" stroke="{t["accent"]}" stroke-width="1.5" '
        f'stroke-linecap="round"/>'
    )
    return document(w + 16, 56, f"Repositório {label}", body, [SANS_BOLD])


def contact_button(icon, label):
    w = text_width(SANS_BOLD, label, 15) + 74
    body = (
        drop(8, 6, w, 44, 22, "#000", 0.35, 6)
        + f'<rect x="8" y="6" width="{w:.1f}" height="44" rx="22" fill="url(#g)"/>'
        f'<rect x="8.5" y="6.5" width="{w - 1:.1f}" height="43" rx="21.5" fill="none" stroke="#9aa560" '
        f'stroke-opacity=".45"/>' + glyph(icon, 30, 19, "#ecede7", 1.6)
        + f'<text x="58" y="33.5" class="gs b" font-size="15" fill="#ecede7">{esc(label)}</text>'
    )
    defs = (
        '<linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5f6a2c"/>'
        '<stop offset="1" stop-color="#3e4519"/></linearGradient>'
    )
    return document(w + 16, 60, label, body, [SANS_BOLD], defs=defs)


def all_assets(projects, calendar, now):
    assets = {}
    for theme in THEMES:
        assets[f"hero-{theme}.svg"] = hero(theme, projects, now)
        assets[f"intro-{theme}.svg"] = intro(theme, projects)
        assets[f"stack-{theme}.svg"] = stack(theme)
        assets[f"contributions-{theme}.svg"] = contributions(theme, calendar)
        assets[f"certs-{theme}.svg"] = certs(theme)
        assets[f"repo-dockkeeper-{theme}.svg"] = repo_button(theme, "DockKeeper")
        assets[f"repo-docdrift-{theme}.svg"] = repo_button(theme, "docdrift")
    assets["contact-linkedin.svg"] = contact_button("linkedin", "LinkedIn")
    assets["contact-email.svg"] = contact_button("email", "E-mail")
    return assets
