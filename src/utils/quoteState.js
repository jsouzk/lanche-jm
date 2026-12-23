import { gerarPayloadPix } from "./pix.js";

export function resolveQuoteState(state, currentKey, eligible) {
  if (!eligible) return { status: "idle", quote: null, error: "" };
  if (state?.key !== currentKey) return { status: "loading", quote: null, error: "" };
  if (state.status === "valid" && state.data?.valid) {
    return { status: "valid", quote: state.data, error: "" };
  }
  if (state.status === "error") return { status: "error", quote: null, error: state.error };
  return { status: "loading", quote: null, error: "" };
}

export function getQuoteErrorMessage(error) {
  if (error?.status === 429) {
    return "Limite de cotacoes atingido. Aguarde um minuto e tente novamente.";
  }
  return error?.message || "Nao foi possivel consultar os valores oficiais.";
}

export function canConfirmOrder(formIsValid, quote) {
  return Boolean(formIsValid && quote?.valid);
}

export function createOfficialPixPayload(quote, paymentMethod, store) {
  if (!quote?.valid || paymentMethod !== "pix" || !store?.pixKey || !store?.pixReceiver || !store?.pixCity) {
    return "";
  }

  return gerarPayloadPix({
    chave: store.pixKey,
    nome: store.pixReceiver,
    cidade: store.pixCity,
    valor: Number(quote.total),
  });
}
