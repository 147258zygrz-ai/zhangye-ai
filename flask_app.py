"""张晔的智能AI — PythonAnywhere WSGI 版（标准库，无需安装任何包）
密钥读取顺序: 环境变量 DEEPSEEK_API_KEY，或同目录上一级 key.txt 文件。
"""
import hashlib, json, os, time, urllib.request, urllib.error, urllib.parse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from server import PAGE, MODEL, DAILY_LIMIT

STATS_FILE = os.path.expanduser("~/stats.json")
ADMIN_FILE = os.path.expanduser("~/admin.txt")
CST = timezone(timedelta(hours=8))

def _key():
    k = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if k:
        return k
    for p in (os.path.expanduser("~/key.txt"),
              os.path.join(os.path.dirname(os.path.abspath(__file__)), "key.txt")):
        try:
            with open(p) as f:
                return f.read().strip()
        except OSError:
            pass
    return ""

usage = defaultdict(list)

def _today():
    return datetime.now(CST).strftime("%Y-%m-%d")

def _load_stats():
    try:
        with open(STATS_FILE) as f:
            return json.load(f)
    except Exception:
        return {}

def _record(ip, kind):
    # kind: "visit" 打开首页 / "msg" 发了一条消息。IP只存哈希，不存原样。
    try:
        stats = _load_stats()
        day = stats.setdefault(_today(), {"visitors": [], "chatters": [], "msgs": 0})
        h = hashlib.sha256(ip.encode()).hexdigest()[:16]
        if kind == "visit" and h not in day["visitors"]:
            day["visitors"].append(h)
        if kind == "msg":
            if h not in day["chatters"]:
                day["chatters"].append(h)
            day["msgs"] += 1
        for old in sorted(stats)[:-30]:
            del stats[old]
        with open(STATS_FILE, "w") as f:
            json.dump(stats, f)
    except Exception:
        pass

def _admin_page(msg=""):
    stats = _load_stats()
    rows = ""
    for date in sorted(stats, reverse=True)[:14]:
        d = stats[date]
        rows += (f"<tr><td>{date}</td><td>{len(d.get('visitors', []))}</td>"
                 f"<td>{len(d.get('chatters', []))}</td><td>{d.get('msgs', 0)}</td></tr>")
    if not rows:
        rows = "<tr><td colspan=4>还没有数据</td></tr>"
    return f"""<!doctype html><html lang=zh><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>张晔的智能AI · 后台</title>
<style>body{{font-family:sans-serif;background:#fff8ec;color:#4a3520;padding:20px}}
table{{border-collapse:collapse;background:#fff}}td,th{{border:1px solid #ecd9b8;padding:8px 14px;text-align:center}}
input,button{{font-size:16px;padding:8px}}</style></head><body>
<h2>张晔的智能AI · 后台统计</h2>{msg}
<table><tr><th>日期</th><th>打开人数</th><th>聊天人数</th><th>消息条数</th></tr>{rows}</table>
<p>余额去 DeepSeek 官网看。聊天内容不保存，这里只有数字。</p></body></html>"""

ADMIN_FORM = """<!doctype html><html lang=zh><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>后台</title>
<style>body{font-family:sans-serif;background:#fff8ec;padding:40px;text-align:center}
input,button{font-size:16px;padding:10px}</style></head><body>
<h3>输入后台密码</h3><form method=post action=/admin>
<input type=password name=pwd> <button>进入</button></form></body></html>"""

def _resp(start_response, code, body, ctype="application/json; charset=utf-8"):
    if isinstance(body, (dict, list)):
        body = json.dumps(body, ensure_ascii=False).encode()
    elif isinstance(body, str):
        body = body.encode()
    start_response(f"{code} OK" if code == 200 else f"{code} Error",
                   [("Content-Type", ctype), ("Content-Length", str(len(body)))])
    return [body]

def application(environ, start_response):
    path, method = environ.get("PATH_INFO", "/"), environ.get("REQUEST_METHOD", "GET")
    ip0 = environ.get("HTTP_X_FORWARDED_FOR", environ.get("REMOTE_ADDR", "?")).split(",")[0].strip()
    if method == "GET" and path == "/":
        _record(ip0, "visit")
        return _resp(start_response, 200, PAGE, "text/html; charset=utf-8")
    if path == "/admin":
        if method == "GET":
            return _resp(start_response, 200, ADMIN_FORM, "text/html; charset=utf-8")
        try:
            length = int(environ.get("CONTENT_LENGTH") or 0)
            form = urllib.parse.parse_qs(environ["wsgi.input"].read(length).decode())
            pwd = form.get("pwd", [""])[0]
            with open(ADMIN_FILE) as f:
                real = f.read().strip()
        except Exception:
            real, pwd = "", "x"
        if real and pwd == real:
            return _resp(start_response, 200, _admin_page(), "text/html; charset=utf-8")
        return _resp(start_response, 200, ADMIN_FORM.replace("输入后台密码", "密码不对，再试一次"),
                     "text/html; charset=utf-8")
    if method == "GET" and path == "/health":
        return _resp(start_response, 200, {"ok": True, "key_configured": bool(_key()), "model": MODEL})
    if method != "POST" or path != "/api/chat":
        return _resp(start_response, 404, {"error": "not found"})
    api_key = _key()
    if not api_key:
        return _resp(start_response, 500, {"error": "后台还没配置好，请联系张晔。"})
    ip = environ.get("HTTP_X_FORWARDED_FOR", environ.get("REMOTE_ADDR", "?")).split(",")[0].strip()
    now = time.time()
    usage[ip] = [t for t in usage[ip] if now - t < 86400]
    if len(usage[ip]) >= DAILY_LIMIT:
        return _resp(start_response, 429, {"error": "今天聊得够多啦，明天再来找我吧。"})
    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
        data = json.loads(environ["wsgi.input"].read(length))
        prompt = str(data.get("prompt", "")).strip()[:2000]
    except Exception:
        return _resp(start_response, 400, {"error": "格式不对"})
    if not prompt:
        return _resp(start_response, 400, {"error": "先输入问题哦"})
    usage[ip].append(now)
    _record(ip, "msg")
    req = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps({"model": MODEL, "messages": [
            {"role": "system", "content": "你是张晔的智能AI，甘谷小助手。回答亲切、简洁、用中文。"},
            {"role": "user", "content": prompt}]}).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            result = json.loads(resp.read())
        return _resp(start_response, 200, {"reply": result["choices"][0]["message"]["content"]})
    except Exception:
        return _resp(start_response, 502, {"error": "AI暂时忙不过来，稍后再试。"})

app = application
