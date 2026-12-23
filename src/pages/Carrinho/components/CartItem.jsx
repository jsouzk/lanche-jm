import { formatCurrency } from "../../../utils/formatCurrency";

function CartItem({ item, quoteItem, quoteStatus, locked, onIncrease, onDecrease, onRemove, onObservationChange }) {
  const cartKey = item.cartId || String(item.id);

  return (
    <div className="cart-item">
      <div className="cart-info">
        <h3>{item.nome}</h3>
        {item.comboPizzas?.length > 0 ? (
          <div className="cart-detail combo-detail">
            {item.comboPizzas.map((pizza) => (
              <span key={`${item.cartId}-${pizza.label}`}>{pizza.label}: {pizza.sabor}</span>
            ))}
          </div>
        ) : (
          item.sabores && <p className="cart-detail">Sabores: {item.sabores}</p>
        )}
        <div className="qty-control">
          <button onClick={() => onDecrease(cartKey)} aria-label={`Diminuir ${item.nome}`} disabled={locked}>
            -
          </button>
          <span>{item.quantity}</span>
          <button onClick={() => onIncrease(cartKey)} aria-label={`Aumentar ${item.nome}`} disabled={locked}>
            +
          </button>
        </div>
        <label className="item-note">
          Observação do item
          <textarea
            rows={2}
            placeholder="Ex: sem cebola, molho separado..."
            value={item.observation || ""}
            disabled={locked}
            onChange={(event) => onObservationChange(cartKey, event.target.value)}
          />
        </label>
      </div>

      <div className="cart-actions">
        <div className="item-prices">
          {quoteItem ? (
            <>
              <span>Unitario oficial: {formatCurrency(Number(quoteItem.unit_price))}</span>
              <strong>Total: {formatCurrency(Number(quoteItem.total))}</strong>
            </>
          ) : (
            <span role="status">
              {quoteStatus === "error" ? "Cotacao indisponivel" : "Aguardando cotacao oficial"}
            </span>
          )}
        </div>
        <button className="btn-remove" onClick={() => onRemove(cartKey)} disabled={locked}>
          Remover
        </button>
      </div>
    </div>
  );
}

export default CartItem;
