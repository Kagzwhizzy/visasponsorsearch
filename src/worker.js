// Visa Sponsor Search – API worker (payments, unlock tokens, email sign-ups). Static site is served from ./dist.
const P = { cv: { usd: 4, kes: 500, name: "CV download" }, cvcl: { usd: 6, kes: 800, name: "CV + cover letter download" } };
const J = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { "content-type": "application/json", "cache-control": "no-store" } });
const te = new TextEncoder();
async function hmac(key, msg, hash = "SHA-256") {
  const k = await crypto.subtle.importKey("raw", te.encode(key), { name: "HMAC", hash }, false, ["sign"]);
  return [...new Uint8Array(await crypto.subtle.sign("HMAC", k, te.encode(msg)))].map(b => b.toString(16).padStart(2, "0")).join("");
}
async function makeToken(env, order, product) {
  const body = `${order}.${product}.${Date.now() + 60 * 864e5}`; // valid 60 days
  return body + "." + (await hmac(env.UNLOCK_SECRET, body));
}
async function readToken(env, t) {
  const p = String(t || "").split(".");
  if (p.length !== 4 || +p[2] < Date.now()) return null;
  return (await hmac(env.UNLOCK_SECRET, p.slice(0, 3).join("."))) === p[3] ? p[1] : null;
}
const sortObj = o => Array.isArray(o) ? o.map(sortObj) : o && typeof o === "object" ? Object.keys(o).sort().reduce((a, k) => (a[k] = sortObj(o[k]), a), {}) : o;
const getOrder = async (env, id) => JSON.parse((await env.VSS.get("order:" + id)) || "null");
const putOrder = (env, id, rec) => env.VSS.put("order:" + id, JSON.stringify(rec), { expirationTtl: 90 * 86400 });
async function markPaid(env, id, rec, ref) {
  rec.status = "paid"; rec.paidAt = Date.now(); rec.ref = ref;
  await putOrder(env, id, rec);
}
async function paypalToken(env) {
  const r = await fetch("https://api-m.paypal.com/v1/oauth2/token", { method: "POST", headers: { authorization: "Basic " + btoa(env.PAYPAL_CLIENT_ID + ":" + env.PAYPAL_SECRET), "content-type": "application/x-www-form-urlencoded" }, body: "grant_type=client_credentials" });
  return (await r.json()).access_token;
}

async function api(req, env, url) {
  const path = url.pathname, origin = url.origin;

  if (path === "/api/order" && req.method === "POST") {
    const b = await req.json().catch(() => ({}));
    const pr = P[b.product];
    if (!pr || !["paystack", "paypal", "np"].includes(b.method)) return J({ error: "bad request" }, 400);
    const id = "VSS" + Date.now().toString(36).toUpperCase() + Math.random().toString(36).slice(2, 7).toUpperCase();
    await putOrder(env, id, { product: b.product, method: b.method, status: "pending", created: Date.now(), country: req.cf?.country || "" });
    if (b.method === "paypal") return J({ order: id, amount: pr.usd.toFixed(2), name: pr.name });
    if (b.method === "paystack") {
      const email = String(b.email || "").trim();
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return J({ error: "Please enter a valid email for your receipt." }, 400);
      const r = await fetch("https://api.paystack.co/transaction/initialize", { method: "POST", headers: { authorization: "Bearer " + env.PAYSTACK_SECRET, "content-type": "application/json" },
        body: JSON.stringify({ email, amount: pr.kes * 100, currency: "KES", reference: id, callback_url: `${origin}/cv.html?order=${id}`, metadata: { product: b.product } }) });
      const d = await r.json();
      return d.status ? J({ order: id, url: d.data.authorization_url }) : J({ error: "Payment could not start. Please try another method." }, 502);
    }
    const r = await fetch("https://api.nowpayments.io/v1/invoice", { method: "POST", headers: { "x-api-key": env.NOWPAYMENTS_API_KEY, "content-type": "application/json" },
      body: JSON.stringify({ price_amount: pr.usd, price_currency: "usd", pay_currency: "usdttrc20", order_id: id, order_description: pr.name, ipn_callback_url: `${origin}/api/np-ipn`, success_url: `${origin}/cv.html?order=${id}`, cancel_url: `${origin}/cv.html` }) });
    const d = await r.json();
    return d.invoice_url ? J({ order: id, url: d.invoice_url }) : J({ error: "Crypto payment could not start. Please try another method." }, 502);
  }

  if (path === "/api/status") {
    const id = url.searchParams.get("order") || "";
    const rec = await getOrder(env, id);
    if (!rec) return J({ paid: false, error: "unknown order" }, 404);
    const pr = P[rec.product];
    if (rec.status !== "paid" && rec.method === "paystack") {
      const d = await (await fetch("https://api.paystack.co/transaction/verify/" + encodeURIComponent(id), { headers: { authorization: "Bearer " + env.PAYSTACK_SECRET } })).json();
      if (d.status && d.data?.status === "success" && d.data.currency === "KES" && d.data.amount >= pr.kes * 100) await markPaid(env, id, rec, String(d.data.id));
    }
    const pp = url.searchParams.get("pp");
    if (rec.status !== "paid" && rec.method === "paypal" && pp && !(await env.VSS.get("pp:" + pp))) {
      const d = await (await fetch("https://api-m.paypal.com/v2/checkout/orders/" + encodeURIComponent(pp), { headers: { authorization: "Bearer " + (await paypalToken(env)) } })).json();
      const u = d.purchase_units?.[0];
      if (d.status === "COMPLETED" && u?.custom_id === id && u.amount?.currency_code === "USD" && +u.amount.value >= pr.usd) {
        await env.VSS.put("pp:" + pp, id);
        await markPaid(env, id, rec, pp);
      }
    }
    return rec.status === "paid" ? J({ paid: true, product: rec.product, token: await makeToken(env, id, rec.product) }) : J({ paid: false });
  }

  if (path === "/api/np-ipn" && req.method === "POST") {
    const raw = await req.text();
    let body; try { body = JSON.parse(raw); } catch { return J({ ok: false }, 400); }
    const sig = await hmac(env.NOWPAYMENTS_IPN_SECRET, JSON.stringify(sortObj(body)), "SHA-512");
    if (sig !== req.headers.get("x-nowpayments-sig")) return J({ ok: false }, 401);
    const id = String(body.order_id || ""), rec = await getOrder(env, id);
    if (rec && rec.status !== "paid" && ["finished", "confirmed"].includes(body.payment_status) && +body.price_amount >= P[rec.product].usd) await markPaid(env, id, rec, String(body.payment_id));
    return J({ ok: true });
  }

  if (path === "/api/pp-health") { try { return J({ ok: !!(await paypalToken(env)) }); } catch { return J({ ok: false }); } }

  if (path === "/api/check") return J({ product: await readToken(env, url.searchParams.get("t")) });

  if (path === "/api/subscribe" && req.method === "POST") {
    const b = await req.json().catch(() => ({}));
    const email = String(b.email || "").trim().toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) || email.length > 120) return J({ error: "Please enter a valid email." }, 400);
    await env.VSS.put("sub:" + email, JSON.stringify({ interest: String(b.interest || "").slice(0, 40), country: req.cf?.country || "", ts: Date.now() }));
    return J({ ok: true });
  }
  return J({ error: "not found" }, 404);
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname.startsWith("/api/")) {
      try { return await api(req, env, url); } catch (e) { return J({ error: "server error" }, 500); }
    }
    return env.ASSETS.fetch(req);
  },
};
