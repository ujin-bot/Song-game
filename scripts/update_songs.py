import json
import re
import time
import urllib.parse
import urllib.request
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}

TJ_POPULAR_URL = "https://www.tjmedia.com/tjsong/song_monthPopular.asp"
BUGS_SEARCH_URL = "https://music.bugs.co.kr/search/track?q={query}"
BUGS_TRACK_URL = "https://music.bugs.co.kr/track/{track_id}"


def fetch_html(url, referer="https://music.bugs.co.kr/", retries=3):
    last_err = None
    req_headers = dict(HEADERS)
    if referer:
        req_headers["Referer"] = referer

    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=20) as res:
                raw = res.read()
                for enc in ("utf-8", "euc-kr", "cp949"):
                    try:
                        return raw.decode(enc)
                    except UnicodeDecodeError:
                        continue
                return raw.decode("utf-8", errors="ignore")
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


def fetch_tj_chart(limit=80):
    html = fetch_html(TJ_POPULAR_URL, referer="https://www.tjmedia.com/")
    soup = BeautifulSoup(html, "html.parser")
    tracks = []
    seen = set()

    for tr in soup.select("table tr"):
        tds = tr.find_all("td")
        if len(tds) < 4:
            continue

        # TJ 인기차트 테이블: 순위 / 곡번호 / 곡제목 / 가수
        texts = [td.get_text(" ", strip=True) for td in tds]
        if not texts[0].isdigit():
            continue

        raw_title = texts[2]
        raw_artist = texts[3]
        clean_title = re.sub(r"\s*\(.*?\)\s*", "", raw_title).strip() or raw_title
        clean_artist = re.sub(r"\s*\(.*?\)\s*", "", raw_artist).strip() or raw_artist

        key = f"{clean_title.lower()}::{clean_artist.lower()}"
        if not clean_title or not clean_artist or key in seen:
            continue

        seen.add(key)
        tracks.append((clean_title, clean_artist))
        if len(tracks) >= limit:
            break

    return tracks


def search_bugs_lyrics(title, artist):
    query = urllib.parse.quote(f"{title} {artist}")
    search_html = fetch_html(BUGS_SEARCH_URL.format(query=query))
    soup = BeautifulSoup(search_html, "html.parser")

    first_row = soup.select_one("table.list.trackList tbody tr[trackid]")
    if not first_row:
        return None, ""

    track_id = first_row.get("trackid")
    track_html = fetch_html(BUGS_TRACK_URL.format(track_id=track_id))
    track_soup = BeautifulSoup(track_html, "html.parser")
    lyrics_box = track_soup.select_one("div.lyricsContainer xmp")
    if not lyrics_box:
        return track_id, ""

    return track_id, lyrics_box.get_text("\n").strip()


def main():
    print("TJ 노래방 인기차트 수집 시작...")
    tj_tracks = fetch_tj_chart(limit=80)
    print(f"TJ 차트에서 {len(tj_tracks)}곡 추출 완료")

    songs = []
    for title, artist in tj_tracks:
        if len(songs) >= 50:
            break
        try:
            track_id, raw_lyrics = search_bugs_lyrics(title, artist)
            snippet = clean_lyrics_snippet(raw_lyrics)
            if not snippet:
                continue

            cho_pattern, title_len = mask_title_hint(title)
            songs.append({
                "id": f"tj_{track_id or len(songs)+1}",
                "title": title,
                "artist": artist,
                "lyrics": snippet,
                "cho": cho_pattern,
                "title_len": title_len,
                "hint": f"가수: {artist} / 제목 길이: {title_len}자"
            })
            print(f"[수집 완료] {title} - {artist}")
            time.sleep(0.7)
        except Exception as e:
            print(f"[건너뜀] {title} - {artist} ({e})")

    if len(songs) < 10:
        raise RuntimeError(f"수집된 곡 수가 너무 적습니다 ({len(songs)}곡). 기존 데이터를 보호합니다.")

    with open("songs.json", "w", encoding="utf-8") as f:
        json.dump(songs, f, ensure_ascii=False, indent=2)

    print(f"총 {len(songs)}곡 노래방 인기차트 기반 songs.json 업데이트 완료!")


if __name__ == "__main__":
    main()