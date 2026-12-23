import assert from "node:assert/strict";
import test from "node:test";

import {
  buildOrderWhatsAppMessage,
  buildOrderWhatsAppUrl,
  compareQuoteWithOrder,
} from "./orderFinalization.js";

const quote = {
  subtotal: "20.00", delivery_fee: "3.50", card_fee: "0.00", total: "23.50",
  amount_paid: "30.00", change: "6.50",
  items: [{
    product_name: "X-Burger", quantity: 2, unit_price: "10.00", total: "20.00",
    flavors: "Calabresa", combo_pizzas: [], observation: "Sem cebola",
  }],
};
const order = {
  ...quote, id: 18, code: "JM-ABC123", customer_name: "Ana", order_type: "entrega",
  address: "Rua A, 10", reference: "Portao azul", delivery_area: 7,
  payment_method: "dinheiro", notes: "Tocar campainha",
  items: [{ ...quote.items[0] }],
};
const store = {
  whatsappNumber: "5592999999999",
  status: { label: "Aberta", detail: "Ate 22h" },
  locaisEntrega: [{ id: 7, value: "centro", label: "Centro", taxa: "3.50" }],
};

test("cotacao e pedido identicos nao exigem nova confirmacao", () => {
  assert.deepEqual(compareQuoteWithOrder(quote, order), {
    hasDifferences: false, amountDueChanged: false, changedFields: [],
  });
});

test("divergencia financeira atualiza o total e exige nova confirmacao", () => {
  const result = compareQuoteWithOrder(quote, { ...order, total: "24.00", change: "6.00" });
  assert.equal(result.hasDifferences, true);
  assert.equal(result.amountDueChanged, true);
  assert.deepEqual(result.changedFields, ["total", "change"]);
});

test("divergencia em item e detectada mesmo sem alterar valor devido", () => {
  const result = compareQuoteWithOrder(quote, {
    ...order, items: [{ ...order.items[0], observation: "Molho separado" }],
  });
  assert.equal(result.hasDifferences, true);
  assert.equal(result.amountDueChanged, false);
});

test("mensagem usa dados e valores do pedido oficial e inclui detalhes", () => {
  const message = buildOrderWhatsAppMessage(order, store).replaceAll("\u00a0", " ");
  for (const value of [
    "JM-ABC123", "X-Burger", "Quantidade: 2", "Calabresa", "Sem cebola",
    "Rua A, 10", "Portao azul", "Centro", "R$ 20,00", "R$ 3,50",
    "R$ 23,50", "R$ 30,00", "R$ 6,50", "Tocar campainha",
  ]) assert.ok(message.includes(value), `mensagem deve conter ${value}`);
});

test("mensagem usa percentual e taxa retornados no pedido oficial", () => {
  const creditOrder = {
    ...order,
    payment_method: "credito",
    card_fee: "1.23",
    card_fee_rate_percent: "5.25",
  };
  const message = buildOrderWhatsAppMessage(creditOrder, store).replaceAll("\u00a0", " ");

  assert.ok(message.includes("Taxa da maquininha (5,25%): R$ 1,23"));
  assert.ok(!message.includes("4,98%"));
});

test("URL de WhatsApp usa o numero fornecido pelo StoreContext", () => {
  const url = buildOrderWhatsAppUrl(order, store);
  assert.ok(url.startsWith("https://wa.me/5592999999999?text="));
  assert.equal(buildOrderWhatsAppUrl(order, { ...store, whatsappNumber: "" }), "");
});
