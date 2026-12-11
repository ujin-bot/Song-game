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

TJ_POPULAR_URL = "https://www.tjmedia.com/tjsong/song_monthPopular.asp"
LRCLIB_SEARCH_URL = "https://lrclib.net/api/search?track_name={title}&artist_name={artist}"
BUGS_SEARCH_URL = "https://music.bugs.co.kr/search/track?q={query}"
BUGS_TRACK_URL = "https://music.bugs.co.kr/track/{track_id}"

TARGET_COUNT = 100
MAX_BUGS_FETCH_PER_RUN = 12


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
            time.sleep(1.5 * attempt)
        except Exception as e:
            last_err = e
            time.sleep(1.5 * attempt)
    raise last_err


def decode_html(raw_bytes):
    for enc in ("utf-8", "euc-kr", "cp949"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="ignore")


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


def fetch_tj_chart(limit=100):
    tracks = []
    seen = set()
    try:
        html = decode_html(fetch_raw(TJ_POPULAR_URL, referer="https://www.tjmedia.com/"))
        soup = BeautifulSoup(html, "html.parser")

        rows = soup.select("table.board_type1 tbody tr") or soup.select("table tr")
        for tr in rows:
            tds = tr.find_all("td")
            if len(tds) < 4:
                continue
            texts = [td.get_text(" ", strip=True) for td in tds]
            if not texts[0].isdigit():
                continue

            raw_title = texts[2]
            raw_artist = texts[3]
            clean_title = re.sub(r"\s*\(.*?\)\s*", "", raw_title).strip() or raw_title
            clean_artist = re.sub(r"\s*\(.*?\)\s*", "", raw_artist).strip() or raw_artist

            key = f"{clean_title.lower()}::{clean_artist.lower()}"
            if clean_title and clean_artist and key not in seen:
                seen.add(key)
                tracks.append((clean_title, clean_artist))
                if len(tracks) >= limit:
                    break
    except Exception as e:
        print(f"[TJ 차트 조회 실패] {e}")
    return tracks


def fetch_lrclib_lyrics(title, artist):
    try:
        url = LRCLIB_SEARCH_URL.format(
            title=urllib.parse.quote(title),
            artist=urllib.parse.quote(artist)
        )
        raw = fetch_raw(url, retries=1)
        items = json.loads(raw.decode("utf-8", errors="ignore"))
        if isinstance(items, list):
            for item in items:
                plain = item.get("plainLyrics") or item.get("syncedLyrics") or ""
                snippet = clean_lyrics_snippet(plain)
                if snippet:
                    return f"lrc_{item.get('id', '')}", snippet
    except Exception:
        pass
    return None, ""


def fetch_bugs_lyrics(title, artist):
    query = urllib.parse.quote(f"{title} {artist}")
    search_html = decode_html(fetch_raw(BUGS_SEARCH_URL.format(query=query), referer="https://music.bugs.co.kr/", retries=1))
    soup = BeautifulSoup(search_html, "html.parser")

    first_row = soup.select_one("table.list.trackList tbody tr[trackid]")
    if not first_row:
        return None, ""

    track_id = str(first_row.get("trackid") or "").strip()
    time.sleep(1.5)
    track_html = decode_html(fetch_raw(BUGS_TRACK_URL.format(track_id=track_id), referer="https://music.bugs.co.kr/", retries=1))
    track_soup = BeautifulSoup(track_html, "html.parser")
    lyrics_box = track_soup.select_one("div.lyricsContainer xmp")
    if not lyrics_box:
        return track_id, ""

    return track_id, clean_lyrics_snippet(lyrics_box.get_text("\n").strip())


def load_existing_songs():
    if not os.path.exists("songs.json"):
        return [], {}
    try:
        with open("songs.json", "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, list):
                return [], {}
            cache_map = {}
            for item in data:
                t = str(item.get("title") or "").strip().lower()
                a = str(item.get("artist") or "").strip().lower()
                if t and a and item.get("lyrics"):
                    cache_map[f"{t}::{a}"] = item
            return data, cache_map
    except Exception:
        return [], {}


def main():
    print("자동 노래방 차트 업데이트 시작...")
    existing_list, cache_map = load_existing_songs()
    tj_tracks = fetch_tj_chart(limit=TARGET_COUNT)
    print(f"TJ 노래방 차트 추출: {len(tj_tracks)}곡")

    songs = []
    used_keys = set()
    bugs_calls = 0
    bugs_blocked = False

    for title, artist in tj_tracks:
        if len(songs) >= TARGET_COUNT:
            break
        key = f"{title.lower()}::{artist.lower()}"
        if key in used_keys:
            continue

        # 1) 기존 songs.json 캐시 재사용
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

        # 2) 해외 차단 없는 LRCLIB 가사 우선 조회
        song_id, snippet = fetch_lrclib_lyrics(title, artist)
        if snippet:
            cho_pattern, title_len = mask_title_hint(title)
            songs.append({
                "id": song_id or f"tj_{len(songs)+1}",
                "title": title,
                "artist": artist,
                "lyrics": snippet,
                "cho": cho_pattern,
                "title_len": title_len,
                "hint": f"가수: {artist} / 제목 길이: {title_len}자"
            })
            used_keys.add(key)
            print(f"[LRCLIB 수집] {title} - {artist}")
            time.sleep(0.3)
            continue

        # 3) 없을 때만 벅스 소량 조회 (429 발생 시 즉시 중단해 차단 악화 방지)
        if not bugs_blocked and bugs_calls < MAX_BUGS_FETCH_PER_RUN:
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
                    used_keys.add(key)
                    print(f"[Bugs 수집 ({bugs_calls}/{MAX_BUGS_FETCH_PER_RUN})] {title} - {artist}")
                time.sleep(2.5)
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    print("[Bugs 429 감지] 이번 실행에서는 벅스 조회를 중단하고 기존 캐시로 보충합니다.")
                    bugs_blocked = True
            except Exception as e:
                print(f"[Bugs 건너뜀] {title} ({e})")

    # 100곡이 아직 다 안 찼다면 기존 songs.json의 곡으로 빈자리 보충
    for old_item in existing_list:
        if len(songs) >= TARGET_COUNT:
            break
        ot = str(old_item.get("title") or "").strip()
        oa = str(old_item.get("artist") or "").strip()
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