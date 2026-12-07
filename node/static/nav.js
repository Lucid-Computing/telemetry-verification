// Shared top bar: Overview · Replay demo · BYOG (the Debug tab went 2026-11-27). Include with <script src="/static/nav.js"></script>
// as the first thing in <body>.
(function () {
  const SECTIONS = [
    { label: "Overview", href: "/overview", match: p => p === "/overview" },
    { label: "Replay demo", href: "/replay", match: p => p === "/replay" },
    { label: "BYOG", href: "/byog", match: p => p === "/byog" || p === "/walkthrough" },   // "Bring Your Own GPUs" (renamed from Walkthrough 2026-11-28)
    // The IVO view is switched off for now. To bring it back: restore this line and the /ivo route in app.py.
    // { label: "IVO", href: "/ivo", match: p => p === "/ivo" },
  ];
  const style = document.createElement("style");
  style.textContent = `
    /* centred reading column on every page; the bar's items line up with it */
    body > *:not(.topnav) { max-width: 1080px; margin-left: auto; margin-right: auto; }
    .topnav { display: flex; align-items: center; gap: 4px; margin: -24px -28px 20px;
              padding: 0 calc(28px + max(0px, (100% - 1080px) / 2));
              height: 44px; border-bottom: 1px solid var(--ring); background: var(--surface);
              position: sticky; top: 0; z-index: 10; font-size: 13.5px; }
    .topnav .brand { font-weight: 600; margin-right: 18px; color: var(--ink); }
    .topnav a { color: var(--ink2); text-decoration: none; padding: 5px 10px; border-radius: 6px; }
    .topnav a:hover { background: var(--grid); }
    .topnav a.on { color: var(--ink); background: var(--grid); font-weight: 600; }
    /* phones: all three tabs fit beside the name (html:root:root outranks the site theme) */
    @media (max-width: 480px) { html:root:root .topnav { padding: 0 16px; } html:root:root .topnav .brand { font-size: 13px; margin-right: 6px; }
      html:root:root .topnav a { padding: 0 6px; letter-spacing: 0; font-size: 10.5px; } html:root:root .topnav a::before { display: none; } }
  `;
  document.head.appendChild(style);
  const nav = document.createElement("nav");
  nav.className = "topnav";
  const here = location.pathname;
  nav.innerHTML = `<span class="brand">Telemetry Verification</span>` + SECTIONS.map(s =>
    `<a href="${s.href}" class="${s.match(here) ? "on" : ""}">${s.label}</a>`).join("");
  document.body.prepend(nav);
})();
