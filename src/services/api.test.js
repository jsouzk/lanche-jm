import assert from "node:assert/strict";
import test from "node:test";

import { createOrder, quoteOrder } from "./api.js";

const jsonResponse = (data, status = 200) => ({
  ok: status >= 200 && status < 300,
  status,
  json: async () => data,
});

test("quote service posts the payload and passes the abort signal", async (context) => {
  const originalFetch = globalThis.fetch;
  const controller = new AbortController();
  let requestOptions;
  let requestUrl;
  globalThis.fetch = async (url, options) => {
    requestUrl = url;
    requestOptions = options;
    return jsonResponse({ valid: true, total: "12.34" });
  };
  context.after(() => { globalThis.fetch = originalFetch; });

  const payload = { payment_method: "pix", items: [{ product_id: 1, quantity: 1 }] };
  const quote = await quoteOrder(payload, { signal: controller.signal });

  assert.equal(quote.valid, true);
  assert.match(requestUrl, /\/orders\/quote\/$/);
  assert.match(requestOptions.body, /product_id/);
  assert.equal(requestOptions.method, "POST");
  assert.equal(requestOptions.signal, controller.signal);
});

test("quote service preserves HTTP 429 status for UI handling", async (context) => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => jsonResponse({ detail: "throttled" }, 429);
  context.after(() => { globalThis.fetch = originalFetch; });

  await assert.rejects(
    quoteOrder({ items: [] }),
    (error) => error.status === 429 && error.message === "throttled",
  );
});

test("createOrder reuses its idempotency key after a failed response", async (context) => {
  const originalFetch = globalThis.fetch;
  const originalStorage = globalThis.sessionStorage;
  const entries = new Map();
  globalThis.sessionStorage = {
    getItem: (key) => entries.get(key) ?? null,
    setItem: (key, value) => entries.set(key, value),
    removeItem: (key) => entries.delete(key),
  };
  const keys = [];
  let call = 0;
  globalThis.fetch = async (_url, options) => {
    keys.push(options.headers["Idempotency-Key"]);
    call += 1;
    return call === 1
      ? jsonResponse({ detail: "temporary failure" }, 503)
      : jsonResponse({ id: 88, total: "12.34" });
  };
  context.after(() => {
    globalThis.fetch = originalFetch;
    if (originalStorage === undefined) delete globalThis.sessionStorage;
    else globalThis.sessionStorage = originalStorage;
  });

  const payload = { customer_name: "Cliente", items: [{ product_id: 1, quantity: 1 }] };
  await assert.rejects(createOrder(payload), /temporary failure/);
  const created = await createOrder(payload);

  assert.equal(created.id, 88);
  assert.equal(keys.length, 2);
  assert.equal(keys[0], keys[1]);
  assert.equal(entries.size, 0);
});
