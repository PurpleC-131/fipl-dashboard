/* =========================================================
   FIPL Dashboard design system: "Instrument"
   Rule: neutral everywhere, colour only when something needs attention.
   ========================================================= */

@font-face {
  font-family: "Inter";
  src: url("/static/fonts/inter-var.woff2") format("woff2");
  font-weight: 100 900;
  font-display: swap;
}

:root, [data-theme="dark"] {
  --bg: #0b0d10;
  --bg-raised: #101317;
  --surface: #14181d;
  --surface-2: #1b2026;
  --border: #232a32;
  --border-strong: #303a45;
  --text: #e7ebf0;
  --text-2: #a3adb8;
  --text-3: #7f8a96;
  --accent: #2563eb;
  --accent-hover: #1d55d6;
  --accent-text: #74a7ff;
  --accent-soft: rgba(37, 99, 235, .18);
  --data: #8fb3de;
  --ok: #3fb67f;   --ok-soft: rgba(63, 182, 127, .14);
  --warn: #e0a326; --warn-soft: rgba(224, 163, 38, .14);
  --bad: #ef5a52;  --bad-soft: rgba(239, 90, 82, .14);
  --shadow-1: 0 1px 2px rgba(0, 0, 0, .4);
  --shadow-2: 0 16px 48px rgba(0, 0, 0, .5);
  --scrim: rgba(4, 6, 9, .6);
  color-scheme: dark;
}

[data-theme="light"] {
  --bg: #f5f6f8;
  --bg-raised: #ffffff;
  --surface: #ffffff;
  --surface-2: #f0f2f5;
  --border: #e2e6eb;
  --border-strong: #cdd4dc;
  --text: #0f1720;
  --text-2: #475262;
  --text-3: #66717f;
  --accent: #1d4ed8;
  --accent-hover: #1e40af;
  --accent-text: #1d4ed8;
  --accent-soft: rgba(29, 78, 216, .12);
  --data: #3b5f8f;
  --ok: #15803d;   --ok-soft: rgba(21, 128, 61, .10);
  --warn: #b45309; --warn-soft: rgba(180, 83, 9, .10);
  --bad: #c62828;  --bad-soft: rgba(198, 40, 40, .10);
  --shadow-1: 0 1px 2px rgba(15, 23, 32, .06);
  --shadow-2: 0 16px 48px rgba(15, 23, 32, .16);
  --scrim: rgba(15, 23, 32, .35);
  color-scheme: light;
}

:root {
  --sun: #f57c20;
  --font: "Inter", "Segoe UI", system-ui, sans-serif;
  --mono: "Cascadia Mono", "JetBrains Mono", Consolas, monospace;
  --s1: 4px; --s2: 8px; --s3: 12px; --s4: 16px; --s5: 24px; --s6: 32px; --s7: 48px;
  --r-sm: 6px; --r-md: 8px; --r-lg: 10px;
  --fs-xs: 11.5px; --fs-sm: 13px; --fs-md: 14px; --fs-lg: 16px;
  --fs-h1: clamp(22px, 1.4vw + 14px, 30px);
  --ease: cubic-bezier(.2, .8, .2, 1);
  --sidebar: 232px;
}

* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body {
  margin: 0; min-height: 100vh;
  font: var(--fs-md)/1.5 var(--font);
  font-feature-settings: "cv11";
  color: var(--text); background: var(--bg);
  -webkit-font-smoothing: antialiased;
}
a { color: var(--accent-text); }
:focus-visible { outline: 2px solid var(--accent-text); outline-offset: 2px; }
.muted { color: var(--text-2); }
.mono { font-family: var(--mono); font-size: 12.5px; white-space: nowrap; font-variant-numeric: tabular-nums; }
kbd { font: 12px var(--mono); padding: 1px 6px; border: 1px solid var(--border-strong); border-bottom-width: 2px; border-radius: var(--r-sm); background: var(--surface); }

.shell { display: grid; grid-template-columns: var(--sidebar) minmax(0, 1fr); min-height: 100vh; }
.sidebar {
  position: sticky; top: 0; height: 100vh;
  display: flex; flex-direction: column; gap: var(--s5);
  padding: var(--s4) var(--s3);
  background: var(--bg-raised); border-right: 1px solid var(--border);
}
.brand { display: flex; align-items: center; gap: 10px; padding: var(--s1) var(--s2); color: inherit; text-decoration: none; }
.mark {
  width: 30px; height: 30px; flex: none; border-radius: var(--r-md); display: grid; place-items: center;
  background: radial-gradient(circle at 35% 30%, #fdb515, var(--sun) 60%, #d7262f);
}
.mark svg { width: 16px; height: 16px; fill: #fff; }
.brand-text strong { display: block; font-size: 14px; font-weight: 700; letter-spacing: .06em; }
.brand-text small { display: block; font-size: var(--fs-xs); color: var(--text-3); }
.nav { display: flex; flex-direction: column; gap: 2px; }
.nav-label { margin: var(--s2) var(--s2) var(--s1); font-size: 11px; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: var(--text-3); }
.nav a {
  display: flex; align-items: center; gap: 10px; padding: 7px 10px; border-radius: var(--r-md);
  color: var(--text-2); text-decoration: none; font-weight: 500;
  transition: background .12s, color .12s;
}
.nav a svg { width: 16px; height: 16px; flex: none; fill: none; stroke: currentColor; stroke-width: 1.75; stroke-linecap: round; stroke-linejoin: round; }
.nav a:hover { background: var(--surface-2); color: var(--text); }
.nav a.active { background: var(--surface-2); color: var(--text); box-shadow: inset 2px 0 0 var(--accent); }
.sidebar-foot { margin-top: auto; display: flex; align-items: center; justify-content: space-between; gap: var(--s2); padding: var(--s2); font-size: var(--fs-xs); color: var(--text-3); }

.main-col { min-width: 0; display: flex; flex-direction: column; }
.topbar {
  position: sticky; top: 0; z-index: 10;
  display: flex; justify-content: space-between; align-items: center; gap: var(--s4);
  height: 52px; padding: 0 var(--s5);
  background: color-mix(in srgb, var(--bg) 88%, transparent); backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--border);
}
.crumbs { font-size: var(--fs-sm); color: var(--text-3); }
.crumbs strong { color: var(--text); font-weight: 600; }
.live { display: flex; align-items: center; gap: 8px; font: 12.5px var(--mono); color: var(--text-2); }
.pulse { width: 7px; height: 7px; border-radius: 50%; background: var(--ok); box-shadow: 0 0 0 3px var(--ok-soft); }
.clock-date { margin-right: 8px; }
.clock-time { color: var(--text); font-variant-numeric: tabular-nums; }
main { width: 100%; max-width: 1280px; margin: 0 auto; padding: var(--s6) var(--s5) var(--s7); }

.hero {
  display: flex; justify-content: space-between; align-items: flex-end; flex-wrap: wrap; gap: var(--s4);
  margin-bottom: var(--s5); padding-bottom: var(--s4); border-bottom: 1px solid var(--border);
}
.eyebrow { margin: 0 0 6px; font-size: var(--fs-xs); font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: var(--text-3); }
.hero h2 { margin: 0 0 4px; font-size: var(--fs-h1); font-weight: 650; letter-spacing: -.02em; line-height: 1.15; }
.hero p { margin: 0; }

.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 8px;
  height: 36px; padding: 0 14px; border: 1px solid transparent; border-radius: var(--r-md);
  background: var(--accent); color: #fff; font: 600 var(--fs-md)/1 var(--font); cursor: pointer;
  transition: background .12s, border-color .12s;
}
.btn:hover { background: var(--accent-hover); }
.btn svg { width: 16px; height: 16px; }
.btn:disabled { opacity: .6; cursor: progress; }
.btn-ghost { background: transparent; color: var(--text); border-color: var(--border-strong); }
.btn-ghost:hover { background: var(--surface-2); }
.icon-btn {
  display: inline-grid; place-items: center; width: 32px; height: 32px; padding: 0;
  border: 1px solid var(--border-strong); border-radius: var(--r-md); background: transparent;
  color: var(--text-2); font-size: 18px; line-height: 1; cursor: pointer; transition: background .12s, color .12s;
}
.icon-btn:hover { background: var(--surface-2); color: var(--text); }
.icon-btn svg { width: 16px; height: 16px; }

.kpis {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 1px;
  margin-bottom: var(--s5); border: 1px solid var(--border); border-radius: var(--r-lg);
  background: var(--border); overflow: hidden;
}
.kpi { padding: var(--s4) var(--s5); background: var(--surface); }
.kpi-label { display: block; font-size: var(--fs-xs); font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: var(--text-3); }
.kpi-value { display: block; margin-top: 6px; font-size: 26px; font-weight: 600; letter-spacing: -.02em; font-variant-numeric: tabular-nums; }
.kpi-value small { margin-left: 4px; font-size: var(--fs-sm); font-weight: 500; color: var(--text-3); }
.kpi-pending { margin-top: 12px; font-size: var(--fs-md); font-weight: 500; color: var(--text-3); }
.kpi-alert { box-shadow: inset 0 2px 0 var(--bad); }
.kpi-alert .kpi-value { color: var(--bad); }

.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: var(--s4); }
.card { padding: var(--s5); border: 1px solid var(--border); border-radius: var(--r-lg); background: var(--surface); transition: border-color .12s; }
.card:hover { border-color: var(--border-strong); }
.card-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: var(--s4); }
.code { padding: 2px 6px; border: 1px solid var(--border-strong); border-radius: var(--r-sm); font: 12px var(--mono); letter-spacing: .06em; color: var(--text-2); }
.status { display: inline-flex; align-items: center; gap: 6px; font-size: var(--fs-xs); color: var(--text-3); }
.status::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: var(--text-3); }
.card-body { display: flex; align-items: center; gap: var(--s4); }
.card h3 { margin: 0; font-size: 18px; font-weight: 600; letter-spacing: -.01em; }
.card-body p { margin: 2px 0 0; font-size: var(--fs-sm); }
.share { color: var(--data); }
.ring { width: 88px; height: 88px; flex: none; }
.ring-track { fill: none; stroke: var(--surface-2); stroke-width: 8; }
.ring-fill { fill: none; stroke: var(--data); stroke-width: 8; stroke-dasharray: var(--dash) 251.3; animation: draw .8s var(--ease) both; }
@keyframes draw { from { stroke-dasharray: 0 251.3; } }
.ring-mw { fill: var(--text); font: 600 20px var(--font); text-anchor: middle; }
.ring-unit { fill: var(--text-3); font: 600 9.5px var(--font); text-anchor: middle; letter-spacing: .1em; }
.facts { display: grid; gap: 0; margin: var(--s4) 0; }
.facts div { display: flex; justify-content: space-between; gap: var(--s3); padding: 7px 0; border-top: 1px solid var(--border); font-size: var(--fs-sm); }
.facts dt { color: var(--text-3); }
.facts dd { margin: 0; text-align: right; }
.units { display: flex; flex-wrap: wrap; gap: 6px; margin: 0; padding: 0; list-style: none; }
.units li { padding: 2px 7px; border: 1px solid var(--border); border-radius: var(--r-sm); font: 11.5px var(--mono); color: var(--text-2); }

.loading { display: none; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: var(--s4); }
.loading.htmx-request { display: grid; }
.loading.htmx-request + #fleet { display: none; }
.skeleton {
  height: 280px; border-radius: var(--r-lg);
  background: linear-gradient(90deg, var(--surface) 0%, var(--surface-2) 50%, var(--surface) 100%);
  background-size: 200% 100%; animation: shimmer 1.2s infinite linear;
}
@keyframes shimmer { to { background-position: -200% 0; } }
.empty { display: grid; place-items: center; gap: 4px; padding: var(--s7) var(--s5); text-align: center; border: 1px dashed var(--border-strong); border-radius: var(--r-lg); color: var(--text-3); }
.empty strong { color: var(--text); font-weight: 600; }
.spin { display: none; width: 14px; height: 14px; border: 2px solid rgba(255, 255, 255, .35); border-top-color: #fff; border-radius: 50%; animation: spin .7s linear infinite; }
.htmx-request .spin { display: inline-block; }
@keyframes spin { to { transform: rotate(360deg); } }

.filters { display: flex; flex-wrap: wrap; align-items: center; gap: var(--s3); margin-bottom: var(--s3); }
.chips { display: inline-flex; gap: 2px; padding: 3px; border: 1px solid var(--border); border-radius: var(--r-md); background: var(--surface); }
.chip input { position: absolute; opacity: 0; pointer-events: none; }
.chip span { display: inline-block; padding: 5px 12px; border-radius: var(--r-sm); font-size: var(--fs-sm); font-weight: 500; color: var(--text-2); cursor: pointer; transition: background .12s, color .12s; }
.chip span:hover { color: var(--text); }
.chip input:checked + span { background: var(--surface-2); color: var(--text); box-shadow: inset 0 0 0 1px var(--border-strong); }
.chip input:focus-visible + span { outline: 2px solid var(--accent-text); outline-offset: 1px; }

input, select, textarea {
  width: 100%; height: 36px; padding: 0 10px;
  border: 1px solid var(--border-strong); border-radius: var(--r-md);
  background: var(--bg-raised); color: var(--text); font: var(--fs-md) var(--font);
  transition: border-color .12s, box-shadow .12s;
}
textarea { height: auto; padding: 8px 10px; line-height: 1.45; resize: vertical; }
input[type=checkbox], input[type=radio] { width: auto; height: auto; }
input:hover, select:hover, textarea:hover { border-color: var(--text-3); }
input:focus, select:focus, textarea:focus { outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
::placeholder { color: var(--text-3); }
select:disabled { opacity: .55; cursor: not-allowed; }
option, optgroup { background: var(--surface); color: var(--text); }
.filters input[type=search] { flex: 1; width: auto; min-width: 240px; }
.filters select { width: auto; }

.table-wrap { overflow-x: auto; border: 1px solid var(--border); border-radius: var(--r-lg); background: var(--surface); }
table { width: 100%; border-collapse: collapse; }
th {
  padding: 10px 12px; text-align: left; white-space: nowrap;
  font-size: var(--fs-xs); font-weight: 600; letter-spacing: .06em; text-transform: uppercase;
  color: var(--text-3); background: var(--surface); border-bottom: 1px solid var(--border);
}
td { padding: 11px 12px; border-bottom: 1px solid var(--border); vertical-align: top; }
tbody tr:last-child td { border-bottom: 0; }
.register { min-width: 960px; }
.register tbody tr { cursor: pointer; transition: background .1s; box-shadow: inset 2px 0 0 var(--row-edge, transparent); }
.register tbody tr:hover { background: var(--surface-2); }
.register td strong { font-weight: 550; }
.register td small { display: block; margin-top: 2px; font-size: 12.5px; color: var(--text-3); }
.register tr.status-active { --row-edge: var(--ok); }
.register tr.status-suspended { --row-edge: var(--warn); }
.register tr.is-overdue { --row-edge: var(--bad); }
.sn { width: 44px; color: var(--text-3); font-variant-numeric: tabular-nums; }
.remark { max-width: 240px; color: var(--text-2); }
.empty-row { padding: var(--s7); text-align: center; color: var(--text-3); cursor: default; }

.pill {
  display: inline-flex; align-items: center; gap: 6px; height: 22px; padding: 0 8px; margin-right: 4px;
  border: 1px solid var(--border-strong); border-radius: 999px;
  font-size: 12px; font-weight: 500; color: var(--text-2); text-transform: capitalize; white-space: nowrap;
}
.pill::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.pill-issued { color: var(--text); }
.pill-active { color: var(--ok); background: var(--ok-soft); border-color: transparent; }
.pill-suspended { color: var(--warn); background: var(--warn-soft); border-color: transparent; }
.pill-overdue { color: var(--bad); background: var(--bad-soft); border-color: transparent; }
.pill-closed, .pill-cancelled { color: var(--text-3); }
.pill-cancelled { text-decoration: line-through; }

.drawer-backdrop { position: fixed; inset: 0; z-index: 40; background: var(--scrim); animation: fade .15s ease-out; }
.drawer {
  position: fixed; top: 0; right: 0; bottom: 0; z-index: 41; width: min(560px, 100vw);
  display: flex; flex-direction: column;
  background: var(--bg-raised); border-left: 1px solid var(--border); box-shadow: var(--shadow-2);
  animation: slide .2s var(--ease);
}
@keyframes slide { from { transform: translateX(24px); opacity: 0; } }
@keyframes fade { from { opacity: 0; } }
.drawer-head { display: flex; justify-content: space-between; align-items: flex-start; gap: var(--s3); padding: var(--s5) var(--s5) var(--s4); border-bottom: 1px solid var(--border); }
.drawer-head h3 { margin: 0; font-size: 18px; font-weight: 600; }
.drawer-head .eyebrow { margin-bottom: 4px; }
.drawer-form { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.drawer-body { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: var(--s4); padding: var(--s5); }
.drawer-body h4 { margin: var(--s2) 0 0; font-size: var(--fs-xs); font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: var(--text-3); }
.drawer-foot { display: flex; justify-content: flex-end; gap: var(--s2); padding: var(--s3) var(--s5); border-top: 1px solid var(--border); background: var(--surface); }
.job { margin: 0; font-size: var(--fs-lg); line-height: 1.5; }

.field { display: flex; flex-direction: column; gap: 6px; }
.field > span { font-size: 12px; font-weight: 500; color: var(--text-2); }
.field em { font-size: 12px; font-style: normal; color: var(--bad); }
.field.has-error :is(input, select, textarea) { border-color: var(--bad); }
.grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: var(--s4); }
.checks { display: flex; flex-wrap: wrap; gap: var(--s2) var(--s5); }
.checks label { display: flex; align-items: center; gap: 8px; cursor: pointer; }
.checks input { width: 16px; height: 16px; accent-color: var(--accent); }
.form-alert { padding: 10px 12px; border: 1px solid var(--bad); border-radius: var(--r-md); background: var(--bad-soft); color: var(--text); font-size: var(--fs-sm); }
.hint { margin: -8px 0 0; font-size: 12px; color: var(--text-3); }

.timeline { margin: 0; padding: 0 0 0 4px; list-style: none; border-left: 1px solid var(--border-strong); }
.timeline li { position: relative; padding: 0 0 12px 16px; font-size: var(--fs-sm); }
.timeline li::before { content: ""; position: absolute; left: -4px; top: 6px; width: 7px; height: 7px; border-radius: 50%; background: var(--text-3); }
.clickable { cursor: pointer; border-radius: var(--r-sm); }
.clickable:hover { background: var(--surface-2); }

@media (max-width: 900px) {
  .shell { grid-template-columns: 1fr; }
  .sidebar {
    position: sticky; top: 0; z-index: 20; height: auto; flex-direction: row; align-items: center;
    gap: var(--s3); padding: var(--s2) var(--s3); overflow-x: auto;
    border-right: 0; border-bottom: 1px solid var(--border);
  }
  .nav { flex-direction: row; }
  .nav-label, .brand-text small, .sidebar-foot span { display: none; }
  .sidebar-foot { margin: 0 0 0 auto; padding: 0; }
  .topbar { position: static; padding: 0 var(--s4); }
  main { padding: var(--s5) var(--s4) var(--s7); }
  .clock-date { display: none; }
}
@media (max-width: 640px) { .grid-2 { grid-template-columns: 1fr; } }
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; }
}
