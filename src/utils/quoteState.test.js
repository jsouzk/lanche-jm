import assert from "node:assert/strict";
import test from "node:test";

import { buildOrderPayload } from "./orderPayload.js";
import {
  canConfirmOrder,
  createOfficialPixPayload,
  getQuoteErrorMessage,
  resolveQuoteState,
} from "./quoteState.js";

const orderInput = (overrides = {}) => ({
  cart: [{ productId: 17, quantity: 1, preco: 999, nome: "Client value", flavorSelections: ["Calabresa"] }],
  nomeCliente: "Cliente",
  tipoPedido: "retirada",
  endereco: "",
  referencia: "",
  local: "",
  pagamento: "pix",
  valorNumerico: 0,
  observacao: "",
  ...overrides,
});

test("initial quote state waits until backend data arrives", () => {
  assert.deepEqual(resolveQuoteState({ status: "idle", key: "" }, "current", true), {
    status: "loading",
    quote: null,
    error: "",
  });
});

test("quantity, delivery area, and payment changes alter the request payload", () => {
  const base = buildOrderPayload(orderInput());
  const quantity = buildOrderPayload(orderInput({ cart: [{ ...orderInput().cart[0], quantity: 3 }] }));
  const delivery = buildOrderPayload(orderInput({
    tipoPedido: "entrega",
    endereco: "Rua A",
    referencia: "Casa",
    local: "area-um",
  }));
  const payment = buildOrderPayload(orderInput({ pagamento: "credito" }));
  const cash = buildOrderPayload(orderInput({ pagamento: "dinheiro", valorNumerico: 25 }));
  const changedFlavor = buildOrderPayload(orderInput({
    cart: [{ ...orderInput().cart[0], flavorSelections: ["Portuguesa"] }],
  }));

  assert.equal(base.items[0].quantity, 1);
  assert.equal(quantity.items[0].quantity, 3);
  assert.equal(delivery.delivery_area_value, "area-um");
  assert.equal(delivery.order_type, "entrega");
  assert.equal(payment.payment_method, "credito");
  assert.equal(cash.amount_paid, "25.00");
  assert.deepEqual(changedFlavor.items[0].flavors, ["Portuguesa"]);
  assert.equal(base.items[0].product_id, 17);
  assert.equal("unit_price" in base.items[0], false);
});

test("confirmation stays disabled without a valid current quote", () => {
  assert.equal(canConfirmOrder(true, null), false);
  assert.equal(canConfirmOrder(true, { valid: false, total: "12.34" }), false);
  assert.equal(canConfirmOrder(true, { valid: true, total: "12.34" }), true);
  assert.equal(canConfirmOrder(false, { valid: true, total: "12.34" }), false);
});

test("an older response is not exposed for a newer payload key", () => {
  const oldResponse = { valid: true, total: "12.34" };
  assert.deepEqual(resolveQuoteState({ status: "valid", key: "old", data: oldResponse }, "new", true), {
    status: "loading",
    quote: null,
    error: "",
  });
});

test("official Pix payload uses the valid quote total only", () => {
  const store = { pixKey: "key", pixReceiver: "Lanche JM", pixCity: "IRANDUBA" };
  const payload = createOfficialPixPayload({ valid: true, total: "15.84" }, "pix", store);

  assert.match(payload, /540515\.84/);
  assert.equal(createOfficialPixPayload(null, "pix", store), "");
  assert.equal(createOfficialPixPayload({ valid: true, total: "15.84" }, "credito", store), "");
});

test("429 errors are shown as a rate limit message", () => {
  assert.match(getQuoteErrorMessage({ status: 429 }), /Limite de cotacoes/);
});
