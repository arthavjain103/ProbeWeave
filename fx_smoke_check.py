import glob

import httpx

BASE = "http://localhost:5173"

r = httpx.get(f"{BASE}/", timeout=10)
print("GET / :", r.status_code)
assert r.status_code == 200

bundle = ""
for path in glob.glob("frontend/dist/assets/*.js"):
    with open(path, encoding="utf-8") as fh:
        bundle += fh.read()
assert bundle, "no built JS bundle"

checks = [
    "tv-directions.webp",  # mascot
    "confidence",  # word flip / aurora headline
    "clarity",
    "OpenAPI",
    "Postman imports",  # scroll velocity strip
    "smooth-cursor-active",  # smooth cursor
    "EFF6FF",  # dither colors
]
for text in checks:
    found = text in bundle
    print(f"bundle contains {text!r}: {found}")
    assert found

r = httpx.get(f"{BASE}/mascots/tv-directions.webp", timeout=10)
print("mascot sheet:", r.status_code, r.headers.get("content-type"))
assert r.status_code == 200

r = httpx.get(f"{BASE}/login", timeout=10)
print("GET /login :", r.status_code)
assert r.status_code == 200

print("FX SMOKE OK")
