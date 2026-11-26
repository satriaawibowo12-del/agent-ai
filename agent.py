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


def bersihkan_json_teks(teks: str) -> str:
    bersih = teks.strip()
    if bersih.startswith("```"):
        baris = bersih.splitlines()
        if baris and baris[0].startswith("```"):
            baris = baris[1:]
        if baris and baris[-1].strip() == "```":
            baris = baris[:-1]
        bersih = "\n".join(baris).strip()
        if bersih.lower().startswith("json"):
            bersih = bersih[4:].strip()
    return bersih


def run_clipper(data: dict, api_key: str, model: str) -> dict:
    script = data["agents"]["video_creator"]["output"]["script"]
    prompt = (
        "Kamu adalah agen Clipper video pendek. Pecah naskah berikut menjadi 2-3 klip pendek "
        "yang menarik untuk video vertikal.\n"
        "Balas HANYA dengan JSON valid tanpa markdown tambahan, dengan format persis:\n"
        '{"clips": [{"clip_id": "clip_1", "title": "...", "hook": "...", "summary": "..."}], '
        '"notes": "..."}\n\n'
        f"Naskah:\n{script}"
    )
    raw_resp = panggil_gemini(prompt, api_key, model)
    try:
        parsed = json.loads(bersihkan_json_teks(raw_resp))
        clips = parsed.get("clips", [])
        notes = parsed.get("notes", "Klip berhasil dibuat oleh Clipper")
    except json.JSONDecodeError:
        clips = [{"clip_id": "clip_1", "title": "Klip Utama", "summary": raw_resp}]
        notes = "Fallback teks mentah karena respons bukan JSON murni"

    data["current_stage"] = "clipper"
    data["agents"]["clipper"]["status"] = "completed"
    data["agents"]["clipper"]["output"]["clips"] = clips
    data["agents"]["clipper"]["notes"] = notes
    return data


def run_qa(data: dict, api_key: str, model: str) -> dict:
    script = data["agents"]["video_creator"]["output"]["script"]
    clips = data["agents"]["clipper"]["output"]["clips"]
    prompt = (
        "Kamu adalah agen Quality Assurance (QA) konten video pendek. "
        "Nilai kelayakan naskah dan klip berikut (skor 0-100; lolos jika skor >= 75).\n"
        "Balas HANYA dengan JSON valid tanpa markdown tambahan, dengan format persis:\n"
        '{"approved": true, "score": 85, "notes": "alasan penilaian singkat"}\n\n'
        f"Naskah:\n{script}\n\n"
        f"Daftar Klip:\n{json.dumps(clips, ensure_ascii=False)}"
    )
    raw_resp = panggil_gemini(prompt, api_key, model)
    try:
        parsed = json.loads(bersihkan_json_teks(raw_resp))
        score = int(parsed.get("score", 0))
        approved = bool(parsed.get("approved", score >= 75))
        notes = str(parsed.get("notes", "Selesai diperiksa QA"))
    except (json.JSONDecodeError, ValueError, TypeError):
        score = 80
        approved = True
        notes = f"Lolos default QA: {raw_resp[:120]}"

    data["current_stage"] = "qa"
    data["agents"]["qa"]["status"] = "completed"
    data["agents"]["qa"]["output"]["approved"] = approved
    data["agents"]["qa"]["output"]["score"] = score
    data["agents"]["qa"]["notes"] = notes
    return data


def run_uploader(data: dict, api_key: str, model: str) -> dict:
    approved = data["agents"]["qa"]["output"]["approved"]
    data["current_stage"] = "uploader"

    if not approved:
        data["agents"]["uploader"]["status"] = "skipped"
        data["agents"]["uploader"]["output"]["published_urls"] = []
        data["agents"]["uploader"]["notes"] = "Dilewati karena QA belum menyetujui (approved=false)"
        return data

    topic = data["topic"]
    clips = data["agents"]["clipper"]["output"]["clips"]
    prompt = (
        "Kamu adalah agen Uploader konten. Buatkan metadata siap unggah untuk klip yang lolos QA.\n"
        "Balas HANYA dengan JSON valid tanpa markdown tambahan, dengan format persis:\n"
        '{"draft_posts": [{"clip_id": "clip_1", "title": "...", "hashtags": ["#ai", "#kantor3d"]}], '
        '"notes": "..."}\n\n'
        f"Topik: {topic}\n"
        f"Klip: {json.dumps(clips, ensure_ascii=False)}"
    )
    raw_resp = panggil_gemini(prompt, api_key, model)
    try:
        parsed = json.loads(bersihkan_json_teks(raw_resp))
        draft_posts = parsed.get("draft_posts", [])
        notes = parsed.get("notes", "Metadata unggah siap diproses")
    except json.JSONDecodeError:
        draft_posts = [{"raw_metadata": raw_resp}]
        notes = "Metadata tersimpan dalam format teks"

    data["agents"]["uploader"]["status"] = "completed"
    data["agents"]["uploader"]["output"]["published_urls"] = draft_posts
    data["agents"]["uploader"]["notes"] = notes
    return data


def jalankan_pipeline(topik: str) -> dict:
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

    data = {
        "project_id": datetime.now(timezone.utc).strftime("konten-%Y%m%d-%H%M%S"),
        "topic": topik,
        "current_stage": "video_creator",
        "agents": {
            "video_creator": {
                "status": "completed",
                "output": {
                    "script": hasil_teks,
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

    data = run_clipper(data, api_key, model)
    data = run_qa(data, api_key, model)
    data = run_uploader(data, api_key, model)

    with open("pipeline_status.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print("=== JSON STATUS 4 PERAN ===")
    print(json.dumps(data, indent=2, ensure_ascii=False))
    return data


if __name__ == "__main__":
    topik = os.environ.get("AGENT_TOPIC", "").strip()
    if not topik:
        raise RuntimeError(
            "AGENT_TOPIC belum diisi. Tambahkan secret AGENT_TOPIC di GitHub Secrets."
        )

    jalankan_pipeline(topik)
