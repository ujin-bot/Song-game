import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}

LRCLIB_SEARCH_URL = "https://lrclib.net/api/search?track_name={title}&artist_name={artist}"
LRCLIB_QUERY_URL = "https://lrclib.net/api/search?q={query}"
BUGS_SEARCH_URL = "https://music.bugs.co.kr/search/track?q={query}"
BUGS_TRACK_URL = "https://music.bugs.co.kr/track/{track_id}"

# 노래방 인기 애창곡 100선 (제목, 가수, 영문/검색 보조어)
KARAOKE_100 = [
    ("응급실", "izi", "응급실 izi"),
    ("소주 한 잔", "임창정", "소주 한 잔 임창정"),
    ("가시", "버즈", "가시 버즈"),
    ("겁쟁이", "버즈", "겁쟁이 버즈"),
    ("남자를 몰라", "버즈", "남자를 몰라 버즈"),
    ("나에게로 떠나는 여행", "버즈", "나에게로 떠나는 여행 버즈"),
    ("Monologue", "버즈", "Monologue 버즈"),
    ("체념", "빅마마", "체념 빅마마"),
    ("보고 싶다", "김범수", "보고 싶다 김범수"),
    ("끝사랑", "김범수", "끝사랑 김범수"),
    ("야생화", "박효신", "야생화 박효신"),
    ("눈의 꽃", "박효신", "눈의 꽃 박효신"),
    ("좋은 날", "아이유", "좋은 날 아이유"),
    ("밤편지", "아이유", "밤편지 아이유"),
    ("너의 의미", "아이유", "너의 의미 아이유"),
    ("금요일에 만나요", "아이유", "금요일에 만나요 아이유"),
    ("사랑을 했다", "iKON", "사랑을 했다 iKON"),
    ("벚꽃 엔딩", "버스커 버스커", "벚꽃 엔딩 버스커 버스커"),
    ("여수 밤바다", "버스커 버스커", "여수 밤바다 버스커 버스커"),
    ("모든 날, 모든 순간", "폴킴", "모든 날 모든 순간 폴킴"),
    ("너를 만나", "폴킴", "너를 만나 폴킴"),
    ("비도 오고 그래서", "헤이즈", "비도 오고 그래서 헤이즈"),
    ("좋니", "윤종신", "좋니 윤종신"),
    ("오르막길", "윤종신", "오르막길 윤종신"),
    ("취중진담", "전람회", "취중진담 전람회"),
    ("기억의 습작", "전람회", "기억의 습작 전람회"),
    ("사랑했나봐", "윤도현", "사랑했나봐 윤도현"),
    ("나는 나비", "YB", "나는 나비 YB"),
    ("흰수염고래", "YB", "흰수염고래 YB"),
    ("천년의 사랑", "박완규", "천년의 사랑 박완규"),
    ("Tears", "소찬휘", "Tears 소찬휘"),
    ("멍", "김현정", "멍 김현정"),
    ("사랑의 배터리", "홍진영", "사랑의 배터리 홍진영"),
    ("아모르 파티", "김연자", "아모르 파티 김연자"),
    ("붉은 노을", "이문세", "붉은 노을 이문세"),
    ("옛사랑", "이문세", "옛사랑 이문세"),
    ("소녀", "이문세", "소녀 이문세"),
    ("거리에서", "성시경", "거리에서 성시경"),
    ("너의 모든 순간", "성시경", "너의 모든 순간 성시경"),
    ("희재", "성시경", "희재 성시경"),
    ("어디에도", "엠씨더맥스", "어디에도 엠씨더맥스"),
    ("잠시만 안녕", "엠씨더맥스", "잠시만 안녕 엠씨더맥스"),
    ("행복하지 말아요", "엠씨더맥스", "행복하지 말아요 엠씨더맥스"),
    ("그대가 분다", "엠씨더맥스", "그대가 분다 엠씨더맥스"),
    ("고해", "임재범", "고해 임재범"),
    ("너를 위해", "임재범", "너를 위해 임재범"),
    ("비상", "임재범", "비상 임재범"),
    ("한 페이지가 될 수 있게", "DAY6", "한 페이지가 될 수 있게 DAY6"),
    ("예뻤어", "DAY6", "예뻤어 DAY6"),
    ("Welcome to the Show", "DAY6", "Welcome to the Show DAY6"),
    ("사건의 지평선", "윤하", "사건의 지평선 윤하"),
    ("비밀번호 486", "윤하", "비밀번호 486 윤하"),
    ("기다리다", "윤하", "기다리다 윤하"),
    ("첫눈처럼 너에게 가겠다", "에일리", "첫눈처럼 너에게 가겠다 에일리"),
    ("보여줄게", "에일리", "보여줄게 에일리"),
    ("헤어지지 못하는 여자, 떠나가지 못하는 남자", "리쌍", "헤어지지 못하는 여자 리쌍"),
    ("자니", "프라이머리", "자니 프라이머리"),
    ("양화대교", "Zion.T", "양화대교 Zion.T"),
    ("꺼내 먹어요", "Zion.T", "꺼내 먹어요 Zion.T"),
    ("TOMBOY", "혁오", "TOMBOY 혁오"),
    ("위잉위잉", "혁오", "위잉위잉 혁오"),
    ("고민중독", "QWER", "고민중독 QWER"),
    ("나는 아픈 건 딱 질색이니까", "(여자)아이들", "나는 아픈 건 딱 질색이니까 아이들"),
    ("밤양갱", "비비", "밤양갱 비비"),
    ("사랑하게 될 거야", "한로로", "사랑하게 될 거야 한로로"),
    ("주저하는 연인들을 위해", "잔나비", "주저하는 연인들을 위해 잔나비"),
    ("뜨거운 여름밤은 가고 남은 건 볼품없지만", "잔나비", "뜨거운 여름밤은 가고 잔나비"),
    ("오랜 날 오랜 밤", "AKMU", "오랜 날 오랜 밤 AKMU"),
    ("어떻게 이별까지 사랑하겠어, 널 사랑하는 거지", "AKMU", "어떻게 이별까지 사랑하겠어 AKMU"),
    ("200%", "AKMU", "200% AKMU"),
    ("그라데이션", "10CM", "그라데이션 10CM"),
    ("스토커", "10CM", "스토커 10CM"),
    ("아메리카노", "10CM", "아메리카노 10CM"),
    ("폰서트", "10CM", "폰서트 10CM"),
    ("우주를 줄게", "볼빨간사춘기", "우주를 줄게 볼빨간사춘기"),
    ("썸 탈꺼야", "볼빨간사춘기", "썸 탈꺼야 볼빨간사춘기"),
    ("질풍가도", "유정석", "질풍가도 유정석"),
    ("말달리자", "크라잉넛", "말달리자 크라잉넛"),
    ("낭만 고양이", "체리필터", "낭만 고양이 체리필터"),
    ("오리 날다", "체리필터", "오리 날다 체리필터"),
    ("아로하", "조정석", "아로하 조정석"),
    ("흔들리는 꽃들 속에서 네 샴푸향이 느껴진거야", "장범준", "흔들리는 꽃들 속에서 장범준"),
    ("사랑은 늘 도망가", "임영웅", "사랑은 늘 도망가 임영웅"),
    ("이제 나만 믿어요", "임영웅", "이제 나만 믿어요 임영웅"),
    ("취기를 빌려", "산들", "취기를 빌려 산들"),
    ("밤하늘의 별을", "경서", "밤하늘의 별을 경서"),
    ("신호등", "이무진", "신호등 이무진"),
    ("에피소드", "이무진", "에피소드 이무진"),
    ("헤어지자 말해요", "박재정", "헤어지자 말해요 박재정"),
    ("너의 번호를 누르고", "안녕", "너의 번호를 누르고 안녕"),
    ("미안해 미워해 사랑해", "Crush", "미안해 미워해 사랑해 Crush"),
    ("첫 만남은 계획대로 되지 않아", "TWS", "첫 만남은 계획대로 되지 않아 TWS"),
    ("Ditto", "NewJeans", "Ditto NewJeans"),
    ("Hype Boy", "NewJeans", "Hype Boy NewJeans"),
    ("Love wins all", "아이유", "Love wins all 아이유"),
    ("천상연", "이창섭", "천상연 이창섭"),
    ("비의 랩소디", "임재현", "비의 랩소디 임재현"),
    ("사랑했었다", "이홍기, 유회승", "사랑했었다 이홍기 유회승"),
    ("인연", "이선희", "인연 이선희"),
    ("그 중에 그대를 만나", "이선희", "그 중에 그대를 만나 이선희"),
]


def fetch_raw(url, referer="", retries=2):
    last_err = None
    req_headers = dict(HEADERS)
    if referer:
        req_headers["Referer"] = referer

    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=15) as res:
                return res.read()
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code == 429:
                raise
            time.sleep(1.0 * attempt)
        except Exception as e:
            last_err = e
            time.sleep(1.0 * attempt)
    raise last_err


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
        if len(line) >= 4 and not re.match(r"^[\(\[\{].*[\)\]\}]$", line):
            lines.append(line)

    if not lines:
        return ""

    candidates = [f"{lines[i]} {lines[i + 1]}" for i in range(len(lines) - 1)]
    if candidates:
        return candidates[len(candidates) // 3]
    return lines[0]


def fetch_lrclib_lyrics(title, artist, fallback_query):
    urls = [
        LRCLIB_SEARCH_URL.format(
            title=urllib.parse.quote(title),
            artist=urllib.parse.quote(artist)
        ),
        LRCLIB_QUERY_URL.format(query=urllib.parse.quote(fallback_query)),
    ]
    for url in urls:
        try:
            raw = fetch_raw(url, retries=1)
            items = json.loads(raw.decode("utf-8", errors="ignore"))
            if isinstance(items, list):
                for item in items:
                    plain = item.get("plainLyrics") or item.get("syncedLyrics") or ""
                    snippet = clean_lyrics_snippet(plain)
                    if snippet:
                        return f"lrc_{item.get('id', '')}", snippet
        except Exception:
            continue
    return None, ""


def fetch_bugs_lyrics(title, artist):
    query = urllib.parse.quote(f"{title} {artist}")
    search_html = fetch_raw(
        BUGS_SEARCH_URL.format(query=query),
        referer="https://music.bugs.co.kr/",
        retries=1
    ).decode("utf-8", errors="ignore")
    soup = BeautifulSoup(search_html, "html.parser")

    first_row = soup.select_one("table.list.trackList tbody tr[trackid]")
    if not first_row:
        return None, ""

    track_id = str(first_row.get("trackid") or "").strip()
    time.sleep(1.5)
    track_html = fetch_raw(
        BUGS_TRACK_URL.format(track_id=track_id),
        referer="https://music.bugs.co.kr/",
        retries=1
    ).decode("utf-8", errors="ignore")
    track_soup = BeautifulSoup(track_html, "html.parser")
    lyrics_box = track_soup.select_one("div.lyricsContainer xmp")
    if not lyrics_box:
        return track_id, ""

    return track_id, clean_lyrics_snippet(lyrics_box.get_text("\n").strip())


def load_cache_map():
    if not os.path.exists("songs.json"):
        return {}
    try:
        with open("songs.json", "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, list):
                return {}
            cache = {}
            for item in data:
                t = str(item.get("title") or "").strip().lower()
                a = str(item.get("artist") or "").strip().lower()
                if t and a and item.get("lyrics"):
                    cache[f"{t}::{a}"] = item
            return cache
    except Exception:
        return {}


def main():
    print("노래방 애창곡 100선 업데이트 시작...")
    cache_map = load_cache_map()
    songs = []
    bugs_calls = 0
    bugs_blocked = False

    for title, artist, q in KARAOKE_100:
        key = f"{title.lower()}::{artist.lower()}"
        if key in cache_map:
            cached = cache_map[key]
            cho_pattern, title_len = mask_title_hint(title)
            songs.append({
                "id": cached.get("id", f"song_{len(songs)+1}"),
                "title": title,
                "artist": artist,
                "lyrics": cached["lyrics"],
                "cho": cho_pattern,
                "title_len": title_len,
                "hint": f"가수: {artist} / 제목 길이: {title_len}자"
            })
            continue

        song_id, snippet = fetch_lrclib_lyrics(title, artist, q)
        if snippet:
            cho_pattern, title_len = mask_title_hint(title)
            songs.append({
                "id": song_id or f"lrc_{len(songs)+1}",
                "title": title,
                "artist": artist,
                "lyrics": snippet,
                "cho": cho_pattern,
                "title_len": title_len,
                "hint": f"가수: {artist} / 제목 길이: {title_len}자"
            })
            print(f"[LRCLIB 완료 ({len(songs)})] {title} - {artist}")
            time.sleep(0.25)
            continue

        if not bugs_blocked and bugs_calls < 15:
            try:
                bugs_calls += 1
                b_id, b_snippet = fetch_bugs_lyrics(title, artist)
                if b_snippet:
                    cho_pattern, title_len = mask_title_hint(title)
                    songs.append({
                        "id": f"bugs_{b_id or len(songs)+1}",
                        "title": title,
                        "artist": artist,
                        "lyrics": b_snippet,
                        "cho": cho_pattern,
                        "title_len": title_len,
                        "hint": f"가수: {artist} / 제목 길이: {title_len}자"
                    })
                    print(f"[Bugs 완료 ({len(songs)})] {title} - {artist}")
                time.sleep(2.0)
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    print("[Bugs 429 감지] 이후 벅스 조회 생략")
                    bugs_blocked = True
            except Exception:
                pass

    if len(songs) < 10:
        raise RuntimeError(f"수집된 곡 수가 너무 적습니다 ({len(songs)}곡). 기존 데이터를 보호합니다.")

    with open("songs.json", "w", encoding="utf-8") as f:
        json.dump(songs, f, ensure_ascii=False, indent=2)

    print(f"총 {len(songs)}곡 songs.json 저장 완료!")


if __name__ == "__main__":
    main()
