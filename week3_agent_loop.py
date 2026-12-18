import json
import os
import time

import requests
from dotenv import load_dotenv

load_dotenv()

API_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
MODEL = "minimaxai/minimax-m3.1-flash"
MAX_STEPS = 6
LOG_FILE = "week3_log.txt"

HTTP_GET_TOOL = {
    "type": "function",
    "function": {
        "name": "http_get",
        "description": "Fetch a URL with HTTP GET. Return status code and a short body summary.",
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


def log(text=""):
    """同時印到畫面與寫進 log 檔。"""
    print(text)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(text + "\n")


def call_model(messages, tools=None):
    api_key = os.environ["NVIDIA_API_KEY"]
    payload = {
        "model": MODEL,
        "messages": messages,
        "max_tokens": 1024,
        "temperature": 1,
        "top_p": 0.95,
    }
    if tools is not None:
        payload["tools"] = tools

    for attempt in range(1, 4):
        resp = requests.post(
            API_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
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

    choice = data["choices"][0]
    return choice["message"], choice.get("finish_reason")


def http_get(url):
    try:
        resp = requests.get(url, timeout=10)
        return {
            "status_code": resp.status_code,
            "body_summary": resp.text[:1500],
        }
    except requests.RequestException as e:
        return {"error": str(e)}


def dispatch(name, arguments):
    if name != "http_get":
        return {"error": f"unknown tool: {name}"}
    try:
        args = json.loads(arguments)
        return http_get(args["url"])
    except (json.JSONDecodeError, KeyError) as e:
        return {"error": f"bad arguments: {e}"}


def roles_of(messages):
    return [m["role"] for m in messages]


def run_agent(task):
    messages = [{"role": "user", "content": task}]
    log(f"任務: {task}")
    log(f"MAX_STEPS = {MAX_STEPS}")

    for step in range(1, MAX_STEPS + 1):
        log(f"\n===== Step {step} =====")
        log(f"送出 messages: 共 {len(messages)} 則，角色順序 {roles_of(messages)}")

        message, finish_reason = call_model(messages, tools=[HTTP_GET_TOOL])
        messages.append(message)

        tool_calls = message.get("tool_calls")
        if not tool_calls:
            log("type: final")
            log(f"reply: {message.get('content')}")
            log(f"停止原因: 回應沒有 tool_calls（finish_reason={finish_reason}）")
            log(f"最終 messages: 共 {len(messages)} 則，角色順序 {roles_of(messages)}")
            return message.get("content")

        log(f"type: tool_call（本輪 {len(tool_calls)} 個工具呼叫）")
        for call in tool_calls:
            name = call["function"]["name"]
            arguments = call["function"]["arguments"]
            log(f"  id: {call['id']}")
            log(f"  模型建議: {name}({arguments})")
            result = dispatch(name, arguments)
            result_text = json.dumps(result, ensure_ascii=False)
            log(f"  程式執行結果: {result_text[:200]}")
            messages.append({
                "role": "tool",
                "tool_call_id": call["id"],
                "content": result_text,
            })

    log(f"\n停止原因: 達到 MAX_STEPS={MAX_STEPS}，強制停止")
    log(f"最終 messages: 共 {len(messages)} 則，角色順序 {roles_of(messages)}")
    return None


if __name__ == "__main__":
    open(LOG_FILE, "w", encoding="utf-8").close()
    run_agent(
        "先用 http_get 抓取 https://example.com，從內容中找出 More information 連結指向的網址，"
        "再用 http_get 抓取那個網址，最後用兩句話說明這兩個頁面的差異。"
    )