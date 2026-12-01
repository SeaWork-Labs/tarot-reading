#!/usr/bin/env python3
"""cardcast —— 塔罗出牌器。

只做一件事：把「抽到哪几张牌、各自正逆」变成可复现的机读事实。
不做解读，不做推荐，不读用户上下文。

纯标准库，无第三方依赖。在技能根目录执行：
    python scripts/cardcast.py --selftest
    python scripts/cardcast.py --layout triad --fmt json
    python scripts/cardcast.py --layout triad --from-cards "月亮逆位,权杖三,星币侍从"
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import secrets
import sys
import time
from datetime import datetime

ENGINE = "cardcast 1.0.0"
DECK_SIZE = 78

PIN_PATTERN = re.compile(r"^[0-9A-Za-z][0-9A-Za-z-]{3,31}$")

# --------------------------------------------------------------------------
# 牌库
# --------------------------------------------------------------------------

MAJOR = (
    ("M00", "0", "愚者", "The Fool"),
    ("M01", "I", "魔术师", "The Magician"),
    ("M02", "II", "女祭司", "The High Priestess"),
    ("M03", "III", "皇后", "The Empress"),
    ("M04", "IV", "皇帝", "The Emperor"),
    ("M05", "V", "教皇", "The Hierophant"),
    ("M06", "VI", "恋人", "The Lovers"),
    ("M07", "VII", "战车", "The Chariot"),
    ("M08", "VIII", "力量", "Strength"),
    ("M09", "IX", "隐者", "The Hermit"),
    ("M10", "X", "命运之轮", "Wheel of Fortune"),
    ("M11", "XI", "正义", "Justice"),
    ("M12", "XII", "倒吊人", "The Hanged Man"),
    ("M13", "XIII", "死神", "Death"),
    ("M14", "XIV", "节制", "Temperance"),
    ("M15", "XV", "恶魔", "The Devil"),
    ("M16", "XVI", "塔", "The Tower"),
    ("M17", "XVII", "星星", "The Star"),
    ("M18", "XVIII", "月亮", "The Moon"),
    ("M19", "XIX", "太阳", "The Sun"),
    ("M20", "XX", "审判", "Judgement"),
    ("M21", "XXI", "世界", "The World"),
)

SUITS = (
    ("W", "权杖", "Wands"),
    ("C", "圣杯", "Cups"),
    ("S", "宝剑", "Swords"),
    ("P", "星币", "Pentacles"),
)

RANK_CN = ("一", "二", "三", "四", "五", "六", "七", "八", "九", "十",
           "侍从", "骑士", "王后", "国王")
RANK_EN = ("Ace", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight",
           "Nine", "Ten", "Page", "Knight", "Queen", "King")
RANK_KEY = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10",
            "侍从", "骑士", "王后", "国王")


def _build_ledger():
    rows = []
    for code, no, cn, en in MAJOR:
        rows.append({
            "code": code, "no": no, "cn": cn, "en": en,
            "arcana": "major", "suit": None, "rank": None,
            "suit_en": None,
        })
    for letter, suit_cn, suit_en in SUITS:
        for idx in range(14):
            rows.append({
                "code": "%s%02d" % (letter, idx + 1),
                "no": str(idx + 1),
                "cn": "%s%s" % (suit_cn, RANK_CN[idx]),
                "en": "%s of %s" % (RANK_EN[idx], suit_en),
                "arcana": "minor",
                "suit": suit_cn,
                "rank": RANK_KEY[idx],
                "suit_en": suit_en,
            })
    return tuple(rows)


LEDGER = _build_ledger()
assert len(LEDGER) == DECK_SIZE, "牌库必须是 78 张，当前 %d" % len(LEDGER)
assert len({row["code"] for row in LEDGER}) == DECK_SIZE, "牌库 code 必须唯一"
assert len({row["cn"] for row in LEDGER}) == DECK_SIZE, "牌库中文名必须唯一"
assert len({row["en"] for row in LEDGER}) == DECK_SIZE, "牌库英文名必须唯一"

# --------------------------------------------------------------------------
# 牌阵
# --------------------------------------------------------------------------

SEAT_PLANS = {
    "lamp": ("一盏灯", ("今日焦点",)),
    "triad": ("三张时间线", ("来处", "当下", "去路")),
    "fork": ("三张岔路", ("甲路", "乙路", "取舍")),
    "bond": ("五张关系", ("你", "对方", "之间", "阻碍", "走向")),
    "hoof": ("七张马蹄", ("过去", "现在", "隐藏影响", "建议", "环境", "阻碍", "结果")),
    "cross": ("凯尔特十字", ("现状核心", "横切阻力", "深层根基", "刚发生的事",
                            "意识目标", "近期走向", "你的姿态", "外部环境",
                            "希望与恐惧", "最终走向")),
}
LAYOUT_ORDER = ("lamp", "triad", "fork", "bond", "hoof", "cross", "free")


def seats_for(layout, count=None):
    """返回座位名元组。free 牌阵按 count 现场生成。"""
    if layout == "free":
        return tuple("第 %d 张" % (i + 1) for i in range(count))
    return SEAT_PLANS[layout][1]


def layout_name(layout):
    if layout == "free":
        return "自由张数"
    return SEAT_PLANS[layout][0]


# --------------------------------------------------------------------------
# 出牌
# --------------------------------------------------------------------------

def die(code, message):
    """中文单行错误，不向调用方泄漏 traceback。"""
    sys.stderr.write("cardcast: %s\n" % message)
    raise SystemExit(code)


def compose_pin(raw=None):
    if raw:
        if not PIN_PATTERN.match(raw):
            die(2, "参数有误：--pin 只能由字母、数字、连字符组成，长度 4-32，且不能以连字符开头。")
        return raw
    return time.strftime("%Y%m%d") + "-" + secrets.token_hex(3)


def riffle(pin):
    """由 pin 派生确定性随机源，返回 (rng, 完整 78 张的洗牌顺序)。

    用 sha256 而不是 hash()：后者受 PYTHONHASHSEED 影响，跨进程不可复现。
    洗牌永远作用在完整 78 张上，因此同一 pin 在不同牌阵下的前 N 张一致。
    """
    digest = hashlib.sha256(("cardcast/1|" + pin).encode("utf-8")).digest()
    rng = random.Random(int.from_bytes(digest[:16], "big"))
    order = list(range(DECK_SIZE))
    rng.shuffle(order)
    return rng, order


def tilt(rng, size, reverse_rate):
    """逐张独立判定正逆位，数量与 size 对应。"""
    return [rng.random() < reverse_rate for _ in range(size)]


def lay_out(size, pin, reverse_rate):
    rng, order = riffle(pin)
    picks = order[:size]
    flips = tilt(rng, size, reverse_rate)
    return picks, flips


# --------------------------------------------------------------------------
# 自带牌录入
# --------------------------------------------------------------------------

_ORIENT_SUFFIX = (
    ("逆位", True), ("正位", False), ("逆", True), ("正", False),
)


def _lookup(token):
    key = token.strip()
    for row in LEDGER:
        if key.upper() == row["code"]:
            return row
    for row in LEDGER:
        if key == row["cn"]:
            return row
    lowered = key.lower()
    for row in LEDGER:
        if lowered == row["en"].lower():
            return row
    return None


def read_intake(raw, expected):
    """解析「月亮逆位,权杖三,星币侍从」。返回 [(row, flipped), ...]。"""
    tokens = [t.strip() for t in raw.split(",") if t.strip()]
    if not tokens:
        die(2, "参数有误：--from-cards 没有读到任何牌名。")

    parsed = []
    for token in tokens:
        name, flipped = token, False
        for suffix, flag in _ORIENT_SUFFIX:
            if name.endswith(suffix) and len(name) > len(suffix):
                name, flipped = name[: -len(suffix)].strip(), flag
                break
        row = _lookup(name)
        if row is None:
            die(2, "参数有误：认不出牌名「%s」。请用中文名、英文名或编号（如 M18、W03）。" % name)
        parsed.append((row, flipped))

    codes = [row["code"] for row, _ in parsed]
    repeated = sorted({c for c in codes if codes.count(c) > 1})
    if repeated:
        die(2, "参数有误：同一副牌里不能出现重复牌（%s）。" % "、".join(repeated))
    if expected is not None and len(parsed) != expected:
        die(2, "参数有误：牌阵需要 %d 张，实际给了 %d 张。" % (expected, len(parsed)))
    return parsed


# --------------------------------------------------------------------------
# 组装输出
# --------------------------------------------------------------------------

def build_hand(picks, flips, seats):
    hand = []
    for seat_index, (card_index, flipped) in enumerate(zip(picks, flips), start=1):
        row = LEDGER[card_index]
        hand.append({
            "seat": seat_index,
            "seat_name": seats[seat_index - 1],
            "code": row["code"],
            "no": row["no"],
            "cn": row["cn"],
            "en": row["en"],
            "arcana": row["arcana"],
            "suit": row["suit"],
            "rank": row["rank"],
            "flipped": flipped,
        })
    return hand


def build_intake_hand(parsed, seats):
    hand = []
    for seat_index, (row, flipped) in enumerate(parsed, start=1):
        hand.append({
            "seat": seat_index,
            "seat_name": seats[seat_index - 1],
            "code": row["code"],
            "no": row["no"],
            "cn": row["cn"],
            "en": row["en"],
            "arcana": row["arcana"],
            "suit": row["suit"],
            "rank": row["rank"],
            "flipped": flipped,
        })
    return hand


def audit_of(hand):
    return {
        "deck": DECK_SIZE,
        "unique": len({item["code"] for item in hand}),
        "fwd": sum(1 for item in hand if not item["flipped"]),
        "rev": sum(1 for item in hand if item["flipped"]),
    }


def payload(layout, size, pin, reverse_rate, source, hand, intake_raw=None):
    data = {
        "engine": ENGINE,
        "plan": {"id": layout, "name": layout_name(layout), "size": size},
        "pin": pin,
        "reverse_rate": reverse_rate,
        "source": source,
        "drawn_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "hand": hand,
        "audit": audit_of(hand),
    }
    if intake_raw is not None:
        data["intake_raw"] = intake_raw
    return data


def as_text(data):
    lines = [
        "%s  ·  %s（%d 张）" % (data["engine"], data["plan"]["name"], data["plan"]["size"]),
        "pin %s  ·  %s  ·  正位 %d / 逆位 %d" % (
            data["pin"] if data["pin"] else "无",
            "脚本出牌" if data["source"] == "cast" else "自带牌录入",
            data["audit"]["fwd"], data["audit"]["rev"],
        ),
        "",
    ]
    for item in data["hand"]:
        lines.append("%2d. %-8s %s %s" % (
            item["seat"],
            item["seat_name"],
            item["cn"],
            "逆位" if item["flipped"] else "正位",
        ))
    return "\n".join(lines)


# --------------------------------------------------------------------------
# 自检
# --------------------------------------------------------------------------

def _selftest():
    checks = []

    def check(name, fn):
        """自检会故意触发参数错误，执行期间静音 stderr，避免噪声淹没结果。"""
        saved = sys.stderr
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
        try:
            fn()
            checks.append((name, True, ""))
        except AssertionError as exc:
            checks.append((name, False, str(exc) or "断言失败"))
        finally:
            sys.stderr.close()
            sys.stderr = saved

    def c1_deck():
        assert len(LEDGER) == 78, "总数 %d" % len(LEDGER)
        assert len({r["code"] for r in LEDGER}) == 78
        assert sum(1 for r in LEDGER if r["arcana"] == "major") == 22
        assert sum(1 for r in LEDGER if r["arcana"] == "minor") == 56
        for letter, _, _ in SUITS:
            assert sum(1 for r in LEDGER if r["code"][0] == letter) == 14, letter

    def c2_names():
        for row in LEDGER:
            for field in ("cn", "en"):
                value = row[field]
                assert value and value == value.strip(), "%s 的 %s 有空值或首尾空白" % (row["code"], field)
        assert len({r["cn"] for r in LEDGER}) == 78
        assert len({r["en"] for r in LEDGER}) == 78

    def c3_replay():
        a = json.dumps(build_payload("cross", "t-0001")["hand"], sort_keys=True, ensure_ascii=False)
        b = json.dumps(build_payload("cross", "t-0001")["hand"], sort_keys=True, ensure_ascii=False)
        assert a == b, "同一 pin 两次结果不同"

    def c4_variety():
        seen = set()
        for i in range(100):
            picks, _ = lay_out(10, "variety-%d" % i, 0.5)
            seen.add(tuple(picks))
        assert len(seen) >= 99, "100 个 pin 只产生 %d 种牌序" % len(seen)

    def c5_fairness():
        counts = {}
        for i in range(8000):
            picks, _ = lay_out(1, "fair-%d" % i, 0.5)
            code = LEDGER[picks[0]]["code"]
            counts[code] = counts.get(code, 0) + 1
        assert len(counts) == 78, "只抽到 %d 种牌" % len(counts)
        mean = 8000 / 78.0
        sigma = (8000 * (1 / 78.0) * (77 / 78.0)) ** 0.5
        low, high = mean - 5 * sigma, mean + 5 * sigma
        worst = max(counts.items(), key=lambda kv: abs(kv[1] - mean))
        assert low <= worst[1] <= high, "分布越界：%s 出现 %d 次，允许 %d-%d" % (worst[0], worst[1], low, high)

    def c6_orientation():
        flips = 0
        total = 0
        for i in range(8000):
            _, marks = lay_out(1, "tilt-%d" % i, 0.5)
            flips += 1 if marks[0] else 0
            total += 1
        ratio = flips / total
        assert abs(ratio - 0.5) <= 0.02, "正逆位比例偏离：%.4f" % ratio
        _, all_fwd = lay_out(5, "edge-0", 0.0)
        assert all_fwd == [False] * 5, "--reverse-rate 0 应为全正位"
        _, all_rev = lay_out(5, "edge-1", 1.0)
        assert all_rev == [True] * 5, "--reverse-rate 1 应为全逆位"

    def c7_free():
        picks, flips = lay_out(78, "full-deck", 0.5)
        assert len(set(picks)) == 78, "整副牌有重复"
        try:
            validate_count(79, "free")
        except SystemExit as exc:
            assert exc.code == 2, "越界张数的退出码应为 2"
        else:
            raise AssertionError("--count 79 未被拒绝")

    def c8_layouts():
        for layout, (_, seats) in SEAT_PLANS.items():
            assert len(seats) == len(set(seats)), "%s 座位名重复" % layout
        assert len(LAYOUT_ORDER) == len(SEAT_PLANS) + 1
        try:
            resolve_layout("nosuch", None)
        except SystemExit as exc:
            assert exc.code == 2, "未知牌阵的退出码应为 2"
        else:
            raise AssertionError("未知牌阵未被拒绝")

    check("牌库完整", c1_deck)
    check("牌名规范", c2_names)
    check("可复现", c3_replay)
    check("牌序多样", c4_variety)
    check("抽牌均匀", c5_fairness)
    check("正逆独立", c6_orientation)
    check("整副与越界", c7_free)
    check("牌阵自洽", c8_layouts)

    passed = sum(1 for _, ok, _ in checks if ok)
    if passed == len(checks):
        print("SELFTEST OK %d/%d" % (passed, len(checks)))
        return 0

    failed = [c for c in checks if not c[1]]
    print("SELFTEST FAIL %d/%d: %s" % (
        passed, len(checks),
        "；".join("%s（%s）" % (name, detail) for name, _, detail in failed),
    ))
    return 3


# --------------------------------------------------------------------------
# 参数与主流程
# --------------------------------------------------------------------------

def validate_count(count, layout):
    if count is None:
        die(2, "参数有误：--layout free 必须同时指定 --count。")
    if count < 1:
        die(2, "参数有误：--count 至少为 1。")
    if count > DECK_SIZE:
        die(2, "参数有误：最多 78 张，--count 收到 %d。" % count)
    return count


def resolve_layout(layout, count):
    if layout not in LAYOUT_ORDER:
        die(2, "参数有误：未知牌阵「%s」，可用：%s。" % (layout, "/".join(LAYOUT_ORDER)))
    if layout != "free" and count is not None:
        die(2, "参数有误：--count 只用于 --layout free；%s 固定 %d 张。"
               % (layout, len(SEAT_PLANS[layout][1])))
    if layout == "free":
        return validate_count(count, layout)
    return len(SEAT_PLANS[layout][1])


def build_payload(layout, pin, reverse_rate=0.5):
    size = len(SEAT_PLANS[layout][1]) if layout != "free" else 1
    seats = seats_for(layout, size)
    picks, flips = lay_out(size, pin, reverse_rate)
    return payload(layout, size, pin, reverse_rate, "cast", build_hand(picks, flips, seats))


def print_layouts():
    for layout in LAYOUT_ORDER:
        if layout == "free":
            print("%-6s %-8s %s" % (layout, "自由张数", "第 1 张…第 N 张（--count 指定）"))
        else:
            name, seats = SEAT_PLANS[layout]
            print("%-6s %-8s %d 张  %s" % (layout, name, len(seats), " / ".join(seats)))


def print_names():
    for row in LEDGER:
        print("%s\t%s\t%s" % (row["code"], row["cn"], row["en"]))


def write_out(directory, data, pin):
    try:
        os.makedirs(directory, exist_ok=True)
        target = os.path.join(directory, "cardcast-%s.json" % (pin or "intake"))
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except OSError as exc:
        die(4, "无法写入 %s（%s），请用 --out 指向可写目录。" % (directory, exc.strerror or exc))
    return target


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="cardcast",
        description="塔罗出牌器：给出可复现的牌面，不做解读。",
    )
    parser.add_argument("--layout", default="triad",
                        help="牌阵 id，默认 triad；用 --layouts 查看全部")
    parser.add_argument("--count", type=int, default=None,
                        help="张数，仅 --layout free 有效")
    parser.add_argument("--pin", default=None,
                        help="复现种子，4-32 位字母数字连字符")
    parser.add_argument("--reverse-rate", type=float, default=0.5,
                        help="逆位概率，0.0-1.0，默认 0.5")
    parser.add_argument("--fmt", choices=("json", "text"), default="json",
                        help="输出格式，默认 json")
    parser.add_argument("--from-cards", default=None,
                        help="自带牌录入，逗号分隔，如「月亮逆位,权杖三」")
    parser.add_argument("--out", default=None,
                        help="把 JSON 写入该目录")
    parser.add_argument("--layouts", action="store_true", help="打印牌阵清单")
    parser.add_argument("--names", action="store_true", help="打印 78 条牌名")
    parser.add_argument("--selftest", action="store_true", help="运行 8 条自检")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])

    if args.selftest:
        return _selftest()
    if args.layouts:
        print_layouts()
        return 0
    if args.names:
        print_names()
        return 0

    if not 0.0 <= args.reverse_rate <= 1.0:
        die(2, "参数有误：--reverse-rate 取值范围 0.0-1.0，收到 %s。" % args.reverse_rate)

    size = resolve_layout(args.layout, args.count)
    seats = seats_for(args.layout, size)

    if args.from_cards is not None:
        parsed = read_intake(args.from_cards, size if args.layout != "free" else None)
        if args.layout == "free":
            size = len(parsed)
            seats = seats_for("free", size)
        data = payload(args.layout, size, None, 0.5, "intake",
                       build_intake_hand(parsed, seats), intake_raw=args.from_cards)
    else:
        pin = compose_pin(args.pin)
        picks, flips = lay_out(size, pin, args.reverse_rate)
        data = payload(args.layout, size, pin, args.reverse_rate, "cast",
                       build_hand(picks, flips, seats))

    if args.out:
        target = write_out(args.out, data, data["pin"])
        sys.stderr.write("cardcast: 已写入 %s\n" % target)

    if args.fmt == "text":
        print(as_text(data))
    else:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as exc:  # 不让 traceback 泄漏给调用方
        sys.stderr.write("cardcast: 出牌失败（%s），本次请改用 --from-cards 或手工抽取。\n"
                         % exc.__class__.__name__)
        sys.exit(1)
