import { formatCurrency } from "./formatCurrency.js";

const paymentOptions = [
  { value: "pix", label: "Pix" },
  { value: "dinheiro", label: "Dinheiro" },
  { value: "credito", label: "Cart\u00e3o de cr\u00e9dito" },
  { value: "debito", label: "Cart\u00e3o de d\u00e9bito" },
];

export const getAvailablePaymentOptions = (pixAvailable) =>
  paymentOptions.filter((option) => pixAvailable || option.value !== "pix");

export const getValidPaymentSelection = (selection, pixAvailable) =>
  selection === "pix" && !pixAvailable ? "" : selection;

export const getPaymentFeeDetails = (paymentMethod, quote) => {
  if (paymentMethod !== "credito" && paymentMethod !== "debito") return "";
  if (quote?.card_fee_rate_percent == null || quote?.card_fee == null) {
    return "A taxa da maquininha ser\u00e1 informada na cota\u00e7\u00e3o oficial.";
  }

  const rate = Number(quote.card_fee_rate_percent).toLocaleString("pt-BR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const fee = formatCurrency(Number(quote.card_fee)).replace("\u00a0", " ");
  return `Taxa oficial da maquininha: ${rate}% (${fee}).`;
};
