"""品目別割り勘の計算ライブラリ（prototype/split.py のライブラリ化）。

ルール（設計メモ準拠）:
  - 既定は全品目を全員で均等割り
  - 税は品目金額に比例配分し、端数は最大品目に寄せて合計を一致させる
  - 各品目は1円単位で割り切り、余りは負担者の順に1円ずつ配る
  - 品目ごとの端数ズレは許容する（2026-12-05決定）。品目ごと計算の結果を正とする
"""


def split_yen(amount, n):
    base, rest = divmod(amount, n)
    return [base + 1 if i < rest else base for i in range(n)]


def compute_split(receipt, n_members, exceptions=None):
    """レシートJSONと人数から、品目別内訳と1人あたり金額を返す。

    exceptions: {品目番号: [負担者番号, ...]}（0始まり）。未指定の品目は全員負担。
    戻り値: {"detail": [...], "per_member": [...], "total": int}
    """
    exceptions = exceptions or {}
    items = receipt.get("items") or []
    total = receipt["total"]
    if not items:
        # 合計のみの領収書スクショなど、品目が読めない場合：合計を均等割りする
        shares = split_yen(total, n_members)
        return {
            "detail": [
                {
                    "item": "合計（品目なし）",
                    "amount_incl_tax": total,
                    "payers": list(range(n_members)),
                    "shares": shares,
                }
            ],
            "per_member": shares,
            "total": total,
            "total_only": True,
        }
    subtotal = sum(i["amount"] for i in items)
    receipt = {**receipt, "subtotal": receipt.get("subtotal", subtotal),
               "tax": receipt.get("tax", 0)}
    if subtotal != receipt["subtotal"]:
        raise ValueError("品目合計と小計が不一致")

    # 税を品目に比例配分（切り捨て、差分は最大金額の品目へ）
    taxes = [i["amount"] * receipt["tax"] // subtotal for i in items]
    diff = receipt["tax"] - sum(taxes)
    if items:
        biggest = max(range(len(items)), key=lambda k: items[k]["amount"])
        taxes[biggest] += diff

    totals = [0] * n_members
    detail = []
    for idx, item in enumerate(items):
        incl = item["amount"] + taxes[idx]
        payers = exceptions.get(idx, list(range(n_members)))
        shares = split_yen(incl, len(payers))
        for payer, share in zip(payers, shares):
            totals[payer] += share
        detail.append(
            {
                "item": item["name"],
                "amount_incl_tax": incl,
                "payers": payers,
                "shares": shares,
            }
        )

    if sum(totals) != receipt["total"]:
        raise ValueError("配分合計とレシート合計が不一致")
    return {"detail": detail, "per_member": totals, "total": receipt["total"],
            "total_only": False}
