"""张晔的智能AI — PythonAnywhere WSGI 版（标准库，无需安装任何包）
密钥读取顺序: 环境变量 DEEPSEEK_API_KEY，或同目录上一级 key.txt 文件。
"""
import json, os, time, urllib.request, urllib.error
from collections import defaultdict
from server import PAGE, MODEL, DAILY_LIMIT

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
    if method == "GET" and path == "/":
        return _resp(start_response, 200, PAGE, "text/html; charset=utf-8")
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
