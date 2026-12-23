export const buildOrderPayload = ({
  cart,
  nomeCliente,
  tipoPedido,
  endereco,
  referencia,
  local,
  pagamento,
  valorNumerico,
  observacao,
}) => ({
  customer_name: nomeCliente.trim(),
  order_type: tipoPedido,
  address: tipoPedido === "entrega" ? endereco.trim() : "",
  reference: tipoPedido === "entrega" ? referencia.trim() : "",
  delivery_area_value: tipoPedido === "entrega" ? local : "",
  payment_method: pagamento,
  amount_paid: pagamento === "dinheiro" ? valorNumerico.toFixed(2) : "0.00",
  notes: observacao.trim(),
  items: cart.map((item) => {
    const flavors = item.flavorSelections ?? (
      item.comboPizzas?.length
        ? item.comboPizzas.map((pizza) => pizza.sabor)
        : item.sabores
          ? item.sabores.split(",").map((flavor) => flavor.trim())
          : []
    );

    return {
      product_id: item.productId,
      quantity: item.quantity,
      flavors,
      observation: item.observation || "",
    };
  }),
});
