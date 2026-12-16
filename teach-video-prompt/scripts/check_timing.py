"""Check one Mandarin storyboard from stdin or a UTF-8 file. No network required."""
import argparse
import math
import re
import sys
import unicodedata
from pathlib import Path

MAX_SECONDS = 120
BASE_RATE = 3.3
DEFAULT_SPEED = 1.25
DEFAULT_HOLD = 0.35
SPEED = re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(?:倍(?:速)?|[xX×](?!\s*\d))')
SHOT = re.compile(
    r"^\s*(?:#{1,5}\s*|[-*]\s+)?(?:\*\*)?(?:【|\[)?(?:镜头\s*\d+\s*[|｜· ]\s*)?"
    r"(\d+(?::\d{2})?)\s*(?:秒|s)?\s*(?:—+|–|~|至|-+|→)\s*"
    r"(\d+(?::\d{2})?)\s*(?:秒|s)?(?=\s|[|｜·】\]*]|$)", re.I)
VOICE = re.compile(r'^\s*(?:[-*]\s+)?(?:\*\*)?旁白(?:\*\*)?\s*[：:]?\s*(.*?)\s*$')
TOTAL = re.compile(r'总时长\s*[：:]?\s*(?:约)?\s*(\d+)\s*秒')
CUE = re.compile(r'^\s*(?:[-*]\s+)?(?:\*\*)?(画面|板书|字幕)(?:\*\*)?\s*[：:]?\s*(.+?)\s*$')
# One written Latin point label is usually a syllable. Expand the longer letter names.
LONG_NAMES = {'W': 3, 'X': 3, 'F': 2, 'H': 2, 'L': 2, 'M': 2, 'N': 2, 'S': 2, 'Y': 1, 'Z': 2}
ONLY_PAUSE = {'无', '无声', '静默', '停顿', '无旁白'}
MATH = re.compile(r"[0-9=+\-*/×÷√²³π∠≤≥<>^\\%∑∫≈≠]|[α-ωΑ-Ω]")

def second(token):
    parts = [int(n) for n in token.split(':')]
    if len(parts) == 2 and parts[-1] > 59:
        raise ValueError('分秒标记错误 ' + token)
    return parts[0] if len(parts) == 1 else parts[0]*60 + parts[1]

def needed(voice, rate, hold):
    if voice in ONLY_PAUSE:
        return 0
    n = sum(LONG_NAMES.get(c.upper(), 1) for c in voice if c.isalpha() or c.isdigit())
    breaks = len(re.findall(r'[，、；。！？,.!?;…]+(?=.+)',voice))
    return round(n/rate + 0.2*breaks + hold, 3)

def check(doc, rate=None, hold=DEFAULT_HOLD, total=None, speed=DEFAULT_SPEED, max_total=None):
    doc = unicodedata.normalize("NFC", doc)
    scenes, errors = [], []
    if rate is None:
        rate = BASE_RATE * speed
    header = next((s.strip() for s in doc.splitlines() if s.strip() and not s.lstrip().startswith('```')), '')
    speeds = [float(m[1]) for m in SPEED.finditer(header)]
    if not any(math.isclose(s, speed) for s in speeds):
        errors.append(f"请在首行注明 {speed:g} 倍速，并按成片时间排镜")
    # Shorter limits are allowed. Neither a target nor a speed setting expands the final timeline.
    limit = MAX_SECONDS if max_total is None else min(MAX_SECONDS, max_total)
    if limit <= 0:
        raise ValueError("时长上限须为正数")
    stated = TOTAL.search(header)
    if not stated:
        errors.append("首行缺少以秒计的总时长")
    elif total is not None and int(stated[1]) != total:
        errors.append("指定总时长与片头不一致")
    elif total is None:
        total = int(stated[1])
    for raw in doc.splitlines():
        raw = raw.strip()
        start = SHOT.match(raw)
        if start:
            scenes.append((second(start[1]),second(start[2]),[],set()))
        elif scenes:
            match = VOICE.match(raw)
            if match:
                scenes[-1][2].append(match[1].strip('“”「」『』" \t'))
            else:
                cue = CUE.match(raw)
                if cue:
                    name, value = cue[1], cue[2].strip('｜|：: “ ”「」『』"*…')
                    if name in scenes[-1][3]:
                        errors.append(f"{scenes[-1][0]} 秒镜头的{name}重复")
                    if value and value not in {'待填', '待定', 'TODO', '...'}:
                        scenes[-1][3].add(name)
    if not scenes:
        errors.append("未识别到分镜时间")
    last = 0
    for a,b,lines,labels in scenes:
        tag = f"{a}—{b} 秒"
        if a != last:
            errors.append(f"{tag} 与上一段不连续，预期从 {last} 秒开始")
        if b <= a:
            errors.append(f"{tag} 时长须为正")
        missing = sorted({'画面','板书','字幕'} - labels)
        if missing:
            errors.append(f"{tag} 缺少{'、'.join(missing)}")
        if len(lines)!=1 or not lines[0].strip('｜|：: ….') or lines[0] in {'待填','待定','TODO'}:
            errors.append(f"{tag} 请单列一行旁白，静默镜头写旁白「无」")
        else:
            voice = lines[0]
            if MATH.search(unicodedata.normalize("NFKC",voice)):
                errors.append(f"{tag} 旁白含数字或公式，先改为口语读法")
            sec = needed(voice,rate,hold)
            if sec > b-a:
                errors.append(f"{tag} 口播含停顿估计需 {math.ceil(sec)} 秒，现有 {b-a} 秒")
        last = b
    if total is not None and total != last:
        errors.append(f"末帧 {last} 秒与总时长 {total} 秒不符")
    longest = max([total or 0, int(stated[1]) if stated else 0] + [s[1] for s in scenes])
    if longest > limit:
        errors.append(f"成片上限为 {limit} 秒，超出 {longest - limit} 秒。请精简重排，保留各问答案与必要依据")
    return len(scenes),last,errors

if __name__ == '__main__':
    cli = argparse.ArgumentParser(description='估算每镜普通话时长并检查分镜字段、起止秒数。')
    cli.add_argument('input', nargs='?', default='-')
    cli.add_argument('--total', type=int, help='指定全片秒数')
    cli.add_argument('--max-total', type=int, help=f'设置更短的上限，单条成片最多 {MAX_SECONDS} 秒')
    cli.add_argument('--speed', type=float, default=DEFAULT_SPEED, help='成片相对正常语速的倍数，默认 1.25')
    cli.add_argument('--rate', type=float, help='直接指定成片每秒音节数，覆盖按倍速换算的结果')
    cli.add_argument('--hold', type=float, default=DEFAULT_HOLD, help='每个有声镜头预留的观察时间')
    args = cli.parse_args()
    if not math.isfinite(args.speed) or args.speed <= 0:
        cli.error('倍速必须为正数')
    if args.rate is None:
        args.rate = BASE_RATE * args.speed
    if not (math.isfinite(args.rate) and math.isfinite(args.hold) and args.rate > 0 and args.hold >= 0):
        cli.error('语速应为正，停顿不能为负')
    text = sys.stdin.read() if args.input == '-' else Path(args.input).read_text(encoding='utf-8-sig')
    try:
        n, finish, problems = check(text, args.rate, args.hold, args.total, args.speed, args.max_total)
    except ValueError as exc:
        cli.error(str(exc))
    print(f"分镜 {n} 段，共 {finish} 秒，{args.speed:g} 倍速，待修正 {len(problems)} 处。仅估算普通话时长和检查结构。")
    for item in problems:
        print(item)
    sys.exit(1 if problems else 0)
