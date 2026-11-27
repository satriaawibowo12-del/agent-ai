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
    if (!res.ok) throw new Error(`Groq ${model} error: ${res.status}`);
    const data = await res.json();
    return data.choices[0].message.content;
  };

  try {
    return await coba(modelUtama);
  } catch {
    return await coba("qwen/qwen3.8-27b");
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    // Endpoint backend gabungan AI untuk halaman web Anda
    if (url.pathname === "/api/generate" && request.method === "POST") {
      try {
        const { transkrip } = await request.json();

        const resGemini = await fetch(
          `https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key=${env.GEMINI_API_KEY}`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              contents: [{ parts: [{ text: `Pilih 1 momen terbaik dan ringkas maksimal 120 kata:\n${transkrip}` }] }]
            })
          }
        );
        const dataGemini = await resGemini.json();
        const ringkasan = dataGemini.candidates[0].content.parts[0].text;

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

    // Jika bukan /api/generate, teruskan ke aset statis web Anda
    return env.ASSETS ? env.ASSETS.fetch(request) : new Response("Not found", { status: 404 });
  }
};
