(() => {
  "use strict";

  const CFG = window.ALERTE_CONFIG || {};
  const SESSION_KEY = "alerteutile.auth";
  const PKCE_KEY = "alerteutile.pkce";

  function base64Url(bytes) {
    let binary = "";
    bytes.forEach((value) => {
      binary += String.fromCharCode(value);
    });
    return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
  }

  function randomToken() {
    const bytes = new Uint8Array(32);
    crypto.getRandomValues(bytes);
    return base64Url(bytes);
  }

  async function sha256(value) {
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
    return base64Url(new Uint8Array(digest));
  }

  function redirectUri() {
    const host = location.hostname;
    if (host === "localhost" || host === "127.0.0.1") {
      return `${location.origin}/`;
    }
    return CFG.redirectUri || `${location.origin}/`;
  }

  function loadSession() {
    try {
      const parsed = JSON.parse(sessionStorage.getItem(SESSION_KEY) || "null");
      if (!parsed || !parsed.id_token) return null;
      return parsed;
    } catch (_) {
      return null;
    }
  }

  function saveSession(tokens) {
    sessionStorage.setItem(
      SESSION_KEY,
      JSON.stringify({
        id_token: tokens.id_token,
        access_token: tokens.access_token || "",
        refresh_token: tokens.refresh_token || "",
      })
    );
  }

  function tokenPayload(token) {
    const part = String(token || "").split(".")[1] || "";
    const json = atob(part.replace(/-/g, "+").replace(/_/g, "/"));
    return JSON.parse(json);
  }

  function isExpired(token) {
    try {
      const exp = Number(tokenPayload(token).exp || 0);
      return !exp || exp * 1000 < Date.now() + 60_000;
    } catch (_) {
      return true;
    }
  }

  function emailFrom(session) {
    try {
      return String(tokenPayload(session.id_token).email || "")
        .trim()
        .toLowerCase();
    } catch (_) {
      return "";
    }
  }

  function personFrom(session) {
    try {
      const claims = tokenPayload(session.id_token);
      const givenName = String(claims.given_name || "").trim();
      const familyName = String(claims.family_name || "").trim();
      const combined = [givenName, familyName].filter(Boolean).join(" ");
      const name = combined || String(claims.name || "").trim();
      return { given_name: givenName, family_name: familyName, name };
    } catch (_) {
      return { given_name: "", family_name: "", name: "" };
    }
  }

  async function startLogin() {
    const verifier = randomToken();
    const state = randomToken();
    sessionStorage.setItem(PKCE_KEY, JSON.stringify({ verifier, state }));
    const challenge = await sha256(verifier);
    const params = new URLSearchParams({
      response_type: "code",
      client_id: CFG.cognitoClientId,
      redirect_uri: redirectUri(),
      scope: "openid email profile",
      code_challenge: challenge,
      code_challenge_method: "S256",
      state,
      lang: "ro",
    });
    location.assign(`${CFG.cognitoDomain}/oauth2/authorize?${params}`);
  }

  async function postToken(body) {
    const response = await fetch(`${CFG.cognitoDomain}/oauth2/token`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body,
    });
    if (!response.ok) {
      throw new Error("Schimbul de token a eșuat");
    }
    return response.json();
  }

  async function exchangeCode(code, verifier) {
    return postToken(
      new URLSearchParams({
        grant_type: "authorization_code",
        client_id: CFG.cognitoClientId,
        redirect_uri: redirectUri(),
        code,
        code_verifier: verifier,
      })
    );
  }

  async function refreshTokens(refreshToken) {
    const data = await postToken(
      new URLSearchParams({
        grant_type: "refresh_token",
        client_id: CFG.cognitoClientId,
        refresh_token: refreshToken,
      })
    );
    return {
      id_token: data.id_token,
      access_token: data.access_token || "",
      refresh_token: data.refresh_token || refreshToken,
    };
  }

  function logout() {
    sessionStorage.removeItem(SESSION_KEY);
    sessionStorage.removeItem(PKCE_KEY);
    const params = new URLSearchParams({
      client_id: CFG.cognitoClientId,
      logout_uri: redirectUri(),
    });
    location.assign(`${CFG.cognitoDomain}/logout?${params}`);
  }

  async function ensureSession() {
    if (!CFG.cognitoDomain || !CFG.cognitoClientId) return null;

    const params = new URLSearchParams(location.search);
    const oauthError = params.get("error");
    if (oauthError) {
      sessionStorage.removeItem(PKCE_KEY);
      throw new Error(params.get("error_description") || oauthError);
    }

    const code = params.get("code");
    if (code) {
      const pkce = JSON.parse(sessionStorage.getItem(PKCE_KEY) || "null");
      sessionStorage.removeItem(PKCE_KEY);
      if (!pkce || !pkce.verifier || pkce.state !== params.get("state")) {
        throw new Error("Sesiunea de login nu mai este validă. Încearcă din nou.");
      }
      const tokens = await exchangeCode(code, pkce.verifier);
      saveSession(tokens);
      const clean = `${location.pathname}${location.hash || ""}`;
      history.replaceState({}, "", clean);
    }

    let session = loadSession();
    if (session && isExpired(session.id_token) && session.refresh_token) {
      try {
        session = await refreshTokens(session.refresh_token);
        saveSession(session);
      } catch (_) {
        sessionStorage.removeItem(SESSION_KEY);
        session = null;
      }
    }

    if (!session || isExpired(session.id_token)) {
      await startLogin();
      return null;
    }
    return session;
  }

  window.ALERTE_AUTH = {
    ensureSession,
    emailFrom,
    personFrom,
    logout,
    startLogin,
  };
})();
