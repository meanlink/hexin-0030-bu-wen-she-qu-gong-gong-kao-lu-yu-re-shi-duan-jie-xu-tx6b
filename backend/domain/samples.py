"""校准券选样与样本指纹。

口径（与 README 的模型说明一致）：交班日（work_day）之前、同一炉位的有效
校准券，按实测日倒序、同日按录入 id 倒序取最近 300 条；训练前再按实测日、
券号排成确定顺序。迟到补录的券按 ``observed_day`` 进入对应日期，撤销的券
（``status='revoked'``）不参与选样。

指纹覆盖入样券的券号与全部实测/输入值，任何一券增减或数值更正都会改变指纹，
调用方据此决定是否需要重算估时。
"""

import json
from hashlib import sha256

SAMPLE_LIMIT = 300

# 进入模型矩阵与快照的列；顺序即核对时的字段顺序。
SAMPLE_COLUMNS = (
    "run_code",
    "observed_day",
    "ambient_c",
    "residual_c",
    "target_c",
    "load_trays",
    "waiting_min",
    "preheat_min",
)


def select_history(conn, oven_code: str, before_day) -> list[dict]:
    """返回交班日之前本炉最近 300 条有效校准券，按训练确定顺序排列。"""
    return conn.execute(
        """
        SELECT run_code, observed_day, ambient_c, residual_c, target_c,
               load_trays, waiting_min, preheat_min
        FROM (
            SELECT run_code, observed_day, ambient_c, residual_c, target_c,
                   load_trays, waiting_min, preheat_min, id
            FROM calibration_cycles
            WHERE oven_code = %s AND observed_day < %s AND status = 'active'
            ORDER BY observed_day DESC, id DESC
            LIMIT %s
        ) recent
        ORDER BY observed_day, run_code
        """,
        (oven_code, before_day, SAMPLE_LIMIT),
    ).fetchall()


def canonical_row(row: dict) -> dict:
    """把数据库行转成可 JSON 序列化、且与旧 digest 口径一致的普通字典。"""
    result = {}
    for column in SAMPLE_COLUMNS:
        value = row[column]
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        result[column] = value
    return result


def snapshot(rows) -> list[dict]:
    """逐券快照（券号 + 实测值），用于查单核对与签字冻结。"""
    return [canonical_row(row) for row in rows]


def fingerprint(rows) -> str:
    """样本内容指纹：入样券集合或任一实测值变化都会得到不同摘要。"""
    payload = json.dumps(
        [canonical_row(row) for row in rows],
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return sha256(payload.encode("utf-8")).hexdigest()
