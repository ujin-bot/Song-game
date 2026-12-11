import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}

TJ_TOP100_URL = "https://www.tjmedia.com/chart/top100"
TJ_HOT100_URL = "https://www.tjmedia.com/chart/hot100"
KY_POPULAR_URL = "https://kysing.kr/popular/"

LRCLIB_SEARCH_URL = "https://lrclib.net/api/search?track_name={title}&artist_name={artist}"
LRCLIB_QUERY_URL = "https://lrclib.net/api/search?q={query}"
BUGS_SEARCH_URL = "https://music.bugs.co.kr/search/track?q={query}"
BUGS_TRACK_URL = "https://music.bugs.co.kr/track/{track_id}"

TARGET_COUNT = 200
MAX_BUGS_CALLS = 15


def fetch_raw(url, referer="", retries=2):
    last_err = None
    req_headers = dict(HEADERS)
    if referer:
        req_headers["Referer"] = referer

    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=20) as res:
                return res.read()
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code == 429:
                raise
            time.sleep(1.2 * attempt)
        except Exception as e:
            last_err = e
            time.sleep(1.2 * attempt)
    raise last_err


def decode_html(raw_bytes):
    for enc in ("utf-8", "euc-kr", "cp949"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="ignore")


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
        if len(line) >= 4 and not re.match(r"^[\(\[\{].*[\)\]\}]$", line):
            lines.append(line)

    if not lines:
        return ""

    candidates = [f"{lines[i]} {lines[i + 1]}" for i in range(len(lines) - 1)]
    if candidates:
        return candidates[len(candidates) // 3]
    return lines[0]


def fetch_tj_chart(url, label):
    tracks = []
    try:
        html = decode_html(fetch_raw(url, referer="https://www.tjmedia.com/"))
        soup = BeautifulSoup(html, "html.parser")

        # 리뉴얼된 TJ 차트 테이블/리스트 파싱
        for tr in soup.select("table tr"):
            tds = tr.find_all("td")
            if len(tds) < 4:
                continue
            texts = [td.get_text(" ", strip=True) for td in tds]
            # 순위(숫자)와 곡번호(숫자)가 포함된 행 추출
            if not any(t.isdigit() for t in texts[:2]):
                continue

            # 보통 [순위, 곡번호, 제목, 가수] 또는 [순위, 앨범/곡번호, 제목, 가수]
            raw_title = texts[-2] if len(texts) >= 4 else texts[2]
            raw_artist = texts[-1] if len(texts) >= 4 else texts[3]

            # 제목/가수 셀 안에 부가 텍스트가 섞인 경우 첫 줄/핵심 텍스트 추출
            title_el = tds[-2].select_one("a, p, strong, span")
            artist_el = tds[-1].select_one("a, p, span")
            if title_el and title_el.get_text(strip=True):
                raw_title = title_el.get_text(" ", strip=True)
            if artist_el and artist_el.get_text(strip=True):
                raw_artist = artist_el.get_text(" ", strip=True)

            title = normalize_meta(raw_title)
            artist = normalize_meta(raw_artist)
            if title and artist and not title.isdigit():
                tracks.append((title, artist, ""))
    except Exception as e:
        print(f"[{label} 수집 오류] {e}")

    print(f"[{label}] {len(tracks)}곡 추출")
    return tracks


def fetch_ky_chart():
    tracks = []
    try:
        html = decode_html(fetch_raw(KY_POPULAR_URL, referer="https://kysing.kr/"))
        soup = BeautifulSoup(html, "html.parser")

        for item in soup.select("ul.popular_chart_list > li, .popular_chart_list li, table tr"):
            title_el = item.select_one(".tit, .song_tit, td.tit")
            artist_el = item.select_one(".singer, .artist, td.singer")
            if not title_el or not artist_el:
                continue

            title = normalize_meta(title_el.get_text(" ", strip=True))
            artist = normalize_meta(artist_el.get_text(" ", strip=True))
            # 금영 인기차트 팝업/상세 영역에 가사 일부가 포함된 경우 함께 추출
            lyrics_el = item.select_one(".lyrics, .lyric, .lyrics_box, p.txt")
            embedded_lyrics = clean_lyrics_snippet(lyrics_el.get_text("\n")) if lyrics_el else ""

            if title and artist:
                tracks.append((title, artist, embedded_lyrics))
    except Exception as e:
        print(f"[금영 인기차트 수집 오류] {e}")

    print(f"[금영 인기차트] {len(tracks)}곡 추출")
    return tracks


def fetch_lrclib_lyrics(title, artist):
    urls = [
        LRCLIB_SEARCH_URL.format(
            title=urllib.parse.quote(title),
            artist=urllib.parse.quote(artist)
        ),
        LRCLIB_QUERY_URL.format(query=urllib.parse.quote(f"{title} {artist}")),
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
    search_html = decode_html(
        fetch_raw(BUGS_SEARCH_URL.format(query=query), referer="https://music.bugs.co.kr/", retries=1)
    )
    soup = BeautifulSoup(search_html, "html.parser")

    first_row = soup.select_one("table.list.trackList tbody tr[trackid]")
    if not first_row:
        return None, ""

    track_id = str(first_row.get("trackid") or "").strip()
    time.sleep(1.5)
    track_html = decode_html(
        fetch_raw(BUGS_TRACK_URL.format(track_id=track_id), referer="https://music.bugs.co.kr/", retries=1)
    )
    track_soup = BeautifulSoup(track_html, "html.parser")
    lyrics_box = track_soup.select_one("div.lyricsContainer xmp")
    if not lyrics_box:
        return track_id, ""

    return track_id, clean_lyrics_snippet(lyrics_box.get_text("\n").strip())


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
    print("노래방 인기차트 200곡 자동 수집 시작...")
    existing_list, cache_map = load_cache()

    # 1. TJ TOP100 + TJ HOT100 + 금영 인기차트 순위 통합 (중복 제거)
    raw_pool = []
    raw_pool.extend(fetch_tj_chart(TJ_TOP100_URL, "TJ TOP100"))
    raw_pool.extend(fetch_tj_chart(TJ_HOT100_URL, "TJ HOT100"))
    raw_pool.extend(fetch_ky_chart())

    merged_candidates = []
    seen_pool = set()
    for title, artist, embedded_lyrics in raw_pool:
        key = f"{title.lower()}::{artist.lower()}"
        if key not in seen_pool:
            seen_pool.add(key)
            merged_candidates.append((title, artist, embedded_lyrics))

    print(f"중복 제거 후 노래방 차트 후보 총 {len(merged_candidates)}곡")

    songs = []
    used_keys = set()
    bugs_calls = 0
    bugs_blocked = False

    for title, artist, embedded_lyrics in merged_candidates:
        if len(songs) >= TARGET_COUNT:
            break

        key = f"{title.lower()}::{artist.lower()}"
        if key in used_keys:
            continue

        # A) 기존 캐시 재사용
        if key in cache_map:
            cached = cache_map[key]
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
            used_keys.add(key)
            continue

        # B) 금영 차트 내장 가사 우선 사용
        if embedded_lyrics:
            cho_pattern, title_len = mask_title_hint(title)
            songs.append({
                "id": f"ky_{len(songs)+1}",
                "title": title,
                "artist": artist,
                "lyrics": embedded_lyrics,
                "cho": cho_pattern,
                "title_len": title_len,
                "hint": f"가수: {artist} / 제목 길이: {title_len}자"
            })
            used_keys.add(key)
            print(f"[금영 가사 수집 ({len(songs)})] {title} - {artist}")
            continue

        # C) 해외 차단 없는 LRCLIB 가사 수집
        lrc_id, lrc_snippet = fetch_lrclib_lyrics(title, artist)
        if lrc_snippet:
            cho_pattern, title_len = mask_title_hint(title)
            songs.append({
                "id": lrc_id or f"lrc_{len(songs)+1}",
                "title": title,
                "artist": artist,
                "lyrics": lrc_snippet,
                "cho": cho_pattern,
                "title_len": title_len,
                "hint": f"가수: {artist} / 제목 길이: {title_len}자"
            })
            used_keys.add(key)
            print(f"[LRCLIB 수집 ({len(songs)})] {title} - {artist}")
            time.sleep(0.2)
            continue

        # D) 없을 때만 벅스 소량 조회
        if not bugs_blocked and bugs_calls < MAX_BUGS_CALLS:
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
                    print(f"[Bugs 수집 ({len(songs)})] {title} - {artist}")
                time.sleep(2.0)
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    print("[Bugs 429 감지] 이번 실행에서 벅스 추가 조회 생략")
                    bugs_blocked = True
            except Exception:
                pass

    # 아직 200곡 미만이면 기존 songs.json 곡으로 빈자리 보충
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

    print(f"최종 {len(songs)}곡 songs.json 업데이트 완료!")


if __name__ == "__main__":
    main()