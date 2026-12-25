#!/usr/bin/env python3
"""张晔的智能AI 后台版
老板只填一次密钥（环境变量），访客打开页面直接聊，看不到密钥。
启动: DEEPSEEK_API_KEY=你的密钥 python3 server.py
打开: http://127.0.0.1:8899
"""
import json, os, time, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from collections import defaultdict

API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
PORT = int(os.environ.get("PORT", "8899"))
DAILY_LIMIT = int(os.environ.get("DAILY_LIMIT", "30"))  # 每人每天最多聊几条，防刷爆余额

usage = defaultdict(list)  # ip -> [timestamps]

PAGE = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>张晔的智能AI</title>
<style>
body{font-family:system-ui,sans-serif;margin:0;background:#fdf6ec}
#app{max-width:720px;margin:0 auto;height:100vh;display:flex;flex-direction:column}
header{padding:14px 18px;background:#fff8ef;border-bottom:1px solid #f3e2c7}
header b{font-size:19px} header small{color:#a07c4f;display:block;margin-top:2px}
#msgs{flex:1;overflow-y:auto;padding:16px}
.msg{max-width:80%;padding:10px 14px;border-radius:16px;margin:8px 0;white-space:pre-wrap;line-height:1.55}
.me{background:#ff9a3c;color:#fff;margin-left:auto}
.ai{background:#fff;box-shadow:0 1px 4px rgba(0,0,0,.06)}
footer{display:flex;gap:8px;padding:12px;background:#fff8ef;border-top:1px solid #f3e2c7}
footer input{flex:1;padding:12px;border:1px solid #ecd9ba;border-radius:999px;font-size:16px}
footer button{padding:12px 20px;border:0;border-radius:999px;background:#ff7a1a;color:#fff;font-size:16px}
.chips{padding:0 16px 8px}.chips button{border:1px solid #ecd9ba;background:#fff;border-radius:999px;padding:7px 12px;margin-right:6px}
</style></head><body><div id="app">
<header><b>张晔的智能AI</b><small>甘谷小助手 · 在线 · 随时陪你</small></header>
<div id="msgs"><div class="msg ai">你好呀，我是张晔的智能AI。学习、生活、查资料，都可以来找我聊哦。</div></div>
<div class="chips">
<button onclick="quick('用一句话介绍甘谷')">介绍甘谷</button>
<button onclick="quick('帮我定一个简单的学习计划')">学习计划</button>
<button onclick="quick('随便聊聊吧')">随便聊聊</button>
</div>
<footer><input id="text" placeholder="输入你的问题..."><button onclick="send()">发送</button></footer>
</div><script>
const msgs=document.getElementById('msgs');
function add(t,c){const d=document.createElement('div');d.className='msg '+c;d.textContent=t;msgs.appendChild(d);msgs.scrollTop=msgs.scrollHeight;return d;}
function quick(t){document.getElementById('text').value=t;send();}
async function send(){
  const box=document.getElementById('text');const text=box.value.trim();if(!text)return;
  add(text,'me');box.value='';const wait=add('思考中…','ai');
  try{
    const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prompt:text})});
    const data=await r.json();wait.textContent=data.reply||data.error||'没收到回答';
  }catch(e){wait.textContent='连不上，请稍后再试。';}
}
document.getElementById('text').addEventListener('keydown',e=>{if(e.key==='Enter')send();});
</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            self._send(200, PAGE, "text/html; charset=utf-8")
        elif self.path == "/health":
            self._send(200, {"ok": True, "key_configured": bool(API_KEY), "model": MODEL})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/api/chat":
            return self._send(404, {"error": "not found"})
        if not API_KEY:
            return self._send(500, {"error": "后台还没配置好，请联系张晔。"})
        ip = self.client_address[0]
        now = time.time()
        usage[ip] = [t for t in usage[ip] if now - t < 86400]
        if len(usage[ip]) >= DAILY_LIMIT:
            return self._send(429, {"error": "今天聊得够多啦，明天再来找我吧。"})
        try:
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            prompt = str(data.get("prompt", "")).strip()[:2000]
        except Exception:
            return self._send(400, {"error": "格式不对"})
        if not prompt:
            return self._send(400, {"error": "先输入问题哦"})
        usage[ip].append(now)
        req = urllib.request.Request(
            "https://api.deepseek.com/chat/completions",
            data=json.dumps({"model": MODEL, "messages": [
                {"role": "system", "content": "你是张晔的智能AI，甘谷小助手。回答亲切、简洁、用中文。"},
                {"role": "user", "content": prompt}]}).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                result = json.loads(resp.read())
            self._send(200, {"reply": result["choices"][0]["message"]["content"]})
        except urllib.error.HTTPError as e:
            self._send(502, {"error": "AI暂时忙不过来，稍后再试。"})
        except Exception:
            self._send(502, {"error": "连不上AI，稍后再试。"})

    def log_message(self, fmt, *args):
        print(fmt % args)

if __name__ == "__main__":
    print(f"张晔的智能AI后台启动: http://127.0.0.1:{PORT}  密钥已配置: {bool(API_KEY)}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
