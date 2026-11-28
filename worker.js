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
        max_tokens: 450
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

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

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
          `https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent?key=${env.GEMINI_API_KEY}`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              contents: [
                {
                  parts: [
                    { text: `Pilih 1 momen terbaik dan ringkas maksimal 120 kata:\n${transkrip}` }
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

        const judul = await panggilGroq(
          "openai/gpt-oss-120b",
          `Buatkan 1 judul menarik dan 1 hook pembuka singkat dari ringkasan ini:\n${ringkasan}`,
          env
        );

        const caption = await panggilGroq(
          "openai/gpt-oss-20b",
          `Buatkan caption TikTok singkat dan 5 hashtag relevan.\nJudul: ${judul}\nRingkasan: ${ringkasan}`,
          env
        );

        return Response.json({ sukses: true, ringkasan, judul, caption });
      } catch (err) {
        return Response.json({ sukses: false, error: err.message }, { status: 500 });
      }
    }

    return env.ASSETS ? env.ASSETS.fetch(request) : new Response("Not found", { status: 404 });
  }
};
