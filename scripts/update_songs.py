import json
import re
import time
import urllib.parse
import urllib.request
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Referer": "https://music.bugs.co.kr/",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}

BUGS_CHART_URL = "https://music.bugs.co.kr/chart/track/day/total"
BUGS_SEARCH_URL = "https://music.bugs.co.kr/search/track?q={query}"
BUGS_TRACK_URL = "https://music.bugs.co.kr/track/{track_id}"

# 대중적으로 잘 알려진 발라드·밴드·R&B·감성곡 중심 검색 키워드
POPULAR_QUERIES = [
    "성시경 발라드",
    "폴킴",
    "10CM",
    "멜로망스",
    "잔나비",
    "데이식스",
    "악뮤",
    "이무진",
    "태연",
    "아이유",
    "박효신",
    "임영웅",
]


def fetch_html(url, retries=3):
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20) as res:
                return res.read().decode("utf-8", errors="ignore")
        except Exception as e:
            last_err = e
            time.sleep(1.5 * attempt)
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


def fetch_track_lyrics(track_id):
    html = fetch_html(BUGS_TRACK_URL.format(track_id=track_id))
    soup = BeautifulSoup(html, "html.parser")
    lyrics_box = soup.select_one("div.lyricsContainer xmp")
    if not lyrics_box:
        return ""
    return lyrics_box.get_text("\n").strip()


def collect_candidates():
    candidates = []
    seen_ids = set()

    # 1. 대중 아티스트/발라드/밴드 검색 결과 우선 수집
    for q in POPULAR_QUERIES:
        try:
            encoded = urllib.parse.quote(q)
            html = fetch_html(BUGS_SEARCH_URL.format(query=encoded))
            soup = BeautifulSoup(html, "html.parser")
            for row in soup.select("table.list.trackList tbody tr[trackid]")[:5]:
                track_id = str(row.get("trackid") or "").strip()
                title_el = row.select_one("p.title a")
                artist_el = row.select_one("p.artist a")
                if not track_id or not title_el or not artist_el or track_id in seen_ids:
                    continue
                seen_ids.add(track_id)
                title = re.sub(r"\s*\(.*?\)\s*", "", title_el.get_text(strip=True)).strip()
                artist = artist_el.get_text(strip=True)
                if title and artist:
                    candidates.append((track_id, title, artist))
            time.sleep(0.5)
        except Exception as e:
            print(f"[검색 건너뜀] {q} ({e})")

    # 2. 일간 차트 곡 일부 추가
    try:
        chart_html = fetch_html(BUGS_CHART_URL)
        chart_soup = BeautifulSoup(chart_html, "html.parser")
        for row in chart_soup.select("table.list.trackList tbody tr[trackid]")[:40]:
            track_id = str(row.get("trackid") or "").strip()
            title_el = row.select_one("p.title a")
            artist_el = row.select_one("p.artist a")
            if not track_id or not title_el or not artist_el or track_id in seen_ids:
                continue
            seen_ids.add(track_id)
            title = re.sub(r"\s*\(.*?\)\s*", "", title_el.get_text(strip=True)).strip()
            artist = artist_el.get_text(strip=True)
            if title and artist:
                candidates.append((track_id, title, artist))
    except Exception as e:
        print(f"[차트 건너뜀] ({e})")

    return candidates


def main():
    print("대중곡 + 차트 후보 수집 시작...")
    candidates = collect_candidates()
    print(f"후보 {len(candidates)}곡 확보")

    songs = []
    for track_id, title, artist in candidates:
        if len(songs) >= 50:
            break
        try:
            raw_lyrics = fetch_track_lyrics(track_id)
            snippet = clean_lyrics_snippet(raw_lyrics)
            if not snippet:
                continue

            cho_pattern, title_len = mask_title_hint(title)
            songs.append({
                "id": f"pop_{track_id}",
                "title": title,
                "artist": artist,
                "lyrics": snippet,
                "cho": cho_pattern,
                "title_len": title_len,
                "hint": f"가수: {artist} / 제목 길이: {title_len}자"
            })
            print(f"[수집 완료] {title} - {artist}")
            time.sleep(0.6)
        except Exception as e:
            print(f"[건너뜀] {title} ({e})")

    if len(songs) < 10:
        raise RuntimeError(f"수집된 곡 수가 너무 적습니다 ({len(songs)}곡). 기존 데이터를 보호합니다.")

    with open("songs.json", "w", encoding="utf-8") as f:
        json.dump(songs, f, ensure_ascii=False, indent=2)

    print(f"총 {len(songs)}곡 songs.json 업데이트 완료!")


if __name__ == "__main__":
    main()