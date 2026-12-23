import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { FaWhatsapp } from "react-icons/fa";

import { useCart } from "../../context/cartContextValue";
import { useStore } from "../../context/storeContext";
import { createOrder, quoteOrder } from "../../services/api";
import { formatCurrency } from "../../utils/formatCurrency";
import { buildOrderPayload } from "../../utils/orderPayload";
import { buildOrderWhatsAppUrl, compareQuoteWithOrder } from "../../utils/orderFinalization";
import {
  getAvailablePaymentOptions,
  getPaymentFeeDetails,
  getValidPaymentSelection,
} from "../../utils/paymentOptions";
import {
  canConfirmOrder,
  createOfficialPixPayload,
  getQuoteErrorMessage,
  resolveQuoteState,
} from "../../utils/quoteState";
import CartItem from "./components/CartItem";
import PixBox from "./components/PixBox";
import ResumoPedido from "./components/ResumoPedido";

import "./styles.css";

const savedCustomerKey = "lanchejm_customer_data";

const getSavedCustomer = () => {
  try {
    return JSON.parse(localStorage.getItem(savedCustomerKey)) || {};
  } catch {
    return {};
  }
};

function Carrinho() {
  const { store, loading: storeLoading, error: storeError, refreshStore } = useStore();
  const locaisEntrega = store?.locaisEntrega ?? [];
  const savedCustomer = useMemo(() => getSavedCustomer(), []);
  const [observacao, setObservacao] = useState("");
  const [tipoPedido, setTipoPedido] = useState(savedCustomer.tipoPedido || "");
  const [endereco, setEndereco] = useState(savedCustomer.endereco || "");
  const [referencia, setReferencia] = useState(savedCustomer.referencia || "");
  const [local, setLocal] = useState(savedCustomer.local || "");
  const [pagamentoSelecionado, setPagamentoSelecionado] = useState(savedCustomer.pagamento || "");
  const [valorPago, setValorPago] = useState("");
  const [valorNumerico, setValorNumerico] = useState(0);
  const [nomeCliente, setNomeCliente] = useState(savedCustomer.nomeCliente || "");
  const [erro, setErro] = useState("");
  const [showReview, setShowReview] = useState(false);
  const [sending, setSending] = useState(false);
  const [confirmedOrder, setConfirmedOrder] = useState(null);
  const [uncertainOrderPayload, setUncertainOrderPayload] = useState(null);
  const [reconfirmationRequired, setReconfirmationRequired] = useState(false);
  const [finalizationNotice, setFinalizationNotice] = useState("");
  const [whatsappError, setWhatsappError] = useState("");
  const [whatsappOpened, setWhatsappOpened] = useState(false);
  const [quoteState, setQuoteState] = useState({ status: "idle", key: "", data: null, error: "" });
  const [quoteRetry, setQuoteRetry] = useState(0);

  const {
    cart,
    increase,
    decrease,
    removeFromCart,
    updateItemObservation,
    clearCart,
  } = useCart();
  const storeStatus = store?.status;
  const pagamento = useMemo(
    () => getValidPaymentSelection(pagamentoSelecionado, Boolean(store?.pixAvailable)),
    [pagamentoSelecionado, store?.pixAvailable],
  );
  const pixUnavailableNotice = Boolean(
    store && !storeLoading && !store.pixAvailable && pagamentoSelecionado === "pix",
  );
  const paymentOptions = getAvailablePaymentOptions(Boolean(store?.pixAvailable));
  const localEntrega = locaisEntrega.find((item) => item.value === local);
  const quoteItemsKey = JSON.stringify(
    buildOrderPayload({
      cart,
      nomeCliente: "",
      tipoPedido,
      endereco,
      referencia,
      local,
      pagamento,
      valorNumerico,
      observacao: "",
    }).items.map(({ product_id, quantity, flavors }) => ({ product_id, quantity, flavors })),
  );
  const quotePayload = useMemo(() => ({
    order_type: tipoPedido,
    address: tipoPedido === "entrega" ? endereco.trim() : "",
    reference: tipoPedido === "entrega" ? referencia.trim() : "",
    delivery_area_value: tipoPedido === "entrega" ? local : "",
    payment_method: pagamento,
    amount_paid: pagamento === "dinheiro" ? valorNumerico.toFixed(2) : "0.00",
    items: JSON.parse(quoteItemsKey),
  }), [quoteItemsKey, tipoPedido, endereco, referencia, local, pagamento, valorNumerico]);
  const quoteKey = JSON.stringify({
    payload: quotePayload,
    deliveryAreas: store?.locaisEntrega.map(({ value, fee }) => [value, fee]) ?? [],
  });
  const quoteEligible = Boolean(
    store
    && !storeLoading
    && cart.length > 0
    && tipoPedido
    && pagamento
    && (tipoPedido !== "entrega" || (localEntrega && endereco.trim() && referencia.trim())),
  );

  useEffect(() => {
    if (!quoteEligible) return undefined;

    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      setQuoteState({ status: "loading", key: quoteKey, data: null, error: "" });
      quoteOrder(quotePayload, { signal: controller.signal })
        .then((data) => {
          if (controller.signal.aborted) return;
          if (!data?.valid || !Array.isArray(data.items)) {
            throw new Error("A API nao retornou uma cotacao valida.");
          }
          setQuoteState({ status: "valid", key: quoteKey, data, error: "" });
        })
        .catch((error) => {
          if (controller.signal.aborted || error.name === "AbortError") return;
          const message = getQuoteErrorMessage(error);
          setQuoteState({ status: "error", key: quoteKey, data: null, error: message });
        });
    }, 300);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [quoteEligible, quoteKey, quotePayload, quoteRetry]);

  const currentQuoteState = resolveQuoteState(quoteState, quoteKey, quoteEligible);
  const { status: quoteStatus, quote: officialQuote, error: quoteError } = currentQuoteState;
  const pricingData = confirmedOrder || officialQuote;
  const pricingStatus = confirmedOrder ? "valid" : quoteStatus;
  const orderLocked = Boolean(confirmedOrder || uncertainOrderPayload);

  const payloadPix = useMemo(
    () => createOfficialPixPayload(
      confirmedOrder ? { ...confirmedOrder, valid: true } : officialQuote,
      pagamento,
      store,
    ),
    [confirmedOrder, officialQuote, pagamento, store],
  );

  const orderId = useMemo(() => {
    const now = new Date();
    const date = now.toISOString().slice(0, 10).replaceAll("-", "");
    const time = now.toTimeString().slice(0, 5).replace(":", "");
    return `JM-${date}-${time}`;
  }, []);

  useEffect(() => {
    localStorage.setItem(
      savedCustomerKey,
      JSON.stringify({ nomeCliente, tipoPedido, endereco, referencia, local, pagamento }),
    );
  }, [nomeCliente, tipoPedido, endereco, referencia, local, pagamento]);

  const handleValorPago = (e) => {
    const apenasNumeros = e.target.value.replace(/\D/g, "");
    if (!apenasNumeros) {
      setValorPago("");
      setValorNumerico(0);
      return;
    }

    const numero = Number(apenasNumeros) / 100;
    setValorNumerico(numero);
    setValorPago(formatCurrency(numero));
  };

  const validarPedido = () => {
    if (storeLoading) return "Carregando as configurações da loja.";
    if (!store) return "As configurações da loja estão indisponíveis. Tente novamente.";
    if (cart.length === 0) return "Seu carrinho está vazio.";
    if (!nomeCliente.trim()) return "Informe seu nome.";
    if (!tipoPedido) return "Escolha entrega ou retirada.";
    if (tipoPedido === "entrega" && !endereco.trim()) return "Informe o endereço completo.";
    if (tipoPedido === "entrega" && !referencia.trim()) return "Informe um ponto de referência.";
    if (tipoPedido === "entrega" && (!local || !localEntrega)) return "Escolha um local de entrega disponível.";
    if (!pagamento) return "Escolha a forma de pagamento.";
    return "";
  };

  const handleClearCart = () => {
    if (confirmedOrder) {
      limparPedidoConfirmado();
      return;
    }
    if (uncertainOrderPayload) return;
    if (window.confirm("Tem certeza que deseja limpar o carrinho?")) {
      clearCart();
    }
  };

  const abrirRevisao = () => {
    if (!officialQuote) {
      setErro(quoteError || "Aguarde uma cotacao oficial valida antes de revisar o pedido.");
      setShowReview(false);
      return;
    }
    const mensagemErro = validarPedido();
    if (mensagemErro) {
      setErro(mensagemErro);
      setShowReview(false);
      return;
    }

    setErro("");
    setShowReview(true);
  };

  const abrirConversaWhatsApp = (pedido, reservedWindow = null) => {
    const url = buildOrderWhatsAppUrl(pedido, store);
    if (!url) {
      setWhatsappError("Pedido registrado no Django. O WhatsApp da loja esta indisponivel; atualize as configuracoes e tente novamente.");
      return false;
    }

    try {
      let tab = reservedWindow;
      if (tab && !tab.closed) {
        tab.location.href = url;
      } else {
        tab = window.open(url, "_blank");
      }
      if (!tab) throw new Error("A janela foi bloqueada pelo navegador.");
      try { tab.opener = null; } catch { /* The browser may restrict opener access. */ }
      setWhatsappError("");
      setWhatsappOpened(true);
      return true;
    } catch {
      reservedWindow?.close?.();
      setWhatsappError("Pedido registrado no Django, mas o WhatsApp nao abriu. Use o botao abaixo para tentar novamente sem criar outro pedido.");
      return false;
    }
  };

  const limparPedidoConfirmado = (openedNow = false) => {
    if (!(whatsappOpened || openedNow) || !window.confirm("A conversa do WhatsApp foi aberta. Deseja limpar o carrinho?")) return;
    clearCart();
    setConfirmedOrder(null);
    setUncertainOrderPayload(null);
    setReconfirmationRequired(false);
    setFinalizationNotice("");
    setWhatsappError("");
    setWhatsappOpened(false);
    setShowReview(false);
  };

  const enviarWhatsApp = async () => {
    if (confirmedOrder) {
      if (abrirConversaWhatsApp(confirmedOrder)) limparPedidoConfirmado(true);
      return;
    }
    if (!officialQuote && !uncertainOrderPayload) {
      setErro(quoteError || "Aguarde uma cotacao oficial valida antes de enviar o pedido.");
      return;
    }
    if (!store?.whatsappNumber && !uncertainOrderPayload) {
      setErro("O WhatsApp da loja esta indisponivel. Tente novamente mais tarde.");
      return;
    }
    if (!uncertainOrderPayload && storeStatus && !storeStatus.isOpen
      && !window.confirm("A loja aparece como fechada agora. Deseja enviar o pedido mesmo assim?")) {
      return;
    }

    const payload = uncertainOrderPayload || buildOrderPayload({
      cart,
      nomeCliente,
      tipoPedido,
      endereco,
      referencia,
      local,
      pagamento,
      valorNumerico,
      observacao,
    });
    let popup = null;
    try { popup = window.open("about:blank", "_blank"); } catch { /* Continue; the UI will offer a retry link. */ }

    setSending(true);
    setErro("");
    setWhatsappError("");

    try {
      const pedido = await createOrder(payload);
      setConfirmedOrder(pedido);
      setUncertainOrderPayload(null);
      setShowReview(true);
      const comparison = compareQuoteWithOrder(officialQuote, pedido);
      setReconfirmationRequired(comparison.hasDifferences);
      setFinalizationNotice(comparison.hasDifferences
        ? comparison.amountDueChanged
          ? "O Django registrou valores diferentes da cotacao. Revise o total oficial abaixo e confirme antes de abrir o WhatsApp."
          : "O Django registrou detalhes diferentes da cotacao. Os dados oficiais do pedido estao atualizados abaixo."
        : "Pedido registrado com os valores oficiais do Django.");
      setSending(false);

      if (comparison.hasDifferences) {
        popup?.close?.();
        return;
      }

      if (abrirConversaWhatsApp(pedido, popup)) limparPedidoConfirmado(true);
    } catch (error) {
      popup?.close?.();
      setSending(false);
      setShowReview(true);
      if (error.status === 400) {
        setUncertainOrderPayload(null);
        setErro(`O Django rejeitou o pedido; nenhum pedido foi criado. ${error.message}`);
      } else if (error.status === 429) {
        setUncertainOrderPayload(null);
        setErro(`Limite de pedidos atingido; nenhum pedido foi criado. Tente novamente mais tarde. ${error.message}`);
      } else {
        setUncertainOrderPayload(payload);
        setErro(`Nao recebemos confirmacao do servidor. O pedido pode ter sido gravado; tente confirmar novamente para verificar sem duplicar. ${error.message}`);
      }
    }
  };

  const faltaPreencher = validarPedido();
  const isFormValid = Boolean(
    confirmedOrder || uncertainOrderPayload || canConfirmOrder(!faltaPreencher, officialQuote),
  );

  return (
    <main className="carrinho">
      <section className="cart-hero">
        <span className="cart-eyebrow">pedido no capricho</span>
        <h1>Carrinho</h1>
        <p>Confira os itens, escolha a entrega e finalize direto pelo WhatsApp.</p>
        <div className={`cart-store-status ${storeStatus?.isOpen ? "open" : "closed"}`}>
          {storeLoading ? (
            <strong>Carregando informações da loja...</strong>
          ) : storeError || !storeStatus ? (
            <><strong>Informações da loja indisponíveis</strong><button type="button" onClick={refreshStore}>Tentar novamente</button></>
          ) : (
            <><strong>{storeStatus.label}</strong><span>{storeStatus.detail}</span></>
          )}
        </div>
      </section>

      {cart.length === 0 ? (
        <div className="empty">
          <p>Seu carrinho está vazio.</p>
          <Link to="/cardapio" className="btn-continue">Continuar comprando</Link>
        </div>
      ) : (
        <>
          <div className="cart-layout">
            <section className="cart-panel cart-items-panel">
              <div className="panel-title-row">
                <h2>Itens escolhidos</h2>
                <Link to="/cardapio">Continuar comprando</Link>
              </div>
              {cart.map((item, index) => (
                <CartItem
                  key={item.cartId || String(item.productId || item.id)}
                  item={item}
                  quoteItem={pricingData?.items[index]}
                  quoteStatus={pricingStatus}
                  locked={orderLocked}
                  onIncrease={increase}
                  onDecrease={decrease}
                  onRemove={removeFromCart}
                  onObservationChange={updateItemObservation}
                />
              ))}
            </section>

            <section className="cart-panel">
              <div className="form-section">
                <h2>Seus dados</h2>
                <input
                  type="text"
                  placeholder="Digite seu nome"
                  value={nomeCliente}
                  disabled={orderLocked}
                  onChange={(e) => setNomeCliente(e.target.value)}
                />
              </div>

              <div className="form-section">
                <h2>Tipo de pedido</h2>
                <div className="option-grid two">
                  {["entrega", "retirada"].map((tipo) => (
                    <label key={tipo}>
                      <input
                        type="radio"
                        name="tipo"
                        value={tipo}
                        checked={tipoPedido === tipo}
                        disabled={orderLocked}
                        onChange={(e) => setTipoPedido(e.target.value)}
                      />
                      {tipo === "entrega" ? "Entrega" : "Retirar no local"}
                    </label>
                  ))}
                </div>
              </div>

              {tipoPedido === "entrega" && (
                <>
                  <div className="form-section">
                    <h2>Endereço</h2>
                    <input
                      type="text"
                      placeholder="Digite seu endereço completo"
                      value={endereco}
                      disabled={orderLocked}
                      onChange={(e) => setEndereco(e.target.value)}
                    />
                    <input
                      type="text"
                      placeholder="Ponto de referência"
                      value={referencia}
                      disabled={orderLocked}
                      onChange={(e) => setReferencia(e.target.value)}
                    />
                  </div>

                  <div className="form-section">
                    <h2>Local de entrega</h2>
                    <div className="option-grid">
                      {locaisEntrega.map((l) => (
                        <label key={l.value}>
                          <input
                            type="radio"
                            name="local"
                            value={l.value}
                            checked={local === l.value}
                            disabled={orderLocked}
                            onChange={(e) => setLocal(e.target.value)}
                          />
                          {l.label} - <strong>{formatCurrency(l.taxa)}</strong>
                        </label>
                      ))}
                      {!storeLoading && !storeError && locaisEntrega.length === 0 && (
                        <p>Nenhuma área de entrega está disponível no momento.</p>
                      )}
                    </div>
                  </div>
                </>
              )}

              <div className="form-section">
                <h2>Forma de pagamento</h2>
                <div className="option-grid two">
                  {paymentOptions.map((op) => (
                    <label key={op.value}>
                      <input
                        type="radio"
                        name="pagamento"
                        value={op.value}
                        checked={pagamento === op.value}
                        disabled={orderLocked}
                        onChange={(e) => {
                          setPagamentoSelecionado(e.target.value);
                        }}
                      />
                      {op.label}
                    </label>
                  ))}
                </div>
                {pixUnavailableNotice && (
                  <p role="status">O Pix esta indisponivel neste ambiente. Escolha outra forma de pagamento.</p>
                )}
                {(pagamento === "credito" || pagamento === "debito") && (
                  <p className="fee-hint">
                    {getPaymentFeeDetails(pagamento, pricingData)}
                  </p>
                )}
              </div>

              <div className="form-section">
                <h2>Observações gerais</h2>
                <textarea
                  placeholder="Ex: entregar no portão, ligar ao chegar..."
                  value={observacao}
                  disabled={orderLocked}
                  onChange={(e) => setObservacao(e.target.value)}
                  rows={4}
                />
              </div>

              {pagamento === "dinheiro" && (
                <div className="form-section">
                  <h3>Valor pago</h3>
                  <input
                    type="text"
                    placeholder="Ex: R$ 50,00"
                    value={valorPago}
                    disabled={orderLocked}
                    onChange={handleValorPago}
                  />
                </div>
              )}

              {pagamento === "pix" && (payloadPix
                ? <PixBox payloadPix={payloadPix} />
                : <p role="status">QR Pix aparece depois de uma cotacao oficial valida.</p>)}

              <ResumoPedido
                quote={pricingData}
                status={pricingStatus}
                error={quoteError}
                onRetry={() => setQuoteRetry((version) => version + 1)}
              />

              {!isFormValid && <p className="missing-hint">{faltaPreencher}</p>}
              {erro && <p className="form-error" role="alert">{erro}</p>}

              <div className="cart-buttons">
                <button className="btn-clear" onClick={handleClearCart} disabled={orderLocked && !whatsappOpened}>
                  Limpar carrinho
                </button>
                <button className="btn-finish" onClick={abrirRevisao} disabled={!isFormValid}>
                  <FaWhatsapp size={18} />
                  Revisar pedido
                </button>
              </div>
            </section>
          </div>

          {showReview && pricingData && (
            <section className="review-panel" aria-live="polite">
              <div className="review-header">
                <div>
                  <span>Pedido {confirmedOrder?.code || orderId}</span>
                  <h2>{confirmedOrder ? "Pedido registrado" : "Confira antes de enviar"}</h2>
                </div>
                <button type="button" onClick={() => setShowReview(false)}>Editar</button>
              </div>

              <div className="review-grid">
                <div>
                  <h3>Cliente</h3>
                  <p>{confirmedOrder?.customer_name || nomeCliente}</p>
                </div>
                <div>
                  <h3>Entrega/retirada</h3>
                  <p>{(confirmedOrder?.order_type || tipoPedido) === "entrega" ? `${localEntrega?.label || "Entrega"} - ${confirmedOrder?.address || endereco}` : "Retirada no local"}</p>
                  {tipoPedido === "entrega" && <small>Referência: {referencia}</small>}
                </div>
                <div>
                  <h3>Pagamento</h3>
                  <p>{(confirmedOrder?.payment_method || pagamento).toUpperCase()}</p>
                </div>
                <div>
                  <h3>Total</h3>
                  <p>{formatCurrency(Number(pricingData.total))}</p>
                </div>
              </div>

              {finalizationNotice && <p className="form-error" role="status">{finalizationNotice}</p>}
              {whatsappError && <p className="form-error" role="alert">{whatsappError}</p>}

              <button
                type="button"
                className="btn-send-whatsapp"
                onClick={enviarWhatsApp}
                disabled={sending || (!confirmedOrder && !uncertainOrderPayload && !isFormValid)}
              >
                <FaWhatsapp size={18} />
                {sending
                  ? "Salvando pedido..."
                  : confirmedOrder
                    ? reconfirmationRequired
                      ? "Confirmar dados e abrir WhatsApp"
                      : "Abrir conversa no WhatsApp"
                    : uncertainOrderPayload
                      ? "Tentar confirmar pedido pendente"
                      : "Enviar pelo WhatsApp"}
              </button>
            </section>
          )}

          <div className="mobile-checkout-bar">
            <span>{pricingData ? `Total: ${formatCurrency(Number(pricingData.total))}` : "Cotacao pendente"}</span>
            <button type="button" onClick={abrirRevisao} disabled={!isFormValid}>
              Revisar
            </button>
          </div>
        </>
      )}
    </main>
  );
}

export default Carrinho;
