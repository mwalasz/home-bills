export default `
:host { display:block; min-height:100vh; background:var(--primary-background-color); color:var(--primary-text-color);
  font-family:var(--ha-font-family-body, Roboto, system-ui, sans-serif); font-size:14px; line-height:1.45;
  --card:var(--ha-card-background, var(--card-background-color, #fff)); --muted:var(--secondary-text-color, #666); --line:var(--divider-color, #e0e0e0);
  --c-blue:#2e76e2; --c-sky:#4bbce5; --c-teal:#1fa497; --c-green:#1d7a1b; --c-lime:#94ac57; --c-yellow:#dfb50e; --c-orange:#fa7208; --c-brown:#784500; --c-red:#da1c36; --c-pink:#f272ae; --c-purple:#6d2cce; --c-gray:#6f6c6d;
  --neutral:#b4b4b4; --good:#006c10; --bad:#b3261e;
  --s-paid:#006c10; --s-to_pay:#0b57a4; --s-due_soon:#ffb300; --s-overdue:#b3261e; --s-upcoming:#8a1fb0; --s-draft:#5a5a5a; --on-overdue:#fff; }
:host(.dark) { --c-blue:#2c6fc9; --c-sky:#69d4fc; --c-teal:#36b3af; --c-green:#37b652; --c-lime:#a5ca73; --c-yellow:#fed94b; --c-orange:#ff7a00; --c-brown:#876134; --c-red:#d8031e; --c-pink:#ea87b3; --c-purple:#a86dfb; --c-gray:#858485;
  --neutral:#6b6b6b; --good:#53c556; --bad:#ff8a80; color-scheme:dark;
  --s-paid:#53c556; --s-to_pay:#62b0ff; --s-due_soon:#ffb300; --s-overdue:#ff6f61; --s-upcoming:#d99bff; --s-draft:#b5b5b5; --on-overdue:#2b0b08; }
* { box-sizing:border-box; }
header { position:sticky; top:0; z-index:3; display:flex; align-items:center; gap:8px; min-height:56px; padding:0 16px;
  background:var(--app-header-background-color, var(--primary-color)); color:var(--app-header-text-color, #fff); }
header h1 { font-size:20px; font-weight:400; margin:0 auto 0 4px; }
nav { display:flex; align-self:stretch; }
nav button { border:0; border-bottom:2px solid transparent; border-radius:0; background:none; color:inherit; padding:0 14px; opacity:.8; }
nav button[aria-current=true] { border-color:currentColor; opacity:1; }
main { max-width:1180px; margin:0 auto; padding:16px; display:grid; gap:16px; }
.card { background:var(--card); border-radius:var(--ha-card-border-radius, 12px); border:1px solid var(--line); padding:16px; min-width:0; }
h2 { font-size:16px; font-weight:500; margin:0 0 12px; }
button, .button { font:inherit; min-height:40px; padding:0 16px; border-radius:20px; border:1px solid var(--line); background:transparent; color:inherit; cursor:pointer; display:inline-flex; align-items:center; justify-content:center; }
button:focus-visible, .button:focus-within, select:focus-visible, input:focus-visible, textarea:focus-visible, summary:focus-visible, tr:focus-visible { outline:2px solid var(--primary-color); outline-offset:2px; }
.primary { background:var(--primary-color); color:var(--text-primary-color, #fff); border-color:transparent; }
.danger { color:var(--bad); }
.button input { position:absolute; opacity:0; width:1px; height:1px; }
button:disabled { opacity:.5; cursor:default; }
.row { display:flex; flex-wrap:wrap; gap:12px; align-items:end; }
.push { margin-left:auto; }
label { display:grid; gap:4px; font-size:12px; color:var(--muted); }
input, select, textarea { font:inherit; font-size:16px; color:var(--primary-text-color); background:var(--card); border:1px solid var(--line); border-radius:8px; padding:8px 10px; min-height:42px; width:100%; min-width:0; }
input[type=checkbox] { width:20px; min-height:20px; height:20px; accent-color:var(--primary-color); }
label.check { display:flex; align-items:center; gap:8px; font-size:14px; color:inherit; }
.tiles { display:grid; grid-template-columns:repeat(auto-fit, minmax(190px, 1fr)); gap:16px; }
.tile > span:first-child { color:var(--muted); display:block; }
.tile .chip { margin:4px 4px 2px 0; } .tile strong { font-size:26px; font-weight:600; display:block; line-height:1.3; }
.up { color:var(--bad); } .down { color:var(--good); }
.charts { display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 440px), 1fr)); gap:16px; }
.wide { grid-column:1 / -1; }
svg { display:block; max-width:100%; } svg text { fill:var(--muted); font-size:12px; font-variant-numeric:tabular-nums; }
.grid { stroke:var(--line); } .axis { stroke:var(--muted); opacity:.6; } .dot { stroke:var(--card); stroke-width:2; }
.hit { fill:transparent; outline:none; } .hit:hover, .hit:focus { fill:var(--primary-text-color); fill-opacity:.06; }
.legend { display:flex; flex-wrap:wrap; gap:4px 16px; margin-bottom:8px; color:var(--muted); font-size:13px; }
i { display:inline-block; width:10px; height:10px; border-radius:3px; margin-right:6px; flex:none; }
.ranked { display:grid; grid-template-columns:max-content 1fr; gap:10px 12px; align-items:center; }
.ranked div { display:flex; align-items:center; gap:8px; padding-right:150px; } .ranked b { height:16px; border-radius:0 4px 4px 0; min-width:2px; } .ranked em { font-style:normal; white-space:nowrap; margin-right:-150px; }
.head { display:flex; flex-wrap:wrap; gap:8px 12px; align-items:center; margin-bottom:12px; } .head h2 { margin:0; }
.switch { display:flex; margin-left:auto; border:1px solid var(--line); border-radius:18px; overflow:hidden; } .switch button { min-height:34px; padding:0 14px; border:0; border-radius:0; font-size:13px; color:var(--muted); }
.switch button[aria-pressed=true] { background:color-mix(in srgb, var(--primary-color) 16%, transparent); color:var(--primary-text-color); font-weight:500; } .switch button:focus-visible { outline-offset:-3px; border-radius:18px; }
.pie { display:flex; flex-wrap:wrap; gap:16px 32px; align-items:center; justify-content:center; } .pie > div { display:grid; grid-template-columns:max-content max-content; gap:8px 20px; } .pie em { font-style:normal; text-align:right; font-variant-numeric:tabular-nums; }
.slice { stroke:var(--card); stroke-width:2; outline:none; } .slice:hover, .slice:focus { opacity:.8; }
.urgent { border-left:4px solid var(--s-due_soon); } .urgent.late { border-left-color:var(--s-overdue); } .urgent tr:last-child td { border:0; } .urgent .link { border:0; padding:0 4px; min-height:32px; }
.wait { display:flex; align-items:center; gap:12px; } .wait b { flex:none; width:18px; height:18px; border-radius:50%; border:2px solid var(--line); border-top-color:var(--primary-color); animation:turn 1s linear infinite; }
@keyframes turn { to { transform:rotate(360deg); } } @media (prefers-reduced-motion:reduce) { .wait b { animation-duration:4s; } }
.colors { display:grid; gap:12px; } .colors h2, .colors .note { margin:0; } .colors > div { display:grid; grid-template-columns:130px 1fr; gap:4px 12px; align-items:center; } .colors .row { display:flex; } .swatches { display:flex; flex-wrap:wrap; gap:6px; }
.swatches button { width:32px; min-height:32px; padding:0; border:2px solid var(--card); border-radius:50%; background:var(--c); } .swatches button[aria-checked=true] { box-shadow:0 0 0 2px var(--primary-text-color); } .swatches button[aria-checked=true]::after { content:"✓"; color:#fff; font-weight:700; text-shadow:0 0 3px #000, 0 0 2px #000; }
@media (max-width:600px) { .colors > div { grid-template-columns:1fr; } }
.stepper { display:flex; gap:4px; align-items:end; } .stepper button { padding:0; width:42px; min-height:42px; border-radius:8px; flex:none; }
.tile small.up, .tile small.down, .tile small.muted { display:block; } .costs h2::first-letter { text-transform:uppercase; }
.costs td:not(:first-child), .costs th:not(:first-child) { text-align:right; } .costs tr:last-child td { border:0; font-weight:500; } .costs td:nth-child(2) { font-weight:500; }
.costs { container-type:inline-size; } @container (max-width:420px) { .costs th, .costs td { padding:8px 3px; font-size:12px; white-space:normal; } .costs i { display:none; } }
.warn { margin:0; padding:10px 12px; border-radius:8px; border:1px solid var(--c-yellow); background:color-mix(in srgb, var(--c-yellow) 12%, transparent); }
.pair { display:grid; grid-template-columns:1fr 1fr; gap:14px; margin-bottom:8px; }
details { margin-top:12px; } summary { cursor:pointer; color:var(--muted); font-size:13px; }
.scroll { overflow-x:auto; } table { border-collapse:collapse; width:100%; font-variant-numeric:tabular-nums; }
th { text-align:left; font-weight:500; color:var(--muted); font-size:12px; } th, td { padding:8px 10px; border-bottom:1px solid var(--line); white-space:nowrap; }
details td:not(:first-child), details th:not(:first-child), .num { text-align:right; }
.filters { display:grid; grid-template-columns:repeat(auto-fill, minmax(min(100%, 150px), 1fr)); gap:12px; } [hidden] { display:none !important; }
.summary { align-items:center; margin-bottom:8px; min-height:40px; }
.list { container-type:inline-size; } .list table { table-layout:auto; } .list td { white-space:normal; overflow-wrap:anywhere; } .list td.num, .list .c-date, .list .c-due, .list td button { white-space:nowrap; overflow-wrap:normal; }
.list th button span { margin-left:4px; } .list th button { min-height:32px; padding:0; border:0; border-radius:4px; font-weight:inherit; font-size:inherit; white-space:nowrap; } .list .c-category { width:13%; } .list .c-provider { width:23%; } .list .c-period { width:17%; }
.clamp { display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:2; overflow:hidden; } small.c-small { display:none; }
@container (max-width:1000px) { .c-period { display:none; } }
@container (max-width:800px) { .c-usage { display:none; } }
@container (max-width:640px) { .list .c-category { width:auto; } .c-date, .c-provider, .c-due { display:none; } small.c-small { display:block; } small.c-small.clamp { display:-webkit-box; } .list th, .list td { padding:8px 4px; } .list td button { padding:0 10px; } .list td.num { white-space:normal; } }
@container (max-width:300px) { .list td button { white-space:normal; padding:4px 6px; font-size:12px; } .list th button { white-space:normal; } }
button.tile { display:block; text-align:left; border-radius:var(--ha-card-border-radius, 12px); min-height:0; } button.tile:hover { border-color:var(--primary-color); } .link { display:block; margin-top:4px; color:var(--primary-color); }
.list tbody tr { cursor:pointer; } .list tbody tr:hover { background:color-mix(in srgb, var(--primary-text-color) 5%, transparent); }
.chip { --c:var(--muted); display:inline-flex; align-items:center; gap:6px; padding:3px 10px 3px 8px; border-radius:20px; border:1px solid color-mix(in srgb, var(--c) 45%, transparent); background:color-mix(in srgb, var(--c) 13%, transparent); color:var(--c); font-size:13px; font-weight:500; white-space:nowrap; } .chip svg { flex:none; }
.s-paid { --c:var(--s-paid); } .s-to_pay { --c:var(--s-to_pay); } .s-due_soon { --c:var(--s-due_soon); background:var(--c); border-color:var(--c); color:#3a2500; } .s-upcoming { --c:var(--s-upcoming); } .s-draft { --c:var(--s-draft); border-style:dashed; }
.s-overdue { --c:var(--s-overdue); background:var(--c); border-color:var(--c); color:var(--on-overdue); } button.chip { min-height:36px; padding:0 14px 0 11px; } button.chip:hover { border-color:var(--c); box-shadow:0 0 0 1px var(--c); }
.muted { color:var(--muted); } .note { margin:0; font-size:13px; color:var(--muted); }
.drafts { display:grid; gap:4px; } .drafts > div { display:flex; align-items:center; gap:12px; } .drafts span { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.jobs { display:grid; gap:4px; } .error { color:var(--bad); }
.editor { display:grid; grid-template-columns:minmax(0, 1fr) minmax(320px, 420px); gap:16px; align-items:start; } .editor.single { grid-template-columns:minmax(0, 560px); }
.pages { display:grid; gap:8px; max-height:calc(100vh - 100px); overflow:auto; } .pages img { width:100%; border:1px solid var(--line); border-radius:6px; background:#fff; min-height:200px; }
form { display:grid; grid-template-columns:1fr 1fr; gap:14px; } form .full { grid-column:1 / -1; }
fieldset { border:1px solid var(--line); border-radius:8px; margin:0; padding:8px 12px 12px; min-width:0; } legend { font-size:12px; color:var(--muted); padding:0 4px; }
.found { display:grid; gap:2px; max-height:220px; overflow:auto; } .found label { min-height:32px; } .found span { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; color:var(--muted); } .found b { font-weight:500; margin-left:auto; white-space:nowrap; font-variant-numeric:tabular-nums; }
.page { position:relative; } .boxes { position:absolute; inset:0; } .page.marking { cursor:crosshair; touch-action:pan-y; user-select:none; } .page:not(.marking) .boxes { display:none; } .page img { display:block; -webkit-user-drag:none; }
.boxes button { position:absolute; min-height:0; padding:0; border:0; border-radius:0; background:#000; opacity:.82; } .boxes button:hover { opacity:.5; } .boxes button:focus-visible { outline-color:#ff5252; }
.tag { display:block; font-size:12px; color:var(--muted); } .tag.up { color:var(--bad); }
.empty { text-align:center; padding:48px 16px; } .empty p { max-width:46ch; margin:0 auto 20px; color:var(--muted); }
#tip { position:fixed; z-index:9; pointer-events:none; background:var(--card); border:1px solid var(--line); border-radius:8px; padding:8px 10px; box-shadow:0 2px 8px rgba(0,0,0,.25); font-size:13px; min-width:130px; }
#tip div { display:flex; align-items:center; } #tip em { font-style:normal; margin-left:auto; padding-left:16px; font-variant-numeric:tabular-nums; } #tip[hidden] { display:none; }
.dragging main { outline:3px dashed var(--primary-color); outline-offset:-4px; }
@media (max-width:760px) { main { padding:12px; } .editor { grid-template-columns:minmax(0, 1fr); } .editor form { order:-1; } .pages { max-height:none; } .hide { display:none; } nav button { padding:0 10px; } }
`;
