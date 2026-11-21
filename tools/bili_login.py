# -*- coding: utf-8 -*-
"""Bilibili QR login — direct passport API (bilibili-api-python v17 is broken:
login_with_password demands a pre-solved Geetest; QrCodeLogin parses empty cookies).

  py -3.12 bili_login.py [cred_path] [--timeout 180]

Opens a QR image; scan with the Bilibili app and confirm on the phone.
Saves {sessdata, bili_jct, dedeuserid, buvid3, ac_time_value} to cred_path.
"""
import json
import os
import argparse
import subprocess
import sys
import time

import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CRED_DEFAULT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "data", "bili_cred.json")
S = requests.Session()
S.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Referer": "https://passport.bilibili.com/login",
})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cred_path", nargs="?", default=CRED_DEFAULT)
    p.add_argument("--timeout", type=int, default=180,
                   help="maximum total seconds, including expired QR refreshes")
    a = p.parse_args()
    cred_path = a.cred_path
    deadline = time.monotonic() + max(1, a.timeout)
    try:
        r0 = S.get("https://www.bilibili.com/", timeout=15)
        buvid3 = S.cookies.get("buvid3", "")
    except Exception as e:
        print("buvid fetch failed:", e)
        buvid3 = ""

    while time.monotonic() < deadline:
        r = S.get("https://passport.bilibili.com/x/passport-login/web/qrcode/generate",
                  timeout=15).json()
        key, url = r["data"]["qrcode_key"], r["data"]["url"]
        import qrcode
        png = os.path.join(os.path.dirname(cred_path) or ".", f"bili_qr_{int(time.time())}.png")
        qrcode.make(url).save(png)
        print("QR saved:", png)
        subprocess.run(["cmd", "/c", "start", "", png], capture_output=True)
        last = None
        for i in range(100):
            if time.monotonic() >= deadline:
                break
            time.sleep(min(2, max(0, deadline - time.monotonic())))
            j = S.get("https://passport.bilibili.com/x/passport-login/web/qrcode/poll",
                      params={"qrcode_key": key}, timeout=15).json()
            code = j["data"]["code"]
            state = {86101: "WAIT", 86090: "SCANNED-CONFIRM-ON-PHONE",
                     86038: "EXPIRED"}.get(code, "DONE")
            if state != last:
                print("state:", state)
                last = state
            if code == 0:
                c = S.cookies.get_dict()
                d = {"sessdata": c.get("SESSDATA", ""), "bili_jct": c.get("bili_jct", ""),
                     "dedeuserid": c.get("DedeUserID", ""), "buvid3": c.get("buvid3", buvid3),
                     "ac_time_value": j["data"].get("refresh_token", "")}
                os.makedirs(os.path.dirname(cred_path) or ".", exist_ok=True)
                with open(cred_path, "w", encoding="utf-8") as f:
                    json.dump(d, f)
                print("LOGIN OK ->", cred_path)
                return
            if code == 86038:
                break
    print(f"LOGIN FAILED after {a.timeout}s; rerun when ready")
    sys.exit(1)


if __name__ == "__main__":
    main()
