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

TARGET_SONG_COUNT = 100
BUGS_SEARCH_URL = "https://music.bugs.co.kr/search/track?q={query}"
BUGS_TRACK_URL = "https://music.bugs.co.kr/track/{track_id}"

KARAOKE_QUERIES = [
    "노래방 발라드",
    "노래방 인기곡",
    "남자 노래방 애창곡",
    "여자 노래방 애창곡",
    "밴드 노래방",
    "OST 발라드",
    "이별 발라드",
    "추억의 노래방",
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
                wait_sec = 6 * (2 ** (attempt - 1))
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


def fetch_track_lyrics(track_id):
    html = fetch_html(BUGS_TRACK_URL.format(track_id=track_id))
    soup = BeautifulSoup(html, "html.parser")
    lyrics_box = soup.select_one("div.lyricsContainer xmp")
    if not lyrics_box:
        return ""
    return lyrics_box.get_text("\n").strip()


def load_existing_songs():
    if not os.path.exists("songs.json"):
        return []
    try:
        with open("songs.json", "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def collect_candidate_tracks():
    candidates = []
    seen_ids = set()
    seen_titles = set()

    for q in KARAOKE_QUERIES:
        try:
            url = BUGS_SEARCH_URL.format(query=urllib.parse.quote(q))
            html = fetch_html(url)
            soup = BeautifulSoup(html, "html.parser")
            rows = soup.select("table.list.trackList tbody tr[trackid]")

            for row in rows[:20]:
                track_id = str(row.get("trackid") or "").strip()
                title_el = row.select_one("p.title a")
                artist_el = row.select_one("p.artist a")
                if not track_id or not title_el or not artist_el:
                    continue

                raw_title = title_el.get_text(strip=True)
                artist = artist_el.get_text(strip=True)
                clean_title = re.sub(r"\s*\(.*?\)\s*", "", raw_title).strip() or raw_title

                norm_key = f"{clean_title.lower()}::{artist.lower()}"
                if track_id in seen_ids or norm_key in seen_titles:
                    continue

                seen_ids.add(track_id)
                seen_titles.add(norm_key)
                candidates.append((track_id, clean_title, artist))
            time.sleep(2.0)
        except Exception as e:
            print(f"[검색 건너뜀] {q} ({e})")
            time.sleep(3.0)

    return candidates


def main():
    print(f"노래방 애창/대중곡 후보 수집 시작 (목표 {TARGET_SONG_COUNT}곡)...")
    existing_songs = load_existing_songs()
    candidates = collect_candidate_tracks()
    print(f"후보 곡 {len(candidates)}곡 확보")

    songs = []
    used_keys = set()

    for track_id, title, artist in candidates:
        if len(songs) >= TARGET_SONG_COUNT:
            break
        try:
            raw_lyrics = fetch_track_lyrics(track_id)
            snippet = clean_lyrics_snippet(raw_lyrics)
            if not snippet:
                continue

            norm_key = f"{title.lower()}::{artist.lower()}"
            if norm_key in used_keys:
                continue
            used_keys.add(norm_key)

            cho_pattern, title_len = mask_title_hint(title)
            songs.append({
                "id": f"bugs_{track_id}",
                "title": title,
                "artist": artist,
                "lyrics": snippet,
                "cho": cho_pattern,
                "title_len": title_len,
                "hint": f"가수: {artist} / 제목 길이: {title_len}자"
            })
            print(f"[수집 완료 ({len(songs)}/{TARGET_SONG_COUNT})] {title} - {artist}")
            time.sleep(1.5)
        except Exception as e:
            print(f"[건너뜀] {title} - {artist} ({e})")
            time.sleep(2.0)

    # 새 수집이 100곡에 못 미치면 기존 songs.json에서 중복 없이 보충
    if len(songs) < TARGET_SONG_COUNT and existing_songs:
        for old_song in existing_songs:
            if len(songs) >= TARGET_SONG_COUNT:
                break
            old_title = str(old_song.get("title") or "").strip()
            old_artist = str(old_song.get("artist") or "").strip()
            norm_key = f"{old_title.lower()}::{old_artist.lower()}"
            if not old_title or norm_key in used_keys:
                continue
            used_keys.add(norm_key)
            songs.append(old_song)

    if len(songs) < 10:
        raise RuntimeError(f"수집된 곡 수가 너무 적습니다 ({len(songs)}곡). 기존 데이터를 보호합니다.")

    with open("songs.json", "w", encoding="utf-8") as f:
        json.dump(songs, f, ensure_ascii=False, indent=2)

    print(f"총 {len(songs)}곡 songs.json 업데이트 완료!")


if __name__ == "__main__":
    main()