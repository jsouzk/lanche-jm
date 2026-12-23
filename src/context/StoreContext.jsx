import { useCallback, useEffect, useMemo, useState } from "react";

import { StoreContext } from "./storeContext";
import { getStore } from "../services/api";
import { isStoreConfigValid, normalizeStore } from "../config/store";

export function StoreProvider({ children }) {
  const [store, setStore] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    let active = true;

    getStore()
      .then((data) => {
        const normalized = normalizeStore(data);
        if (!isStoreConfigValid(normalized)) {
          throw new Error("A API retornou configurações incompletas da loja.");
        }
        if (active) setStore(normalized);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message || "Não foi possível carregar as configurações da loja.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [reloadToken]);

  const refreshStore = useCallback(() => {
    setLoading(true);
    setError("");
    setStore(null);
    setReloadToken((current) => current + 1);
  }, []);

  const value = useMemo(
    () => ({ store, loading, error, refreshStore }),
    [store, loading, error, refreshStore],
  );

  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>;
}
