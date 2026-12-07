"""Gemini APIでレシート写真を品目JSONに読み取る。

試作（custom.google-gemini/bin/gemini.py の receipt コマンド）と同じ
プロンプトと後処理を使う。APIキーは環境変数 GEMINI_API_KEY から読む。
"""
import base64
import io
import json
import os
import re
import urllib.request

BASE = "https://generativelanguage.googleapis.com"
DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash")

PROMPT = (
    "この画像は、紙のレシートの写真か、領収書・電子レシート・注文履歴・"
    "決済完了画面などのスクリーンショットです。金額を読み取り、次のJSON形式だけで返してください。説明文は不要です。\n"
    '{"store": "店名", "datetime": "YYYY-MM-DD HH:MM", '
    '"items": [{"name": "品目名", "quantity": 個数, "amount": 金額(円・税抜の表示価格), '
    '"category": "酒類|料理|飲み物|食品・お菓子|日用品|その他"}], '
    '"subtotal": 小計(円), "tax": 消費税額(円), "total": 合計(円)}\n'
    "ルール: 品目はレシートに印字された行ごとに1件にすること（同じ名前でも行が別なら別件）。"
    "amountはその行の金額そのもの。読み取れない項目は含めないこと。"
    "品目名の先頭にある「*」などの記号（軽減税率マーク等）は取り除くこと。"
    "categoryは品目名から推定すること。お菓子・スナック類は「食品・お菓子」とすること。"
    "スクリーンショットの場合、ステータスバーやボタン、広告などの画面の装飾は無視し、"
    "領収書・注文・決済の金額が書かれた部分だけを読むこと。"
    "品目が表示されていない画面（PayPayの支払い完了画面のように合計だけのもの）は "
    "itemsを空の配列にし、subtotalに合計額、taxに0を入れること。"
    "小計・消費税が表示されていない場合は subtotalを品目金額の合計、taxを0とすること。"
)


def normalize_receipt(text):
    """モデル出力のJSONをパースし、品目名の先頭記号（軽減税率マーク等）を除去する。

    スクショ対応：品目なし（合計のみ）の場合は items=[] のままとし、
    subtotal/tax が欠けていれば品目合計・0で補う。
    """
    data = json.loads(text)
    items = data.setdefault("items", [])
    for item in items:
        name = item.get("name", "")
        name = re.sub(r"^[\s*＊※]+", "", name)
        name = re.sub(r"\s+", " ", name).strip()
        item["name"] = name
    subtotal = sum(i.get("amount", 0) for i in items)
    if not items:
        # 合計のみの画面：小計は合計額、税は0として扱う
        data.setdefault("subtotal", data.get("total", 0))
        data.setdefault("tax", 0)
    else:
        data.setdefault("subtotal", subtotal)
        data.setdefault("tax", 0)
    return data


def _downscale_jpeg(image_bytes, max_width=1024):
    """画像を最大幅1024pxのJPEGに変換し、(mime, base64) を返す。"""
    from PIL import Image

    img = Image.open(io.BytesIO(image_bytes))
    if img.width > max_width:
        img = img.resize((max_width, int(img.height * max_width / img.width)))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=85)
    return "image/jpeg", base64.b64encode(buf.getvalue()).decode()


def read_receipt(image_bytes, model=DEFAULT_MODEL, timeout=180):
    """レシート画像バイト列を受け取り、品目JSON(dict)を返す。"""
    api_key = os.environ["GEMINI_API_KEY"]
    mime, b64 = _downscale_jpeg(image_bytes)
    body = {
        "contents": [
            {
                "parts": [
                    {"text": PROMPT},
                    {"inline_data": {"mime_type": mime, "data": b64}},
                ]
            }
        ],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    request = urllib.request.Request(
        f"{BASE}/v1beta/models/{model}:generateContent",
        data=json.dumps(body).encode(),
        method="POST",
    )
    request.add_header("Content-Type", "application/json")
    request.add_header("x-goog-api-key", api_key)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        result = json.loads(response.read())
    text = result["candidates"][0]["content"]["parts"][0]["text"]
    return normalize_receipt(text)
