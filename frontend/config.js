// Configurare runtime pentru alerteutile.ro.
// cognitoClientId este public. Secretul Google ramane in Secrets Manager.
window.ALERTE_CONFIG = {
  brand: "alerteutile.ro",
  defaultUserEmail: "",
  apiBaseUrl: "https://api.alerteutile.ro",
  cognitoDomain: "https://alerteutile.auth.eu-central-1.amazoncognito.com",
  cognitoClientId: "48bg4a95u8kq9p0nc63omvoues",
  redirectUri: "https://alerteutile.ro/",
};
