import json
import os
import re
import urllib.error
import urllib.request

CLOVA_API_KEY = os.environ.get("CLOVA_API_KEY", "").strip()
ENDPOINT_URL = os.environ.get(
    "ENDPOINT_URL",
    os.environ.get(
        "CLOVA_API_URL",
        "https://clovastudio.stream.ntruss.com/v1/openai/chat/completions"
    )
).strip()
MODEL_NAME = os.environ.get("CLOVA_MODEL", "HCX-005").strip()

CHOSUNG_FILE = "chosung.json"
BALANCE_FILE = "balance.json"
TARGET_COUNT = 300

# 초성퀴즈: 한 번에 15개씩 최대 2라운드(= 1회 실행당 최대 30개)
CHOSUNG_PER_CALL = 15
CHOSUNG_ROUNDS = 2

# 밸런스게임: 1회 실행당 최대 30개
BALANCE_BATCH_SIZE = 30

CHO_LIST = [
    "ㄱ", "ㄲ", "ㄴ", "ㄷ", "ㄸ", "ㄹ", "ㅁ", "ㅂ", "ㅃ",
    "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅉ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"
]


def get_chosung(text: str) -> str:
    result = []
    for ch in text:
        code = ord(ch)
        if 0xAC00 <= code <= 0xD7A3:
            result.append(CHO_LIST[(code - 0xAC00) // 588])
        elif ch == " ":
            continue
        else:
            result.append(ch)
    return "".join(result)


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", "", str(text or "")).strip().lower()


def make_balance_key(opt_a: str, opt_b: str) -> str:
    norm_a = normalize_text(opt_a)
    norm_b = normalize_text(opt_b)
    pair = sorted([norm_a, norm_b])
    return f"{pair[0]}|||{pair[1]}"


def load_json(path: str):
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_json(path: str, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def extract_json_array(raw_text: str):
    cleaned = str(raw_text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            return parsed
    except Exception:
        pass

    match = re.search(r"\[[\s\S]*\]", cleaned)
    if match:
        candidate = match.group(0)
        for text_try in (candidate, re.sub(r"[\r\n]+", " ", candidate)):
            try:
                parsed = json.loads(text_try)
                if isinstance(parsed, list):
                    return parsed
            except Exception:
                continue

    recovered = []
    for obj_match in re.finditer(r"\{[^{}]*\}", cleaned):
        block = re.sub(r"[\r\n]+", " ", obj_match.group(0))
        try:
            obj = json.loads(block)
            if isinstance(obj, dict):
                recovered.append(obj)
        except Exception:
            continue

    if recovered:
        return recovered

    raise ValueError(f"유효한 JSON 배열을 찾지 못했습니다. 앞부분: {cleaned[:200]}")


def call_clova(prompt: str) -> str:
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {
                "role": "system",
                "content": "당신은 한국 오픈채팅 퀴즈 및 게임 데이터를 생성하는 도우미입니다. 반드시 유효한 JSON 배열만 출력하고 다른 설명은 붙이지 마세요."
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        "temperature": 0.9
    }

    req = urllib.request.Request(
        ENDPOINT_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {CLOVA_API_KEY}",
            "Content-Type": "application/json; charset=utf-8"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_detail = ""
        try:
            err_detail = e.read().decode("utf-8")
        except Exception:
            pass
        raise RuntimeError(f"HTTP {e.code} {e.reason}: {err_detail}")

    if isinstance(body, dict):
        if "choices" in body and len(body["choices"]) > 0:
            msg = body["choices"][0].get("message") or {}
            if "content" in msg:
                return str(msg["content"])
        if "result" in body and isinstance(body["result"], dict):
            msg = body["result"].get("message") or {}
            if "content" in msg:
                return str(msg["content"])

    raise RuntimeError(f"예상하지 못한 클로바 응답 구조: {body}")


def deduplicate_chosung_items(raw_items):
    cleaned = []
    seen = set()
    next_id = 1
    for row in raw_items:
        if not isinstance(row, dict):
            continue
        ans = re.sub(r"[\"']", "", str(row.get("answer", "")).strip())
        norm_ans = normalize_text(ans)
        if not norm_ans or len(norm_ans) < 2 or len(norm_ans) > 8 or norm_ans in seen:
            continue
        if not re.fullmatch(r"[가-힣0-9\s]+", ans):
            continue
        cat = str(row.get("category", "상식")).strip() or "상식"
        hint = str(row.get("hint", "")).replace('"', "'").strip() or f"{cat} 관련 단어"
        cleaned.append({
            "id": next_id,
            "category": cat,
            "cho": get_chosung(ans),
            "answer": ans,
            "hint": hint
        })
        seen.add(norm_ans)
        next_id += 1
    return cleaned, seen


def deduplicate_balance_items(raw_items):
    cleaned = []
    seen_pairs = set()
    next_id = 1
    for row in raw_items:
        if not isinstance(row, dict):
            continue
        opt_a = str(row.get("a", "")).strip()
        opt_b = str(row.get("b", "")).strip()
        norm_a = normalize_text(opt_a)
        norm_b = normalize_text(opt_b)
        if not norm_a or not norm_b or norm_a == norm_b:
            continue
        pair_key = make_balance_key(opt_a, opt_b)
        if pair_key in seen_pairs:
            continue
        cleaned.append({
            "id": next_id,
            "a": opt_a,
            "b": opt_b
        })
        seen_pairs.add(pair_key)
        next_id += 1
    return cleaned, seen_pairs


def update_chosung():
    loaded = load_json(CHOSUNG_FILE)
    items, existing_answers = deduplicate_chosung_items(loaded)

    if len(items) >= TARGET_COUNT:
        save_json(CHOSUNG_FILE, items[:TARGET_COUNT])
        print(f"[초성퀴즈] 이미 목표 개수({len(items[:TARGET_COUNT])}/{TARGET_COUNT})를 달성했습니다.")
        return

    total_added = 0
    for r in range(CHOSUNG_ROUNDS):
        if len(items) >= TARGET_COUNT:
            break
        need = min(CHOSUNG_PER_CALL, TARGET_COUNT - len(items))
        recent_answers = [x["answer"] for x in items[-50:]]

        prompt = f"""
한국 오픈채팅 퀴즈용 초성 문제를 {need}개 만드세요.
- 주제: 영화, 드라마, 음식, 사자성어, 속담, 스포츠, 여행지, 일상상식, 유행어, 캐릭터 중 골고루
- answer: 공백 제외 2~7글자 한글 단어/표현 (따옴표·특수문자 금지)
- hint: 정답 글자를 쓰지 않은 15자 이내 짧은 단서
- 아래 단어와 겹치지 않게 새롭고 다양한 단어로만 작성:
{json.dumps(recent_answers, ensure_ascii=False)}

JSON 배열만 출력:
[
  {{"category": "음식", "answer": "떡볶이", "hint": "매콤달콤 국민 분식"}}
]
"""
        raw = call_clova(prompt)
        generated = extract_json_array(raw)

        next_id = len(items) + 1
        round_added = 0
        for row in generated:
            if len(items) >= TARGET_COUNT:
                break
            if not isinstance(row, dict):
                continue
            ans = re.sub(r"[\"']", "", str(row.get("answer", "")).strip())
            cat = str(row.get("category", "상식")).strip() or "상식"
            hint = str(row.get("hint", "")).replace('"', "'").strip() or f"{cat} 관련 단어"
            norm_ans = normalize_text(ans)

            if not norm_ans or len(norm_ans) < 2 or len(norm_ans) > 8:
                continue
            if norm_ans in existing_answers:
                continue
            if not re.fullmatch(r"[가-힣0-9\s]+", ans):
                continue

            items.append({
                "id": next_id,
                "category": cat,
                "cho": get_chosung(ans),
                "answer": ans,
                "hint": hint
            })
            existing_answers.add(norm_ans)
            next_id += 1
            round_added += 1
            total_added += 1

        print(f"[초성퀴즈 {r + 1}/{CHOSUNG_ROUNDS}회차] {round_added}개 추가 (누적 {len(items)}개)")

    save_json(CHOSUNG_FILE, items)
    print(f"[초성퀴즈] 이번 실행 총 {total_added}개 추가 완료 (현재 총 {len(items)}개)")


def update_balance():
    loaded = load_json(BALANCE_FILE)
    items, existing_pairs = deduplicate_balance_items(loaded)

    if len(items) >= TARGET_COUNT:
        save_json(BALANCE_FILE, items[:TARGET_COUNT])
        print(f"[밸런스게임] 이미 목표 개수({len(items[:TARGET_COUNT])}/{TARGET_COUNT})를 달성했습니다.")
        return

    need = min(BALANCE_BATCH_SIZE, TARGET_COUNT - len(items))
    recent_questions = [f"{x['a']} vs {x['b']}" for x in items[-60:]]

    prompt = f"""
2030 오픈채팅 친목·벙 모임에서 회원들이 열띠게 토론할 수 있는 재미있는 밸런스 게임 질문을 {need}개 생성해 주세요.
- 주제: 연애, 음식, 직장/돈, 초능력, 여행, 인간관계, 술자리, 취미 등 다양하게 구성
- 지나치게 불쾌하거나 선을 넘는 주제는 제외하고 유쾌하고 고민되는 선택지로 작성
- 각 선택지(a, b)는 25자 이내로 간결하게 작성
- 아래 최근 질문들과 같거나 순서만 바뀐(A vs B / B vs A) 질문은 피해서 출제:
{json.dumps(recent_questions, ensure_ascii=False)}

반드시 아래 JSON 배열 형식으로만 출력하세요:
[
  {{"a": "평생 라면 안 먹기", "b": "평생 치킨 안 먹기"}}
]
"""
    raw = call_clova(prompt)
    generated = extract_json_array(raw)

    next_id = len(items) + 1
    added = 0
    for row in generated:
        if len(items) >= TARGET_COUNT:
            break
        if not isinstance(row, dict):
            continue
        opt_a = str(row.get("a", "")).strip()
        opt_b = str(row.get("b", "")).strip()
        norm_a = normalize_text(opt_a)
        norm_b = normalize_text(opt_b)
        if not norm_a or not norm_b or norm_a == norm_b:
            continue

        pair_key = make_balance_key(opt_a, opt_b)
        if pair_key in existing_pairs:
            continue

        items.append({
            "id": next_id,
            "a": opt_a,
            "b": opt_b
        })
        existing_pairs.add(pair_key)
        next_id += 1
        added += 1

    save_json(BALANCE_FILE, items)
    print(f"[밸런스게임] {added}개 추가 완료 (중복 제외 총 {len(items)}개)")


if __name__ == "__main__":
    if not CLOVA_API_KEY:
        raise RuntimeError("CLOVA_API_KEY 환경변수가 설정되지 않았습니다.")
    update_chosung()
    update_balance()
