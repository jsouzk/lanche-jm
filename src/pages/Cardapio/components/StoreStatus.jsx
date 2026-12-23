function StoreStatus({ status, loading, error, onRetry }) {
  if (loading) {
    return <div className="store-status"><strong>Carregando horário...</strong></div>;
  }

  if (error || !status) {
    return (
      <div className="store-status closed" role="status">
        <strong>Informações da loja indisponíveis</strong>
        <button type="button" onClick={onRetry}>Tentar novamente</button>
      </div>
    );
  }

  return (
    <div className={`store-status ${status.isOpen ? "open" : "closed"}`}>
      <strong>{status.label}</strong>
      <span>{status.detail}</span>
    </div>
  );
}

export default StoreStatus;
