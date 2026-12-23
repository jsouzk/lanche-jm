import { Link } from "react-router-dom";
import { FaShoppingCart } from "react-icons/fa";

function ResumoCarrinhoFlutuante({ cart }) {
  const totalItens = cart.reduce((acc, item) => acc + item.quantity, 0);

  if (totalItens === 0) return null;

  return (
    <Link className="floating-cart" to="/carrinho">
      <FaShoppingCart aria-hidden="true" />
      <span>
        Ver carrinho
        <strong>{totalItens} item(ns) - consultar cotacao oficial</strong>
      </span>
    </Link>
  );
}

export default ResumoCarrinhoFlutuante;
