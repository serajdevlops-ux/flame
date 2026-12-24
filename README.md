<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Flame — Local AI Agent for Desktop &amp; Mobile</title>
<style>
  :root {
    --bg: #0b0b0f;
    --bg-elev: #121218;
    --card: #16161e;
    --card-2: #1c1c26;
    --border: rgba(255, 255, 255, 0.08);
    --border-hi: rgba(255, 130, 32, 0.42);
    --text: #f5f5f7;
    --muted: #9a9aa8;
    --accent: #ff7a18;
    --accent-2: #ffb347;
    --accent-glow: rgba(255, 122, 24, 0.25);
    --ok: #2dd4bf;
    --shadow: 0 24px 64px rgba(0, 0, 0, 0.45);
    --radius: 16px;
  }
  [data-theme="light"] {
    --bg: #f6f6f9;
    --bg-elev: #ffffff;
    --card: #ffffff;
    --card-2: #f0f0f5;
    --border: rgba(15, 15, 25, 0.10);
    --border-hi: rgba(255, 110, 10, 0.48);
    --text: #121218;
    --muted: #5a5a6e;
    --accent-glow: rgba(255, 122, 24, 0.18);
    --shadow: 0 18px 48px rgba(15, 15, 30, 0.08);
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html { scroll-behavior: smooth; }
  body {
    font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.55;
    min-height: 100vh;
    overflow-x: hidden;
  }
  /* Ambient LM Studio-style warm glow */
  .bg-glow {
    position: fixed; inset: 0; pointer-events: none; z-index: 0;
    background:
      radial-gradient(640px 380px at 50% -60px, rgba(255, 122, 24, 0.22), transparent 70%),
      radial-gradient(480px 360px at 88% 22%, rgba(255, 179, 71, 0.10), transparent 70%),
      radial-gradient(420px 340px at 10% 70%, rgba(255, 77, 0, 0.08), transparent 70%);
  }
  .wrap { position: relative; z-index: 1; max-width: 1120px; margin: 0 auto; padding: 0 22px; }

  /* Sticky Top Nav */
  nav {
    position: sticky; top: 0; z-index: 40;
    backdrop-filter: blur(18px);
    background: color-mix(in srgb, var(--bg) 78%, transparent);
    border-bottom: 1px solid var(--border);
  }
  .nav-inner {
    max-width: 1120px; margin: 0 auto; padding: 14px 22px;
    display: flex; align-items: center; justify-content: space-between; gap: 16px;
  }
  .brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 18px; letter-spacing: -0.02em; text-decoration: none; color: var(--text); }
  .nav-links { display: flex; align-items: center; gap: 22px; }
  .nav-links a { color: var(--muted); text-decoration: none; font-size: 14px; font-weight: 500; transition: color .15s; }
  .nav-links a:hover { color: var(--text); }
  .nav-actions { display: flex; align-items: center; gap: 10px; }

  /* Buttons */
  .btn {
    display: inline-flex; align-items: center; justify-content: center; gap: 8px;
    padding: 10px 18px; border-radius: 11px; border: 1px solid var(--border);
    background: var(--card); color: var(--text); font-size: 14px; font-weight: 600;
    cursor: pointer; text-decoration: none; transition: transform .12s ease, border-color .15s, background .15s, box-shadow .15s;
    user-select: none;
  }
  .btn:hover { border-color: var(--border-hi); transform: translateY(-1px); }
  .btn:active { transform: translateY(0); }
  .btn-primary {
    background: linear-gradient(135deg, #ff6b00, #ff9d2e);
    border-color: transparent; color: #111;
    box-shadow: 0 8px 26px var(--accent-glow);
  }
  .btn-primary:hover { box-shadow: 0 12px 32px rgba(255, 122, 24, 0.40); border-color: transparent; }
  .btn-lg { padding: 14px 24px; font-size: 15px; border-radius: 13px; }
  .btn-sm { padding: 7px 12px; font-size: 12.5px; border-radius: 9px; }
  .icon-btn {
    width: 38px; height: 38px; padding: 0; border-radius: 10px;
    display: inline-flex; align-items: center; justify-content: center;
    border: 1px solid var(--border); background: var(--card); color: var(--text); cursor: pointer;
  }
  .icon-btn:hover { border-color: var(--border-hi); }

  /* Hero */
  .hero { padding: 68px 0 42px; text-align: center; }
  .pill {
    display: inline-flex; align-items: center; gap: 8px;
    padding: 6px 14px; border-radius: 999px; font-size: 12.5px; font-weight: 600;
    background: var(--card); border: 1px solid var(--border); color: var(--muted);
    margin-bottom: 22px;
  }
  .pill .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--ok); box-shadow: 0 0 10px var(--ok); }
  h1 {
    font-size: clamp(38px, 6.2vw, 66px);
    font-weight: 800; letter-spacing: -0.04em; line-height: 1.05;
    margin-bottom: 18px;
  }
  .grad {
    background: linear-gradient(120deg, #ff6b00 0%, #ffad33 60%, #ffe066 100%);
    -webkit-background-clip: text; background-clip: text; color: transparent;
  }
  .hero-sub {
    max-width: 650px; margin: 0 auto 30px;
    font-size: clamp(16px, 2vw, 18.5px); color: var(--muted);
  }
  .cta-row { display: flex; flex-wrap: wrap; gap: 12px; justify-content: center; margin-bottom: 16px; }
  .cta-note { font-size: 12.5px; color: var(--muted); }

  /* Interactive LM Studio-style App Preview */
  .studio-frame {
    margin: 46px auto 0; max-width: 980px;
    background: var(--bg-elev); border: 1px solid var(--border);
    border-radius: 20px; box-shadow: var(--shadow); overflow: hidden; text-align: left;
  }
  .studio-bar {
    display: flex; align-items: center; justify-content: space-between;
    padding: 12px 16px; border-bottom: 1px solid var(--border); background: var(--card);
    gap: 10px; flex-wrap: wrap;
  }
  .lights { display: flex; gap: 7px; }
  .lights span { width: 11px; height: 11px; border-radius: 50%; background: rgba(255,255,255,0.14); }
  .lights span:nth-child(1) { background: #ff5f56; }
  .lights span:nth-child(2) { background: #ffbd2e; }
  .lights span:nth-child(3) { background: #27c93f; }
  .studio-tabs { display: flex; gap: 6px; background: var(--bg); padding: 4px; border-radius: 10px; border: 1px solid var(--border); }
  .status-dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: var(--ok); box-shadow: 0 0 8px var(--ok); margin-right: 6px; vertical-align: middle; }
  .studio-tab {
    border: 0; background: transparent; color: var(--muted); padding: 6px 12px;
    border-radius: 7px; font-size: 12.5px; font-weight: 600; cursor: pointer; display: inline-flex; align-items: center; gap: 6px;
  }
  .studio-tab.active { background: var(--card-2); color: var(--text); }
  .studio-body { display: grid; grid-template-columns: 230px 1fr; min-height: 310px; }
  .studio-side { border-right: 1px solid var(--border); padding: 14px; display: flex; flex-direction: column; gap: 8px; background: color-mix(in srgb, var(--bg-elev) 70%, var(--card)); }
  .side-lbl { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; color: var(--muted); margin-bottom: 4px; }
  .side-item {
    padding: 9px 11px; border-radius: 10px; border: 1px solid transparent;
    background: transparent; color: var(--muted); font-size: 13px; text-align: left;
    cursor: pointer; display: flex; align-items: center; justify-content: space-between;
  }
  .side-item:hover { background: var(--card-2); color: var(--text); }
  .side-item.active { background: rgba(255, 122, 24, 0.13); border-color: var(--border-hi); color: var(--text); font-weight: 600; }
  .studio-main { padding: 20px; display: flex; flex-direction: column; justify-content: space-between; gap: 16px; }
  .chat-box { display: flex; flex-direction: column; gap: 12px; }
  .msg { padding: 11px 14px; border-radius: 13px; font-size: 13.5px; max-width: 88%; }
  .msg.user { align-self: flex-end; background: var(--card-2); border: 1px solid var(--border); }
  .msg.ai { align-self: flex-start; background: rgba(255, 122, 24, 0.10); border: 1px solid rgba(255, 122, 24, 0.25); }
  .msg code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; background: rgba(0,0,0,0.28); padding: 2px 6px; border-radius: 6px; }
  .demo-prompts { display: flex; flex-wrap: wrap; gap: 8px; }
  .chip-btn {
    border: 1px solid var(--border); background: var(--card); color: var(--muted);
    padding: 7px 12px; border-radius: 999px; font-size: 12.5px; cursor: pointer; transition: all .15s;
  }
  .chip-btn:hover { border-color: var(--border-hi); color: var(--text); }

  /* Sections */
  section { padding: 64px 0 0; }
  .sec-head { text-align: center; max-width: 640px; margin: 0 auto 36px; }
  .sec-head h2 { font-size: clamp(26px, 3.8vw, 38px); font-weight: 800; letter-spacing: -0.03em; margin-bottom: 10px; }
  .sec-head p { color: var(--muted); font-size: 15.5px; }

  /* Download Cards */
  .grid-2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 16px; }
  .grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; }
  .card {
    background: var(--card); border: 1px solid var(--border);
    border-radius: var(--radius); padding: 22px; transition: border-color .15s, transform .15s;
  }
  .card:hover { border-color: var(--border-hi); transform: translateY(-2px); }
  .dl-top { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
  .badge {
    font-size: 11px; font-weight: 700; padding: 4px 9px; border-radius: 999px;
    background: rgba(255, 122, 24, 0.14); color: var(--accent-2); border: 1px solid rgba(255, 122, 24, 0.30);
  }
  .badge.ok { background: rgba(45, 212, 191, 0.12); color: var(--ok); border-color: rgba(45, 212, 191, 0.30); }
  .card h3 { font-size: 18px; font-weight: 700; margin-bottom: 5px; }
  .card p { font-size: 13.5px; color: var(--muted); margin-bottom: 16px; }
  .dl-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .size-tag { font-size: 12px; color: var(--muted); font-family: ui-monospace, Menlo, monospace; }

  /* Command Copy Cards */
  .cmd-box {
    background: #08080c; color: #f0f0f5; border: 1px solid var(--border);
    border-radius: 12px; padding: 14px 16px; display: flex; align-items: center; justify-content: space-between; gap: 12px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; overflow-x: auto;
  }
  [data-theme="light"] .cmd-box { background: #16161e; }

  /* FAQ Accordion */
  .faq { max-width: 820px; margin: 0 auto; display: flex; flex-direction: column; gap: 10px; }
  .faq-item { background: var(--card); border: 1px solid var(--border); border-radius: 13px; overflow: hidden; }
  .faq-q {
    width: 100%; border: 0; background: transparent; color: var(--text);
    padding: 16px 20px; font-size: 15px; font-weight: 600; text-align: left;
    display: flex; align-items: center; justify-content: space-between; cursor: pointer;
  }
  .faq-a { display: none; padding: 0 20px 16px; font-size: 14px; color: var(--muted); }
  .faq-item.open .faq-a { display: block; }

  /* Toast */
  .toast {
    position: fixed; bottom: 22px; left: 50%; transform: translateX(-50%) translateY(90px);
    background: #1d1d28; color: #fff; border: 1px solid var(--border-hi);
    padding: 11px 18px; border-radius: 12px; font-size: 13.5px; font-weight: 600;
    box-shadow: 0 14px 40px rgba(0,0,0,0.45); transition: transform .22s ease; z-index: 99;
  }
  .toast.show { transform: translateX(-50%) translateY(0); }

  footer { margin-top: 76px; border-top: 1px solid var(--border); padding: 28px 0 42px; color: var(--muted); font-size: 13px; text-align: center; }

  @media (max-width: 780px) {
    .nav-links { display: none; }
    .studio-body { grid-template-columns: 1fr; }
    .studio-side { border-right: 0; border-bottom: 1px solid var(--border); flex-direction: row; overflow-x: auto; }
    .side-lbl { display: none; }
    .grid-2, .grid-3 { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>
<div class="bg-glow"></div>

<nav>
  <div class="nav-inner">
    <a class="brand" href="#top">
      <svg width="26" height="26" viewBox="0 0 64 64" fill="none">
        <defs>
          <linearGradient id="fg1" x1="32" y1="6" x2="32" y2="58" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stop-color="#ffaa00"/><stop offset="55%" stop-color="#ff6b00"/><stop offset="100%" stop-color="#ff4500"/>
          </linearGradient>
        </defs>
        <path d="M29 6C34 15 39 20 39 29C42 26 44 23 44 19C49 25 51 32 51 39C51 49 44 56 36 58C40 53 41 47 38 41C36 37 33 34 31 30C27 36 25 41 26 47C23 45 21 42 21 38C18 44 20 51 26 57C18 54 13 47 13 38C13 28 21 21 27 14C29 11 29.5 8.5 29 6Z" fill="url(#fg1)"/>
      </svg>
      <span>Flame</span>
    </a>
    <div class="nav-links">
      <a href="#preview">Studio</a>
      <a href="#downloads">Downloads</a>
      <a href="#features">Features</a>
      <a href="#connect">Connect</a>
      <a href="#faq">FAQ</a>
    </div>
    <div class="nav-actions">
      <button class="icon-btn" id="themeBtn" title="Toggle theme" aria-label="Toggle theme"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg></button>
      <a class="btn btn-primary btn-sm" href="#downloads">Download</a>
    </div>
  </div>
</nav>

<main class="wrap" id="top">
  <!-- HERO -->
  <header class="hero">
    <div class="pill"><span class="dot"></span><span>Flame · Desktop &amp; Android</span></div>
    <h1>Meet <span class="grad">Flame</span>.<br/>Run AI agents locally.</h1>
    <p class="hero-sub">
      A fast, clean AI assistant for Windows and Android. Work privately on your own devices or connect to your favorite cloud model in one click.
    </p>
    <div class="cta-row">
      <button class="btn btn-primary btn-lg" onclick="smartDownload('windows')"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg> Download for Windows (.exe)</button>
      <button class="btn btn-lg" onclick="smartDownload('android')"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="2" width="12" height="20" rx="2.5"/><line x1="12" y1="18" x2="12.01" y2="18"/></svg> Download for Android (.apk)</button>
      <a class="btn btn-lg" href="#connect"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg> Quick Connect</a>
    </div>
    <p class="cta-note" id="detectedNote">Auto-detecting your device…</p>

    <!-- INTERACTIVE LM STUDIO-STYLE WORKSPACE -->
    <div class="studio-frame" id="preview">
      <div class="studio-bar">
        <div class="lights"><span></span><span></span><span></span></div>
        <div class="studio-tabs">
          <button class="studio-tab active" data-tab="chat" onclick="switchTab('chat')"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg> Chat</button>
          <button class="studio-tab" data-tab="server" onclick="switchTab('server')"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="7" rx="2"/><rect x="2" y="14" width="20" height="7" rx="2"/><line x1="6" y1="6.5" x2="6.01" y2="6.5"/><line x1="6" y1="17.5" x2="6.01" y2="17.5"/></svg> Local Server</button>
          <button class="studio-tab" data-tab="mobile" onclick="switchTab('mobile')"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="2" width="12" height="20" rx="2.5"/><line x1="12" y1="18" x2="12.01" y2="18"/></svg> Nearby Mobile</button>
        </div>
        <span style="font-size:12px; color:var(--muted); font-family:ui-monospace,Menlo,monospace;" id="studioStatus"><span class="status-dot"></span>Ready · No API key</span>
      </div>
      <div class="studio-body">
        <aside class="studio-side">
          <div class="side-lbl">Workspace</div>
          <button class="side-item active" onclick="pickMode(this, 'llama-server')">llama-server <span>LAN</span></button>
          <button class="side-item" onclick="pickMode(this, 'no-ui')">Background Mode <span>8765</span></button>
          <button class="side-item" onclick="pickMode(this, 'tools')">Agent Tools <span>8</span></button>
          <button class="side-item" onclick="pickMode(this, 'android')">Android APK <span>80 KB</span></button>
        </aside>
        <div class="studio-main">
          <div class="chat-box" id="chatDemo">
            <div class="msg user">Connect Flame on my phone to my PC without an API key.</div>
            <div class="msg ai">Done! Open Flame on your phone, choose <strong>Local / Nearby device</strong>, and enter your computer address on the same Wi-Fi.</div>
          </div>
          <div class="demo-prompts">
            <button class="chip-btn" onclick="runDemo('exe')">How do I install Flame on Windows?</button>
            <button class="chip-btn" onclick="runDemo('llama')">How do I connect locally?</button>
            <button class="chip-btn" onclick="runDemo('apk')">How fast is Flame on Android?</button>
            <button class="chip-btn" onclick="runDemo('tools')">What tools does Flame have?</button>
          </div>
        </div>
      </div>
    </div>
  </header>

  <!-- DOWNLOADS -->
  <section id="downloads">
    <div class="sec-head">
      <h2>Download Flame</h2>
      <p>Click any button below to download automatically—no sign-in or waiting page required.</p>
    </div>
    <div class="grid-2" id="dlGridPrimary"></div>
    <div class="grid-3" id="dlGridExtra" style="margin-top:16px;"></div>
  </section>

  <!-- FEATURES -->
  <section id="features">
    <div class="sec-head">
      <h2>Built like a studio. Runs anywhere.</h2>
      <p>Everything you need to run local models, inspect files, search the web, and control Flame from your phone.</p>
    </div>
    <div class="grid-3">
      <div class="card">
        <span class="badge">Private Local</span>
        <h3 style="margin-top:10px;">Nearby Wi-Fi Mode</h3>
        <p>Connect straight to your computer on the same Wi-Fi without needing an API key.</p>
      </div>
      <div class="card">
        <span class="badge">Lightweight</span>
        <h3 style="margin-top:10px;">Fast Mobile App</h3>
        <p>Lightweight, fast to launch, and ready for your home screen with the Flame icon.</p>
      </div>
      <div class="card">
        <span class="badge">Background Mode</span>
        <h3 style="margin-top:10px;">Stay Connected</h3>
        <p>Keep Flame running quietly on your computer so your phone stays connected over Wi-Fi.</p>
      </div>
    </div>
  </section>

  <!-- QUICK CONNECT -->
  <section id="connect">
    <div class="sec-head">
      <h2>Quick Start</h2>
      <p>Pick your platform and start using Flame in seconds.</p>
    </div>
    <div class="grid-3">
      <div class="card">
        <h3>1. Download</h3>
        <p>Choose Windows or Android above and save the installer to your device.</p>
      </div>
      <div class="card">
        <h3>2. Choose Mode</h3>
        <p>Use Local / Nearby device on your Wi-Fi without an API key, or connect a cloud model.</p>
      </div>
      <div class="card">
        <h3>3. Start Building</h3>
        <p>Open Flame and start chatting, working with files, and running tasks right away.</p>
      </div>
    </div>
  </section>

  <!-- FAQ -->
  <section id="faq">
    <div class="sec-head">
      <h2>Frequently Asked Questions</h2>
    </div>
    <div class="faq">
      <div class="faq-item">
        <button class="faq-q" onclick="this.parentElement.classList.toggle('open')">Do I need an API key to use Flame locally? <span>+</span></button>
        <div class="faq-a">No. Choose <strong>Local / Nearby device (No API key)</strong> inside Flame, enter your <code>llama-server</code> URL (like <code>http://192.168.1.10:8080/v1</code>), and click Connect.</div>
      </div>
      <div class="faq-item">
        <button class="faq-q" onclick="this.parentElement.classList.toggle('open')">Why does Android pause when installing Flame.apk? <span>+</span></button>
        <div class="faq-a">Even though the native APK is only ~80 KB, Google Play Protect can hang on a cloud scan for signed apps. Turn on Airplane mode (or pause Play Protect scan for 10 seconds) and it installs immediately.</div>
      </div>
      <div class="faq-item">
        <button class="faq-q" onclick="this.parentElement.classList.toggle('open')">Can I share this download page? <span>+</span></button>
        <div class="faq-a">Yes—your Flame downloads can stay available online anytime from any device.</div>
      </div>
    </div>
  </section>
</main>

<footer>
  <div class="wrap">Flame · Local AI Agent for Windows &amp; Android · Built for speed &amp; privacy.</div>
</footer>

<div class="toast" id="toast"></div>

<script>
  const INITIAL_MANIFEST = {"windows": {"key": "windows", "label": "Flame for Windows", "filename": "Flame.exe", "platform": "Windows 10 / 11 (x64)", "badge": "Windows", "available": true, "size": "Direct download", "url": "./Flame.exe"}, "android": {"key": "android", "label": "Flame for Android", "filename": "Flame-signed.apk", "platform": "Android 7.0+", "badge": "Android", "available": true, "size": "Direct download", "url": "./Flame-signed.apk"}, "source": {"key": "source", "label": "Flame Source Script", "filename": "flame.py", "platform": "Desktop source package", "badge": "Desktop", "available": true, "size": "168 KB", "url": "./flame.py"}, "builder": {"key": "builder", "label": "Windows EXE Builder", "filename": "build_flame.bat", "platform": "Windows builder utility", "badge": "Utility", "available": true, "size": "2 KB", "url": "./build_flame.bat"}, "icons": {"key": "icons", "label": "Flame Icon Pack", "filename": "flame_icons.zip", "platform": "PNG (512x512) + Multi-size Windows ICO", "badge": "Icons", "available": true, "size": "257 KB", "url": "./flame_icons.zip"}};
  let manifest = INITIAL_MANIFEST;

  function toast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(window.__t);
    window.__t = setTimeout(() => el.classList.remove("show"), 2600);
  }

  function copyText(id) {
    const txt = document.getElementById(id).textContent.trim();
    navigator.clipboard.writeText(txt).then(() => toast("Copied to clipboard!"));
  }

  document.getElementById("themeBtn").addEventListener("click", () => {
    const html = document.documentElement;
    html.dataset.theme = html.dataset.theme === "dark" ? "light" : "dark";
  });

  // Auto-detect visitor device
  (function () {
    const ua = navigator.userAgent || "";
    const note = document.getElementById("detectedNote");
    if (/android/i.test(ua)) note.textContent = "Detected Android — tap Download for Android (.apk) above.";
    else if (/win/i.test(ua)) note.textContent = "Detected Windows — tap Download for Windows (.exe) above.";
    else note.textContent = "Choose your platform above to start downloading.";
  })();

  function renderDownloads() {
    const primary = ["windows", "android"];
    const extra = ["source", "builder", "icons"];
    const cardHTML = (item) => `
      <div class="card">
        <div class="dl-top">
          <span class="badge ${item.available ? "ok" : ""}">${item.badge}</span>
          <span class="size-tag">${item.size}</span>
        </div>
        <h3>${item.label}</h3>
        <p>${item.platform}</p>
        <div class="dl-foot">
          <span class="size-tag">${item.filename}</span>
          <button class="btn ${item.available ? "btn-primary" : ""} btn-sm" onclick="smartDownload('${item.key}')">
            ${item.available ? '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg> Download' : 'Missing locally'}
          </button>
        </div>
      </div>`;
    document.getElementById("dlGridPrimary").innerHTML = primary.map(k => cardHTML(manifest[k])).join("");
    document.getElementById("dlGridExtra").innerHTML = extra.map(k => cardHTML(manifest[k])).join("");
  }

  function smartDownload(key) {
    const item = manifest[key];
    if (!item || !item.available) {
      toast("Place " + (item ? item.filename : "the file") + " next to flame_website.py to enable download.");
      return;
    }
    const a = document.createElement("a");
    a.href = item.url;
    a.download = item.filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    toast("Downloading " + item.filename + "…");
  }

  function switchTab(tab) {
    document.querySelectorAll(".studio-tab").forEach(b => b.classList.toggle("active", b.dataset.tab === tab));
    const box = document.getElementById("chatDemo");
    const status = document.getElementById("studioStatus");
    if (tab === "chat") {
      status.innerHTML = '<span class="status-dot"></span>Ready · No API key';
      box.innerHTML = `
        <div class="msg user">Connect Flame on my phone to my PC without an API key.</div>
        <div class="msg ai">Done! Open Flame on your phone, choose <strong>Local / Nearby device</strong>, and enter your computer address on the same Wi-Fi.</div>`;
    } else if (tab === "server") {
      status.innerHTML = '<span class="status-dot"></span>Listening · 0.0.0.0:8080';
      box.innerHTML = `
        <div class="msg user">Start llama-server for LAN devices</div>
        <div class="msg ai">Your local server is ready for nearby devices on your Wi-Fi with no API key required.</div>`;
    } else {
      status.innerHTML = '<span class="status-dot"></span>Paired · Android APK';
      box.innerHTML = `
        <div class="msg user">Test mobile connection</div>
        <div class="msg ai">Connected to your nearby computer. Designed cleanly for mobile screens.</div>`;
    }
  }

  function pickMode(btn, mode) {
    document.querySelectorAll(".side-item").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    if (mode === "llama-server") switchTab("server");
    else if (mode === "android") switchTab("mobile");
    else switchTab("chat");
  }

  function runDemo(kind) {
    const box = document.getElementById("chatDemo");
    const replies = {
      exe: ["How do I install Flame on Windows?", "Click Download for Windows above, open the downloaded file, and Flame is ready to use."],
      llama: ["How do I connect locally?", "Start Flame on your computer, then pick Local / Nearby device on your phone over the same Wi-Fi."],
      apk: ["How fast is Flame on Android?", "Flame is compact and lightweight, so it launches quickly and stays smooth on any phone."],
      tools: ["What tools does Flame have?", "Flame can write and read files, browse the web, check your screen, and help you finish tasks faster."],
    };
    const [q, a] = replies[kind];
    box.innerHTML = `<div class="msg user">${q}</div><div class="msg ai">${a}</div>`;
  }

  renderDownloads();
</script>
</body>
</html>
