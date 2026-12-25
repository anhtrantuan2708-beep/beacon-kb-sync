from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

from ask import ask_optibot
from src.config import load_settings
from src.state import SyncManifest

HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>OptiBot Mini-Clone — Live RAG Support Assistant</title>
<style>
  :root {
    --brand: #13B584;
    --brand-dark: #0D966C;
    --bg: #F4F6F8;
    --card: #FFFFFF;
    --ink: #18222F;
    --muted: #5F6C7B;
    --border: #E2E8F0;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", sans-serif;
    background: var(--bg); color: var(--ink);
    min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 24px;
  }
  .shell {
    width: 100%; max-width: 440px; height: 650px; background: var(--card);
    border-radius: 16px; overflow: hidden; display: flex; flex-direction: column;
    box-shadow: 0 24px 60px rgba(15, 23, 42, 0.14); border: 1px solid var(--border);
  }
  .hdr {
    background: linear-gradient(135deg, var(--brand), var(--brand-dark));
    color: #fff; padding: 18px 20px;
  }
  .hdr-top { display: flex; justify-content: space-between; align-items: center; }
  .hdr h1 { font-size: 16px; font-weight: 700; letter-spacing: -0.01em; }
  .badge { font-size: 11px; background: rgba(255,255,255,0.2); padding: 3px 9px; border-radius: 99px; font-weight: 600; }
  .hdr p { font-size: 12px; opacity: 0.9; margin-top: 6px; }
  .msgs {
    flex: 1; overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 12px;
    background: #FAFBFD;
  }
  .msg {
    max-width: 88%; padding: 11px 14px; border-radius: 14px; font-size: 13.5px; line-height: 1.5;
    white-space: pre-wrap; word-break: break-word;
  }
  .msg.bot {
    align-self: flex-start; background: #fff; border: 1px solid var(--border);
    border-bottom-left-radius: 4px; color: var(--ink);
  }
  .msg.user {
    align-self: flex-end; background: var(--brand); color: #fff;
    border-bottom-right-radius: 4px;
  }
  .msg a { color: #0066CC; text-decoration: underline; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; padding: 8px 16px 4px; background: #FAFBFD; }
  .chip {
    border: 1px solid #C8EADF; background: #ECFAF5; color: #0B7A57;
    padding: 6px 10px; border-radius: 99px; font-size: 12px; font-weight: 500; cursor: pointer;
  }
  .chip:hover { background: #D7F5EB; }
  .bar {
    display: flex; gap: 8px; padding: 12px 14px; border-top: 1px solid var(--border); background: #fff;
  }
  .bar input {
    flex: 1; border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px;
    font-size: 13.5px; outline: none;
  }
  .bar input:focus { border-color: var(--brand); }
  .bar button {
    border: none; background: var(--brand); color: #fff; border-radius: 10px;
    padding: 0 16px; font-size: 13.5px; font-weight: 600; cursor: pointer;
  }
  .bar button:disabled { opacity: 0.55; cursor: not-allowed; }
</style>
</head>
<body>
<div class="shell">
  <div class="hdr">
    <div class="hdr-top">
      <h1>OptiBot Support Assistant</h1>
      <span class="badge" id="meta">Loading KB...</span>
    </div>
    <p>Grounded strictly in synced support.optisigns.com Markdown docs via Gemini File Search.</p>
  </div>
  <div class="msgs" id="msgs">
    <div class="msg bot">Hi, I'm OptiBot, here to help with OptiSigns questions like "How do I add a YouTube video?" or "Getting Started".</div>
  </div>
  <div class="chips">
    <button class="chip" data-q="How do I add a YouTube video?">How do I add a YouTube video?</button>
    <button class="chip" data-q="How do I restore deleted content from Trash?">Restore from Trash</button>
    <button class="chip" data-q="What devices work with OptiSigns?">Supported Devices</button>
  </div>
  <form class="bar" id="form">
    <input id="input" type="text" placeholder="Type your message here..." autocomplete="off" />
    <button id="send" type="submit">Send</button>
  </form>
</div>
<script>
const msgs = document.getElementById('msgs');
const input = document.getElementById('input');
const sendBtn = document.getElementById('send');
fetch('/api/status').then(r=>r.json()).then(d=>{
  document.getElementById('meta').textContent = `${d.files} docs · ${d.chunks} chunks`;
}).catch(()=>{});

function linkify(text) {
  let esc = text.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  esc = esc.replace(/\\[([^\\]]+)\\]\\((https?:\\/\\/[^\\s)]+)\\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  esc = esc.replace(/(^|[^"'>])(https?:\\/\\/[^\\s)<]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
  esc = esc.replace(/\\*\\*([^*]+)\\*\\*/g, '<strong>$1</strong>');
  return esc;
}
function addMsg(text, cls) {
  const el = document.createElement('div');
  el.className = 'msg ' + cls;
  el.innerHTML = cls === 'bot' ? linkify(text) : text;
  msgs.appendChild(el);
  msgs.scrollTop = msgs.scrollHeight;
  return el;
}
async function ask(q) {
  if (!q.trim()) return;
  addMsg(q, 'user');
  input.value = '';
  sendBtn.disabled = true;
  const pending = addMsg('Searching synced docs...', 'bot');
  try {
    const res = await fetch('/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: q })
    });
    const data = await res.json();
    pending.innerHTML = linkify(data.answer || data.error || 'No response');
  } catch (err) {
    pending.textContent = 'Request failed: ' + err.message;
  } finally {
    sendBtn.disabled = false;
    input.focus();
  }
}
document.getElementById('form').addEventListener('submit', e => { e.preventDefault(); ask(input.value); });
document.querySelectorAll('.chip').forEach(c => c.addEventListener('click', () => ask(c.dataset.q)));
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/status":
            settings = load_settings()
            manifest = SyncManifest(settings.state_file)
            self._send_json(
                200,
                {
                    "store": manifest.store_name,
                    "files": len(manifest.articles),
                    "chunks": sum(a.chunks for a in manifest.articles.values()),
                },
            )
            return
        raw = HTML_PAGE.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/ask":
            self._send_json(404, {"error": "Not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        question = str(body.get("question") or "").strip()
        if not question:
            self._send_json(400, {"error": "question is required"})
            return
        try:
            answer = ask_optibot(question)
            self._send_json(200, {"answer": answer})
        except Exception as exc:
            self._send_json(500, {"error": str(exc)})


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    print(f"OptiBot Mini-Clone UI running at http://127.0.0.1:{port}")
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
