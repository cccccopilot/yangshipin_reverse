#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import json
import random
import re
import string
import time
from pathlib import Path
from typing import Dict, Tuple
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

APP_VER = "1.43.139"
PLATFORM = "4330701"
ENCRYPT_VER = "8.1"
SDTFROM = "4330701"
BASE_PAGE_URL = "https://w.yangshipin.cn/"
AES_KEY = bytes.fromhex("4E2918885FD98109869D14E0231A0BF4")
AES_IV = bytes.fromhex("16B17E519DDD0CE5B79D7A63A4DD801C")
MAGIC = "mg3c3b04ba"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"
)


def parse_vid(inp: str) -> str:
    if re.fullmatch(r"[a-z0-9]{8,}", inp):
        return inp
    qs = parse_qs(urlparse(inp).query)
    if "vid" in qs and qs["vid"]:
        return qs["vid"][0]
    m = re.search(r"vid=([a-z0-9]{8,})", inp)
    if m:
        return m.group(1)
    raise ValueError("未从输入中解析到 vid。请传 vid 或完整 URL。")


def to_signed_32(n: int) -> int:
    return n if n < 0x80000000 else n - 0x100000000


def get_qn(text: str) -> int:
    val = 0
    for ch in text:
        val = ((val << 5) - val + ord(ch)) & 0xFFFFFFFF
    return to_signed_32(val)


def make_ckey(vid: str, tm: str, app_ver: str, guid: str, platform: str) -> str:
    src = (
        f"|{vid}|{tm}|{MAGIC}|{app_ver}|{guid}|{platform}|{BASE_PAGE_URL}|"
        "mozilla/5.0 (windows nt ||Mozilla|Netscape|Win32|"
    )
    payload = f"|{get_qn(src)}{src}"
    encrypted = AES.new(AES_KEY, AES.MODE_CBC, AES_IV).encrypt(pad(payload.encode("utf-8"), 16))
    return "--01" + encrypted.hex().upper()


def rand_token(n: int = 18) -> str:
    alpha = string.ascii_lowercase + string.digits
    return "".join(random.choice(alpha) for _ in range(n))


def make_guid() -> str:
    # 与网页抓包风格保持一致
    return f"{int(time.time() * 1000):x}_{rand_token(12)}"


def make_flowid() -> str:
    return f"{int(time.time() * 1000):x}_{rand_token(12)}"


def fetch_text(url: str, headers: Dict[str, str]) -> str:
    req = Request(url=url, headers=headers, method="GET")
    with urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def fetch_jsonp(url: str, headers: Dict[str, str]) -> Dict:
    text = fetch_text(url, headers)
    m = re.search(r"\((\{.*\})\)\s*$", text)
    if not m:
        raise RuntimeError(f"JSONP 解析失败，响应片段: {text[:160]}")
    return json.loads(m.group(1))


def build_playvinfo_url(vid: str, guid: str, flowid: str, defn: str) -> Tuple[str, str, str]:
    tm = str(int(time.time()))
    ckey = make_ckey(vid, tm, APP_VER, guid, PLATFORM)
    params = {
        "callback": "jsonp1",
        "guid": guid,
        "platform": PLATFORM,
        "vid": vid,
        "defn": defn,
        "charge": "0",
        "defaultfmt": "auto",
        "otype": "json",
        "defnpayver": "1",
        "appVer": APP_VER,
        "sphttps": "1",
        "sphls": "1",
        "spwm": "4",
        "dtype": "1",
        "defsrc": "1" if defn == "auto" else "2",
        "encryptVer": ENCRYPT_VER,
        "sdtfrom": SDTFROM,
        "cKey": ckey,
        "panoramic": "false",
        "flowid": flowid,
    }
    return "https://playvv.yangshipin.cn/playvinfo?" + urlencode(params), ckey, tm


def extract_mp4_url(play_info: Dict) -> Tuple[str, Dict]:
    vi = ((play_info.get("vl") or {}).get("vi") or [None])[0]
    if not vi:
        em = play_info.get("em")
        raise RuntimeError(f"playvinfo 无可用视频数据，em={em}，响应={json.dumps(play_info)[:240]}")
    base = (((vi.get("ul") or {}).get("ui") or [None])[0] or {}).get("url")
    fn = vi.get("fn")
    vkey = vi.get("fvkey")
    if not base or not fn or not vkey:
        raise RuntimeError("响应缺少 base/fn/fvkey，无法拼接 mp4。")
    # 实测只需要 vkey 即可
    return f"{base}{fn}?vkey={vkey}", vi


def download_file(url: str, out_path: Path, headers: Dict[str, str]) -> None:
    req = Request(url=url, headers=headers, method="GET")
    with urlopen(req, timeout=60) as resp, out_path.open("wb") as f:
        while True:
            chunk = resp.read(1024 * 256)
            if not chunk:
                break
            f.write(chunk)


def main() -> None:
    parser = argparse.ArgumentParser(description="Yangshipin video downloader (pure algorithm cKey)")
    parser.add_argument("--input", required=True, help="vid 或完整页面 URL")
    parser.add_argument("--defn", default="auto", help="auto|hd|shd|fhd")
    parser.add_argument("--out-dir", default=str(Path(__file__).parent / "downloads"))
    parser.add_argument("--filename", default="", help="输出文件名，默认 <vid>.mp4")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    vid = parse_vid(args.input)
    guid = make_guid()
    flowid = make_flowid()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    req_headers = {"User-Agent": UA, "Referer": BASE_PAGE_URL}
    play_url, ckey, tm = build_playvinfo_url(vid, guid, flowid, args.defn)
    info = fetch_jsonp(play_url, req_headers)
    mp4_url, vi = extract_mp4_url(info)

    file_name = args.filename.strip() or f"{vid}.mp4"
    out_file = out_dir / file_name
    meta_file = out_dir / f"{vid}.meta.json"

    meta = {
        "input": args.input,
        "vid": vid,
        "request": {
            "guid": guid,
            "flowid": flowid,
            "platform": PLATFORM,
            "appVer": APP_VER,
            "tm": tm,
            "cKey": ckey,
            "playvinfo_url": play_url,
        },
        "video": {
            "title": vi.get("ti"),
            "defn": args.defn,
            "fn": vi.get("fn"),
            "fvkey": vi.get("fvkey"),
            "size": vi.get("fs"),
            "duration": vi.get("td"),
            "mp4_url": mp4_url,
        },
    }
    meta_file.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"vid: {vid}")
    print(f"title: {vi.get('ti')}")
    print(f"mp4: {mp4_url}")
    print(f"meta: {meta_file}")

    if args.dry_run:
        print("dry-run: 仅输出可播放与签名信息，不下载文件。")
        return

    download_headers = {"User-Agent": UA, "Referer": BASE_PAGE_URL}
    download_file(mp4_url, out_file, download_headers)
    print(f"下载完成: {out_file}")


if __name__ == "__main__":
    main()
