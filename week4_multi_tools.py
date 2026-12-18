import json
import os
import sys
import time

import requests
from dotenv import load_dotenv

load_dotenv()

API_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
MODEL = "minimaxai/minimax-m3.1-flash"
MAX_STEPS = 6
LOG_FILE = None

TASKS = {
    "success": (
        "先用 read_file 讀取 hello.txt，再用 http_get 抓取 https://example.com，最後各用一句話說明兩次結果。",
        "week4_success_log.txt",
    ),
    "fail": (
        "先用 read_file 讀取 missing_notes.txt；如果讀不到，就改用 http_get 抓取 https://example.com，並說明兩次結果的差別。",
        "week4_fail_log.txt",
    ),
}

HTTP_GET_SCHEMA = {
    "type": "function",
    "function": {
        "name": "http_get",
        "description": "Fetch a URL over HTTP GET. Return the status code and a short body summary.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "Absolute http(s) URL to fetch.",
                }
            },
            "required": ["url"],
        },
    },
}

READ_FILE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "read_file",
        "description": "Read a UTF-8 text file from the working directory. Return the first 200 characters.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to the file, relative to the working directory.",
                }
            },
            "required": ["path"],
        },
    },
}


def log(text=""):
    """同時印到畫面，並寫進 log 檔（如果有指定）。"""
    print(text)
    if LOG_FILE:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(text + "\n")


def http_get(url):
    resp = requests.get(url, timeout=10)
    return {"status_code": resp.status_code, "body_summary": resp.text[:120]}


def read_file(path):
    with open(path, encoding="utf-8") as handle:
        return {"path": path, "text": handle.read()[:200]}


TOOLS = {
    "http_get": {"schema": HTTP_GET_SCHEMA, "handler": http_get},
    "read_file": {"schema": READ_FILE_SCHEMA, "handler": read_file},
}

TOOL_SCHEMAS = [tool["schema"] for tool in TOOLS.values()]


def ok(tool, result):
    return {"ok": True, "tool": tool, "result": result}


def fail(tool, error_type, message, **extra):
    return {"ok": False, "tool": tool, "error": {"type": error_type, "message": message, **extra}}


def dispatch(name, arguments):
    tool = TOOLS.get(name)
    if tool is None:
        return fail(name, "unknown_tool", f"no tool named {name}", available=sorted(TOOLS))

    try:
        args = json.loads(arguments)
    except json.JSONDecodeError as exc:
        return fail(name, "bad_arguments_json", str(exc), received=arguments[:200])

    if not isinstance(args, dict):
        return fail(
            name, "bad_arguments_json", "arguments must be a JSON object", received=arguments[:200]
        )

    required = tool["schema"]["function"]["parameters"].get("required", [])
    missing = [key for key in required if key not in args]
    if missing:
        return fail(
            name,
            "missing_argument",
            f"missing: {', '.join(missing)}",
            expected=required,
            received=list(args),
        )

    try:
        return ok(name, tool["handler"](**args))
    except FileNotFoundError:
        return fail(name, "file_not_found", f"no file at {args.get('path')}", path=args.get("path"))
    except requests.Timeout:
        return fail(name, "timeout", "the server accepted the connection but never answered")
    except requests.RequestException as exc:
        return fail(name, "connection_error", str(exc), url=args.get("url"))
    except Exception as exc:
        return fail(name, "tool_crashed", f"{type(exc).__name__}: {exc}")


def call_model(messages):
    api_key = os.environ["NVIDIA_API_KEY"]
    for attempt in range(1, 4):
        resp = requests.post(
            API_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": MODEL,
                "messages": messages,
                "tools": TOOL_SCHEMAS,
                "max_tokens": 1024,
                "temperature": 1,
                "top_p": 0.95,
            },
            timeout=60,
        )
        log(f"API status: {resp.status_code}")
        if resp.status_code not in (429, 503, 529):
            break
        log(f"伺服器忙碌，{attempt * 5} 秒後重試...")
        time.sleep(attempt * 5)

    try:
        data = resp.json()
    except ValueError:
        log(f"error: {resp.text}")
        raise SystemExit(1)
    if not resp.ok:
        log(f"error: {data.get('error', data)}")
        raise SystemExit(1)
    return data["choices"][0]["message"]


def run(task):
    messages = [{"role": "user", "content": task}]

    for step in range(1, MAX_STEPS + 1):
        before = len(messages)
        message = call_model(messages)
        calls = message.get("tool_calls") or []

        if not calls:
            log(f"step {step} final  messages {before}  stop: no tool_calls")
            log(f"reply: {message.get('content')}")
            return message.get("content")

        messages.append(message)
        results = []
        for call in calls:
            result = dispatch(call["function"]["name"], call["function"]["arguments"])
            results.append(result)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

        for result in results:
            log(
                f"step {step} tool_call  {result['tool']}  ok {result['ok']}"
                f"  messages {before} -> {len(messages)}"
            )
            if result["ok"]:
                log(f"  result: {json.dumps(result['result'], ensure_ascii=False)[:150]}")
            else:
                log(f"  error.type: {result['error']['type']}")
                log(f"  error.message: {result['error']['message']}")

    log(f"max_steps {MAX_STEPS} reached  messages {len(messages)}")
    return None


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "fail"
    if mode not in TASKS:
        raise SystemExit("用法: python week4_multi_tools.py success  或  python week4_multi_tools.py fail")
    task, LOG_FILE = TASKS[mode]
    open(LOG_FILE, "w", encoding="utf-8").close()
    log(f"任務: {task}")
    run(task)