/**
 * Knowledge Studio V2 — Zero-Cost Cloudflare Relay Worker (D1 + R2)
 *
 * Security invariants:
 * - Rejects all requests if env.API_TOKEN is missing or blank.
 * - Uses SHA-256 + constant-time byte XOR comparison for Bearer Token auth.
 * - Restricts image uploads to image/png|jpeg|webp|gif and <= 8 MiB.
 * - Validates R2 asset keys against strict safe filename patterns.
 * - Never exposes internal stack traces or Error.message in 500 responses.
 */

const MAX_IMAGE_BYTES = 8 * 1024 * 1024;
const MAX_D1_IMAGE_BYTES = 1572864;
const MAX_ACK_IDS = 100;
const MAX_SNAPSHOT_CARDS = 60;
const MAX_SNAPSHOT_SCHEDULES = 100;
const ASSET_KEY_RE = /^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$/;

const MIME_TO_EXT = {
  "image/png": { ext: "png", mime: "image/png" },
  "image/jpeg": { ext: "jpg", mime: "image/jpeg" },
  "image/jpg": { ext: "jpg", mime: "image/jpeg" },
  "image/webp": { ext: "webp", mime: "image/webp" },
  "image/gif": { ext: "gif", mime: "image/gif" },
};

const ALLOWED_KINDS = new Set(["link", "text", "image", "notice", "chat_log"]);

function corsHeaders(env) {
  const origin = (env && env.ALLOWED_ORIGIN && String(env.ALLOWED_ORIGIN).trim()) || "*";
  return {
    "Access-Control-Allow-Origin": origin,
    "Access-Control-Allow-Headers": "Authorization, Content-Type",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Vary": "Origin",
  };
}

function jsonResponse(env, payload, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      ...corsHeaders(env),
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}

async function sha256Bytes(input) {
  const buf = new TextEncoder().encode(String(input || ""));
  const digest = await crypto.subtle.digest("SHA-256", buf);
  return new Uint8Array(digest);
}

async function verifyBearerAuth(request, env) {
  const configured = env && env.API_TOKEN ? String(env.API_TOKEN).trim() : "";
  if (!configured) {
    return { ok: false, status: 500, error: "relay_not_configured" };
  }
  const header = request.headers.get("Authorization") || "";
  if (!header.startsWith("Bearer ")) {
    return { ok: false, status: 401, error: "unauthorized" };
  }
  const presented = header.slice(7).trim();
  if (!presented) {
    return { ok: false, status: 401, error: "unauthorized" };
  }
  const [a, b] = await Promise.all([sha256Bytes(presented), sha256Bytes(configured)]);
  let diff = a.length ^ b.length;
  for (let i = 0; i < a.length; i += 1) {
    diff |= a[i] ^ b[i];
  }
  if (diff !== 0) {
    return { ok: false, status: 401, error: "unauthorized" };
  }
  return { ok: true };
}

function decodeBase64Image(rawValue, fallbackMime = "") {
  const raw = String(rawValue || "").trim();
  let mime = String(fallbackMime || "").trim().toLowerCase();
  let b64 = raw;
  const match = raw.match(/^data:([a-zA-Z0-9/+.-]+);base64,(.+)$/s);
  if (match) {
    mime = match[1].toLowerCase();
    b64 = match[2];
  }
  if (!mime) {
    mime = "image/jpeg";
  }
  const spec = MIME_TO_EXT[mime];
  if (!spec) {
    throw new Error("unsupported_image_mime");
  }
  const cleanB64 = b64.replace(/\s+/g, "");
  if (cleanB64.length > Math.ceil((MAX_IMAGE_BYTES * 4) / 3) + 16) {
    throw new Error("image_too_large");
  }
  const bin = atob(cleanB64);
  if (bin.length === 0 || bin.length > MAX_IMAGE_BYTES) {
    throw new Error("image_size_invalid");
  }
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) {
    bytes[i] = bin.charCodeAt(i);
  }
  return { bytes, mime: spec.mime, ext: spec.ext };
}

function bytesToBase64(bytes) {
  let bin = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    bin += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(bin);
}

function base64ToBytes(b64) {
  const bin = atob(String(b64 || ""));
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) {
    bytes[i] = bin.charCodeAt(i);
  }
  return bytes;
}

function hasR2(env) {
  return Boolean(env && env.ASSETS_BUCKET && typeof env.ASSETS_BUCKET.put === "function");
}

async function putAsset(env, key, bytes, mime) {
  if (hasR2(env)) {
    await env.ASSETS_BUCKET.put(key, bytes, { httpMetadata: { contentType: mime } });
    return;
  }
  if (bytes.byteLength > MAX_D1_IMAGE_BYTES) {
    throw new Error("image_too_large_for_d1");
  }
  const now = new Date().toISOString();
  await env.DB.prepare(
    "INSERT OR REPLACE INTO relay_assets (key, mime, data_b64, size_bytes, created_at) VALUES (?, ?, ?, ?, ?)"
  )
    .bind(key, mime, bytesToBase64(bytes), bytes.byteLength, now)
    .run();
}

async function getAsset(env, key) {
  if (hasR2(env)) {
    const obj = await env.ASSETS_BUCKET.get(key);
    if (!obj) {
      return null;
    }
    return {
      body: obj.body,
      contentType: (obj.httpMetadata && obj.httpMetadata.contentType) || "application/octet-stream",
    };
  }
  const row = await env.DB.prepare("SELECT mime, data_b64 FROM relay_assets WHERE key = ?").bind(key).first();
  if (!row || !row.data_b64) {
    return null;
  }
  return {
    body: base64ToBytes(row.data_b64),
    contentType: row.mime || "application/octet-stream",
  };
}

async function deleteAsset(env, key) {
  if (hasR2(env)) {
    await env.ASSETS_BUCKET.delete(key);
    return;
  }
  await env.DB.prepare("DELETE FROM relay_assets WHERE key = ?").bind(key).run();
}

function inferPushKind(explicitKind, text, url, hasImage) {
  const k = String(explicitKind || "").trim();
  if (ALLOWED_KINDS.has(k)) {
    return k;
  }
  if (url || /^https?:\/\/\S+$/i.test(text)) {
    return "link";
  }
  if (hasImage) {
    return "image";
  }
  return "text";
}

async function handlePush(request, env) {
  const contentType = (request.headers.get("content-type") || "").toLowerCase();
  const id = crypto.randomUUID();
  let text = "";
  let url = "";
  let sourceApp = "iphone";
  let explicitKind = "";
  let imagePayload = null;

  if (contentType.includes("multipart/form-data")) {
    const form = await request.formData();
    text = String(form.get("text") || "").trim();
    url = String(form.get("url") || "").trim();
    sourceApp = String(form.get("source_app") || "iphone").trim() || "iphone";
    explicitKind = String(form.get("kind") || "").trim();

    const fileField = form.get("image") || form.get("file");
    if (fileField && typeof fileField === "object" && typeof fileField.arrayBuffer === "function") {
      const mime = String(fileField.type || "image/jpeg").toLowerCase();
      const spec = MIME_TO_EXT[mime];
      if (!spec) {
        return jsonResponse(env, { error: "unsupported_image_mime" }, 400);
      }
      if (fileField.size > MAX_IMAGE_BYTES) {
        return jsonResponse(env, { error: "image_too_large" }, 413);
      }
      const arr = new Uint8Array(await fileField.arrayBuffer());
      if (arr.byteLength > MAX_IMAGE_BYTES) {
        return jsonResponse(env, { error: "image_too_large" }, 413);
      }
      if (arr.byteLength > 0) {
        imagePayload = { bytes: arr, mime: spec.mime, ext: spec.ext };
      }
    } else if (form.get("image_base64")) {
      try {
        imagePayload = decodeBase64Image(form.get("image_base64"), form.get("image_mime"));
      } catch (err) {
        const code = err.message === "image_too_large" ? 413 : 400;
        return jsonResponse(env, { error: err.message }, code);
      }
    }
  } else {
    const data = await request.json();
    if (!data || typeof data !== "object") {
      return jsonResponse(env, { error: "invalid_json" }, 400);
    }
    text = String(data.text || "").trim();
    url = String(data.url || "").trim();
    sourceApp = String(data.source_app || "iphone").trim() || "iphone";
    explicitKind = String(data.kind || "").trim();
    if (data.image_base64) {
      try {
        imagePayload = decodeBase64Image(data.image_base64, data.image_mime);
      } catch (err) {
        const code = err.message === "image_too_large" ? 413 : 400;
        return jsonResponse(env, { error: err.message }, code);
      }
    }
  }

  const combinedText = [text, url].filter(Boolean).join("\n");
  if (!combinedText && !imagePayload) {
    return jsonResponse(env, { error: "empty_payload" }, 400);
  }

  let imageKey = null;
  if (imagePayload) {
    imageKey = `${id}.${imagePayload.ext}`;
    try {
      await putAsset(env, imageKey, imagePayload.bytes, imagePayload.mime);
    } catch (err) {
      const code = err && err.message === "image_too_large_for_d1" ? 413 : 500;
      return jsonResponse(env, { error: (err && err.message) || "asset_store_failed" }, code);
    }
  }

  const kind = inferPushKind(explicitKind, combinedText, url, Boolean(imageKey));
  const createdAt = new Date().toISOString();

  await env.DB.prepare(
    "INSERT INTO relay_inbox (id, kind, payload_text, image_r2_key, source_app, status, created_at) VALUES (?, ?, ?, ?, ?, 'pending', ?)"
  )
    .bind(id, kind, combinedText, imageKey, sourceApp.slice(0, 64), createdAt)
    .run();

  return jsonResponse(env, { ok: true, id, kind, image_r2_key: imageKey, created_at: createdAt });
}

async function handlePull(env) {
  const res = await env.DB.prepare(
    "SELECT id, kind, payload_text, image_r2_key, source_app, status, created_at FROM relay_inbox WHERE status = 'pending' ORDER BY created_at ASC LIMIT 100"
  ).all();
  const rows = res.results || [];
  const items = rows.map((row) => ({
    ...row,
    image_url: row.image_r2_key ? `/api/asset/${encodeURIComponent(row.image_r2_key)}` : null,
  }));
  return jsonResponse(env, { ok: true, items, count: items.length });
}

async function handleAck(request, env) {
  const data = await request.json();
  if (!data || !Array.isArray(data.ids)) {
    return jsonResponse(env, { error: "ids_array_required" }, 400);
  }
  const ids = data.ids.map((x) => String(x || "").trim()).filter(Boolean).slice(0, MAX_ACK_IDS);
  let acked = 0;
  for (const id of ids) {
    const row = await env.DB.prepare("SELECT image_r2_key FROM relay_inbox WHERE id = ?").bind(id).first();
    if (!row) {
      continue;
    }
    if (row.image_r2_key && ASSET_KEY_RE.test(row.image_r2_key)) {
      await deleteAsset(env, row.image_r2_key);
    }
    await env.DB.prepare("UPDATE relay_inbox SET status = 'acked' WHERE id = ?").bind(id).run();
    acked += 1;
  }
  return jsonResponse(env, { ok: true, acked });
}

async function handleSyncSnapshot(request, env) {
  const data = await request.json();
  if (!data || typeof data !== "object") {
    return jsonResponse(env, { error: "invalid_json" }, 400);
  }
  const cards = Array.isArray(data.cards) ? data.cards.slice(0, MAX_SNAPSHOT_CARDS) : [];
  const schedules = Array.isArray(data.schedules) ? data.schedules.slice(0, MAX_SNAPSHOT_SCHEDULES) : [];
  const now = new Date().toISOString();

  let syncedCards = 0;
  for (const card of cards) {
    if (!card || !card.record_id) {
      continue;
    }
    let thumbKey = card.thumb_r2_key || "";
    if (card.thumb_base64) {
      try {
        const img = decodeBase64Image(card.thumb_base64, card.thumb_mime || "image/jpeg");
        const safeId = String(card.record_id).replace(/[^a-zA-Z0-9_-]/g, "_").slice(0, 64);
        thumbKey = `thumb_${safeId}.${img.ext}`;
        await putAsset(env, thumbKey, img.bytes, img.mime);
      } catch {
        thumbKey = card.thumb_r2_key || "";
      }
    }
    await env.DB.prepare(
      "INSERT OR REPLACE INTO mobile_cards (record_id, platform, source_sub, category, title, one_liner, density_score, thumb_r2_key, source_url, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
    )
      .bind(
        String(card.record_id),
        String(card.platform || ""),
        String(card.source_sub || ""),
        String(card.category || ""),
        String(card.title || ""),
        String(card.one_liner || ""),
        Number(card.density_score || 0),
        String(thumbKey),
        String(card.source_url || ""),
        String(card.updated_at || now)
      )
      .run();
    syncedCards += 1;
  }

  let syncedSchedules = 0;
  for (const item of schedules) {
    if (!item || !item.title) {
      continue;
    }
    const kind = item.kind === "prep_task" ? "prep_task" : "event";
    await env.DB.prepare(
      "INSERT OR REPLACE INTO mobile_schedules (id, title, kind, start_at, end_at, location, source_label, evidence_quote, status, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
    )
      .bind(
        String(item.id || crypto.randomUUID()),
        String(item.title),
        kind,
        String(item.start_at || ""),
        String(item.end_at || ""),
        String(item.location || ""),
        String(item.source_label || ""),
        String(item.evidence_quote || ""),
        String(item.status || "open"),
        String(item.updated_at || now)
      )
      .run();
    syncedSchedules += 1;
  }

  return jsonResponse(env, { ok: true, cards: syncedCards, schedules: syncedSchedules });
}

async function handleAsset(keyParam, env) {
  let key = "";
  try {
    key = decodeURIComponent(keyParam);
  } catch {
    return jsonResponse(env, { error: "invalid_asset_key" }, 400);
  }
  if (!ASSET_KEY_RE.test(key) || key.includes("..")) {
    return jsonResponse(env, { error: "invalid_asset_key" }, 400);
  }
  const asset = await getAsset(env, key);
  if (!asset) {
    return new Response("Not found", { status: 404, headers: corsHeaders(env) });
  }
  return new Response(asset.body, {
    status: 200,
    headers: {
      ...corsHeaders(env),
      "Content-Type": asset.contentType || "application/octet-stream",
      "X-Content-Type-Options": "nosniff",
      "Cache-Control": "private, max-age=300",
    },
  });
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") {
      return new Response("", { status: 204, headers: corsHeaders(env) });
    }

    const authCheck = await verifyBearerAuth(request, env);
    if (!authCheck.ok) {
      return jsonResponse(env, { error: authCheck.error }, authCheck.status);
    }

    const url = new URL(request.url);
    const path = url.pathname;

    try {
      if (path === "/api/health" && request.method === "GET") {
        return jsonResponse(env, {
          ok: true,
          service: "khub-relay",
          storage_mode: hasR2(env) ? "r2" : "d1_fallback",
          ts: new Date().toISOString(),
        });
      }
      if (path === "/api/push" && request.method === "POST") {
        return await handlePush(request, env);
      }
      if (path === "/api/pull" && request.method === "GET") {
        return await handlePull(env);
      }
      if (path === "/api/ack" && request.method === "POST") {
        return await handleAck(request, env);
      }
      if (path === "/api/sync/snapshot" && request.method === "POST") {
        return await handleSyncSnapshot(request, env);
      }
      if (path === "/api/mobile/feed" && request.method === "GET") {
        const res = await env.DB.prepare("SELECT * FROM mobile_cards ORDER BY updated_at DESC LIMIT 30").all();
        const results = (res.results || []).map((c) => ({
          ...c,
          thumb_url: c.thumb_r2_key ? `/api/asset/${encodeURIComponent(c.thumb_r2_key)}` : null,
        }));
        return jsonResponse(env, { ok: true, items: results, results });
      }
      if (path === "/api/mobile/schedule" && request.method === "GET") {
        const res = await env.DB.prepare("SELECT * FROM mobile_schedules ORDER BY start_at ASC").all();
        const results = res.results || [];
        return jsonResponse(env, { ok: true, items: results, results });
      }
      if (path.startsWith("/api/asset/") && request.method === "GET") {
        return await handleAsset(path.slice("/api/asset/".length), env);
      }
      return jsonResponse(env, { error: "not_found" }, 404);
    } catch (err) {
      console.error("Worker error:", err);
      return jsonResponse(env, { error: "internal_error" }, 500);
    }
  },
};
