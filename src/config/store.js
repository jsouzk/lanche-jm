export const normalizeStore = (data) => {
  const pixAvailable = [data?.pixKey, data?.pixReceiver, data?.pixCity]
    .every((value) => typeof value === "string" && value.trim().length > 0);

  return {
    ...data,
    pixAvailable,
    locaisEntrega: (Array.isArray(data?.locaisEntrega) ? data.locaisEntrega : []).map((area) => ({
      ...area,
      taxa: Number(area.taxa ?? area.fee ?? 0),
    })),
  };
};

export const isStoreConfigValid = (store) => Boolean(
  store?.whatsappNumber
  && store.status
  && Array.isArray(store.locaisEntrega),
);
