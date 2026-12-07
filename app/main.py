"""集金・自動催促ボット — M1: Webhook土台＋レシート読み取り接続。

流れ:
  1. グループでレシート写真が送られる
  2. すぐに「読み取り中」をリプライ（無料）し、処理はバックグラウンドへ
     （Geminiの読み取りは数十秒かかることがあり、Webhookの応答制限に収まらないため）
  3. Geminiで品目まで読み取り → splitterで割り勘計算 → 結果をプッシュ送信

人数の決め方（M1の簡易仕様）:
  - テキストで「4人」と送ると、そのグループの割り勘人数として記憶する
  - 未指定なら、そのグループで発言したことのあるメンバーの人数（最低1人）

状態はメモリ内のみ（M1の骨組み）。再起動で消える。
"""
import base64
import hashlib
import hmac
import os
import re

from fastapi import BackgroundTasks, FastAPI, Request, Response

import line_api
import receipt_ai
from splitter import compute_split

app = FastAPI()

CHANNEL_SECRET = os.environ.get("LINE_CHANNEL_SECRET", "")

# グループごとの状態: {"members": [userId,...], "headcount": int|None}
groups = {}
# 通数カウンタ（骨組み）: プッシュ送信の回数と宛先人数の概算を数える
counters = {"push_calls": 0, "push_recipients_est": 0}


def verify_signature(body: bytes, signature: str) -> bool:
    mac = hmac.new(CHANNEL_SECRET.encode(), body, hashlib.sha256)
    expected = base64.b64encode(mac.digest()).decode()
    return hmac.compare_digest(expected, signature or "")


def group_state(group_id):
    return groups.setdefault(group_id, {"members": [], "headcount": None})


def remember_member(state, user_id):
    if user_id and user_id not in state["members"]:
        state["members"].append(user_id)


def format_result(receipt, result, n_members):
    lines = [f"🧾 {receipt.get('store', 'レシート')}"]
    lines.append(f"合計 ¥{result['total']:,} を {n_members}人で割り勘")
    if result.get("total_only"):
        lines.append("※品目が読み取れなかったため、合計を均等割りしています")
    lines.append("")
    lines.append("【品目（税込）】")
    for d in result["detail"]:
        lines.append(f"・{d['item']} ¥{d['amount_incl_tax']:,}")
    lines.append("")
    lines.append("【1人あたり】")
    for i, amount in enumerate(result["per_member"], start=1):
        lines.append(f"メンバー{i}: ¥{amount:,}")
    return "\n".join(lines)


def process_receipt_image(group_id, message_id):
    """バックグラウンド処理: 画像取得 → AI読み取り → 計算 → 結果をプッシュ。"""
    state = group_state(group_id)
    try:
        image_bytes = line_api.get_message_content(message_id)
        receipt = receipt_ai.read_receipt(image_bytes)
        n_members = state["headcount"] or max(len(state["members"]), 1)
        result = compute_split(receipt, n_members)
        text = format_result(receipt, result, n_members)
    except Exception:
        text = "読み取りに失敗しました。レシート全体が写った写真をもう一度送ってください。"
    line_api.push_message(group_id, text)
    counters["push_calls"] += 1
    counters["push_recipients_est"] += max(len(state["members"]), 1)


@app.get("/")
def health():
    return {"status": "ok", "counters": counters}


@app.post("/webhook")
async def webhook(request: Request, background_tasks: BackgroundTasks):
    body = await request.body()
    if not verify_signature(body, request.headers.get("x-line-signature", "")):
        return Response(status_code=400)
    payload = await request.json()

    for event in payload.get("events", []):
        source = event.get("source", {})
        group_id = source.get("groupId") or source.get("userId")
        if not group_id:
            continue
        state = group_state(group_id)
        remember_member(state, source.get("userId"))

        if event.get("type") == "memberJoined":
            for m in event.get("joined", {}).get("members", []):
                remember_member(state, m.get("userId"))
            continue

        if event.get("type") != "message":
            continue
        message = event.get("message", {})

        if message.get("type") == "image":
            # まず即時リプライ（無料）で受け付けを伝え、重い処理は裏で回す
            line_api.reply_message(event["replyToken"], "レシート／領収書を読み取り中です…")
            background_tasks.add_task(process_receipt_image, group_id, message["id"])
        elif message.get("type") == "text":
            m = re.fullmatch(r"\s*(\d+)\s*人\s*", message.get("text", ""))
            if m:
                state["headcount"] = int(m.group(1))
                line_api.reply_message(
                    event["replyToken"],
                    f"割り勘の人数を{state['headcount']}人に設定しました。レシート写真を送ってください。",
                )

    return {"status": "ok"}
