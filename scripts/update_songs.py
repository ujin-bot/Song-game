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
    "Referer": "https://music.bugs.co.kr/",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}

BUGS_SEARCH_URL = "https://music.bugs.co.kr/search/track?q={query}"
BUGS_TRACK_URL = "https://music.bugs.co.kr/track/{track_id}"

# 노래방 인기 애창곡·대중가요 100곡 (제목, 가수)
KARAOKE_POPULAR_SONGS = [
    ("응급실", "izi"),
    ("소주 한 잔", "임창정"),
    ("가시", "버즈"),
    ("겁쟁이", "버즈"),
    ("남자를 몰라", "버즈"),
    ("체념", "빅마마"),
    ("보고 싶다", "김범수"),
    ("끝사랑", "김범수"),
    ("야생화", "박효신"),
    ("눈의 꽃", "박효신"),
    ("좋은 날", "아이유"),
    ("밤편지", "아이유"),
    ("너의 의미", "아이유"),
    ("금요일에 만나요", "아이유"),
    ("사랑을 했다", "iKON"),
    ("벚꽃 엔딩", "버스커 버스커"),
    ("여수 밤바다", "버스커 버스커"),
    ("처음엔 사랑이란게", "버스커 버스커"),
    ("모든 날, 모든 순간", "폴킴"),
    ("너를 만나", "폴킴"),
    ("비도 오고 그래서", "헤이즈"),
    ("좋니", "윤종신"),
    ("오르막길", "윤종신"),
    ("취중진담", "전람회"),
    ("기억의 습작", "전람회"),
    ("사랑했나봐", "윤도현"),
    ("나는 나비", "YB"),
    ("흰수염고래", "YB"),
    ("잊을게", "YB"),
    ("천년의 사랑", "박완규"),
    ("Tears", "소찬휘"),
    ("멍", "김현정"),
    ("사랑의 배터리", "홍진영"),
    ("아모르 파티", "김연자"),
    ("붉은 노을", "이문세"),
    ("옛사랑", "이문세"),
    ("소녀", "이문세"),
    ("거리에서", "성시경"),
    ("너의 모든 순간", "성시경"),
    ("희재", "성시경"),
    ("좋을텐데", "성시경"),
    ("어디에도", "엠씨더맥스"),
    ("잠시만 안녕", "엠씨더맥스"),
    ("행복하지 말아요", "엠씨더맥스"),
    ("그대가 분다", "엠씨더맥스"),
    ("발걸음", "에메랄드 캐슬"),
    ("고해", "임재범"),
    ("너를 위해", "임재범"),
    ("비상", "임재범"),
    ("사랑Two", "윤도현"),
    ("한 페이지가 될 수 있게", "DAY6"),
    ("예뻤어", "DAY6"),
    ("Welcome to the Show", "DAY6"),
    ("사건의 지평선", "윤하"),
    ("비밀번호 486", "윤하"),
    ("기다리다", "윤하"),
    ("혜성", "윤하"),
    ("첫눈처럼 너에게 가겠다", "에일리"),
    ("보여줄게", "에일리"),
    ("헤어지지 못하는 여자, 떠나가지 못하는 남자", "리쌍"),
    ("광대", "리쌍"),
    ("자니", "프라이머리"),
    ("씨스루", "프라이머리"),
    ("양화대교", "Zion.T"),
    ("꺼내 먹어요", "Zion.T"),
    ("No Make Up", "Zion.T"),
    ("TOMBOY", "혁오"),
    ("위잉위잉", "혁오"),
    ("와리가리", "혁오"),
    ("고민중독", "QWER"),
    ("나는 아픈 건 딱 질색이니까", "(여자)아이들"),
    ("밤양갱", "비비"),
    ("사랑하게 될 거야", "한로로"),
    ("입춘", "한로로"),
    ("주저하는 연인들을 위해", "잔나비"),
    ("뜨거운 여름밤은 가고 남은 건 볼품없지만", "잔나비"),
    ("오랜 날 오랜 밤", "AKMU"),
    ("어떻게 이별까지 사랑하겠어, 널 사랑하는 거지", "AKMU"),
    ("200%", "AKMU"),
    ("Give Love", "AKMU"),
    ("그라데이션", "10CM"),
    ("스토커", "10CM"),
    ("아메리카노", "10CM"),
    ("폰서트", "10CM"),
    ("사랑은 은하수 다방에서", "10CM"),
    ("오늘 취하면", "SURAN"),
    ("우주를 줄게", "볼빨간사춘기"),
    ("썸 탈꺼야", "볼빨간사춘기"),
    ("여행", "볼빨간사춘기"),
    ("나에게로 떠나는 여행", "버즈"),
    ("Monologue", "버즈"),
    ("활주", "버즈"),
    ("질풍가도", "유정석"),
    ("쾌지나 칭칭나네", "크라잉넛"),
    ("말달리자", "크라잉넛"),
    ("밤이 깊었네", "크라잉넛"),
    ("낭만 고양이", "체리필터"),
    ("오리 날다", "체리필터"),
    ("해에게서 소년에게", "넥스트"),
    ("아로하", "조정석"),
    ("흔들리는 꽃들 속에서 네 샴푸향이 느껴진거야", "장범준"),
]


def fetch_html(url, retries=3):
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20) as res:
                return res.read().decode("utf-8", errors="ignore")
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code == 429:
                wait_sec = 8 * (2 ** (attempt - 1))
                print(f"[429 제한] {wait_sec}초 대기 후 재시도 ({attempt}/{retries})...")
                time.sleep(wait_sec)
            else:
                time.sleep(2.0 * attempt)
        except Exception as e:
            last_err = e
            time.sleep(2.0 * attempt)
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
    lines = [line.strip() for line in raw_lyrics.splitlines() if line.strip()]
    filtered = [
        line for line in lines
        if len(line) >= 3 and not re.match(r"^[\(\[\{].*[\)\]\}]$", line)
    ]
    if not filtered:
        return ""

    candidates = []
    for i in range(len(filtered) - 1):
        candidates.append(f"{filtered[i]} {filtered[i + 1]}")

    if candidates:
        return candidates[len(candidates) // 3]
    if len(filtered) >= 2:
        return f"{filtered[0]} {filtered[1]}"
    return filtered[0]


def load_existing_map():
    if not os.path.exists("songs.json"):
        return {}
    try:
        with open("songs.json", "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, list):
                return {}
            result = {}
            for item in data:
                t = str(item.get("title") or "").strip().lower()
                a = str(item.get("artist") or "").strip().lower()
                if t and a and item.get("lyrics"):
                    result[f"{t}::{a}"] = item
            return result
    except Exception:
        return {}


def search_bugs_lyrics(title, artist):
    query = urllib.parse.quote(f"{title} {artist}")
    search_html = fetch_html(BUGS_SEARCH_URL.format(query=query))
    soup = BeautifulSoup(search_html, "html.parser")

    first_row = soup.select_one("table.list.trackList tbody tr[trackid]")
    if not first_row:
        return None, ""

    track_id = str(first_row.get("trackid") or "").strip()
    time.sleep(1.2)
    track_html = fetch_html(BUGS_TRACK_URL.format(track_id=track_id))
    track_soup = BeautifulSoup(track_html, "html.parser")
    lyrics_box = track_soup.select_one("div.lyricsContainer xmp")
    if not lyrics_box:
        return track_id, ""

    return track_id, lyrics_box.get_text("\n").strip()


def main():
    print("노래방 인기 애창곡 100선 업데이트 시작...")
    existing_map = load_existing_map()
    songs = []

    for title, artist in KARAOKE_POPULAR_SONGS:
        key = f"{title.lower()}::{artist.lower()}"
        if key in existing_map:
            cached = existing_map[key]
            cho_pattern, title_len = mask_title_hint(title)
            songs.append({
                "id": cached.get("id", f"karaoke_{len(songs)+1}"),
                "title": title,
                "artist": artist,
                "lyrics": cached["lyrics"],
                "cho": cho_pattern,
                "title_len": title_len,
                "hint": f"가수: {artist} / 제목 길이: {title_len}자"
            })
            print(f"[캐시 재사용 ({len(songs)})] {title} - {artist}")
            continue

        try:
            track_id, raw_lyrics = search_bugs_lyrics(title, artist)
            snippet = clean_lyrics_snippet(raw_lyrics)
            if not snippet:
                print(f"[가사 없음] {title} - {artist}")
                time.sleep(1.5)
                continue

            cho_pattern, title_len = mask_title_hint(title)
            songs.append({
                "id": f"bugs_{track_id or len(songs)+1}",
                "title": title,
                "artist": artist,
                "lyrics": snippet,
                "cho": cho_pattern,
                "title_len": title_len,
                "hint": f"가수: {artist} / 제목 길이: {title_len}자"
            })
            print(f"[수집 완료 ({len(songs)})] {title} - {artist}")
            time.sleep(1.8)
        except Exception as e:
            print(f"[건너뜀] {title} - {artist} ({e})")
            time.sleep(2.5)

    if len(songs) < 10:
        raise RuntimeError(f"수집된 곡 수가 너무 적습니다 ({len(songs)}곡). 기존 데이터를 보호합니다.")

    with open("songs.json", "w", encoding="utf-8") as f:
        json.dump(songs, f, ensure_ascii=False, indent=2)

    print(f"총 {len(songs)}곡 노래방 애창곡 기반 songs.json 업데이트 완료!")


if __name__ == "__main__":
    main()