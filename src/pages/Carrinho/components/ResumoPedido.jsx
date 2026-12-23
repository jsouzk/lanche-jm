import { formatCurrency } from "../../../utils/formatCurrency";

function ResumoPedido({ quote, status, error, onRetry }) {
  if (!quote || status !== "valid") {
    return (
      <div className="cart-total" aria-live="polite">
        {status === "loading" ? (
          <p role="status">Calculando valores oficiais...</p>
        ) : status === "error" ? (
          <div role="alert">
            <p>Cotacao indisponivel: {error}</p>
            <button type="button" onClick={onRetry}>Tentar cotar novamente</button>
          </div>
        ) : (
          <p>Preencha entrega e pagamento para consultar os valores oficiais.</p>
        )}
      </div>
    );
  }

  return (
    <div className="cart-total" aria-live="polite">
      <p><span>Subtotal</span><span>{formatCurrency(Number(quote.subtotal))}</span></p>
      <p><span>Entrega</span><span>{formatCurrency(Number(quote.delivery_fee))}</span></p>
      <p><span>Taxa maquininha</span><span>{formatCurrency(Number(quote.card_fee))}</span></p>
      <h2><span>Total oficial</span><span>{formatCurrency(Number(quote.total))}</span></h2>
      {quote.payment_method === "dinheiro" && (
        <>
          <p><span>Valor pago</span><span>{formatCurrency(Number(quote.amount_paid))}</span></p>
          <p><span>Troco</span><span>{formatCurrency(Number(quote.change))}</span></p>
        </>
      )}
    </div>
  );
}

export default ResumoPedido;
