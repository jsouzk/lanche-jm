const API_BASE_URL = import.meta.env?.VITE_API_URL || "http://127.0.0.1:8000/api";

const request = async (path, options = {}) => {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
    ...options,
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const requestError = new Error(
      error.detail
        || error.non_field_errors?.[0]
        || Object.values(error).flat().find((value) => typeof value === "string")
        || "Erro ao comunicar com a API.",
    );
    requestError.status = response.status;
    throw requestError;
  }

  return response.json();
};

let pendingOrder = null;

const createIdempotencyKey = () => {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
  if (!globalThis.crypto?.getRandomValues) {
    throw new Error("Este navegador não oferece geração segura de chave para o pedido.");
  }
  const bytes = globalThis.crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = [...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
};

export const createOrder = async (payload) => {
  const body = JSON.stringify(payload);
  const storageKey = "lanche-jm-pending-order";
  let saved = pendingOrder;

  try {
    saved = JSON.parse(sessionStorage.getItem(storageKey)) || saved;
  } catch {
    // Keep the in-memory fallback when session storage is unavailable.
  }

  const idempotencyKey = saved?.body === body ? saved.key : createIdempotencyKey();
  pendingOrder = { body, key: idempotencyKey };
  try {
    sessionStorage.setItem(storageKey, JSON.stringify(pendingOrder));
  } catch {
    // The request still gets a unique key for server-side duplicate protection.
  }

  const result = await request("/orders/", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body,
  });

  pendingOrder = null;
  try {
    sessionStorage.removeItem(storageKey);
  } catch {
    // Ignore storage cleanup failures after a successful API response.
  }
  return result;
};

export const getStore = () => request("/store/");

export const getMenu = () => request("/menu/");

export const quoteOrder = (payload, { signal } = {}) =>
  request("/orders/quote/", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
