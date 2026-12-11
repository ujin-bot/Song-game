import json
import os
import re
import time
import urllib.parse
import urllib.request
from playwright.sync_api import sync_playwright

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}

TJ_URLS = [
    ("TJ TOP100", "https://www.tjmedia.com/chart/top100"),
    ("TJ HOT100", "https://www.tjmedia.com/chart/hot100"),
]

# TJ 차트 부족분 보충용 국내 인기 대중가요 풀
BACKUP_KOREAN_SONGS = [
    ("응급실", "izi"), ("소주 한 잔", "임창정"), ("가시", "버즈"), ("겁쟁이", "버즈"),
    ("남자를 몰라", "버즈"), ("나에게로 떠나는 여행", "버즈"), ("체념", "빅마마"),
    ("보고 싶다", "김범수"), ("끝사랑", "김범수"), ("야생화", "박효신"), ("눈의 꽃", "박효신"),
    ("좋은 날", "아이유"), ("밤편지", "아이유"), ("너의 의미", "아이유"), ("금요일에 만나요", "아이유"),
    ("사랑을 했다", "iKON"), ("벚꽃 엔딩", "버스커 버스커"), ("여수 밤바다", "버스커 버스커"),
    ("모든 날, 모든 순간", "폴킴"), ("너를 만나", "폴킴"), ("비도 오고 그래서", "헤이즈"),
    ("좋니", "윤종신"), ("오르막길", "윤종신"), ("취중진담", "전람회"), ("기억의 습작", "전람회"),
    ("사랑했나봐", "윤도현"), ("나는 나비", "YB"), ("흰수염고래", "YB"), ("천년의 사랑", "박완규"),
    ("사랑의 배터리", "홍진영"), ("아모르 파티", "김연자"), ("붉은 노을", "이문세"), ("옛사랑", "이문세"),
    ("소녀", "이문세"), ("거리에서", "성시경"), ("너의 모든 순간", "성시경"), ("희재", "성시경"),
    ("어디에도", "엠씨더맥스"), ("잠시만 안녕", "엠씨더맥스"), ("행복하지 말아요", "엠씨더맥스"),
    ("그대가 분다", "엠씨더맥스"), ("고해", "임재범"), ("너를 위해", "임재범"), ("비상", "임재범"),
    ("한 페이지가 될 수 있게", "DAY6"), ("예뻤어", "DAY6"), ("사건의 지평선", "윤하"),
    ("비밀번호 486", "윤하"), ("기다리다", "윤하"), ("첫눈처럼 너에게 가겠다", "에일리"),
    ("보여줄게", "에일리"), ("헤어지지 못하는 여자, 떠나가지 못하는 남자", "리쌍"),
    ("양화대교", "Zion.T"), ("꺼내 먹어요", "Zion.T"), ("위잉위잉", "혁오"), ("고민중독", "QWER"),
    ("나는 아픈 건 딱 질색이니까", "(여자)아이들"), ("밤양갱", "비비"), ("사랑하게 될 거야", "한로로"),
    ("주저하는 연인들을 위해", "잔나비"), ("오랜 날 오랜 밤", "AKMU"),
    ("어떻게 이별까지 사랑하겠어, 널 사랑하는 거지", "AKMU"), ("그라데이션", "10CM"),
    ("스토커", "10CM"), ("아메리카노", "10CM"), ("폰서트", "10CM"), ("우주를 줄게", "볼빨간사춘기"),
    ("썸 탈꺼야", "볼빨간사춘기"), ("질풍가도", "유정석"), ("말달리자", "크라잉넛"),
    ("낭만 고양이", "체리필터"), ("오리 날다", "체리필터"), ("아로하", "조정석"),
    ("흔들리는 꽃들 속에서 네 샴푸향이 느껴진거야", "장범준"), ("사랑은 늘 도망가", "임영웅"),
    ("이제 나만 믿어요", "임영웅"), ("취기를 빌려", "산들"), ("밤하늘의 별을", "경서"),
    ("신호등", "이무진"), ("에피소드", "이무진"), ("헤어지자 말해요", "박재정"),
    ("너의 번호를 누르고", "안녕"), ("미안해 미워해 사랑해", "Crush"), ("천상연", "이창섭"),
    ("비의 랩소디", "임재현"), ("사랑했었다", "이홍기, 유회승"), ("인연", "이선희"),
    ("그 중에 그대를 만나", "이선희"), ("첫 만남은 계획대로 되지 않아", "TWS"),
    ("밤이 깊었네", "크라잉넛"), ("활주", "버즈"), ("혜성", "윤하"), ("광대", "리쌍"),
    ("자니", "프라이머리"), ("와리가리", "혁오"), ("입춘", "한로로"), ("여행", "볼빨간사춘기"),
    ("사랑은 은하수 다방에서", "10CM"), ("오늘 취하면", "SURAN"), ("좋을텐데", "성시경"),
]

LRCLIB_SEARCH_URL = "https://lrclib.net/api/search?track_name={title}&artist_name={artist}"
LRCLIB_QUERY_URL = "https://lrclib.net/api/search?q={query}"
TARGET_COUNT = 200


def clean_text(text):
    if not text:
        return ""
    # 보이지 않는 특수문자(variation selector, zero-width 등) 제거
    text = re.sub(r"[\u200b-\u200f\u202a-\u202e\ufe00-\ufe0f]", "", str(text))
    text = re.sub(r"\s*\(.*?\)\s*", "", text)
    text = re.sub(r"\s*\[.*?\]\s*", "", text)
    return re.sub(r"\s+", " ", text).strip()


def has_hangul(text):
    return bool(re.search(r"[가-힣]", str(text or "")))


def has_japanese_or_hanja(text):
    # 히라가나, 가타카나, CJK 한자 포함 여부
    return bool(re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", str(text or "")))


def is_valid_korean_quiz_song(title, artist, lyrics):
    if not title or not artist or not lyrics:
        return False
    if title.upper() == "MR" or title.isdigit():
        return False
    # 일본어/한자 제목이나 일본어 가사 제외
    if has_japanese_or_hanja(title) or has_japanese_or_hanja(lyrics):
        return False
    # 제목에 한글이 최소 1글자 이상 포함되어야 초성 힌트가 유효함
    if not has_hangul(title):
        return False
    # 가사에도 한글이 포함되어야 함
    if not has_hangul(lyrics):
        return False
    return True


def mask_title_hint(title):
    cho_list = [
        "ㄱ", "ㄲ", "ㄴ", "ㄷ", "ㄸ", "ㄹ", "ㅁ", "ㅂ", "ㅃ",
        "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅉ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"
    ]
    cho_chars = []
    non_space_count = 0

    for ch in title:
        if ch.isspace():
            continue
        non_space_count += 1
        code = ord(ch)
        if 0xAC00 <= code <= 0xD7A3:
            cho_idx = (code - 0xAC00) // 588
            cho_chars.append(cho_list[cho_idx])
        elif ch in cho_list:
            cho_chars.append(ch)
        else:
            cho_chars.append("□")

    return "".join(cho_chars), non_space_count


def clean_lyrics_snippet(raw_lyrics):
    if not raw_lyrics:
        return ""
    lines = []
    for line in raw_lyrics.splitlines():
        line = re.sub(r"\[.*?\]", "", line).strip()
        line = clean_text(line)
        if len(line) >= 3 and not re.match(r"^[\(\[\{].*[\)\]\}]$", line):
            lines.append(line)

    if not lines:
        return ""

    candidates = [f"{lines[i]} {lines[i + 1]}" for i in range(len(lines) - 1)]
    if candidates:
        return candidates[len(candidates) // 3]
    return lines[0]


def extract_tracks_from_json_obj(obj, out_list):
    if isinstance(obj, dict):
        title_keys = ["songTitle", "title", "SONG_TITLE", "TITLE", "pro", "songName"]
        artist_keys = ["singer", "artist", "SINGER", "ARTIST", "artistName", "singerName"]
        t_val = next((obj[k] for k in title_keys if k in obj and isinstance(obj[k], str)), None)
        a_val = next((obj[k] for k in artist_keys if k in obj and isinstance(obj[k], str)), None)
        if t_val and a_val:
            out_list.append((clean_text(t_val), clean_text(a_val)))
        for v in obj.values():
            extract_tracks_from_json_obj(v, out_list)
    elif isinstance(obj, list):
        for item in obj:
            extract_tracks_from_json_obj(item, out_list)


def scrape_tj_with_browser():
    tracks = []
    seen = set()
    intercepted = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=HEADERS["User-Agent"],
            locale="ko-KR",
            viewport={"width": 1280, "height": 900},
        )
        page = context.new_page()

        def handle_response(res):
            try:
                ct = res.headers.get("content-type", "")
                if any(k in ct for k in ("json", "javascript", "text/plain")) and "tjmedia" in res.url:
                    body = res.text()
                    if body.strip().startswith(("{", "[")):
                        extract_tracks_from_json_obj(json.loads(body), intercepted)
            except Exception:
                pass

        page.on("response", handle_response)

        for label, url in TJ_URLS:
            try:
                print(f"[{label}] 접속 중: {url}")
                page.goto(url, wait_until="networkidle", timeout=35000)
                page.wait_for_timeout(3000)

                # TOP100 페이지의 '전체' 탭이 있다면 클릭 시도
                try:
                    all_btn = page.locator("text=전체").first
                    if all_btn.is_visible(timeout=1500):
                        all_btn.click()
                        page.wait_for_timeout(2000)
                except Exception:
                    pass

                # 페이지 하단까지 스크롤해 지연 렌더링 유도
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(1500)

                body_text = page.inner_text("body")
                lines = [clean_text(ln) for ln in body_text.splitlines() if clean_text(ln)]
                count_before = len(tracks)

                for t, a in intercepted:
                    key = f"{t.lower()}::{a.lower()}"
                    if t and a and has_hangul(t) and key not in seen:
                        seen.add(key)
                        tracks.append((t, a))

                for i in range(len(lines) - 3):
                    if lines[i].isdigit() and 1 <= int(lines[i]) <= 100 and lines[i + 1].isdigit():
                        t = clean_text(lines[i + 2])
                        a = clean_text(lines[i + 3])
                        key = f"{t.lower()}::{a.lower()}"
                        if t and a and has_hangul(t) and key not in seen:
                            seen.add(key)
                            tracks.append((t, a))

                print(f"[{label}] 한국어 제목 후보 {len(tracks) - count_before}곡 추출")
            except Exception as e:
                print(f"[{label} 오류] {e}")

        browser.close()

    return tracks


def fetch_lrclib_lyrics(title, artist):
    queries = [
        LRCLIB_SEARCH_URL.format(
            title=urllib.parse.quote(title),
            artist=urllib.parse.quote(artist)
        ),
        LRCLIB_QUERY_URL.format(query=urllib.parse.quote(f"{title} {artist}")),
        LRCLIB_QUERY_URL.format(query=urllib.parse.quote(title)),
    ]
    for url in queries:
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=12) as res:
                items = json.loads(res.read().decode("utf-8", errors="ignore"))
                if isinstance(items, list):
                    for item in items:
                        plain = item.get("plainLyrics") or item.get("syncedLyrics") or ""
                        snippet = clean_lyrics_snippet(plain)
                        if is_valid_korean_quiz_song(title, artist, snippet):
                            return f"lrc_{item.get('id', '')}", snippet
        except Exception:
            continue
    return None, ""


def load_clean_cache():
    if not os.path.exists("songs.json"):
        return [], {}
    try:
        with open("songs.json", "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, list):
                return [], {}
            valid_list = []
            cache_map = {}
            for item in data:
                t = clean_text(item.get("title"))
                a = clean_text(item.get("artist"))
                lyr = clean_text(item.get("lyrics"))
                if is_valid_korean_quiz_song(t, a, lyr):
                    cho_pattern, title_len = mask_title_hint(t)
                    cleaned_item = {
                        "id": str(item.get("id") or ""),
                        "title": t,
                        "artist": a,
                        "lyrics": lyr,
                        "cho": cho_pattern,
                        "title_len": title_len,
                        "hint": f"가수: {a} / 제목 길이: {title_len}자"
                    }
                    valid_list.append(cleaned_item)
                    cache_map[f"{t.lower()}::{a.lower()}"] = cleaned_item
            return valid_list, cache_map
    except Exception:
        return [], {}


def main():
    print("한국어 노래방 인기차트 200곡 정제 수집 시작...")
    existing_valid, cache_map = load_clean_cache()

    # 1. TJ 차트 + 국내 인기 애창곡 풀 통합
    candidate_pool = scrape_tj_with_browser()
    candidate_pool.extend(BACKUP_KOREAN_SONGS)

    songs = []
    used_keys = set()
    used_ids = set()

    for title, artist in candidate_pool:
        if len(songs) >= TARGET_COUNT:
            break

        t = clean_text(title)
        a = clean_text(artist)
        if not has_hangul(t) or has_japanese_or_hanja(t) or t.upper() == "MR":
            continue

        key = f"{t.lower()}::{a.lower()}"
        if key in used_keys:
            continue

        if key in cache_map:
            cached = cache_map[key]
            cid = cached["id"] or f"song_{len(songs)+1}"
            if cid in used_ids:
                cid = f"{cid}_{len(songs)+1}"
            used_ids.add(cid)
            used_keys.add(key)
            cached["id"] = cid
            songs.append(cached)
            continue

        lrc_id, snippet = fetch_lrclib_lyrics(t, a)
        if snippet:
            sid = lrc_id or f"song_{len(songs)+1}"
            if sid in used_ids:
                sid = f"{sid}_{len(songs)+1}"
            used_ids.add(sid)
            used_keys.add(key)

            cho_pattern, title_len = mask_title_hint(t)
            songs.append({
                "id": sid,
                "title": t,
                "artist": a,
                "lyrics": snippet,
                "cho": cho_pattern,
                "title_len": title_len,
                "hint": f"가수: {a} / 제목 길이: {title_len}자"
            })
            print(f"[수집 완료 ({len(songs)}/{TARGET_COUNT})] {t} - {a}")
            time.sleep(0.15)

    # 200곡 미만일 때 기존 정제된 한국어 캐시로 200곡까지 보충
    for old_item in existing_valid:
        if len(songs) >= TARGET_COUNT:
            break
        key = f"{old_item['title'].lower()}::{old_item['artist'].lower()}"
        if key in used_keys:
            continue
        oid = old_item["id"] or f"song_{len(songs)+1}"
        if oid in used_ids:
            oid = f"{oid}_{len(songs)+1}"
        old_item["id"] = oid
        used_ids.add(oid)
        used_keys.add(key)
        songs.append(old_item)

    if len(songs) < 10:
        raise RuntimeError(f"수집된 곡 수가 너무 적습니다 ({len(songs)}곡). 기존 데이터를 보호합니다.")

    with open("songs.json", "w", encoding="utf-8") as f:
        json.dump(songs, f, ensure_ascii=False, indent=2)

    print(f"최종 {len(songs)}곡 한국어 노래방 퀴즈 데이터 저장 완료!")


if __name__ == "__main__":
    main()