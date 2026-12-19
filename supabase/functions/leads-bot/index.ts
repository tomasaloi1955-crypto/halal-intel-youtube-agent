// leads-bot: Telegram-бот заявок на автоматизацию.
// Без базы данных и без хранимых ключей: ключ бота приходит от самого Telegram
// в заголовке X-Telegram-Bot-Api-Secret-Token (его задаёт setWebhook из GitHub
// Actions, где ключ лежит в секретах), а id чата для заявок — в адресе вебхука.
// Шаги разговора закодированы в кнопках, поэтому памяти между сообщениями не нужно.

const OWNER_LINK = "https://t.me/Freya2013";

const NICHES: Record<string, string> = {
  salon: "Салон / барбершоп",
  clinic: "Клиника / стоматология",
  school: "Онлайн-школа / курсы",
  shop: "Магазин / доставка",
  service: "Услуги / сервис",
  other: "Другое",
};

const PAINS: Record<string, string> = {
  book: "Запись и напоминания клиентам",
  faq: "Ответы на одни и те же вопросы",
  lost: "Заявки теряются",
  content: "Посты и контент",
  reports: "Отчёты и таблицы",
  other: "Другое",
};

const SOURCES: Record<string, string> = {
  yt: "YouTube", tt: "TikTok", ig: "Instagram", tg: "Telegram-канал", ads: "Telegram-группы",
};

function decodeToken(h: string | null): string | null {
  if (!h) return null;
  const i = h.indexOf("_");
  if (i < 1) return null;
  const t = h.slice(0, i) + ":" + h.slice(i + 1);
  return /^\d{5,15}:[A-Za-z0-9_-]{30,}$/.test(t) ? t : null;
}

function kb(rows: [string, string][][]) {
  return { inline_keyboard: rows.map((r) => r.map(([text, data]) => ({ text, callback_data: data }))) };
}

function pairs(obj: Record<string, string>, prefix: string): [string, string][][] {
  const items = Object.entries(obj).map(([k, v]) => [v, prefix + k] as [string, string]);
  const rows: [string, string][][] = [];
  for (let i = 0; i < items.length; i += 2) rows.push(items.slice(i, i + 2));
  return rows;
}

function who(u: any): string {
  const name = [u?.first_name, u?.last_name].filter(Boolean).join(" ");
  const nick = u?.username ? `@${u.username}` : "без ника";
  return `${name || "Без имени"} (${nick}, id ${u?.id})`;
}

Deno.serve(async (req: Request) => {
  const ok = () => new Response("ok");
  if (req.method !== "POST") return ok();
  const token = decodeToken(req.headers.get("x-telegram-bot-api-secret-token"));
  const notify = new URL(req.url).searchParams.get("notify") || "";
  if (!token || !/^-?\d{3,20}$/.test(notify)) return new Response("forbidden", { status: 403 });

  const api = (method: string, body: unknown) =>
    fetch(`https://api.telegram.org/bot${token}/${method}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).catch(() => null);

  let upd: any;
  try { upd = await req.json(); } catch { return ok(); }

  // Нажатие кнопки
  if (upd.callback_query) {
    const cq = upd.callback_query;
    const chat = cq.message?.chat?.id;
    const parts = String(cq.data || "").split(":");
    await api("answerCallbackQuery", { callback_query_id: cq.id });
    if (parts[0] === "n" && NICHES[parts[1]]) {
      const src = parts[2] || "";
      await api("sendMessage", {
        chat_id: chat,
        text: "Что сейчас отнимает больше всего времени?",
        reply_markup: kb(pairs(PAINS, `p:${parts[1]}:`).map((r) => r.map(([t, d]) => [t, d + ":" + src] as [string, string]))),
      });
    } else if (parts[0] === "p" && NICHES[parts[1]] && PAINS[parts[2]]) {
      const niche = NICHES[parts[1]], pain = PAINS[parts[2]], src = SOURCES[parts[3]] || "не указан";
      await api("sendMessage", {
        chat_id: notify,
        text: `🔥 Новая заявка на автоматизацию\n\nКто: ${who(cq.from)}\nБизнес: ${niche}\nБоль: ${pain}\nОткуда: ${src}`,
      });
      await api("sendMessage", {
        chat_id: chat,
        text:
          "Спасибо, заявка передана! Автор напишет вам и бесплатно за 15 минут разберёт, что в вашем бизнесе можно автоматизировать.\n\n" +
          "Чтобы связаться было проще, отправьте номер кнопкой ниже или напишите сами.",
        reply_markup: {
          keyboard: [[{ text: "📱 Отправить номер", request_contact: true }]],
          resize_keyboard: true,
          one_time_keyboard: true,
        },
      });
      await api("sendMessage", {
        chat_id: chat,
        text: "Написать автору напрямую:",
        reply_markup: { inline_keyboard: [[{ text: "Написать в Telegram", url: OWNER_LINK }]] },
      });
    }
    return ok();
  }

  const msg = upd.message;
  if (!msg || msg.chat?.type !== "private") return ok();
  const chat = msg.chat.id;

  if (typeof msg.text === "string" && msg.text.startsWith("/start")) {
    const src = (msg.text.split(" ")[1] || "").replace(/[^a-z]/g, "").slice(0, 5);
    await api("sendMessage", {
      chat_id: chat,
      text:
        "Здравствуйте! Я бот-помощник по автоматизации бизнеса 🤖\n\n" +
        "За минуту поймём, что у вас можно отдать роботам: запись клиентов, ответы на вопросы, заявки, посты. " +
        "Потом автор бесплатно разберёт это с вами за 15 минут.\n\nЧем вы занимаетесь?",
      reply_markup: kb(pairs(NICHES, "n:").map((r) => r.map(([t, d]) => [t, d + ":" + src] as [string, string]))),
    });
    return ok();
  }

  if (msg.contact) {
    await api("sendMessage", {
      chat_id: notify,
      text: `📱 Номер к заявке\n\nКто: ${who(msg.from)}\nНомер: ${msg.contact.phone_number}`,
    });
    await api("sendMessage", {
      chat_id: chat,
      text: "Спасибо, номер передан автору. Скоро с вами свяжутся.",
      reply_markup: { remove_keyboard: true },
    });
    return ok();
  }

  if (typeof msg.text === "string" && msg.text.trim()) {
    await api("sendMessage", {
      chat_id: notify,
      text: `✉️ Сообщение в боте заявок\n\nКто: ${who(msg.from)}\nТекст: ${msg.text.slice(0, 1500)}`,
    });
    await api("sendMessage", {
      chat_id: chat,
      text: "Спасибо, передал автору. Чтобы оставить заявку по шагам, нажмите /start.",
    });
  }
  return ok();
});
