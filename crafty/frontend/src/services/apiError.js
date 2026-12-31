export function getApiErrorMessage(error, fallback) {
  const serverMessage =
    error?.response?.data?.message || error?.response?.data?.error;

  if (serverMessage) {
    return serverMessage;
  }

  if (!error?.response) {
    const apiUrl =
      error?.config?.baseURL || import.meta.env.VITE_API_BASE_URL;

    return `Cannot reach the CraftieDIY API at ${apiUrl || "the configured URL"}. Ensure the backend and local MySQL are running.`;
  }

  return fallback;
}
