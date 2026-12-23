import { formatCurrency } from "./formatCurrency.js";

const financialFields = [
  "subtotal",
  "delivery_fee",
  "card_fee",
  "card_fee_rate_percent",
  "total",
  "amount_paid",
  "change",
];

const moneyValue = (value) => Number(value ?? 0).toFixed(2);

export function compareQuoteWithOrder(quote, order) {
  if (!quote || !order) {
    return { hasDifferences: true, amountDueChanged: true, changedFields: ["order"] };
  }

  const changedFields = financialFields.filter(
    (field) => moneyValue(quote[field]) !== moneyValue(order[field]),
  );
  const quoteItems = quote.items || [];
  const orderItems = order.items || [];
  const itemsDiffer = quoteItems.length !== orderItems.length || quoteItems.some((item, index) => {
    const registered = orderItems[index];
    return !registered
      || item.product_name !== registered.product_name
      || Number(item.quantity) !== Number(registered.quantity)
      || moneyValue(item.unit_price) !== moneyValue(registered.unit_price)
      || moneyValue(item.total) !== moneyValue(registered.total)
      || (item.flavors || "") !== (registered.flavors || "")
      || JSON.stringify(item.combo_pizzas || []) !== JSON.stringify(registered.combo_pizzas || [])
      || (item.observation || "") !== (registered.observation || "");
  });

  if (itemsDiffer) changedFields.push("items");
  const amountDueChanged = ["total", "amount_paid", "change"].some((field) => changedFields.includes(field));
  return { hasDifferences: changedFields.length > 0, amountDueChanged, changedFields };
}

export function buildOrderWhatsAppMessage(order, store) {
  const items = (order.items || []).map((item, index) => {
    const combos = item.combo_pizzas?.length
      ? `\n${item.combo_pizzas.map((pizza) => `   ${pizza.label}: ${pizza.sabor}`).join("\n")}`
      : "";
    const flavors = !combos && item.flavors ? `\n   Sabores: ${item.flavors}` : "";
    const observation = item.observation?.trim() ? `\n   Obs. item: ${item.observation.trim()}` : "";
    return `${index + 1}. ${item.product_name}\n   Quantidade: ${item.quantity}\n   Unitario: ${formatCurrency(Number(item.unit_price))}\n   Total item: ${formatCurrency(Number(item.total))}${combos}${flavors}${observation}`;
  }).join("\n\n");

  const deliveryArea = store?.locaisEntrega?.find(
    (area) => String(area.id) === String(order.delivery_area),
  );
  const delivery = order.order_type === "entrega"
    ? `Entrega\nEndereco: ${order.address}\nReferencia: ${order.reference}\nLocal: ${deliveryArea?.label || "Area nao identificada"}\nTaxa: ${formatCurrency(Number(order.delivery_fee))}`
    : "Retirada no local";
  const paymentLabels = {
    pix: "Pix",
    dinheiro: "Dinheiro",
    credito: "Cartao de credito",
    debito: "Cartao de debito",
  };
  const paymentDetails = [
    `Forma: ${paymentLabels[order.payment_method] || order.payment_method}`,
    order.payment_method === "credito" || order.payment_method === "debito"
      ? `Taxa da maquininha${order.card_fee_rate_percent == null ? "" : ` (${Number(order.card_fee_rate_percent).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}%)`}: ${formatCurrency(Number(order.card_fee))}`
      : "",
    order.payment_method === "dinheiro" ? `Valor pago: ${formatCurrency(Number(order.amount_paid))}` : "",
    order.payment_method === "dinheiro" ? `Troco: ${formatCurrency(Number(order.change))}` : "",
    order.payment_method === "pix" ? "Enviar comprovante apos o Pix" : "",
  ].filter(Boolean).join("\n");
  const storeStatus = store?.status
    ? `${store.status.label} (${store.status.detail})`
    : "Status indisponivel";

  return `NOVO PEDIDO - LANCHE J.M
Pedido: ${order.code}

Loja: ${storeStatus}

CLIENTE
Nome: ${order.customer_name}

ITENS
${items}

ENTREGA/RETIRADA
${delivery}

PAGAMENTO
${paymentDetails}

RESUMO
Subtotal: ${formatCurrency(Number(order.subtotal))}
Entrega: ${formatCurrency(Number(order.delivery_fee))}
Taxa maquininha: ${formatCurrency(Number(order.card_fee))}
Total: ${formatCurrency(Number(order.total))}

OBSERVACOES GERAIS
${order.notes?.trim() || "Sem observacoes."}`;
}

export function buildOrderWhatsAppUrl(order, store) {
  if (!store?.whatsappNumber) return "";
  const message = buildOrderWhatsAppMessage(order, store);
  return `https://wa.me/${store.whatsappNumber}?text=${encodeURIComponent(message)}`;
}
