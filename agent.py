import json
import os
import time
from datetime import datetime, timezone
from urllib import error, request

API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()


def jalankan_agen(topik: str):
  if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY belum dipasang!")

  url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={API_KEY}"

  prompt = f"""
Kamu adalah agen riset & penulis konten kreatif.
Topik hari ini: "{topik}"

Buatkan dalam Bahasa Indonesia:
1. 3 Ide Sudut Pandang Konten (singkat)
2. 1 Hook 3 Detik Pertama yang bikin penasaran
3. 1 Draf Naskah Video Pendek (maksimal 80 kata)
""".strip()

  payload = {"contents": [{"parts": [{"text": prompt}]}]}
  req = request.Request(
      url=url,
      data=json.dumps(payload).encode("utf-8"),
      headers={"Content-Type": "application/json"},
      method="POST",
  )

  maks_percobaan = 6
  raw = None

  for percobaan in range(1, maks_percobaan + 1):
    try:
      with request.urlopen(req, timeout=120) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
      break
    except error.HTTPError as e:
      detail = e.read().decode("utf-8", errors="ignore")
      if e.code == 503 and percobaan < maks_percobaan:
        jeda = percobaan * 10
        print(
            f"Server padat (503), mencoba ulang dalam {jeda} detik"
            f" ({percobaan}/{maks_percobaan})..."
        )
        time.sleep(jeda)
        continue
      raise RuntimeError(f"Error dari Google API ({e.code}): {detail}")

  if raw is None:
    raise RuntimeError("Gagal mendapatkan respons dari Google API.")

  candidates = raw.get("candidates") or []
  parts = (
      (candidates[0].get("content") or {}).get("parts") or []
      if candidates
      else []
  )
  hasil_teks = "".join(p.get("text", "") for p in parts).strip()

  data_output = {
      "waktu_utc": datetime.now(timezone.utc).isoformat(),
      "topik": topik,
      "hasil": hasil_teks,
  }

  with open("hasil_agen.json", "w", encoding="utf-8") as f:
    json.dump(data_output, f, ensure_ascii=False, indent=2)

  print("=== AGEN SELESAI BEKERJA ===")
  print(hasil_teks)


if __name__ == "__main__":
  topik = os.environ.get(
      "AGENT_TOPIC", "tips produktif pakai AI untuk pelajar"
  ).strip()
  jalankan_agen(topik)