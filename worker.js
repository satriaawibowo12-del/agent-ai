// trigger build
async function panggilGroq(modelUtama, prompt, env) {
  const coba = async (model) => {
    const res = await fetch("https://api.groq.com/openai/v1/chat/completions", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Authorization": `Bearer ${env.GROQ_API_KEY}`
      },
      body: JSON.stringify({
        model,
        messages: [
          { role: "system", content: "Jawab singkat, padat, bahasa Indonesia natural untuk TikTok." },
          { role: "user", content: prompt }
        ],
        max_tokens: 300
      })
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(`Groq (${model}) status ${res.status}: ${JSON.stringify(data)}`);
    }
    const teks = data?.choices?.[0]?.message?.content;
    if (!teks) {
      throw new Error(`Groq (${model}) kosong: ${JSON.stringify(data)}`);
    }
    return teks;
  };

  try {
    return await coba(modelUtama);
  } catch (errUtama) {
    try {
      return await coba("qwen/qwen3.8-27b");
    } catch (errCadangan) {
      throw new Error(`${errUtama.message} | Cadangan gagal: ${errCadangan.message}`);
    }
  }
}

async function jalankanPerintahAgen(perintah, env) {
  const resGemini = await fetch(
    `https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent?key=${env.GEMINI_API_KEY}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        contents: [
          {
            parts: [
              {
                text: `Anda koordinator 4 agen AI (video_creator, clipper, qa_reviewer, uploader) untuk produksi konten pendek.
Berdasarkan perintah user berikut: "${perintah}"

Kembalikan HANYA JSON murni tanpa markdown/backtick dengan struktur persis:
{
  "ringkasan_rencana": "rencana singkat maksimal 50 kata",
  "script_hook": "judul, hook 3 detik pertama, dan draf singkat",
  "caption": "caption + 5 hashtag",
  "agents": {
    "video_creator": { "status": "completed", "activity": "aktivitas singkat di kantor 3D", "bubble": "balon chat singkat", "notes": "catatan tugas" },
    "clipper": { "status": "completed", "activity": "aktivitas pemotongan klip", "bubble": "balon chat singkat", "notes": "catatan klip" },
    "qa_reviewer": { "status": "completed", "activity": "aktivitas pemeriksaan kualitas", "bubble": "balon chat singkat", "notes": "catatan QA" },
    "uploader": { "status": "completed", "activity": "aktivitas persiapan/unggah", "bubble": "balon chat singkat", "notes": "catatan upload" }
  }
}`
              }
            ]
          }
        ]
      })
    }
  );

  const dataGemini = await resGemini.json().catch(() => ({}));
  if (!resGemini.ok) {
    throw new Error(`Gemini status ${resGemini.status}: ${JSON.stringify(dataGemini)}`);
  }

  const mentah = dataGemini?.candidates?.[0]?.content?.parts?.[0]?.text || "";
  const bersih = mentah.replace(/^```json\s*/i, "").replace(/^```\s*/i, "").replace(/```$/i, "").trim();

  try {
    return JSON.parse(bersih);
  } catch {
    return {
      ringkasan_rencana: bersih.slice(0, 240) || "Perintah diproses oleh tim agen.",
      script_hook: bersih,
      caption: "#KontenAI #Otomatisasi #TikTokKreator",
      agents: {
        video_creator: { status: "completed", activity: "Menyusun naskah & hook", bubble: "Skrip siap!", notes: perintah },
        clipper: { status: "completed", activity: "Memotong segmen klip utama", bubble: "Klip dipotong!", notes: "Siap review" },
        qa_reviewer: { status: "completed", activity: "Mengecek kualitas hook & durasi", bubble: "QA aman!", notes: "Lolos cek awal" },
        uploader: { status: "completed", activity: "Menyiapkan caption & antrean upload", bubble: "Siap terbit!", notes: "Menunggu jadwal" }
      }
    };
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname === "/api/command" && request.method === "POST") {
      try {
        if (!env.GEMINI_API_KEY) {
          throw new Error("GEMINI_API_KEY belum terbaca di environment Worker");
        }
        const body = await request.json().catch(() => ({}));
        const perintah = String(body?.perintah || body?.transkrip || "").trim();
        if (!perintah) {
          throw new Error("Field 'perintah' wajib dikirim dalam body JSON");
        }

        const rencana = await jalankanPerintahAgen(perintah, env);
        return Response.json({
          sukses: true,
          perintah,
          ...rencana
        });
      } catch (err) {
        return Response.json({ sukses: false, error: err.message }, { status: 500 });
      }
    }

    if (url.pathname === "/api/generate" && request.method === "POST") {
      try {
        if (!env.GEMINI_API_KEY) {
          throw new Error("GEMINI_API_KEY belum terbaca di environment Worker");
        }
        if (!env.GROQ_API_KEY) {
          throw new Error("GROQ_API_KEY belum terbaca di environment Worker");
        }

        const body = await request.json().catch(() => ({}));
        const transkrip = body?.transkrip;
        if (!transkrip) {
          throw new Error("Field 'transkrip' wajib dikirim dalam body JSON");
        }

        const resGemini = await fetch(
          `[https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent?key=$](https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent?key=$){env.GEMINI_API_KEY}`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              contents: [
                {
                  parts: [
                    { text: `Pilih 1 momen terbaik dan ringkas maksimal 100 kata:\n${transkrip}` }
                  ]
                }
              ]
            })
          }
        );

        const dataGemini = await resGemini.json().catch(() => ({}));
        if (!resGemini.ok) {
          throw new Error(`Gemini status ${resGemini.status}: ${JSON.stringify(dataGemini)}`);
        }

        const ringkasan = dataGemini?.candidates?.[0]?.content?.parts?.[0]?.text;
        if (!ringkasan) {
          throw new Error(`Gemini tidak mengembalikan teks: ${JSON.stringify(dataGemini)}`);
        }

        const paketKonten = await panggilGroq(
          "openai/gpt-oss-20b",
          `Dari ringkasan ini, buat singkat dalam bahasa Indonesia:\n1. Judul & Hook pembuka\n2. Caption TikTok + 5 hashtag relevan\n\nRingkasan:\n${ringkasan}`,
          env
        );

        return Response.json({
          sukses: true,
          ringkasan,
          judul: paketKonten,
          caption: paketKonten
        });
      } catch (err) {
        return Response.json({ sukses: false, error: err.message }, { status: 500 });
      }
    }

    return env.ASSETS ? env.ASSETS.fetch(request) : new Response("Not found", { status: 404 });
  }
};
