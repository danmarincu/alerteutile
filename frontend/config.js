// Configurare runtime pentru alerteutile.ro (S3 static hosting).
// Cand adaugi un API Gateway HTTP API in fata DynamoDB, completeaza apiBaseUrl
// (ex: "https://api.alerteutile.ro"). Daca ramane gol, pagina functioneaza in mod
// static S3 cu snapshot-ul initial al datelor + salvare locala in browser.
window.ALERTE_CONFIG = {
  brand: "alerteutile.ro",
  defaultUserEmail: "dan@danmarincu.com",
  apiBaseUrl: "",
};
