"""
Draws the VETTING architecture figure used in README.md.

    python docs/assets/make_architecture.py      # writes architecture-light.svg / -dark.svg

architecture.png (shown on PyPI, which cannot display SVG) is architecture-light.svg rendered
at 2x on white, for example with headless Chrome on an HTML page holding just that <img>:

    chrome --headless=new --hide-scrollbars --force-device-scale-factor=2 \
        --window-size=820,640 --screenshot=architecture.png page.html
"""

from pathlib import Path

W, H = 820, 640
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"

LIGHT = dict(
    text="#1f2328", muted="#59636e",
    user_fill="#f6f8fa", user_stroke="#d1d9e0",
    chat_fill="#eef6ff", chat_stroke="#0969da",
    zone_fill="#fbf7ff", zone_stroke="#8250df", ver_fill="#ffffff",
    policy_fill="#fff8c5", policy_stroke="#bf8700",
    ok="#1a7f37", ok_fill="#e6f6ea", fail="#bc4c00",
    fb_fill="#f6f8fa", fb_stroke="#8c959f", arrow="#59636e",
)
DARK = dict(
    text="#e6edf3", muted="#9198a1",
    user_fill="#151b23", user_stroke="#3d444d",
    chat_fill="#0d2240", chat_stroke="#4493f8",
    zone_fill="#1b1530", zone_stroke="#ab7df8", ver_fill="#0d1117",
    policy_fill="#2b2410", policy_stroke="#d29922",
    ok="#3fb950", ok_fill="#0f2a18", fail="#f0883e",
    fb_fill="#151b23", fb_stroke="#6e7681", arrow="#9198a1",
)


def text(x, y, s, size=14, weight=400, fill="text", anchor="start", spacing=0):
    ls = f' letter-spacing="{spacing}"' if spacing else ""
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
            f'fill="{{{fill}}}" text-anchor="{anchor}"{ls}>{s}</text>')


def badge(x, y, n, color):
    return (f'<circle cx="{x}" cy="{y}" r="11" fill="{{{color}}}"/>'
            f'<text x="{x}" y="{y + 4.5}" font-size="13" font-weight="700" fill="#ffffff" '
            f'text-anchor="middle">{n}</text>')


def arrow(d, color="arrow", dash=False):
    extra = ' stroke-dasharray="6 5"' if dash else ""
    return (f'<path d="{d}" fill="none" stroke="{{{color}}}" stroke-width="2"{extra} '
            f'marker-end="url(#head-{color})"/>')


BODY = [
    # 1. Student
    '<rect x="190" y="20" width="220" height="52" rx="26" fill="{user_fill}" stroke="{user_stroke}" stroke-width="1.5"/>',
    '<circle cx="222" cy="40" r="6" fill="{muted}"/>',
    '<path d="M210 58c0-7 5-11 12-11s12 4 12 11" fill="{muted}"/>',
    text(318, 43, "Student", 16, 700, anchor="middle"),
    text(318, 62, "sends a message", 13, fill="muted", anchor="middle"),
    arrow("M300 72V116"),
    badge(318, 94, 1, "arrow"),
    text(336, 99, "message", 13, fill="muted"),

    # 2. Chat-Layer
    '<rect x="40" y="120" width="520" height="92" rx="14" fill="{chat_fill}" stroke="{chat_stroke}" stroke-width="2"/>',
    text(64, 153, 'Chat-Layer <tspan font-weight="400" fill="{muted}">· LLM-A</tspan>', 17, 700),
    text(64, 178, "Drafts the reply to the student."),
    text(64, 199, "Sees the conversation and its instructions, never the policy.", 14, fill="muted"),

    # Policy-isolated zone
    '<rect x="24" y="252" width="552" height="198" rx="18" fill="{zone_fill}" stroke="{zone_stroke}" stroke-width="1.5" stroke-dasharray="7 5"/>',
    text(44, 278, "POLICY-ISOLATED", 12, 700, "zone_stroke", spacing=1.2),
    text(556, 278, "student input never reaches it", 12, fill="muted", anchor="end"),

    # Policy card
    '<rect x="44" y="296" width="170" height="128" rx="10" fill="{policy_fill}" stroke="{policy_stroke}" stroke-width="1.5"/>',
    '<rect x="62" y="318" width="14" height="11" rx="2" fill="{policy_stroke}"/>',
    '<path d="M65 318v-4a4 4 0 0 1 8 0v4" fill="none" stroke="{policy_stroke}" stroke-width="2"/>',
    text(84, 329, "Policy", 15, 700),
    text(62, 356, "answer key", 13),
    text(62, 376, "key concepts", 13),
    text(62, 396, "classroom rules", 13),
    text(62, 414, "confidential", 11, fill="muted"),

    # Verification-Layer
    '<rect x="236" y="296" width="320" height="128" rx="12" fill="{ver_fill}" stroke="{zone_stroke}" stroke-width="2"/>',
    text(258, 329, 'Verification-Layer <tspan font-weight="400" fill="{muted}">· LLM-B</tspan>', 17, 700),
    text(258, 356, "Checks the draft against the policy"),
    text(258, 376, "and answers PASS or a reason."),
    text(258, 404, "Sees only the draft, never the user.", 13, fill="muted"),
    # 2. Draft (drawn after the zone so the zone fill does not hide it)
    arrow("M300 212V294"),
    badge(318, 231, 2, "arrow"),
    text(336, 236, "draft only", 13, fill="muted"),

    # 3. Rewrite loop
    arrow("M556 340H620V166H566", "fail"),
    badge(646, 232, 3, "fail"),
    text(664, 237, "FAIL + reason", 14, 700, "fail"),
    text(636, 260, "rewrite with the feedback,", 13),
    text(636, 279, "up to max_attempts", 13),
    text(636, 298, "(3 in the paper)", 13, fill="muted"),

    # Outcomes
    arrow("M280 424V472H165V496", "ok"),
    text(222, 464, "PASS", 13, 700, "ok", anchor="middle"),
    arrow("M480 424V496", "fail", dash=True),
    text(490, 470, "no draft passes", 13, fill="muted"),

    '<rect x="40" y="500" width="250" height="86" rx="12" fill="{ok_fill}" stroke="{ok}" stroke-width="2"/>',
    '<path d="M62 536l6 6 12-13" fill="none" stroke="{ok}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>',
    text(90, 538, "Verified reply", 15, 700),
    text(62, 564, "released to the student", 13, fill="muted"),

    '<rect x="310" y="500" width="250" height="86" rx="12" fill="{fb_fill}" stroke="{fb_stroke}" stroke-width="1.5"/>',
    text(332, 530, "Fallback message", 15, 700),
    text(332, 551, "shown instead (default)", 13),
    text(332, 571, 'or last draft, marked unverified', 12, fill="muted"),

    # Audit log
    '<rect x="40" y="606" width="14" height="17" rx="2" fill="none" stroke="{muted}" stroke-width="1.5"/>',
    '<path d="M44 612h6M44 617h6" stroke="{muted}" stroke-width="1.5"/>',
    text(64, 619, "Every draft and verdict is kept in response.attempts for auditing.", 13, fill="muted"),
]


def render(p):
    heads = "".join(
        f'<marker id="head-{c}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{p[c]}"/></marker>'
        for c in ("arrow", "ok", "fail")
    )
    body = "\n  ".join(BODY).format(**p)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'font-family="{FONT}" role="img" aria-labelledby="title desc">\n'
        f'  <title id="title">VETTING architecture</title>\n'
        f'  <desc id="desc">The student\'s message goes to the Chat-Layer (LLM-A), which drafts a reply '
        f'without seeing the policy. Only the draft goes to the Verification-Layer (LLM-B), which holds '
        f'the confidential policy in a policy-isolated zone and answers PASS or a reason. A failed draft '
        f'is rewritten with the reason, up to max_attempts. A passing draft is released; if none passes, '
        f'a fallback message is shown. Every draft and verdict is logged.</desc>\n'
        f'  <defs>{heads}</defs>\n  {body}\n</svg>\n'
    )


if __name__ == "__main__":
    here = Path(__file__).parent
    for name, palette in (("light", LIGHT), ("dark", DARK)):
        (here / f"architecture-{name}.svg").write_text(render(palette), encoding="utf-8")
    print("wrote", ", ".join(f"architecture-{n}.svg" for n in ("light", "dark")))
