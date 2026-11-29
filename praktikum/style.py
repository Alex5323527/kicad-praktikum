"""Оформление HTML-отчётов практикума (цвета платы: маска, медь)."""

CSS = """
:root{color-scheme:light dark;--bg:light-dark(#fff,#0b1310);--ink:light-dark(#14211b,#e3ebe6);--mut:light-dark(#4d5e56,#9fb2a8);
--line:light-dark(#d9e2dd,#24352d);--mask:#0d4a35;--cu:#d4802a;--ok:light-dark(#0a7a4f,#5fd39f);--bad:light-dark(#b3261e,#ff8a80)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16.5px/1.6 "Segoe UI",system-ui,sans-serif}
header{background:var(--mask);color:#f4f7f2;padding:22px max(5vw,16px)}h1{margin:0;font:700 30px/1.15 "Segoe UI",sans-serif}
header p{margin:6px 0 0;color:#cfe2d8}main{max-width:900px;margin:0 auto;padding:22px max(4vw,16px)}
.verdict{font:700 22px/1.3 "Segoe UI",sans-serif;margin:0 0 14px}.pass{color:var(--ok)}.fail{color:var(--bad)}
.d{border:1px solid var(--line);border-left:4px solid var(--cu);border-radius:6px;padding:12px 14px;margin:10px 0}
.d.ok{border-left-color:var(--ok)}.d h3{margin:0 0 4px;font-size:17px}.d p{margin:4px 0}.mut{color:var(--mut)}
pre{white-space:pre-wrap;background:light-dark(#f4f6f2,#0f1a15);border:1px solid var(--line);border-radius:6px;padding:12px}
ul{padding-left:20px}
"""
