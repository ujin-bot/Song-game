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
BATCH_SIZE = 25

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
    cleaned = raw_text.strip()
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
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, list):
                return parsed
        except Exception:
            pass

    # 전체 배열 파싱이 실패할 경우 개별 JSON 객체 단위로 복구 시도
    recovered = []
    for obj_match in re.finditer(r"\{[^{}]*\}", cleaned):
        try:
            obj = json.loads(obj_match.group(0))
            if isinstance(obj, dict):
                recovered.append(obj)
        except Exception:
            continue

    if recovered:
        return recovered

    raise ValueError("응답에서 유효한 JSON 배열을 찾지 못했습니다.")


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
        "temperature": 0.85,
        "max_tokens": 4096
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


def update_chosung():
    items = load_json(CHOSUNG_FILE)
    if len(items) >= TARGET_COUNT:
        print(f"[초성퀴즈] 이미 목표 개수({len(items)}/{TARGET_COUNT})를 달성했습니다.")
        return

    existing_answers = {re.sub(r"\s+", "", x.get("answer", "")) for x in items}
    need = min(BATCH_SIZE, TARGET_COUNT - len(items))
    sample_excludes = list(existing_answers)[-60:]

    prompt = f"""
한국 오픈채팅방 친목 모임에서 다 같이 즐길 수 있는 재미있는 초성 퀴즈 문제를 {need}개 생성해 주세요.
- 카테고리: 영화, 드라마, 음식, 사자성어, 속담, 스포츠, 여행지, 일상상식 중 골고루 섞기
- 정답(answer)은 공백 제외 2~6글자의 대중적이고 명확한 한국어 단어나 고유명사만 사용
- 힌트(hint)는 정답 글자를 직접 포함하지 않는 재치 있는 설명 1문장
- 다음 기존 정답들과 절대 중복되지 않게 출제: {sample_excludes}

반드시 아래 JSON 배열 형식으로만 출력하세요:
[
  {{"category": "영화", "answer": "범죄도시", "hint": "마동석 주연의 통쾌한 형사 액션 영화"}}
]
"""
    raw = call_clova(prompt)
    generated = extract_json_array(raw)

    next_id = max([int(x.get("id", 0)) for x in items], default=0) + 1
    added = 0
    for row in generated:
        if not isinstance(row, dict):
            continue
        ans = str(row.get("answer", "")).strip()
        cat = str(row.get("category", "상식")).strip()
        hint = str(row.get("hint", "")).strip()
        norm_ans = re.sub(r"\s+", "", ans)

        if not norm_ans or len(norm_ans) < 2 or norm_ans in existing_answers:
            continue
        if not re.fullmatch(r"[가-힣\s]+", ans):
            continue

        cho = get_chosung(ans)
        items.append({
            "id": next_id,
            "category": cat,
            "cho": cho,
            "answer": ans,
            "hint": hint or f"{cat} 관련 단어입니다."
        })
        existing_answers.add(norm_ans)
        next_id += 1
        added += 1

    save_json(CHOSUNG_FILE, items)
    print(f"[초성퀴즈] {added}개 추가 완료 (총 {len(items)}개)")


def update_balance():
    items = load_json(BALANCE_FILE)
    if len(items) >= TARGET_COUNT:
        print(f"[밸런스게임] 이미 목표 개수({len(items)}/{TARGET_COUNT})를 달성했습니다.")
        return

    existing_pairs = {f"{x.get('a','').strip()}|{x.get('b','').strip()}" for x in items}
    need = min(BATCH_SIZE, TARGET_COUNT - len(items))
    sample_excludes = [x.get("a", "") for x in items[-40:]]

    prompt = f"""
2030 오픈채팅 친목·벙 모임에서 회원들이 열띠게 토론할 수 있는 재미있는 밸런스 게임 질문을 {need}개 생성해 주세요.
- 주제: 연애, 음식, 직장/돈, 초능력, 여행, 인간관계, 술자리 등 다양하게 구성
- 지나치게 불쾌하거나 선을 넘는 주제는 제외하고 유쾌하고 고민되는 선택지로 작성
- 각 선택지(a, b)는 25자 이내로 간결하게 작성
- 다음 기존 질문들과 겹치지 않게 출제: {sample_excludes}

반드시 아래 JSON 배열 형식으로만 출력하세요:
[
  {{"a": "평생 라면 안 먹기", "b": "평생 치킨 안 먹기"}}
]
"""
    raw = call_clova(prompt)
    generated = extract_json_array(raw)

    next_id = max([int(x.get("id", 0)) for x in items], default=0) + 1
    added = 0
    for row in generated:
        if not isinstance(row, dict):
            continue
        opt_a = str(row.get("a", "")).strip()
        opt_b = str(row.get("b", "")).strip()
        pair_key = f"{opt_a}|{opt_b}"

        if not opt_a or not opt_b or pair_key in existing_pairs:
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
    print(f"[밸런스게임] {added}개 추가 완료 (총 {len(items)}개)")


if __name__ == "__main__":
    if not CLOVA_API_KEY:
        raise RuntimeError("CLOVA_API_KEY 환경변수가 설정되지 않았습니다.")
    update_chosung()
    update_balance()