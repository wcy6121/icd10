"""網頁內嵌資料的壓縮格式：每一筆只存跟前一筆不同的部分，下載量約少三分之一。

同一欄相鄰兩筆常只差一兩個字（右側／左側／未明示）。每筆記兩個數：開頭有幾個字
相同、結尾有幾個字相同（0–61，用 0-9A-Za-z 一個字元表示），再接中間不同的字。
``unpack_db`` 與 template.html 的 ``unpackEntries`` 是同一套還原規則。
"""

from __future__ import annotations

DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
COLUMNS = ("c", "en", "zh", "s7", "k", "ax")   # 沒有 ax 的條目存成空字串
LIMIT = len(DIGITS) - 1
SEPARATOR = "\x7f"   # DEL 控制字元，官方資料不會出現；用換行分隔的話，來源欄位一有換行就無法建置


def _pack_column(values: list[str]) -> list[str]:
    head: list[str] = []
    middle: list[str] = []
    previous = ""
    for value in values:
        if SEPARATOR in value or any(ord(ch) > 0xFFFF for ch in value):
            raise ValueError(f"壓縮格式不支援的字元：{value!r}")   # JS 以 UTF-16 計長度
        limit = min(len(value), len(previous), LIMIT)
        start = 0
        while start < limit and value[start] == previous[start]:
            start += 1
        limit = min(len(value) - start, len(previous) - start, LIMIT)
        end = 0
        while end < limit and value[-1 - end] == previous[-1 - end]:
            end += 1
        head.append(DIGITS[start] + DIGITS[end])
        middle.append(value[start:len(value) - end])
        previous = value
    return ["".join(head), SEPARATOR.join(middle)]


def _unpack_column(packed: list[str]) -> list[str]:
    head, middle = packed
    values: list[str] = []
    previous = ""
    for index, text in enumerate(middle.split(SEPARATOR)):
        start = DIGITS.index(head[index * 2])
        end = DIGITS.index(head[index * 2 + 1])
        previous = previous[:start] + text + previous[len(previous) - end:]
        values.append(previous)
    return values


def pack_db(db: dict) -> dict:
    entries = db["entries"]
    if any(entry.get("ax") == "" or set(entry) - {*COLUMNS, "b"} for entry in entries):
        raise ValueError("entries 有壓縮格式不認得的欄位")
    packed = {key: value for key, value in db.items() if key != "entries"}
    packed["packed"] = {
        "n": len(entries),
        "b": [index for index, entry in enumerate(entries) if entry.get("b")],
        **{key: _pack_column([entry.get(key, "") for entry in entries]) for key in COLUMNS},
    }
    if unpack_db(packed) != db:
        raise ValueError("壓縮後還原的資料與原始資料不同")
    return packed


def unpack_db(packed: dict) -> dict:
    data = packed["packed"]
    columns = {key: _unpack_column(data[key]) for key in COLUMNS}
    common = set(data["b"])
    entries = []
    for index in range(data["n"]):
        entry = {key: columns[key][index] for key in ("c", "en", "zh", "s7", "k")}
        if index in common:
            entry["b"] = 1
        if columns["ax"][index]:
            entry["ax"] = columns["ax"][index]
        entries.append(entry)
    result = {key: value for key, value in packed.items() if key != "packed"}
    result["entries"] = entries
    return result
