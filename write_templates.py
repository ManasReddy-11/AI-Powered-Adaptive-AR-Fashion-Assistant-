"""Helper script to write HTML templates."""
import os

BASE = r"c:\Users\manas\Virtual-Trial-Room-main\Virtual-Trial-Room-main\app\templates"

# ── tryon.html ──────────────────────────────────────────────────────────────
tryon = """\
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Try On - AR Fashion Assistant</title>
  <link rel="stylesheet" href="/static/css/style.css" />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700&display=swap" rel="stylesheet" />
</head>
<body class="tryon-page">

  <nav class="top-bar">
    <a class="back-btn" href="/">&#8592; Back</a>
    <span class="top-title">AR Fashion Assistant &mdash; <strong>{{ category | title }}</strong></span>
    <a href="/snapshots" class="snap-gallery-btn">&#128247; Gallery</a>
  </nav>

  <div class="tryon-layout">

    <!-- Live AR camera feed -->
    <div class="feed-wrapper">
      <img id="video-feed" src="/video_feed/{{ category }}" alt="AR Fashion Feed" />
      <div class="feed-badge" id="size-badge">SIZE: -</div>
      <div class="gesture-hint">
        &#128072; Swipe hand to change outfit &nbsp;|&nbsp; &#128077; Thumbs Up to save
      </div>
    </div>

    <!-- Side control panel -->
    <aside class="control-panel">
      <h2>&#127918; Controls</h2>

      <div class="ctrl-group">
        <h3>&#128248; Outfit Selection</h3>
        <div class="btn-row">
          <button class="ctrl-btn" data-key="p">&#8592; Prev Shirt</button>
          <button class="ctrl-btn" data-key="n">Next Shirt &#8594;</button>
        </div>
        <div class="btn-row">
          <button class="ctrl-btn" data-key="b">&#8592; Prev Pants</button>
          <button class="ctrl-btn" data-key="m">Next Pants &#8594;</button>
        </div>
      </div>

      <div class="ctrl-group">
        <h3>&#128085; Shirt Position <small>(W/A/S/D)</small></h3>
        <div class="dpad">
          <button class="ctrl-btn dpad-btn" data-key="w">&#9650;</button>
          <div class="dpad-mid">
            <button class="ctrl-btn dpad-btn" data-key="a">&#9668;</button>
            <button class="ctrl-btn dpad-btn" data-key="d">&#9658;</button>
          </div>
          <button class="ctrl-btn dpad-btn" data-key="s">&#9660;</button>
        </div>
        <div class="btn-row">
          <button class="ctrl-btn" data-key="z">Shirt +</button>
          <button class="ctrl-btn" data-key="x">Shirt -</button>
        </div>
      </div>

      <div class="ctrl-group">
        <h3>&#128087; Pants Position <small>(I/J/K/L)</small></h3>
        <div class="dpad">
          <button class="ctrl-btn dpad-btn" data-key="i">&#9650;</button>
          <div class="dpad-mid">
            <button class="ctrl-btn dpad-btn" data-key="j">&#9668;</button>
            <button class="ctrl-btn dpad-btn" data-key="l">&#9658;</button>
          </div>
          <button class="ctrl-btn dpad-btn" data-key="k">&#9660;</button>
        </div>
        <div class="btn-row">
          <button class="ctrl-btn" data-key="c">Pants +</button>
          <button class="ctrl-btn" data-key="v">Pants -</button>
        </div>
      </div>

      <div class="ctrl-group">
        <h3>&#9889; Actions</h3>
        <button class="action-btn snapshot-btn" data-key="q">&#128247; Save Snapshot</button>
        <button class="action-btn pause-btn"    data-key="r" id="pause-btn">&#9646;&#9646; Pause</button>
        <button class="action-btn reset-btn"    data-key="0">&#8635; Reset All</button>
      </div>

      <div class="ctrl-group rec-panel" id="rec-panel">
        <h3>&#129504; AI Recommendations</h3>
        <div id="rec-content">
          <span class="loading-dots">Analysing body…</span>
        </div>
      </div>

      <div class="ctrl-group shortcut-legend">
        <h3>&#9000; Keyboard Shortcuts</h3>
        <table class="key-table">
          <tr><td>W / A / S / D</td><td>Move shirt</td></tr>
          <tr><td>I / J / K / L</td><td>Move pants</td></tr>
          <tr><td>N &nbsp;/&nbsp; P</td><td>Next / Prev shirt</td></tr>
          <tr><td>M &nbsp;/&nbsp; B</td><td>Next / Prev pants</td></tr>
          <tr><td>Z &nbsp;/&nbsp; X</td><td>Shirt scale &#177;</td></tr>
          <tr><td>C &nbsp;/&nbsp; V</td><td>Pants scale &#177;</td></tr>
          <tr><td>Q</td><td>Save snapshot</td></tr>
          <tr><td>R</td><td>Pause / Resume</td></tr>
          <tr><td>0</td><td>Reset all</td></tr>
        </table>
      </div>

      <div class="voice-hint">
        <strong>&#127897; Voice commands:</strong><br />
        "next shirt" &bull; "previous pants" &bull; "save photo" &bull; "pause" &bull; "formal" / "summer" / "winter"<br />
        <em>Tamil:</em> "&#2905;&#2975;&#3009;&#2980;&#3021;&#2980; &#2970;&#2975;&#3021;&#2975;&#3016;" &bull; "&#2986;&#2975;&#2990;&#3021; &#2970;&#3014;&#2990;&#3007;"
      </div>

    </aside>
  </div>

  <div id="snap-toast" class="toast hidden">&#10003; Snapshot saved!</div>

  <script src="/static/js/main.js"></script>
</body>
</html>
"""

# ── snapshots.html ─────────────────────────────────────────────────────────
snapshots = """\
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>Snapshot Gallery - AR Fashion Assistant</title>
  <link rel="stylesheet" href="/static/css/style.css" />
</head>
<body class="snapshots-page">
  <nav class="top-bar">
    <a class="back-btn" href="/">&#8592; Back</a>
    <span class="top-title">&#128247; Snapshot Gallery</span>
  </nav>
  <div class="snap-gallery">
    {% if snapshots %}
      {% for s in snapshots %}
        <div class="snap-item">
          <img src="/static/snapshots/{{ s }}" alt="{{ s }}" />
          <p>{{ s }}</p>
        </div>
      {% endfor %}
    {% else %}
      <div class="snap-empty">
        <p>No snapshots yet. Press <kbd>Q</kbd> or click "Save Snapshot" while trying on an outfit.</p>
        <a href="/" class="btn btn-primary">Try an Outfit</a>
      </div>
    {% endif %}
  </div>
</body>
</html>
"""

for name, content in [("tryon.html", tryon), ("snapshots.html", snapshots)]:
    path = os.path.join(BASE, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Written: {path}")
