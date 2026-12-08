// Configurare runtime pentru alerteutile.ro.
// cognitoClientId este public. Secretul Google ramane in Secrets Manager.
window.ALERTE_CONFIG = {
  brand: "alerteutile.ro",
  defaultUserEmail: "",
  apiBaseUrl: "https://api.alerteutile.ro",
  cognitoDomain: "https://alerteutile.auth.eu-central-1.amazoncognito.com",
  cognitoClientId: "2jv5kir5ft3kpb2g46ri2r481",
  redirectUri: "https://alerteutile.ro/",
};
