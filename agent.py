from datetime import datetime, timezone
import json
import os
from urllib import error, request


def panggil_gemini(prompt: str, api_key: str, model: str) -> str:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt}
                ]
            }
        ]
    }
    req = request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP Error {exc.code} dari Gemini API: {detail}") from exc
    except error.URLError as exc:
        raise RuntimeError(f"Gagal terhubung ke Gemini API: {exc.reason}") from exc

    candidates = body.get("candidates", [])
    if not candidates:
        raise RuntimeError(f"Respons kosong dari Gemini API: {body}")

    parts = candidates[0].get("content", {}).get("parts", [])
    teks = "".join(part.get("text", "") for part in parts if "text" in part).strip()
    if not teks:
        raise RuntimeError(f"Teks respons tidak ditemukan pada kandidat: {candidates[0]}")
    return teks


def buat_dan_simpan_status(topik: str, naskah_ringkas: str) -> dict:
    data = {
        "project_id": datetime.now(timezone.utc).strftime("konten-%Y%m%d-%H%M%S"),
        "topic": topik,
        "current_stage": "video_creator",
        "agents": {
            "video_creator": {
                "status": "completed",
                "output": {
                    "script": naskah_ringkas,
                    "raw_video_ref": "raw_video_001.mp4",
                },
                "notes": "Siap dipotong menjadi klip pendek",
            },
            "clipper": {
                "status": "pending",
                "output": {
                    "clips": [],
                },
                "notes": "",
            },
            "qa": {
                "status": "pending",
                "output": {
                    "approved": False,
                    "score": None,
                },
                "notes": "",
            },
            "uploader": {
                "status": "pending",
                "output": {
                    "published_urls": [],
                },
                "notes": "",
            },
        },
    }

    with open("pipeline_status.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print("=== JSON STATUS 4 PERAN ===")
    print(json.dumps(data, indent=2, ensure_ascii=False))
    return data


def jalankan_agen(topik: str) -> str:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY belum diatur.")

    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"

    prompt = (
        f"Kamu adalah agen pembuat konten singkat berbahasa Indonesia. "
        f"Buatkan hasil untuk topik: '{topik}'.\n"
        f"Format keluaran:\n"
        f"1. 3 Ide Sudut Pandang (Angle) Konten\n"
        f"2. Hook 3 Detik Pertama (Paling Bikin Penasaran)\n"
        f"3. Draf Naskah Video Pendek (Maksimal 80 Kata)"
    )

    hasil_teks = panggil_gemini(prompt, api_key, model)

    data_output = {
        "waktu_utc": datetime.now(timezone.utc).isoformat(),
        "topik": topik,
        "hasil": hasil_teks,
    }

    with open("hasil_agen.json", "w", encoding="utf-8") as f:
        json.dump(data_output, f, ensure_ascii=False, indent=2)

    print("=== AGEN SELESAI BEKERJA ===")
    print(hasil_teks)
    return hasil_teks


if __name__ == "__main__":
    topik = os.environ.get("AGENT_TOPIC", "").strip()
    if not topik:
        raise RuntimeError(
            "AGENT_TOPIC belum diisi. Tambahkan secret AGENT_TOPIC di GitHub Secrets."
        )

    hasil_konten = jalankan_agen(topik)
    buat_dan_simpan_status(topik, hasil_konten)
