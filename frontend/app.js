(() => {
  "use strict";

  const CFG = window.ALERTE_CONFIG || {
    brand: "alerteutile.ro",
    defaultUserEmail: "",
    apiBaseUrl: "",
  };

  function storageKey() {
    const email = state.subscription.email || CFG.defaultUserEmail || "local";
    return `alerteutile:subscription:${email}`;
  }

  // Catalogul de sectoare din Bucuresti (cele cu baselined: true sunt active in DynamoDB).
  const SECTORS_CATALOG = [
    {
      id: "Sector 3",
      label: "Sector 3",
      baselined: true,
      feeds: "Consultări PUD și autorizații de construire",
    },
    {
      id: "Sector 4",
      label: "Sector 4",
      baselined: true,
      feeds: "Consultări publice de urbanism PUD",
    },
    {
      id: "PMB",
      label: "PMB / CGMB",
      baselined: true,
      feeds: "Proiecte în dezbatere publică CGMB, PUZ și urbanism",
    },
  ];

  // Tipuri de proiecte / documente suportate de SubscribersTable (project_types).
  const PROJECT_TYPES_CATALOG = [
    {
      id: "PUD",
      label: "Consultări publice PUD",
      detail: "Planuri Urbanistice de Detaliu aflate în informare / consultare",
    },
    {
      id: "PUZ",
      label: "Consultări publice PUZ",
      detail: "Planuri Urbanistice Zonale în dezbatere publică",
    },
    {
      id: "Autorizatie",
      label: "Autorizații de construire (AC / CU)",
      detail: "Liste lunare de autorizații de construire și certificate de urbanism",
    },
    {
      id: "Hotarare CGMB",
      label: "Hotărâri & regulamente CGMB",
      detail: "Strategii, comisii de avizare și regulamente de urbanism PMB",
    },
  ];

  // Abonamentul curent din SubscribersTable pentru dan@danmarincu.com.
  const DEFAULT_SUBSCRIPTION = {
    email: CFG.defaultUserEmail,
    name: "",
    given_name: "",
    family_name: "",
    active: true,
    domain: "urbanism",
    city: "bucuresti",
    sectors: ["Sector 3", "Sector 4", "PMB"],
    project_types: ["PUD", "PUZ"],
    keywords: [],
    updated_at: "2026-11-29T21:17:45Z",
  };

  // Snapshot cu proiecte reale colectate din DynamoDB (ProjectsTable).
  const INITIAL_PROJECTS = [
    {
      source_id: "sector4_pud",
      sector: "Sector 4",
      project_type: "PUD",
      title: "Drumul Crețeștilor nr. 37-47",
      address: "Drumul Crețeștilor nr. 37-47",
      height_regime: "Ds+P+4E+5-6Er+7Er",
      published_date: "07.12.2026",
      deadline_date: "22.12.2026",
      summary:
        "Proiect pentru construcția unui imobil de locuințe colective cu regim de înălțime Ds+P+4E+5-6Er+7Er în Sector 4.",
      source_url:
        "https://ps4.ro/urbanism/documentatii-de-urbanism-aflate-in-procedura-de-informare-si-consultare-a-publicului/",
      documents: [
        {
          label: "CONSULTARE_PUD_Drumul Cretestilor nr. 37-47_1.pdf",
          url: "https://ps4.ro/wp-content/uploads/2026/12/CONSULTARE_PUD_Drumul-Cretestilor-nr.-37-47_1.pdf",
        },
      ],
      tags: ["locuinte colective", "sector 4", "pud"],
    },
    {
      source_id: "sector4_pud",
      sector: "Sector 4",
      project_type: "PUD",
      title: "Șos. Berceni nr. 40",
      address: "Șos. Berceni nr. 40",
      height_regime: "P+1E",
      published_date: "18.11.2026",
      deadline_date: "03.12.2026",
      summary:
        "Construire imobil P+1E cu funcțiune mixtă - spațiu comercial la parter și locuire la etaj, amenajare incintă.",
      source_url:
        "https://ps4.ro/urbanism/documentatii-de-urbanism-aflate-in-procedura-de-informare-si-consultare-a-publicului/",
      documents: [
        {
          label: "CONSULTARE PUD - SOS BERCENI 40.pdf",
          url: "https://ps4.ro/wp-content/uploads/2026/11/CONSULTARE-PUD-SOS-BERCENI-40.pdf",
        },
      ],
      tags: ["functiune mixta", "comercial", "sector 4"],
    },
    {
      source_id: "sector4_pud",
      sector: "Sector 4",
      project_type: "PUD",
      title: "Drumul Dealu Bradului nr. 168-176",
      address: "Drumul Dealu Bradului nr. 168-176",
      height_regime: "2S+P+20E",
      published_date: "02.11.2026",
      deadline_date: "17.11.2026",
      summary:
        "Construire locuințe cu funcțiuni mixte (locuințe colective, servicii, showroom) cu regim de înălțime 2S+P+20E.",
      source_url:
        "https://ps4.ro/urbanism/documentatii-de-urbanism-aflate-in-procedura-de-informare-si-consultare-a-publicului/",
      documents: [
        {
          label: "CONSULTARE_PUD_Drumul Dealu Bradului 244985.pdf",
          url: "https://ps4.ro/wp-content/uploads/2026/10/CONSULTARE_PUD_-Drumul-Dealu-Bradului-244985.pdf",
        },
      ],
      tags: ["locuinte colective", "showroom", "turn"],
    },
    {
      source_id: "sector3_pud",
      sector: "Sector 3",
      project_type: "PUD",
      title: "Str. Lt. Col. Dumitru Papazoglu nr. 83 / Str. Arcușului nr. 2A",
      address: "Str. Lt. Col. Dumitru Papazoglu nr. 83 / Str. Arcușului nr. 2A",
      height_regime: "Stehnic+P+2E-3Er",
      published_date: "29.10.2026",
      deadline_date: "",
      summary:
        "Construire imobil cu funcțiune mixtă de locuințe colective mici și birouri, regim Stehnic+P+2E-3Er.",
      source_url: "https://www.primarie3.ro/index.php/primaria/urbanism_detaliu/99",
      documents: [
        {
          label: "PUD 02_2026 Papazoglu 83 / Arcusului 2A (PDF)",
          url: "https://www.primarie3.ro/index.php/primaria/urbanism_detaliu/99",
        },
      ],
      tags: ["locuinte colective", "birouri", "sector 3"],
    },
    {
      source_id: "sector3_ac",
      sector: "Sector 3",
      project_type: "Autorizatie",
      title: "Lista Autorizații de Construire - Octombrie 2026",
      address: "Primăria Sector 3 - AC 10.2026",
      height_regime: "",
      published_date: "03.11.2026",
      deadline_date: "",
      summary:
        "Lista oficială a autorizațiilor de construire emise în luna octombrie 2026 pe raza Sectorului 3.",
      source_url: "https://www.primarie3.ro/index.php/primaria/autorizatii_constructii",
      documents: [
        {
          label: "AC_10.2026.pdf",
          url: "https://www.primarie3.ro/images/uploads/formulare/AC_10.2026.pdf",
        },
      ],
      tags: ["autorizatii construire", "sector 3"],
    },
    {
      source_id: "pmb_cgmb",
      sector: "PMB",
      project_type: "Hotarare CGMB",
      title: "Comisia locală de avizare integrată a documentațiilor de urbanism (CGMB #1744)",
      address: "",
      height_regime: "",
      published_date: "22.10.2026",
      deadline_date: "02.11.2026",
      summary:
        "Proiect de hotărâre privind constituirea și organizarea Comisiei locale de avizare integrată a documentațiilor de amenajare a teritoriului și urbanism.",
      source_url: "https://www3.pmb.ro/institutii/cgmb/dezb_publica/proiecte/1744",
      documents: [
        {
          label: "Detalii proiect CGMB #1744",
          url: "https://www3.pmb.ro/institutii/cgmb/dezb_publica/proiecte/1744",
        },
      ],
      tags: ["urbanism", "avizare", "cgmb"],
    },
    {
      source_id: "pmb_cgmb",
      sector: "PMB",
      project_type: "Hotarare CGMB",
      title: "Regulamentul de intervenție pentru calitatea arhitectural-ambientală ZAP (CGMB #1727)",
      address: "",
      height_regime: "",
      published_date: "20.05.2026",
      deadline_date: "02.06.2026",
      summary:
        "Proiect de hotărâre CGMB pentru aprobarea Regulamentului de intervenție în zonele de acțiune prioritară (ZAP) din București.",
      source_url: "https://www3.pmb.ro/institutii/cgmb/dezb_publica/proiecte/1727",
      documents: [
        {
          label: "Detalii proiect CGMB #1727",
          url: "https://www3.pmb.ro/institutii/cgmb/dezb_publica/proiecte/1727",
        },
      ],
      tags: ["zap", "regulament urbanism", "calitate arhitecturala"],
    },
  ];

  const state = {
    subscription: { ...DEFAULT_SUBSCRIPTION },
    sectorsCatalog: SECTORS_CATALOG.map((s) => ({ ...s })),
    projects: INITIAL_PROJECTS.slice(),
    showAllProjects: false,
    apiConnected: false,
    alertSort: { key: "published", dir: "desc" },
    alertFilters: { name: "", sector: "", type: "" },
    openAlerts: {},
  };

  function stripDiacritics(str) {
    return (str || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function loadLocalSubscription() {
    try {
      const raw = localStorage.getItem(storageKey());
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed === "object" && Array.isArray(parsed.sectors)) {
        return { ...DEFAULT_SUBSCRIPTION, ...parsed };
      }
    } catch (_) {
      // Ignore storage errors in private browsing mode.
    }
    return null;
  }

  function saveLocalSubscription(sub) {
    try {
      localStorage.setItem(storageKey(), JSON.stringify(sub));
    } catch (_) {
      // Ignore storage errors.
    }
  }

  function matchesSubscription(project, sub) {
    const city = projectCity(project);
    const wanted = sub.city || "bucuresti";
    if (city && city !== wanted) return false;
    if (wanted === "bucuresti") {
      const sectors = new Set((sub.sectors || []).map(stripDiacritics));
      if (!sectors.has("all") && !sectors.has(stripDiacritics(project.sector))) {
        return false;
      }
    }

    const types = new Set((sub.project_types || []).map(stripDiacritics));
    if (!types.has("all") && !types.has(stripDiacritics(project.project_type))) {
      return false;
    }

    const keywords = (sub.keywords || []).map(stripDiacritics).filter(Boolean);
    if (keywords.length > 0) {
      const haystack = stripDiacritics(
        [
          project.sector,
          project.title,
          project.address,
          project.summary,
          project.project_type,
          project.height_regime,
          (project.tags || []).join(" "),
        ].join(" ")
      );
      if (!keywords.some((kw) => haystack.includes(kw))) {
        return false;
      }
    }

    return true;
  }

  function formatTypeLabel(typeId) {
    const found = PROJECT_TYPES_CATALOG.find((t) => t.id === typeId);
    return found ? found.label : typeId;
  }

  function renderProfileCard() {
    const sub = state.subscription;
    const statusText = sub.active ? "Activ" : "În pauză";

    const dotHeader = document.getElementById("headerStatusDot");
    const userLabel = document.getElementById("headerUserEmail");
    if (dotHeader) {
      dotHeader.classList.toggle("status-dot--paused", !sub.active);
    }
    if (userLabel) {
      userLabel.textContent = sub.email;
    }

    const cardEmail = document.getElementById("profileEmail");
    const cardName = document.getElementById("profileName");
    const cardStatus = document.getElementById("profileStatus");
    const cardDomainCity = document.getElementById("profileDomainCity");
    const cardSectors = document.getElementById("profileSectors");
    const cardTypes = document.getElementById("profileTypes");
    const cardKeywords = document.getElementById("profileKeywords");

    if (cardEmail) cardEmail.textContent = sub.email;
    if (cardName) cardName.textContent = sub.name || "Cont fără nume";
    if (cardStatus) {
      cardStatus.innerHTML = `<span class="status-dot ${sub.active ? "" : "status-dot--paused"}" style="display:inline-block;margin-right:8px;"></span>${statusText}`;
    }
    if (cardDomainCity) {
      const domainLabel = DOMAIN_LABELS[sub.domain] || "Urbanism";
      const cityLabel = CITY_LABELS[sub.city] || "București";
      cardDomainCity.textContent = `${domainLabel} • ${cityLabel}`;
    }
    if (cardSectors) {
      cardSectors.textContent = sub.sectors.length ? sub.sectors.join(", ") : "Niciun sector";
    }
    if (cardTypes) {
      cardTypes.textContent = sub.project_types.length
        ? sub.project_types.map(formatTypeLabel).join(", ")
        : "Niciun tip selectat";
    }
    if (cardKeywords) {
      cardKeywords.textContent = sub.keywords && sub.keywords.length ? sub.keywords.join(", ") : "Toate (fără filtru)";
    }
    syncDomainChrome();
  }

  const DOMAIN_LABELS = {
    urbanism: "Urbanism",
    licitatii: "Licitații",
    finantari: "Finanțări",
    instante: "Instanțe",
  };

  const CITY_LABELS = {
    bucuresti: "București",
    timisoara: "Timișoara",
    cluj: "Cluj-Napoca",
    iasi: "Iași",
  };

  function syncDomainChrome() {
    const slug = state.subscription.domain || "urbanism";
    const crumb = document.getElementById("crumbDomain");
    const title = document.getElementById("sidebarDomain");
    if (crumb) crumb.textContent = slug;
    if (title) title.textContent = DOMAIN_LABELS[slug] || slug;
  }

  function projectCity(item) {
    const explicit = String(item.city || "").trim().toLowerCase();
    if (explicit) return explicit;
    const sector = stripDiacritics(item.sector || "");
    if (sector.startsWith("sector") || sector === "pmb") return "bucuresti";
    return "";
  }

  function sectorLabel(sector) {
    const found = SECTORS_CATALOG.find((item) => item.id === sector);
    return found ? found.label : sector || "";
  }

  function placeLabel(item) {
    const city = projectCity(item);
    const cityName = CITY_LABELS[city] || "";
    if (city === "bucuresti") {
      const sector = sectorLabel(item.sector);
      return sector ? `${cityName}, ${sector}` : cityName;
    }
    return cityName || sectorLabel(item.sector);
  }

  function selectedCity() {
    return document.getElementById("fieldCity")?.value || state.subscription.city || "bucuresti";
  }

  function syncSectorsField() {
    const field = document.getElementById("sectorsField");
    if (field) field.hidden = selectedCity() !== "bucuresti";
  }

  function alertName(item) {
    return item.address || item.title || "";
  }

  function publishedStamp(value) {
    const match = String(value || "").match(/(\d{1,2})[./](\d{1,2})[./](\d{4})/);
    if (!match) return 0;
    return Date.UTC(Number(match[3]), Number(match[2]) - 1, Number(match[1]));
  }

  function sortMark(key) {
    if (state.alertSort.key !== key) return "";
    return state.alertSort.dir === "asc" ? " ↑" : " ↓";
  }

  function columnMatches(value, query) {
    const needle = stripDiacritics(query).trim();
    if (!needle) return true;
    return stripDiacritics(value).includes(needle);
  }

  function syncSortButtons() {
    document.querySelectorAll("[data-sort]").forEach((button) => {
      const key = button.dataset.sort;
      const label = button.dataset.label || "";
      button.classList.toggle("is-active", state.alertSort.key === key);
      button.textContent = `${label}${sortMark(key)}`;
    });
  }

  function renderAlertsList() {
    const container = document.getElementById("alertsList");
    const countEl = document.getElementById("alertsCount");
    if (!container) return;

    const matched = state.projects.filter((p) => matchesSubscription(p, state.subscription));
    const pool = state.showAllProjects ? state.projects : matched;
    const filters = state.alertFilters;
    const searching = [filters.name, filters.sector, filters.type].some((value) => value.trim());
    const items = pool
      .filter(
        (item) =>
          columnMatches(alertName(item), filters.name) &&
          columnMatches(placeLabel(item), filters.sector) &&
          columnMatches(item.project_type, filters.type)
      )
      .slice();
    const direction = state.alertSort.dir === "asc" ? 1 : -1;
    items.sort((left, right) => {
      if (state.alertSort.key === "name") {
        return alertName(left).localeCompare(alertName(right), "ro") * direction;
      }
      const byDate = (publishedStamp(left.published_date) - publishedStamp(right.published_date)) * direction;
      if (byDate !== 0) return byDate;
      return alertName(left).localeCompare(alertName(right), "ro");
    });

    syncSortButtons();

    if (countEl) {
      if (searching) {
        countEl.textContent = `${items.length} din ${pool.length} alerte afișate după căutare`;
      } else {
        countEl.textContent = state.showAllProjects
          ? `Afișate toate ${pool.length} proiecte recente (${matched.length} potrivesc filtrele curente)`
          : `${matched.length} din ${state.projects.length} proiecte recente potrivesc filtrele tale`;
      }
    }

    if (!items.length) {
      container.innerHTML = `
        <div class="empty-state">
          ${
            searching
              ? "Niciun rezultat pentru căutarea din tabel."
              : "Nu există alerte recente pentru sectoarele alese."
          }
        </div>`;
      return;
    }

    container.innerHTML = items
        .map((item) => {
          const heading = alertName(item);
          const key = `${item.source_id || ""}:${item.item_key || heading}`;
          const open = Boolean(state.openAlerts[key]);
          const heightPill = item.height_regime
            ? `<li>${escapeHtml(item.height_regime)}</li>`
            : "";
          const docLinks = (item.documents || [])
            .slice(0, 2)
            .map(
              (doc) =>
                `<a href="${escapeHtml(doc.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(
                  doc.label
                )}</a>`
            )
            .join("");
          const sourceLink = item.source_url
            ? `<a class="link--subtle" href="${escapeHtml(
                item.source_url
              )}" target="_blank" rel="noopener noreferrer">Pagina sursă</a>`
            : "";
          const tagPills = (item.tags || [])
            .slice(0, 4)
            .map((t) => `<li>#${escapeHtml(t)}</li>`)
            .join("");
          const deadline = item.deadline_date
            ? `<span>Termen observații: ${escapeHtml(item.deadline_date)}</span>`
            : "";

          return `
          <article class="alert-row ${open ? "is-open" : ""}">
            <button class="alert-row__summary" type="button" data-expand="${escapeHtml(key)}" aria-expanded="${open}">
              <span class="alert-row__title">${escapeHtml(heading)}</span>
              <span class="alert-row__meta alert-row__date">${escapeHtml(item.published_date || "fără dată")}</span>
              <span class="alert-row__meta alert-row__sector">${escapeHtml(placeLabel(item))}</span>
              <span class="alert-row__meta alert-row__type">${escapeHtml(item.project_type || "")}</span>
              <span class="alert-row__chevron" aria-hidden="true"></span>
            </button>
            <div class="alert-row__detail" ${open ? "" : "hidden"}>
              <h3>${escapeHtml(item.title || heading)}</h3>
              <p>${escapeHtml(item.summary || "")}</p>
              <div class="tile__meta">
                <span>Publicat: ${escapeHtml(item.published_date || "fără dată")}</span>
                ${deadline}
              </div>
              <ul class="pill-list">
                <li class="pill--sector">${escapeHtml(placeLabel(item))}</li>
                <li class="pill--type">${escapeHtml(item.project_type || "")}</li>
                ${heightPill}
                ${tagPills}
              </ul>
              <div class="tile__links">${docLinks}${sourceLink}</div>
            </div>
          </article>`;
        })
        .join("");
  }

  function renderFormCheckboxes() {
    const sectorsHost = document.getElementById("sectorsCheckboxes");
    const typesHost = document.getElementById("typesCheckboxes");
    const sub = state.subscription;

    if (sectorsHost) {
      const selectableSectors = state.sectorsCatalog.filter((s) => s.baselined !== false);

      sectorsHost.innerHTML = selectableSectors
        .map((sector) => {
          const checked = sub.sectors.includes(sector.id);
          return `
          <label class="check-card ${checked ? "is-checked" : ""}">
            <input type="checkbox" name="sectors" value="${escapeHtml(sector.id)}" ${
              checked ? "checked" : ""
            } />
            <span>
              <span class="check-card__title">${escapeHtml(sector.label)}</span>
              <span class="check-card__sub">${escapeHtml(sector.feeds)}</span>
            </span>
          </label>
        `;
        })
        .join("");
    }

    if (typesHost) {
      typesHost.innerHTML = PROJECT_TYPES_CATALOG.map((t) => {
        const checked = sub.project_types.includes(t.id);
        return `
          <label class="check-card ${checked ? "is-checked" : ""}">
            <input type="checkbox" name="project_types" value="${escapeHtml(t.id)}" ${
              checked ? "checked" : ""
            } />
            <span>
              <span class="check-card__title">${escapeHtml(t.label)}</span>
              <span class="check-card__sub">${escapeHtml(t.detail)}</span>
            </span>
          </label>
        `;
      }).join("");
    }

    const emailInput = document.getElementById("fieldEmail");
    const givenInput = document.getElementById("fieldGivenName");
    const familyInput = document.getElementById("fieldFamilyName");
    const keywordsInput = document.getElementById("fieldKeywords");
    const activeInput = document.getElementById("fieldActive");
    const domainSelect = document.getElementById("fieldDomain");
    const citySelect = document.getElementById("fieldCity");

    if (emailInput) {
      emailInput.value = sub.email;
      emailInput.readOnly = Boolean(window.ALERTE_SESSION);
    }
    if (givenInput) givenInput.value = sub.given_name || "";
    if (familyInput) familyInput.value = sub.family_name || "";
    if (keywordsInput) keywordsInput.value = (sub.keywords || []).join(", ");
    if (activeInput) activeInput.checked = Boolean(sub.active);
    if (domainSelect) domainSelect.value = sub.domain || "urbanism";
    if (citySelect) citySelect.value = sub.city || "bucuresti";
    syncSectorsField();
    syncDomainChrome();

    bindCheckCardStyling();
  }

  function bindCheckCardStyling() {
    document.querySelectorAll(".check-card input[type='checkbox']").forEach((input) => {
      input.addEventListener("change", () => {
        const card = input.closest(".check-card");
        if (card) card.classList.toggle("is-checked", input.checked);
      });
    });
  }

  function showFormFeedback(message, isError = false) {
    const banner = document.getElementById("formFeedback");
    if (!banner) return;
    banner.textContent = message;
    banner.className = `alert-banner is-visible ${isError ? "alert-banner--err" : "alert-banner--ok"}`;
  }

  function apiHeaders(extra) {
    const headers = { Accept: "application/json", ...(extra || {}) };
    if (window.ALERTE_SESSION && window.ALERTE_SESSION.id_token) {
      headers.Authorization = `Bearer ${window.ALERTE_SESSION.id_token}`;
    }
    return headers;
  }

  async function tryFetchFromApi() {
    if (!CFG.apiBaseUrl) return;
    const base = CFG.apiBaseUrl.replace(/\/+$/, "");
    try {
      const resp = await fetch(`${base}/alerts`, { headers: apiHeaders() });
      if (!resp.ok) return;
      const data = await resp.json();
      if (data.subscription) {
        state.subscription = { ...DEFAULT_SUBSCRIPTION, ...data.subscription };
      }
      if (Array.isArray(data.projects) && data.projects.length) {
        state.projects = data.projects;
      }
      if (Array.isArray(data.sectors_catalog) && data.sectors_catalog.length) {
        const localById = Object.fromEntries(SECTORS_CATALOG.map((sector) => [sector.id, sector]));
        const selectable = data.sectors_catalog
          .filter((sector) => sector.baselined !== false && localById[sector.id])
          .map((sector) => ({ ...sector, ...localById[sector.id] }));
        if (selectable.length) state.sectorsCatalog = selectable;
      }
      state.apiConnected = true;
    } catch (_) {
      state.apiConnected = false;
    }
  }

  async function persistSubscription(updated) {
    if (CFG.apiBaseUrl) {
      const base = CFG.apiBaseUrl.replace(/\/+$/, "");
      const resp = await fetch(`${base}/subscription`, {
        method: "PUT",
        headers: apiHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify(updated),
      });
      if (!resp.ok) {
        throw new Error(`API HTTP ${resp.status}`);
      }
      state.apiConnected = true;
      const data = await resp.json();
      return {
        message: "Preferințele au fost salvate.",
        subscription: data.subscription || updated,
      };
    }
    saveLocalSubscription(updated);
    return {
      message: "Preferințele au fost salvate în acest browser.",
      subscription: updated,
    };
  }

  const VIEWS = ["alerte", "configurare", "home", "domenii"];

  function currentView() {
    const hash = (location.hash || "").replace(/^#/, "");
    return VIEWS.includes(hash) ? hash : "alerte";
  }

  function showView(name) {
    const view = VIEWS.includes(name) ? name : "alerte";
    document.querySelectorAll("[data-view]").forEach((section) => {
      section.hidden = section.dataset.view !== view;
    });
    document.querySelectorAll("[data-nav]").forEach((link) => {
      const active = link.dataset.nav === view;
      link.classList.toggle("is-active", active);
      if (active) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
  }

  function isNarrow() {
    return window.matchMedia("(max-width: 980px)").matches;
  }

  function applySidebar(collapsed) {
    document.body.classList.toggle("sidebar-collapsed", collapsed);
    const label = collapsed ? "Arată meniul" : "Ascunde meniul";
    document.querySelectorAll("[data-sidebar-toggle]").forEach((button) => {
      button.setAttribute("aria-expanded", String(!collapsed));
      button.setAttribute("aria-label", label);
    });
  }

  function persistSidebar(collapsed) {
    applySidebar(collapsed);
    try {
      localStorage.setItem("alerteutile.sidebar", collapsed ? "collapsed" : "open");
    } catch (_) {
      // Ignore.
    }
  }

  function bindEvents() {
    document.querySelectorAll("[data-sidebar-toggle]").forEach((button) => {
      button.addEventListener("click", () => {
        persistSidebar(!document.body.classList.contains("sidebar-collapsed"));
      });
    });

    const sidebarCollapse = document.getElementById("sidebarCollapse");
    if (sidebarCollapse) {
      sidebarCollapse.addEventListener("click", () => persistSidebar(true));
    }

    document.querySelectorAll("[data-nav]").forEach((link) => {
      link.addEventListener("click", () => {
        if (isNarrow()) persistSidebar(true);
      });
    });

    window.addEventListener("hashchange", () => showView(currentView()));

    const alertsTable = document.getElementById("alertsTable");
    if (alertsTable) {
      alertsTable.addEventListener("click", (event) => {
        const sortButton = event.target.closest("[data-sort]");
        if (sortButton) {
          const key = sortButton.dataset.sort;
          if (state.alertSort.key === key) {
            state.alertSort.dir = state.alertSort.dir === "asc" ? "desc" : "asc";
          } else {
            state.alertSort = { key, dir: key === "name" ? "asc" : "desc" };
          }
          renderAlertsList();
          return;
        }
        const expandButton = event.target.closest("[data-expand]");
        if (!expandButton) return;
        const key = expandButton.dataset.expand;
        state.openAlerts[key] = !state.openAlerts[key];
        renderAlertsList();
      });
    }

    [
      ["filterName", "name"],
      ["filterSector", "sector"],
      ["filterType", "type"],
    ].forEach(([id, key]) => {
      const input = document.getElementById(id);
      if (!input) return;
      input.addEventListener("input", () => {
        state.alertFilters[key] = input.value;
        renderAlertsList();
      });
    });

    const citySelect = document.getElementById("fieldCity");
    if (citySelect) {
      citySelect.addEventListener("change", () => syncSectorsField());
    }

    const showAllToggle = document.getElementById("showAllProjectsToggle");
    if (showAllToggle) {
      showAllToggle.addEventListener("change", () => {
        state.showAllProjects = showAllToggle.checked;
        renderAlertsList();
      });
    }

    const selectAllBtn = document.getElementById("selectAllBaselinedBtn");
    if (selectAllBtn) {
      selectAllBtn.addEventListener("click", () => {
        document
          .querySelectorAll("input[name='sectors']:not(:disabled)")
          .forEach((checkbox) => {
            checkbox.checked = true;
            const card = checkbox.closest(".check-card");
            if (card) card.classList.add("is-checked");
          });
      });
    }

    const resetBtn = document.getElementById("resetFormBtn");
    if (resetBtn) {
      resetBtn.addEventListener("click", () => {
        state.subscription = {
          ...state.subscription,
          domain: DEFAULT_SUBSCRIPTION.domain,
          city: DEFAULT_SUBSCRIPTION.city,
          sectors: DEFAULT_SUBSCRIPTION.sectors.slice(),
        };
        try {
          localStorage.removeItem(storageKey());
        } catch (_) {
          // Ignore.
        }
        renderProfileCard();
        renderFormCheckboxes();
        renderAlertsList();
        showFormFeedback("Domeniul, orașul și sectoarele au fost resetate.");
      });
    }

    const logoutBtn = document.getElementById("logoutBtn");
    if (logoutBtn && window.ALERTE_AUTH) {
      logoutBtn.addEventListener("click", () => window.ALERTE_AUTH.logout());
    }

    const form = document.getElementById("preferencesForm");
    if (form) {
      form.addEventListener("submit", async (event) => {
        event.preventDefault();

        const city = document.getElementById("fieldCity")?.value || "bucuresti";
        const selectedSectors =
          city === "bucuresti"
            ? Array.from(form.querySelectorAll("input[name='sectors']:checked")).map((el) => el.value)
            : [];

        if (city === "bucuresti" && !selectedSectors.length) {
          showFormFeedback("Selectează cel puțin un sector.", true);
          return;
        }

        const sessionEmail =
          window.ALERTE_AUTH && window.ALERTE_SESSION
            ? window.ALERTE_AUTH.emailFrom(window.ALERTE_SESSION)
            : "";
        const updated = {
          email: (
            sessionEmail ||
            document.getElementById("fieldEmail")?.value ||
            CFG.defaultUserEmail
          )
            .trim()
            .toLowerCase(),
          given_name: state.subscription.given_name || "",
          family_name: state.subscription.family_name || "",
          name: state.subscription.name || "",
          active: state.subscription.active !== false,
          domain: document.getElementById("fieldDomain")?.value || "urbanism",
          city,
          sectors: selectedSectors,
          project_types: state.subscription.project_types || [],
          keywords: state.subscription.keywords || [],
          updated_at: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
        };

        try {
          const saved = await persistSubscription(updated);
          state.subscription = { ...updated, ...(saved.subscription || {}) };
          const givenInput = document.getElementById("fieldGivenName");
          const familyInput = document.getElementById("fieldFamilyName");
          if (givenInput) givenInput.value = state.subscription.given_name || "";
          if (familyInput) familyInput.value = state.subscription.family_name || "";
          renderProfileCard();
          renderAlertsList();
          showFormFeedback(saved.message, false);
        } catch (err) {
          showFormFeedback(`Eroare la salvare: ${err.message}`, true);
        }
      });
    }
  }

  async function init() {
    const yearEl = document.getElementById("year");
    if (yearEl) yearEl.textContent = String(new Date().getFullYear());

    if (window.ALERTE_AUTH && CFG.cognitoClientId) {
      try {
        window.ALERTE_SESSION = await window.ALERTE_AUTH.ensureSession();
      } catch (err) {
        document.body.classList.remove("auth-pending");
        showFormFeedback(err.message || "Autentificarea nu a reușit.", true);
        bindEvents();
        return;
      }
      if (!window.ALERTE_SESSION) return;
      const email = window.ALERTE_AUTH.emailFrom(window.ALERTE_SESSION);
      if (email) state.subscription.email = email;
      const person = window.ALERTE_AUTH.personFrom(window.ALERTE_SESSION);
      if (person.name) {
        state.subscription.given_name = person.given_name;
        state.subscription.family_name = person.family_name;
        state.subscription.name = person.name;
      }
    }

    document.body.classList.remove("auth-pending");

    const local = loadLocalSubscription();
    if (local) {
      const personName = state.subscription.name;
      state.subscription = {
        ...local,
        email: state.subscription.email || local.email,
        given_name: state.subscription.given_name || local.given_name || "",
        family_name: state.subscription.family_name || local.family_name || "",
        name: personName || local.name || "",
      };
    }

    applySidebar(true);
    await tryFetchFromApi();
    showView(currentView());
    renderProfileCard();
    renderFormCheckboxes();
    renderAlertsList();
    bindEvents();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
