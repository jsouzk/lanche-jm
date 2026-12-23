import { formatCurrency } from "../../../utils/formatCurrency";

function DeliveryRates({ areas = [], loading, error, onRetry }) {
  return (
    <section className="delivery-rates" aria-label="Taxas de entrega">
      <div>
        <h2>Taxas de entrega</h2>
        <p>Confira o valor antes de finalizar o pedido.</p>
      </div>

      {loading ? (
        <p role="status">Carregando áreas de entrega...</p>
      ) : error ? (
        <p role="alert">
          Taxas de entrega indisponíveis. <button type="button" onClick={onRetry}>Tentar novamente</button>
        </p>
      ) : areas.length ? (
        <ul>
          {areas.map((local) => (
            <li key={local.value}>
              <span>{local.label}</span>
              <strong>{formatCurrency(local.taxa)}</strong>
            </li>
          ))}
        </ul>
      ) : (
        <p>Nenhuma área de entrega está disponível no momento.</p>
      )}
    </section>
  );
}

export default DeliveryRates;
