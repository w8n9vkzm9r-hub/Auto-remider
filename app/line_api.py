"""LINE Messaging API の最小クライアント。

使うのは3つだけ: 画像コンテンツ取得、リプライ送信、プッシュ送信。
アクセストークンは環境変数 LINE_CHANNEL_ACCESS_TOKEN から読む。
"""
import json
import os
import urllib.request

BASE = "https://api.line.me"
DATA_BASE = "https://api-data.line.me"


def _request(method, url, body=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Authorization", f"Bearer {os.environ['LINE_CHANNEL_ACCESS_TOKEN']}")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read()
        return json.loads(raw) if raw else {}


def get_message_content(message_id, timeout=60):
    """ユーザーが送った画像などのコンテンツ本体（バイト列）を取得する。"""
    request = urllib.request.Request(
        f"{DATA_BASE}/v2/bot/message/{message_id}/content", method="GET"
    )
    request.add_header("Authorization", f"Bearer {os.environ['LINE_CHANNEL_ACCESS_TOKEN']}")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def reply_message(reply_token, text):
    """リプライ（無料）でテキストを返す。replyTokenは1回限り・短時間で失効する。"""
    return _request(
        "POST",
        f"{BASE}/v2/bot/message/reply",
        {"replyToken": reply_token, "messages": [{"type": "text", "text": text}]},
    )


def push_message(to, text):
    """プッシュ（通数課金対象）でテキストを送る。to はグループIDまたはユーザーID。"""
    return _request(
        "POST",
        f"{BASE}/v2/bot/message/push",
        {"to": to, "messages": [{"type": "text", "text": text}]},
    )
