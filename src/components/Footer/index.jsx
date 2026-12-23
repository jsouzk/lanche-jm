import { FaInstagram, FaMapMarkerAlt, FaWhatsapp } from "react-icons/fa";
import { useStore } from "../../context/storeContext";
import "./styles.css";

const socials = [
  {
    href: "https://www.instagram.com/_.lanche.jm/",
    label: "Instagram",
    icon: <FaInstagram className="icon" />,
    className: "social-link",
  },
  {
    href: "https://maps.app.goo.gl/nCecd1X9Cof7u9dn7",
    label: "Ver localização",
    icon: <FaMapMarkerAlt className="icon" />,
    className: "social-link",
  },
];

function Footer() {
  const { store, loading, refreshStore } = useStore();

  return (
    <footer className="footer">
      <div className="footer-container">
        <div className="footer-top">
          <div className="footer-brand">
            <h2>
              Lanche <span>J.M</span>
            </h2>
            <p>Lago do Limão - Iranduba, AM</p>
            <p>Funcionamento: {loading ? "carregando..." : store?.status?.detail || "indisponivel"}</p>
            <p>Localizado em frente a quadra</p>
          </div>

          <div className="socials">
            {socials.map(({ href, label, icon, className }) => (
              <a key={label} href={href} target="_blank" rel="noreferrer" className={className}>
                {icon}
                <span>{label}</span>
              </a>
            ))}
            {store?.whatsappNumber ? (
              <a
                href={`https://wa.me/${store.whatsappNumber}?text=${encodeURIComponent("Ola, gostaria de fazer um pedido!")}`}
                target="_blank"
                rel="noreferrer"
                className="social-link whatsapp"
              >
                <FaWhatsapp className="icon" />
                <span>Pedir pelo WhatsApp</span>
              </a>
            ) : (
              <button type="button" className="social-link whatsapp" onClick={refreshStore}>
                <FaWhatsapp className="icon" />
                <span>{loading ? "Carregando WhatsApp..." : "WhatsApp indisponivel ? tentar novamente"}</span>
              </button>
            )}
          </div>
        </div>

        <div className="footer-bottom">
          <p className="footer-text">
            © {new Date().getFullYear()} Lanche J.M - Todos os direitos reservados
          </p>
          <p className="footer-credit">
            Desenvolvido por{" "}
            <a href="https://github.com/jsouzk" target="_blank" rel="noreferrer">
              Julio Souza
            </a>
          </p>
        </div>
      </div>
    </footer>
  );
}

export default Footer;
