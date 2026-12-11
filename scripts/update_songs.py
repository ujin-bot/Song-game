import json
import os
import re
import time
import urllib.parse
import urllib.request
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}

TJ_URLS = [
    ("TJ TOP100", "https://www.tjmedia.com/chart/top100"),
    ("TJ HOT100", "https://www.tjmedia.com/chart/hot100"),
]

LRCLIB_SEARCH_URL = "https://lrclib.net/api/search?track_name={title}&artist_name={artist}"
LRCLIB_QUERY_URL = "https://lrclib.net/api/search?q={query}"
TARGET_COUNT = 200


def normalize_meta(text):
    text = re.sub(r"\s*\(.*?\)\s*", "", str(text or ""))
    text = re.sub(r"\s*\[.*?\]\s*", "", text)
    return text.strip()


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
        if len(line) >= 3 and not re.match(r"^[\(\[\{].*[\)\]\}]$", line):
            lines.append(line)

    if not lines:
        return ""

    candidates = [f"{lines[i]} {lines[i + 1]}" for i in range(len(lines) - 1)]
    if candidates:
        return candidates[len(candidates) // 3]
    return lines[0]


def scrape_tj_with_browser():
    tracks = []
    seen = set()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=HEADERS["User-Agent"],
            locale="ko-KR",
        )
        page = context.new_page()

        for label, url in TJ_URLS:
            try:
                print(f"[{label}] 브라우저 접속 중: {url}")
                page.goto(url, wait_until="networkidle", timeout=30000)
                page.wait_for_timeout(2500)

                html = page.content()
                soup = BeautifulSoup(html, "html.parser")

                count_before = len(tracks)
                rows = soup.select("table tbody tr, table tr, ul li")
                for row in rows:
                    cells = row.find_all(["td", "div", "p", "span"], recursive=False)
                    texts = [c.get_text(" ", strip=True) for c in cells if c.get_text(strip=True)]
                    if len(texts) < 3:
                        continue

                    if not any(t.isdigit() and 1 <= int(t) <= 100 for t in texts[:2]):
                        continue

                    raw_title = texts[-2]
                    raw_artist = texts[-1]
                    title = normalize_meta(raw_title)
                    artist = normalize_meta(raw_artist)

                    key = f"{title.lower()}::{artist.lower()}"
                    if title and artist and not title.isdigit() and key not in seen:
                        seen.add(key)
                        tracks.append((title, artist))

                print(f"[{label}] {len(tracks) - count_before}곡 추출 완료")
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
                        if snippet:
                            return f"lrc_{item.get('id', '')}", snippet
        except Exception:
            continue
    return None, ""


def load_cache():
    if not os.path.exists("songs.json"):
        return [], {}
    try:
        with open("songs.json", "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, list):
                return [], {}
            cache_map = {}
            for item in data:
                t = normalize_meta(item.get("title")).lower()
                a = normalize_meta(item.get("artist")).lower()
                if t and a and item.get("lyrics"):
                    cache_map[f"{t}::{a}"] = item
            return data, cache_map
    except Exception:
        return [], {}


def main():
    print("TJ 노래방 인기차트(TOP100 + HOT100) 브라우저 수집 시작...")
    existing_list, cache_map = load_cache()
    tj_tracks = scrape_tj_with_browser()
    print(f"총 {len(tj_tracks)}곡 TJ 차트 후보 확보")

    songs = []
    used_keys = set()

    for title, artist in tj_tracks:
        if len(songs) >= TARGET_COUNT:
            break

        key = f"{title.lower()}::{artist.lower()}"
        if key in used_keys:
            continue

        if key in cache_map:
            cached = cache_map[key]
            cho_pattern, title_len = mask_title_hint(title)
            songs.append({
                "id": cached.get("id", f"tj_{len(songs)+1}"),
                "title": title,
                "artist": artist,
                "lyrics": cached["lyrics"],
                "cho": cho_pattern,
                "title_len": title_len,
                "hint": f"가수: {artist} / 제목 길이: {title_len}자"
            })
            used_keys.add(key)
            continue

        lrc_id, snippet = fetch_lrclib_lyrics(title, artist)
        if snippet:
            cho_pattern, title_len = mask_title_hint(title)
            songs.append({
                "id": lrc_id or f"tj_{len(songs)+1}",
                "title": title,
                "artist": artist,
                "lyrics": snippet,
                "cho": cho_pattern,
                "title_len": title_len,
                "hint": f"가수: {artist} / 제목 길이: {title_len}자"
            })
            used_keys.add(key)
            print(f"[가사 매칭 ({len(songs)})] {title} - {artist}")
            time.sleep(0.15)

    for old_item in existing_list:
        if len(songs) >= TARGET_COUNT:
            break
        ot = normalize_meta(old_item.get("title"))
        oa = normalize_meta(old_item.get("artist"))
        okey = f"{ot.lower()}::{oa.lower()}"
        if ot and okey not in used_keys:
            used_keys.add(okey)
            songs.append(old_item)

    if len(songs) < 10:
        raise RuntimeError(f"수집된 곡 수가 너무 적습니다 ({len(songs)}곡). 기존 데이터를 보호합니다.")

    with open("songs.json", "w", encoding="utf-8") as f:
        json.dump(songs, f, ensure_ascii=False, indent=2)

    print(f"최종 {len(songs)}곡 songs.json 저장 완료!")


if __name__ == "__main__":
    main()