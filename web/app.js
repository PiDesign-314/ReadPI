/* ReadPI front-end — vanilla JS, no build step. */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const state = {
    boot: null,
    providers: {},
    files: [],
    jobId: null,
    batchId: null,
    batch: null,
    logJobId: "",
    cursor: 0,
    timer: null,
    running: false,
    glossaries: [],
    providerModels: {},
    saveTimer: null,
    stage: "entry",
    stageTimer: null,
    pricing: null,
    priceTimer: null,
    priceSeq: 0,
    priceRetryKey: "",
  };

  const el = {
    brandHome: $("#brand-home"),
    btnTheme: $("#btn-theme"),
    stageEntry: $("#stage-entry"),
    stageWork: $("#stage-work"),
    heroDrop: $("#hero-drop"),
    heroDropTitle: $("#hero-drop-title"),
    enginePill: $("#engine-pill"),
    engineText: $("#engine-text"),
    enginePath: $("#engine-path"),
    dropZone: $("#drop-zone"),
    fileInput: $("#file-input"),
    fileList: $("#file-list"),
    batchToolbar: $("#batch-toolbar"),
    batchSelectAll: $("#batch-select-all"),
    batchCount: $("#batch-count"),
    batchItems: $("#batch-items"),
    btnChoose: $("#btn-choose"),
    langOut: $("#lang-out"),
    langIn: $("#lang-in"),
    provider: $("#provider"),
    model: $("#model"),
    modelOptions: $("#model-options"),
    pageMode: $("#page-mode"),
    pageRange: $("#page-range"),
    dualMode: $("#dual-mode"),
    glossary: $("#glossary"),
    autoGlossary: $("#auto-glossary"),
    saveGlossary: $("#save-glossary"),
    skipReferences: $("#skip-references"),
    referencePage: $("#reference-page"),
    priceInput: $("#price-input"),
    priceOutput: $("#price-output"),
    priceCurrency: $("#price-currency"),
    priceManualEnabled: $("#price-manual-enabled"),
    priceManual: $("#price-manual"),
    priceDetail: $("#price-detail"),
    priceMeta: $("#price-meta"),
    priceBadge: $("#price-badge"),
    btnPriceRefresh: $("#btn-price-refresh"),
    usageLine: $("#usage-line"),
    outputDir: $("#output-dir"),
    btnOutput: $("#btn-output"),
    baseUrl: $("#base-url"),
    apiKey: $("#api-key"),
    btnReveal: $("#btn-reveal"),
    rememberKey: $("#remember-key"),
    qps: $("#qps"),
    poolWorkers: $("#pool-workers"),
    thinkingMode: $("#thinking-mode"),
    watermark: $("#watermark"),
    termModel: $("#term-model"),
    customPrompt: $("#custom-prompt"),
    skipScanned: $("#skip-scanned"),
    ocrWorkaround: $("#ocr-workaround"),
    openWhenDone: $("#open-when-done"),
    btnTest: $("#btn-test"),
    testResult: $("#test-result"),
    btnAdvanced: $("#btn-advanced"),
    advanced: $("#advanced"),
    progressBlock: $("#progress-block"),
    jobCard: $("#job-card"),
    jobName: $("#job-name"),
    jobMeta: $("#job-meta"),
    jobNote: $("#job-note"),
    stage: $("#stage"),
    percent: $("#percent"),
    progressFill: $("#progress-fill"),
    btnLog: $("#btn-log"),
    log: $("#log"),
    summary: $("#summary"),
    btnStart: $("#btn-start"),
    btnCancel: $("#btn-cancel"),
    btnRetryFailed: $("#btn-retry-failed"),
    resultCard: $("#result-card"),
    resultList: $("#result-list"),
    btnQuit: $("#btn-quit"),
    toasts: $("#toasts"),
    glossaryModal: $("#glossary-modal"),
    glossaryList: $("#glossary-list"),
    presetList: $("#preset-list"),
    glossaryName: $("#glossary-name"),
    glossaryEntries: $("#glossary-entries"),
    glossaryCount: $("#glossary-count"),
    btnGlossary: $("#btn-glossary"),
    btnGlossaryClose: $("#btn-glossary-close"),
    btnGlossarySave: $("#btn-glossary-save"),
    glossaryImport: $("#glossary-import"),
    openSettings: $("#open-settings"),
    settingsModal: $("#settings-modal"),
    settingsClose: $("#settings-close"),
    settingsCancel: $("#settings-cancel"),
    settingsDone: $("#settings-done"),
    quickProvider: $("#quick-provider"),
    quickModel: $("#quick-model"),
    quickModelOptions: $("#quick-model-options"),
    quickModelToggle: $("#quick-model-toggle"),
    quickModelMenu: $("#quick-model-menu"),
    modelToggle: $("#model-toggle"),
    modelMenu: $("#model-menu"),
    quickLangIn: $("#quick-lang-in"),
    quickLangOut: $("#quick-lang-out"),
    quickDual: $("#quick-dual"),
    quickGlossary: $("#quick-glossary"),
    quickKey: $("#quick-key"),
    quickKeyState: $("#quick-key-state"),
    compatFirst: $("#compat-first"),
    longDocHint: $("#longdoc-hint"),
    helpTip: $("#help-tip"),
    btnSettingsEntry: $("#btn-settings-entry"),
    btnHeroSettings: $("#btn-hero-settings"),
    zoteroStatus: $("#zotero-status"),
    zoteroDownload: $("#zotero-download"),
    zoteroSettingsManageWrap: $("#zotero-settings-manage-wrap"),
    zoteroSettingsManage: $("#zotero-settings-manage"),
    zoteroCallout: $("#zotero-callout"),
    zoteroCalloutVersion: $("#zotero-callout-version"),
    zoteroCalloutDownload: $("#zotero-callout-download"),
    zoteroConnectToggle: $("#zotero-connect-toggle"),
    zoteroConnectPanel: $("#zotero-connect-panel"),
    zoteroConnectHost: $("#zotero-connect-host"),
    zoteroTokenRow: $("#zotero-token-row"),
    zoteroTokenValue: $("#zotero-token-value"),
    zoteroTokenPlaceholder: $("#zotero-token-placeholder"),
    zoteroGenerateToken: $("#zotero-generate-token"),
    zoteroRevokeToken: $("#zotero-revoke-token"),
    zoteroPairNote: $("#zotero-pair-note"),
    zoteroPanelStatus: $("#zotero-panel-status"),
  };

  const zoteroUi = {
    info: null,
    force: false,
    expanded: false,
    code: "",
    busy: false,
    timer: null,
  };

  /* ------------------------------------------------------------- theme -- */
  const THEME_KEY = "babeldoc-theme";
  const THEMES = ["auto", "light", "dark"];

  function initialTheme() {
    const params = new URLSearchParams(location.search);
    const fromUrl = params.get("theme");
    if (fromUrl === "light" || fromUrl === "dark") return fromUrl;
    const stored = localStorage.getItem(THEME_KEY);
    return THEMES.includes(stored) ? stored : "auto";
  }

  function applyTheme(theme) {
    const root = document.documentElement;
    if (theme === "auto") root.removeAttribute("data-theme");
    else root.dataset.theme = theme;
    localStorage.setItem(THEME_KEY, theme);
    if (el.btnTheme) {
      el.btnTheme.title =
        theme === "auto" ? "外观：跟随系统" : theme === "dark" ? "外观：深色" : "外观：浅色";
    }
  }

  function cycleTheme() {
    const stored = localStorage.getItem(THEME_KEY) || "auto";
    const next = THEMES[(THEMES.indexOf(stored) + 1) % THEMES.length];
    applyTheme(next);
  }

  /* ----------------------------------------------------------- utilities -- */
  async function api(path, options = {}) {
    const opts = { ...options };
    if (opts.body && !(opts.body instanceof FormData)) {
      opts.headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
      opts.body = JSON.stringify(opts.body);
    }
    const response = await fetch(path, opts);
    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }
    if (!response.ok) {
      throw new Error((data && data.error) || `请求失败（${response.status}）`);
    }
    return data;
  }

  function toast(message, kind = "") {
    const node = document.createElement("div");
    node.className = `toast ${kind}`;
    node.textContent = message;
    el.toasts.appendChild(node);
    setTimeout(() => node.remove(), 4200);
  }

  function formatSize(bytes) {
    if (!bytes && bytes !== 0) return "—";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  }

  function totalPages() {
    return state.files.reduce((sum, item) => sum + (item.pages || 0), 0);
  }

  function prefersReducedMotion() {
    return Boolean(
      window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches
    );
  }

  function pulse(node) {
    if (!node || prefersReducedMotion()) return;
    node.classList.remove("bump");
    void node.offsetWidth;
    node.classList.add("bump");
    node.addEventListener("animationend", () => node.classList.remove("bump"), { once: true });
  }

  function spawnRipple(x, y) {
    if (prefersReducedMotion()) return;
    const node = document.createElement("span");
    node.className = "ripple";
    node.style.left = `${x}px`;
    node.style.top = `${y}px`;
    document.body.appendChild(node);
    node.addEventListener("animationend", () => node.remove(), { once: true });
    setTimeout(() => node.remove(), 1000);
  }

  /* ----------------------------------------------------------- tooltips --
   * One shared floating bubble for advanced-option explanations. The bubble
   * lives on <body> so neither the settings card's overflow nor the sheet's
   * scroll container can clip it; it is positioned in viewport coordinates
   * and clamped to the visible area. */
  const HELP_DELAY = 150;
  let helpTimer = null;
  let helpAnchor = null;

  function placeHelpTip() {
    if (!helpAnchor || !el.helpTip || el.helpTip.hidden) return;
    const anchorRect = helpAnchor.getBoundingClientRect();
    const tipRect = el.helpTip.getBoundingClientRect();
    const margin = 8;
    let top = anchorRect.top - tipRect.height - 8;
    if (top < margin) {
      const below = anchorRect.bottom + 8;
      top =
        below + tipRect.height <= window.innerHeight - margin
          ? below
          : Math.max(margin, window.innerHeight - tipRect.height - margin);
    }
    const centered = anchorRect.left + anchorRect.width / 2 - tipRect.width / 2;
    const left = Math.max(margin, Math.min(centered, window.innerWidth - tipRect.width - margin));
    el.helpTip.style.top = `${Math.round(top)}px`;
    el.helpTip.style.left = `${Math.round(left)}px`;
  }

  function showHelpTip(anchor) {
    if (!anchor || !el.helpTip) return;
    const text = anchor.getAttribute("data-help");
    if (!text) return;
    clearTimeout(helpTimer);
    helpTimer = null;
    helpAnchor = anchor;
    el.helpTip.textContent = text;
    el.helpTip.hidden = false;
    placeHelpTip();
  }

  function hideHelpTip() {
    clearTimeout(helpTimer);
    helpTimer = null;
    helpAnchor = null;
    if (el.helpTip) el.helpTip.hidden = true;
  }

  function scheduleHelpTip(anchor) {
    clearTimeout(helpTimer);
    helpTimer = setTimeout(() => showHelpTip(anchor), HELP_DELAY);
  }

  function bindHelpTips() {
    $$("[data-help]").forEach((anchor) => {
      anchor.addEventListener("pointerenter", (event) => {
        if (event.pointerType === "touch") return;
        scheduleHelpTip(anchor);
      });
      anchor.addEventListener("pointerleave", (event) => {
        if (event.pointerType === "touch") return;
        hideHelpTip();
      });
      /* focusin/focusout bubble from the checkbox and the ? button. */
      anchor.addEventListener("focusin", () => scheduleHelpTip(anchor));
      anchor.addEventListener("focusout", () => hideHelpTip());
    });
    /* Touch / click affordance for the ? button (also stops the label from
       toggling its checkbox when the fact was asked for). */
    $$(".help-dot").forEach((button) => {
      button.addEventListener("click", (event) => {
        event.preventDefault();
        event.stopPropagation();
        const anchor = button.closest("[data-help]");
        if (!el.helpTip.hidden && helpAnchor === anchor) hideHelpTip();
        else showHelpTip(anchor);
      });
    });
    window.addEventListener("scroll", placeHelpTip, true);
    window.addEventListener("resize", placeHelpTip);
    document.addEventListener(
      "keydown",
      (event) => {
        if (event.key === "Escape" && el.helpTip && !el.helpTip.hidden) {
          hideHelpTip();
          event.stopPropagation();
        }
      },
      true
    );
  }

  /* ------------------------------------------------------------- stages --
   * "entry"  — nothing uploaded yet, only the single drop target is shown.
   * "work"   — files present, the settings/action/results cards fade in.
   */
  const STAGE_OUT_MS = 190;
  const ENTRANCE_MS = 1100;
  let entranceTimer = null;

  function showStage(next, options = {}) {
    if (state.stage === next && !options.force) return;
    const animate = options.animate !== false;
    const target = next === "work" ? el.stageWork : el.stageEntry;
    const other = next === "work" ? el.stageEntry : el.stageWork;
    state.stage = next;
    document.body.dataset.stage = next;
    clearTimeout(state.stageTimer);

    const reveal = () => {
      other.hidden = true;
      other.classList.remove("stage-leaving", "stage-enter");
      target.hidden = false;
      target.classList.remove("stage-enter");
      void target.offsetWidth; /* restart the entrance animations */
      if (animate) {
        target.classList.add("stage-enter");
        clearTimeout(entranceTimer);
        entranceTimer = setTimeout(() => target.classList.remove("stage-enter"), ENTRANCE_MS);
      }
      if (next === "work") afterWorkReveal();
      window.scrollTo({ top: 0, behavior: prefersReducedMotion() ? "auto" : "smooth" });
    };

    if (!animate || prefersReducedMotion()) {
      reveal();
      return;
    }
    other.classList.remove("stage-enter");
    other.classList.add("stage-leaving");
    state.stageTimer = setTimeout(reveal, STAGE_OUT_MS);
  }

  function syncStage() {
    showStage(state.files.length ? "work" : "entry");
  }

  /* 顶栏品牌即首页入口：清掉当前选择并回到上传页。翻译进行中时保留
     工作区，避免把正在看的进度藏起来。 */
  function goHome() {
    if (state.running) {
      toast("翻译进行中，请等待完成或先取消任务", "bad");
      return;
    }
    state.files = [];
    state.jobId = null;
    state.cursor = 0;
    clearTimeout(state.timer);
    state.timer = null;
    el.progressBlock.hidden = true;
    el.resultCard.hidden = true;
    el.usageLine.hidden = true;
    el.log.hidden = true;
    el.log.textContent = "";
    el.btnLog.setAttribute("aria-expanded", "false");
    renderFiles();
    refreshSummary();
    syncStage();
    persistFiles();
    if (location.search || location.hash) {
      history.replaceState(null, "", "./");
    }
  }

  function openAdvanced() {
    el.advanced.hidden = false;
    el.btnAdvanced.setAttribute("aria-expanded", "true");
  }

  /* 模型、API 地址与 Key 现在都在设置面板的首屏分组里，第一次上传后
     无需再预先展开「高级设置」；#advanced 深链仍然可用。 */
  function afterWorkReveal() {
    if (location.hash === "#advanced") openAdvanced();
  }

  /* ------------------------------------------------------------- render -- */
  function renderLanguages() {
    const options = state.boot.languages
      .map((lang) => `<option value="${lang.code}">${lang.label}</option>`)
      .join("");
    el.langOut.innerHTML = options;
    el.langIn.innerHTML = options;
    el.quickLangOut.innerHTML = options;
    el.quickLangIn.innerHTML = options;
  }

  function renderProviders() {
    const providerOptions = state.boot.providers
      .map((item) => `<option value="${item.id}">${item.name}</option>`)
      .join("");
    el.provider.innerHTML = providerOptions;
    el.quickProvider.innerHTML = providerOptions;
    state.providerModels = {};
    state.boot.providers.forEach((item) => {
      state.providerModels[item.id] = {
        models: item.models,
        base_url: item.base_url,
        hint: item.hint,
        thinking: Boolean(item.thinking),
      };
    });
  }

  function renderModelOptions(providerId) {
    const preset = state.providerModels[providerId] || { models: [] };
    const modelOptions = preset.models
      .map((name) => `<option value="${name}"></option>`)
      .join("");
    el.modelOptions.innerHTML = modelOptions;
    el.quickModelOptions.innerHTML = modelOptions;
  }

  /* ---------------------------------------------------- model comboboxes --
   * Edge's app window often ignores the click target of a native datalist
   * arrow, so both model fields also get a real chevron + menu. The existing
   * <datalist> elements stay in the DOM as a fallback, and free typing keeps
   * working: the input remains the source of truth, options only fill it. */
  const modelCombos = [];

  function providerIdFor(select) {
    return (select && select.value) || el.provider.value;
  }

  function providerModelList(providerId) {
    const preset = state.providerModels[providerId] || {};
    return Array.isArray(preset.models) ? preset.models.slice() : [];
  }

  function closeAllCombos(except) {
    modelCombos.forEach((combo) => {
      if (combo !== except) combo.closeMenu();
    });
  }

  function refreshModelCombos() {
    modelCombos.forEach((combo) => combo.refresh());
  }

  function createModelCombo({ input, toggle, menu, providerSelect }) {
    if (!input || !toggle || !menu) return null;
    let open = false;
    let options = [];
    let activeIndex = -1;

    function build() {
      const models = providerModelList(providerIdFor(providerSelect));
      const current = input.value.trim();
      if (!models.length) {
        menu.innerHTML =
          '<p class="combo-empty" role="presentation">可直接输入自定义模型</p>';
      } else {
        const rows = models
          .map((name) => {
            const selected = name === current;
            return (
              `<button type="button" class="combo-option${selected ? " is-selected" : ""}"` +
              ` role="option" tabindex="-1" aria-selected="${selected}"` +
              ` data-value="${escapeHtml(name)}">` +
              `<span class="combo-option-text">${escapeHtml(name)}</span>` +
              `${selected ? '<span class="combo-check" aria-hidden="true">✓</span>' : ""}` +
              "</button>"
            );
          })
          .join("");
        menu.innerHTML =
          `${rows}<p class="combo-note" role="presentation">也可直接输入自定义模型</p>`;
      }
      options = $$(".combo-option", menu);
      options.forEach((option) => {
        option.addEventListener("click", () => choose(option.dataset.value || ""));
      });
      activeIndex = -1;
    }

    function place() {
      if (!open) return;
      const rect = input.getBoundingClientRect();
      const width = Math.min(Math.max(rect.width, 180), 340);
      menu.style.width = `${Math.round(width)}px`;
      const menuRect = menu.getBoundingClientRect();
      const margin = 8;
      const left = Math.max(
        margin,
        Math.min(rect.left, window.innerWidth - width - margin)
      );
      let top = rect.bottom + 4;
      if (top + menuRect.height > window.innerHeight - margin) {
        const above = rect.top - menuRect.height - 4;
        top =
          above >= margin
            ? above
            : Math.max(margin, window.innerHeight - menuRect.height - margin);
      }
      menu.style.left = `${Math.round(left)}px`;
      menu.style.top = `${Math.round(top)}px`;
    }

    function setActive(index, scroll = true) {
      if (!options.length) {
        activeIndex = -1;
        return;
      }
      activeIndex = ((index % options.length) + options.length) % options.length;
      options.forEach((option, i) =>
        option.classList.toggle("is-active", i === activeIndex)
      );
      if (scroll && options[activeIndex]) {
        options[activeIndex].scrollIntoView({ block: "nearest" });
      }
    }

    function closeMenu() {
      if (!open) return;
      open = false;
      menu.hidden = true;
      toggle.setAttribute("aria-expanded", "false");
      input.setAttribute("aria-expanded", "false");
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
    }

    function openMenu() {
      if (input.disabled || toggle.disabled) return;
      closeAllCombos(combo);
      build();
      open = true;
      menu.hidden = false;
      toggle.setAttribute("aria-expanded", "true");
      input.setAttribute("aria-expanded", "true");
      place();
      const selected = options.findIndex((option) =>
        option.classList.contains("is-selected")
      );
      setActive(selected >= 0 ? selected : -1, false);
      window.addEventListener("scroll", place, true);
      window.addEventListener("resize", place);
    }

    function refresh() {
      build();
      if (open) place();
    }

    function choose(value) {
      input.value = value;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));
      closeMenu();
      input.focus();
    }

    input.addEventListener("keydown", (event) => {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        if (!open) {
          openMenu();
          return;
        }
        setActive(activeIndex + (event.key === "ArrowDown" ? 1 : -1));
        return;
      }
      if (event.key === "Enter" && open) {
        event.preventDefault();
        if (activeIndex >= 0 && options[activeIndex]) {
          choose(options[activeIndex].dataset.value || "");
        } else {
          closeMenu();
        }
        return;
      }
      if (event.key === "Escape" && open) {
        event.preventDefault();
        event.stopPropagation();
        closeMenu();
        return;
      }
      if (open && event.key === "Home") {
        event.preventDefault();
        setActive(0);
        return;
      }
      if (open && event.key === "End") {
        event.preventDefault();
        setActive(options.length - 1);
        return;
      }
      /* Tabbing out of the field should not leave a floating menu behind. */
      if (open && event.key === "Tab") closeMenu();
    });

    toggle.addEventListener("click", (event) => {
      event.preventDefault();
      if (open) {
        closeMenu();
      } else {
        openMenu();
        input.focus();
      }
    });

    /* A pointerdown outside both the field and the menu dismisses it. */
    document.addEventListener("pointerdown", (event) => {
      if (!open) return;
      const target = event.target;
      if (menu.contains(target) || input.contains(target) || toggle.contains(target)) {
        return;
      }
      closeMenu();
    });
    window.addEventListener("blur", closeMenu);

    const combo = { input, toggle, menu, build, refresh, openMenu, closeMenu };
    modelCombos.push(combo);
    return combo;
  }

  function bindModelCombos() {
    createModelCombo({
      input: el.quickModel,
      toggle: el.quickModelToggle,
      menu: el.quickModelMenu,
      providerSelect: el.quickProvider,
    });
    createModelCombo({
      input: el.model,
      toggle: el.modelToggle,
      menu: el.modelMenu,
      providerSelect: el.provider,
    });
  }

  /* Docs of 30+ pages are where upstream blank-output bugs surface; suggest
     the compat switch without ever turning it on for the user. */
  function updateLongDocHint() {
    if (!el.longDocHint) return;
    const pages = totalPages();
    if (pages >= 30) {
      el.longDocHint.innerHTML =
        `当前文档共 <strong>${pages}</strong> 页，属于长文档；` +
        "若译文出现空白，建议开启兼容性优先后重译";
      el.longDocHint.hidden = false;
    } else {
      el.longDocHint.hidden = true;
    }
  }

  function renderGlossarySelect() {
    const current = el.glossary.value;
    const options = ['<option value="">不使用术语库</option>']
      .concat(
        state.glossaries.map(
          (item) => `<option value="${item.id}">${item.name}（${item.count} 条）</option>`
        )
      )
      .join("");
    el.glossary.innerHTML = options;
    el.quickGlossary.innerHTML = options;
    if (current && state.glossaries.some((g) => g.id === current)) {
      el.glossary.value = current;
      el.quickGlossary.value = current;
    }
  }

  function renderPageModeOptions() {
    const pages = totalPages();
    const suffix = pages ? `（共 ${pages} 页）` : "";
    const current = el.pageMode.value;
    el.pageMode.innerHTML = [
      `<option value="all">全部页${suffix}</option>`,
      '<option value="custom">自定义范围…</option>',
    ].join("");
    if (current === "custom") el.pageMode.value = "custom";
  }

  function selectedFiles() {
    return state.files.filter((file) => file.selected !== false);
  }

  function renderFiles() {
    el.dropZone.classList.toggle("compact", state.files.length > 0);
    if (!state.files.length) {
      el.fileList.hidden = true;
      el.fileList.innerHTML = "";
      if (el.batchToolbar) el.batchToolbar.hidden = true;
      return;
    }
    if (el.batchToolbar) el.batchToolbar.hidden = false;
    const chosen = selectedFiles().length;
    if (el.batchCount) {
      el.batchCount.textContent = chosen === state.files.length
        ? `${state.files.length} 篇待翻译`
        : `已选 ${chosen} / ${state.files.length} 篇`;
    }
    if (el.batchSelectAll) {
      el.batchSelectAll.checked = chosen > 0 && chosen === state.files.length;
      el.batchSelectAll.indeterminate = chosen > 0 && chosen < state.files.length;
      el.batchSelectAll.disabled = state.running;
    }
    el.fileList.hidden = false;
    el.fileList.innerHTML = state.files
      .map((file, index) => {
        const chosenFile = file.selected !== false;
        return `
        <div class="file-row${chosenFile ? "" : " unselected"}" data-path="${escapeHtml(file.path)}" style="--i:${index}">
          <label class="file-check" title="${chosenFile ? "不翻译这篇" : "选择这篇"}">
            <input class="file-checkbox" type="checkbox" data-path="${escapeHtml(file.path)}"
                   ${chosenFile ? "checked" : ""} ${state.running ? "disabled" : ""}
                   aria-label="${chosenFile ? "取消选择" : "选择"} ${escapeHtml(file.name)}">
          </label>
          <div class="file-badge" aria-hidden="true">${chosenFile ? String(index + 1).padStart(2, "0") : "—"}</div>
          <div class="file-body">
            <div class="file-name" title="${escapeHtml(file.path)}">${escapeHtml(file.name)}</div>
            <div class="file-meta">${file.pages ? `${file.pages} 页` : "页数未知"} · ${formatSize(file.size)}</div>
          </div>
          <button class="file-remove" type="button" title="移除" aria-label="移除 ${escapeHtml(file.name)}"
                  ${state.running ? "disabled" : ""}>✕</button>
        </div>`;
      })
      .join("");
    $$(".file-remove", el.fileList).forEach((button) => {
      button.addEventListener("click", () => removeFile(button.closest(".file-row")));
    });
    $$(".file-checkbox", el.fileList).forEach((input) => {
      input.addEventListener("change", () => {
        const file = state.files.find((item) => item.path === input.dataset.path);
        if (!file) return;
        file.selected = input.checked;
        renderFiles();
        refreshSummary();
        persistFiles();
      });
    });
  }

  function removeFile(row) {
    if (!row) return;
    if (state.running) {
      toast("翻译进行中，先取消任务再移除文件", "bad");
      return;
    }
    const path = row.dataset.path || "";
    if (!state.files.some((file) => file.path === path)) return;

    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      const index = state.files.findIndex((file) => file.path === path);
      if (index >= 0) state.files.splice(index, 1);
      renderFiles();
      refreshSummary();
      syncStage();
      persistFiles();
    };

    if (prefersReducedMotion()) {
      finish();
      return;
    }
    row.classList.add("removing");
    row.addEventListener("animationend", finish, { once: true });
    setTimeout(finish, 260);
  }

  function escapeHtml(text) {
    return String(text ?? "").replace(/[&<>"']/g, (ch) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[ch]));
  }

  function refreshSummary() {
    const chosen = selectedFiles();
    if (!state.files.length) {
      el.summary.textContent = "还没有添加文件";
    } else if (!chosen.length) {
      el.summary.textContent = "还没有勾选要翻译的 PDF";
    } else {
      const pages = chosen.reduce((sum, file) => sum + (Number(file.pages) || 0), 0);
      const scope = chosen.length === state.files.length
        ? `<strong>${chosen.length}</strong> 个文件`
        : `已选 <strong>${chosen.length}</strong> / ${state.files.length} 个文件`;
      el.summary.innerHTML = `${scope}${
        pages ? ` · 共 <strong>${pages}</strong> 页` : ""
      }`;
    }
    el.btnStart.disabled = !chosen.length || state.running;
    el.btnStart.textContent = state.running
      ? (chosen.length > 1 ? "批量翻译中…" : "翻译中…")
      : chosen.length > 1
        ? `批量翻译 ${chosen.length} 篇`
        : "开始翻译";
    renderPageModeOptions();
    updateLongDocHint();
    if (state.files.length) pulse(el.summary);
  }

  function renderEngine(info) {
    const publicShared = Boolean(state.boot && state.boot.public_shared);
    if (info.available) {
      el.enginePill.classList.add("ok");
      el.enginePill.classList.remove("bad");
      el.engineText.textContent = info.version ? `BabelDOC ${info.version}` : "BabelDOC 已就绪";
      el.enginePath.textContent = publicShared ? "公网共享入口 · 独立访客工作区" : info.path;
    } else {
      el.enginePill.classList.add("bad");
      el.enginePill.classList.remove("ok");
      el.engineText.textContent = "未检测到 BabelDOC";
      el.enginePath.textContent = "请先运行：uv tool install babeldoc";
    }
    /* Narrow toolbars hide the label but keep the status dot; the full text
       stays available as a tooltip / accessible name. */
    el.enginePill.title = el.engineText.textContent;
    el.enginePill.setAttribute("aria-label", el.engineText.textContent);
  }

  /* -------------------------------------------------------------- pricing --
   * The settings sheet shows the synced official price and only reveals the
   * manual inputs when the user explicitly opts in.  A provider/model switch
   * refreshes the quote after a short debounce. */
  function formatPriceValue(value) {
    const number = Number(value);
    if (!Number.isFinite(number)) return "—";
    if (number === 0) return "0";
    const digits = number < 0.01 ? 4 : number < 1 ? 3 : 2;
    return number.toFixed(digits).replace(/\.?0+$/, "");
  }

  function formatPriceStamp(value) {
    const date = new Date(value);
    if (!value || Number.isNaN(date.getTime())) return "";
    const pad = (part) => String(part).padStart(2, "0");
    return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }

  function setPriceBadge(label, stateName) {
    if (!el.priceBadge) return;
    el.priceBadge.textContent = label;
    el.priceBadge.dataset.state = stateName;
  }

  function renderPrice(data) {
    const price = data && data.price;
    if (!price) {
      setPriceBadge("未知", "unknown");
      el.priceDetail.textContent = "未匹配到该模型的价格";
      el.priceMeta.textContent = "可稍后刷新，或开启手动覆盖";
      return;
    }
    const symbol = price.symbol || "";
    if (price.source === "free") {
      el.priceDetail.textContent = "免费接口，不产生模型费用";
    } else {
      const parts = [
        `输入 ${symbol}${formatPriceValue(price.input)}`,
        `输出 ${symbol}${formatPriceValue(price.output)}`,
      ];
      if (Number(price.cached) > 0) {
        parts.push(`缓存命中 ${symbol}${formatPriceValue(price.cached)}`);
      }
      el.priceDetail.textContent = `${parts.join(" · ")} · 每百万 tokens`;
    }
    const meta = [];
    if (price.source_label) meta.push(price.source_label);
    if (price.updated_at) meta.push(`${formatPriceStamp(price.updated_at)} 更新`);
    if (price.stale) meta.push("缓存价");
    if (price.note) meta.push(price.note);
    el.priceMeta.textContent = meta.join(" · ");

    const badge = {
      official: ["官网", "official"],
      official_api: ["官网", "official"],
      catalog: ["自动", "catalog"],
      table: ["内置", "table"],
      free: ["免费", "free"],
    }[price.source] || ["未知", "unknown"];
    if (price.stale && price.source !== "table") {
      badge[0] = "缓存";
      badge[1] = "stale";
    }
    setPriceBadge(badge[0], badge[1]);
  }

  function syncManualPrice() {
    if (!el.priceManual || !el.priceManualEnabled) return;
    const manual = el.priceManualEnabled.checked;
    el.priceManual.hidden = !manual;
    const price = state.pricing && state.pricing.price;
    if (!manual || !price) return;
    if (!el.priceInput.value) el.priceInput.value = price.input;
    if (!el.priceOutput.value) el.priceOutput.value = price.output;
    if (!el.priceCurrency.value && price.currency) el.priceCurrency.value = price.currency;
  }

  async function loadPrice(refresh = false) {
    if (!el.provider || !el.priceDetail) return;
    const provider = el.provider.value;
    const model = (el.model.value || "").trim();
    if (!provider || !model) {
      setPriceBadge("待定", "loading");
      el.priceDetail.textContent = "选择模型后自动获取官网价格";
      el.priceMeta.textContent = "";
      return;
    }
    const seq = ++state.priceSeq;
    setPriceBadge(refresh ? "同步中" : "读取中", "loading");
    el.priceDetail.textContent = refresh ? "正在从官网获取最新价格…" : "正在读取官网价格…";
    el.priceMeta.textContent = "";
    try {
      const data = refresh
        ? await api("api/pricing/refresh", {
            method: "POST",
            body: { provider, model },
          })
        : await api(
            `api/pricing?provider=${encodeURIComponent(provider)}&model=${encodeURIComponent(model)}`
          );
      if (seq !== state.priceSeq) return;
      state.pricing = data;
      renderPrice(data);
      syncManualPrice();
      /* On a cold start the background sync may still be running; retry shortly
         after so a transient "built-in price" becomes the official quote
         without the user pressing anything. */
      if (data && data.price && data.price.source === "table") {
        const key = `${provider}|${model}`;
        const stillSyncing = Boolean(data.status && data.status.refreshing);
        if (state.priceRetryKey !== key || stillSyncing) {
          state.priceRetryKey = key;
          clearTimeout(state.priceTimer);
          state.priceTimer = setTimeout(() => {
            loadPrice();
          }, 6000);
        }
      }
    } catch (error) {
      if (seq !== state.priceSeq) return;
      state.pricing = null;
      setPriceBadge("失败", "error");
      el.priceDetail.textContent = "价格获取失败";
      el.priceMeta.textContent = "可稍后重试，或开启手动覆盖";
    }
  }

  function queuePriceRefresh(delay = 250) {
    clearTimeout(state.priceTimer);
    state.priceRetryKey = "";
    state.priceTimer = setTimeout(() => {
      loadPrice();
    }, delay);
  }

  /* ------------------------------------------------------------ settings -- */
  function applySettings(settings) {
    const providerId = settings.active_provider || "zhipu";
    el.provider.value = providerId;
    renderModelOptions(providerId);

    const providerState = (settings.providers || {})[providerId] || {};
    const preset = state.providerModels[providerId] || {};

    el.langOut.value = settings.lang_out || "zh";
    el.langIn.value = settings.lang_in || "en";
    el.pageMode.value = settings.page_mode || "all";
    el.pageRange.value = settings.page_range || "";
    el.pageRange.hidden = el.pageMode.value !== "custom";
    el.dualMode.value = settings.dual_mode || "side";
    el.autoGlossary.checked = settings.auto_glossary !== false;
    el.saveGlossary.checked = settings.save_glossary !== false;
    el.skipReferences.checked = settings.skip_references !== false;
    el.referencePage.value = settings.reference_page || "";
    el.priceInput.value = settings.price_input || "";
    el.priceOutput.value = settings.price_output || "";
    el.priceCurrency.value = settings.price_currency || "";
    el.priceManualEnabled.checked = settings.price_mode === "manual";
    syncManualPrice();
    el.outputDir.value = settings.output_dir || "";
    el.watermark.value = settings.watermark || "no_watermark";
    el.qps.value = settings.qps || 4;
    el.poolWorkers.value = settings.pool_workers || 8;
    el.thinkingMode.value = settings.thinking_mode || "off";
    el.termModel.value = settings.term_model || "";
    el.customPrompt.value = settings.custom_prompt || "";
    el.skipScanned.checked = !!settings.skip_scanned;
    el.ocrWorkaround.checked = !!settings.ocr_workaround;
    el.compatFirst.checked = !!settings.compat_first;
    el.openWhenDone.checked = settings.open_when_done !== false;
    el.rememberKey.checked = !!providerState.remember;
    el.baseUrl.value = providerState.base_url || preset.base_url || "";
    el.model.value = providerState.model || (preset.models && preset.models[0]) || "";
    // The server never sends the key back any more. An empty field means
    // "keep whatever is already stored", so the panel can be reopened safely.
    el.apiKey.value = "";
    syncProviderFields(providerId);

    const ids = settings.glossary_ids || [];
    el.glossary.value = ids.length ? ids[0] : "";
    renderPageModeOptions();
    updateSettingsSummary();
    loadPrice();
  }

  function collectSettings() {
    const providerId = el.provider.value;
    const providers = JSON.parse(JSON.stringify(state.providers || {}));
    providers[providerId] = {
      base_url: el.baseUrl.value.trim(),
      model: el.model.value.trim(),
      remember: el.rememberKey.checked,
      // Omitted when untouched: the server keeps the stored key instead of
      // wiping it, which used to happen whenever the panel was saved again.
      ...((el.apiKey.value || "").trim() ? { api_key: el.apiKey.value.trim() } : {}),
    };
    const glossaryId = el.glossary.value;
    return {
      active_provider: providerId,
      providers,
      lang_in: el.langIn.value,
      lang_out: el.langOut.value,
      page_mode: el.pageMode.value,
      page_range: el.pageRange.value.trim(),
      dual_mode: el.dualMode.value,
      glossary_ids: glossaryId ? [glossaryId] : [],
      auto_glossary: el.autoGlossary.checked,
      save_glossary: el.saveGlossary.checked,
      skip_references: el.skipReferences.checked,
      reference_page: el.referencePage.value.trim(),
      price_input: el.priceInput.value.trim(),
      price_output: el.priceOutput.value.trim(),
      price_currency: el.priceCurrency.value,
      price_mode: el.priceManualEnabled.checked ? "manual" : "auto",
      output_dir: el.outputDir.value.trim(),
      watermark: el.watermark.value,
      open_when_done: el.openWhenDone.checked,
      qps: Number(el.qps.value) || 4,
      pool_workers: Number(el.poolWorkers.value) || 8,
      thinking_mode: el.thinkingMode.value || "off",
      custom_prompt: el.customPrompt.value,
      skip_scanned: el.skipScanned.checked,
      ocr_workaround: el.ocrWorkaround.checked,
      compat_first: el.compatFirst.checked,
      term_model: el.termModel.value.trim(),
      term_model_enabled: Boolean(el.termModel.value.trim()),
    };
  }

  function optionLabel(select) {
    const option = select.options[select.selectedIndex];
    return option ? option.textContent.trim() : "";
  }

  function updateSettingsSummary() {
    if (!el.quickProvider) return;
    el.quickProvider.value = el.provider.value;
    el.quickModel.value = el.model.value;
    el.quickModel.disabled = el.model.disabled;
    el.quickLangIn.value = el.langIn.value;
    el.quickLangOut.value = el.langOut.value;
    el.quickDual.value = el.dualMode.value;
    el.quickGlossary.value = el.glossary.value;
    updateKeyStatus();
  }

  /* Only the *state* of the active provider's key is surfaced here — never
     the key itself. */
  function activeKeyStatus() {
    const providerId = el.provider.value;
    if (providerId === "google_free") {
      return {
        label: "无需 Key",
        state: "free",
        title: "内置免费接口，无需填写 API Key",
      };
    }
    const key = (el.apiKey.value || "").trim();
    const storedKey = Boolean(((state.providers || {})[el.provider.value] || {}).api_key_set);
    if (!key && !storedKey) {
      return { label: "未填写", state: "empty", title: "还没有填写 API Key，点击填写" };
    }
    if (!key && storedKey) {
      return {
        label: "已保存",
        state: "saved",
        title: "Key 已保存在当前工作区，页面不再回显",
      };
    }
    if (!el.rememberKey.checked) {
      return {
        label: "未保存",
        state: "warn",
        title: "已填写但未勾选「记住 Key」，重启应用后需要重新填写",
      };
    }
    return { label: "已保存", state: "saved", title: "Key 已保存在当前工作区" };
  }

  function updateKeyStatus() {
    if (!el.quickKey || !el.quickKeyState) return;
    const status = activeKeyStatus();
    el.quickKeyState.textContent = status.label;
    el.quickKeyState.dataset.state = status.state;
    el.quickKey.title = `API Key：${status.label} · ${status.title}`;
    el.quickKey.setAttribute("aria-label", `API Key：${status.label}，点击打开设置`);
  }

  /* Jump straight to the key field: open the existing sheet and focus
     #api-key (it now lives next to the model field; autosave picks the edit up). */
  function openKeySettings() {
    openSettingsSheet();
    el.apiKey.focus();
  }

  function syncProviderFields(providerId) {
    const free = providerId === "google_free";
    el.baseUrl.disabled = free;
    el.apiKey.disabled = free;
    el.model.disabled = free;
    if (el.quickModel) {
      el.quickModel.disabled = free;
      el.quickModel.placeholder = free ? "内置 Google 翻译" : "模型名称";
    }
    [el.modelToggle, el.quickModelToggle].forEach((node) => {
      if (node) node.disabled = free;
    });
    if (free) closeAllCombos(null);
    el.baseUrl.placeholder = free ? "内置免费接口，无需填写" : "https://…/v1";
    const storedProvider = (state.providers || {})[providerId] || {};
    if (free) {
      el.apiKey.placeholder = "无需 API Key";
    } else if (storedProvider.api_key_set) {
      el.apiKey.placeholder = `已保存 ${storedProvider.api_key_hint || ""}（留空则不修改）`;
    } else {
      el.apiKey.placeholder = "sk-…";
    }
    if (el.thinkingMode) {
      const preset = state.providerModels[providerId] || {};
      const supported = Boolean(preset.thinking);
      el.thinkingMode.disabled = !supported;
      el.thinkingMode.title = supported
        ? "关闭后模型不再先推理再翻译：输出 tokens 约为 1/4，速度更快"
        : "当前服务商不支持该开关，设置会被忽略";
    }
    if (free) {
      el.baseUrl.value = "";
      el.apiKey.value = "";
      el.model.value = "google-translate";
    }
  }

  function openSettingsSheet() {
    updateSettingsSummary();
    updateLongDocHint();
    refreshZoteroStatus();
    el.settingsModal.hidden = false;
    document.body.classList.add("settings-open");
    if (el.btnSettingsEntry) el.btnSettingsEntry.setAttribute("aria-expanded", "true");
    el.settingsClose.focus();
  }

  /* ------------------------------------------------------------- Zotero -- *
     A website cannot inspect local desktop add-ons. "connected" therefore
     means this ReadPI workspace has actually heard from its Zotero plugin
     (or the private owner flow already has its library snapshot). The card
     disappears on that real connection, not merely on a download click. */
  function zoteroBaseUrl() {
    try {
      const url = new URL("./", window.location.href);
      url.search = "";
      url.hash = "";
      return url.href.replace(/\/$/, "");
    } catch {
      return location.origin;
    }
  }

  function setZoteroPanelStatus(message = "", kind = "") {
    if (!el.zoteroPanelStatus) return;
    el.zoteroPanelStatus.textContent = message;
    if (kind) el.zoteroPanelStatus.dataset.kind = kind;
    else delete el.zoteroPanelStatus.dataset.kind;
  }

  function renderZoteroIntegration() {
    const data = zoteroUi.info || {};
    const plugin = data.plugin || {};
    const available = Boolean(plugin.available);
    const connected = Boolean(data.connected);
    const pairingEnabled = Boolean(data.pairing_enabled);
    const version = plugin.version ? `v${plugin.version}` : "";
    const count = Number(data.token_count) || 0;
    const maxTokens = Number(data.max_tokens) || 5;

    const showCallout = available && (!connected || zoteroUi.force);
    if (el.zoteroCallout) el.zoteroCallout.hidden = !showCallout;
    if (el.zoteroCalloutVersion) {
      el.zoteroCalloutVersion.textContent = available
        ? `ReadPI 插件 ${version}${connected && zoteroUi.force ? " · 已连接" : ""}`
        : "插件安装包暂不可用";
    }
    if (el.zoteroCalloutDownload) el.zoteroCalloutDownload.hidden = !available;
    if (el.zoteroConnectToggle) {
      el.zoteroConnectToggle.hidden = !pairingEnabled;
      el.zoteroConnectToggle.textContent = connected
        ? "管理 Zotero 连接"
        : data.paired
          ? "继续连接 Zotero"
          : "已安装？连接当前工作区";
      el.zoteroConnectToggle.setAttribute(
        "aria-expanded",
        String(Boolean(zoteroUi.expanded && showCallout && pairingEnabled))
      );
    }
    if (el.zoteroConnectPanel) {
      el.zoteroConnectPanel.hidden = !(showCallout && pairingEnabled && zoteroUi.expanded);
    }
    if (el.zoteroConnectHost) el.zoteroConnectHost.textContent = zoteroBaseUrl();
    if (el.zoteroGenerateToken) {
      el.zoteroGenerateToken.disabled = zoteroUi.busy || count >= maxTokens;
      el.zoteroGenerateToken.textContent = zoteroUi.busy
        ? "正在生成…"
        : count >= maxTokens
          ? "连接码已达上限"
          : count > 0
            ? "生成新的连接码"
            : "生成连接码";
    }
    if (el.zoteroRevokeToken) {
      el.zoteroRevokeToken.hidden = !data.paired;
      el.zoteroRevokeToken.disabled = zoteroUi.busy;
    }
    if (el.zoteroPairNote) {
      el.zoteroPairNote.textContent = count > 0
        ? `当前工作区有 ${count}/${maxTokens} 个连接码；旧连接码在重置前仍可用。`
        : pairingEnabled
          ? "一个连接码对应一台电脑，只为当前工作区授权。"
          : "";
    }
    if (el.zoteroTokenRow) el.zoteroTokenRow.hidden = !zoteroUi.code;
    if (el.zoteroTokenValue && zoteroUi.code) el.zoteroTokenValue.textContent = zoteroUi.code;
    if (el.zoteroTokenPlaceholder) {
      el.zoteroTokenPlaceholder.hidden = Boolean(zoteroUi.code);
      el.zoteroTokenPlaceholder.textContent = data.paired
        ? "当前工作区已有连接码。为安全起见不会再次显示；遗失时请生成新的或断开全部后重连。"
        : "点击下方按钮生成 · 一个连接码对应一台电脑";
    }

    if (el.zoteroStatus) {
      if (!zoteroUi.info) {
        el.zoteroStatus.textContent = "无法读取 Zotero 集成状态";
      } else if (!available) {
        el.zoteroStatus.textContent = "插件安装包缺失，请重新安装或更新 ReadPI";
      } else if (connected) {
        const linked = Number(data.link_count) || 0;
        el.zoteroStatus.textContent = `插件 ${version} 已连接${linked ? ` · 已关联 ${linked} 篇` : ""}`;
      } else if (data.paired) {
        el.zoteroStatus.textContent = `已生成 ${count} 个连接码，等待 Zotero 插件连接当前工作区`;
      } else {
        el.zoteroStatus.textContent = `插件 ${version} 可下载 · 尚未连接当前工作区`;
      }
    }
    if (el.zoteroDownload) {
      el.zoteroDownload.hidden = !available;
      el.zoteroDownload.textContent = connected ? "下载 / 更新插件" : "下载插件";
      if (version) el.zoteroDownload.download = `babeldoc-zotero-${plugin.version}.xpi`;
    }
    if (el.zoteroSettingsManageWrap) {
      el.zoteroSettingsManageWrap.hidden = !pairingEnabled || !available;
    }
    if (el.zoteroSettingsManage) {
      el.zoteroSettingsManage.textContent = connected
        ? "连接另一台电脑 / 管理 Zotero 连接"
        : data.paired
          ? "继续连接 Zotero / 管理连接码"
          : "已安装 Zotero 插件？生成连接码";
    }
  }

  async function refreshZoteroIntegration(options = {}) {
    try {
      const data = await api("api/zotero/integration");
      zoteroUi.info = data && typeof data === "object" ? data : null;
      renderZoteroIntegration();
      return zoteroUi.info;
    } catch (error) {
      if (!options.quiet) {
        if (el.zoteroStatus) el.zoteroStatus.textContent = `无法读取集成状态：${error.message}`;
        setZoteroPanelStatus(`无法读取 Zotero 连接状态：${error.message}`, "bad");
      }
      return null;
    }
  }

  /* Kept for existing callers: settings opening refreshes the same public-safe
     summary used by the homepage card instead of the owner-only debug status. */
  function refreshZoteroStatus() {
    return refreshZoteroIntegration({ quiet: false });
  }

  function toggleZoteroPanel(forceOpen = false) {
    const opening = forceOpen === true ? true : !zoteroUi.expanded;
    zoteroUi.expanded = opening;
    if (opening && zoteroUi.info && zoteroUi.info.connected) zoteroUi.force = true;
    if (!opening && zoteroUi.info && zoteroUi.info.connected) zoteroUi.force = false;
    renderZoteroIntegration();
  }

  async function copyZoteroText(text) {
    if (!text) throw new Error("没有可复制的内容");
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      try {
        await navigator.clipboard.writeText(text);
        return;
      } catch {
        /* fall back to a temporary selection for older/non-secure contexts */
      }
    }
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    area.style.pointerEvents = "none";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand && document.execCommand("copy");
    area.remove();
    if (!ok) throw new Error("浏览器不允许自动复制，请手动选中复制");
  }

  async function generateZoteroToken() {
    if (zoteroUi.busy) return;
    zoteroUi.busy = true;
    renderZoteroIntegration();
    setZoteroPanelStatus("正在为当前工作区生成连接码…");
    try {
      const result = await api("api/zotero/pair", { method: "POST", body: {} });
      if (!result || !result.token) throw new Error("服务器没有返回连接码");
      zoteroUi.code = result.token;
      zoteroUi.busy = false;
      await refreshZoteroIntegration({ quiet: true });
      setZoteroPanelStatus("连接码已生成。把它粘贴到 Zotero 的 ReadPI 设置并点「检测」。", "good");
      try {
        await copyZoteroText(result.token);
        setZoteroPanelStatus("连接码已生成并复制。请在 Zotero 设置 → ReadPI 中粘贴，然后点「检测」。", "good");
      } catch {
        setZoteroPanelStatus("连接码已生成。点击连接码右侧的「复制」，粘贴到 Zotero 设置 → ReadPI。", "good");
      }
    } catch (error) {
      zoteroUi.busy = false;
      renderZoteroIntegration();
      setZoteroPanelStatus(`生成失败：${error.message}`, "bad");
      toast(`生成 Zotero 连接码失败：${error.message}`, "bad");
    }
  }

  async function revokeZoteroTokens() {
    if (zoteroUi.busy) return;
    if (!confirm("断开当前工作区的全部 Zotero 连接？已连接的电脑需要新的连接码才能继续。")) return;
    zoteroUi.busy = true;
    renderZoteroIntegration();
    setZoteroPanelStatus("正在断开 Zotero 连接…");
    try {
      const result = await api("api/zotero/pair/revoke", { method: "POST", body: {} });
      zoteroUi.code = "";
      zoteroUi.busy = false;
      zoteroUi.force = true;
      await refreshZoteroIntegration({ quiet: true });
      setZoteroPanelStatus(`已断开 ${Number(result && result.removed) || 0} 个连接码；需要时请重新生成。`, "good");
      toast("已断开当前工作区的 Zotero 连接", "good");
    } catch (error) {
      zoteroUi.busy = false;
      renderZoteroIntegration();
      setZoteroPanelStatus(`断开失败：${error.message}`, "bad");
    }
  }

  function manageZoteroConnections() {
    closeSettingsSheet();
    zoteroUi.force = true;
    zoteroUi.expanded = true;
    renderZoteroIntegration();
    if (el.zoteroCallout) {
      el.zoteroCallout.scrollIntoView({
        behavior: prefersReducedMotion() ? "auto" : "smooth",
        block: "center",
      });
      if (el.zoteroConnectToggle) el.zoteroConnectToggle.focus({ preventScroll: true });
    }
  }

  function closeSettingsSheet() {
    el.settingsModal.hidden = true;
    document.body.classList.remove("settings-open");
    if (el.btnSettingsEntry) el.btnSettingsEntry.setAttribute("aria-expanded", "false");
    updateSettingsSummary();
  }

  function scheduleSave() {
    clearTimeout(state.saveTimer);
    state.saveTimer = setTimeout(async () => {
      try {
        const result = await api("api/settings", { method: "POST", body: collectSettings() });
        if (result && result.settings && result.settings.providers) {
          state.providers = result.settings.providers;
        }
      } catch {
        /* settings are best-effort */
      }
    }, 600);
  }

  function switchProvider() {
    const providerId = el.provider.value;
    renderModelOptions(providerId);
    const saved = (state.providers || {})[providerId];
    const preset = state.providerModels[providerId] || { models: [], base_url: "" };
    el.baseUrl.value = (saved && saved.base_url) || preset.base_url || "";
    el.model.value = (saved && saved.model) || (preset.models[0] || "");
    el.apiKey.value = "";
    el.rememberKey.checked = Boolean(saved && saved.remember);
    syncProviderFields(providerId);
    updateSettingsSummary();
    refreshModelCombos();
    scheduleSave();
    queuePriceRefresh(0);
  }

  /* --------------------------------------------------------------- files -- */
  function addFiles(items) {
    let added = 0;
    for (const item of items || []) {
      if (!item || !item.path) continue;
      if (state.files.some((file) => file.path === item.path)) continue;
      if (!/\.pdf$/i.test(item.path)) continue;
      state.files.push({ ...item, selected: true });
      added += 1;
    }
    if (added) {
      renderFiles();
      refreshSummary();
      syncStage();
      persistFiles();
      toast(`已添加 ${added} 个文件`, "good");
    }
    return added;
  }

  /* ------------------------------------------------------ session restore --
   * Opening 结果库 / 阅读器 leaves this page; keep the chosen files so coming
   * back to the same window lands on the same work state. */
  const FILE_KEY = "babeldoc-open-files";

  function persistFiles() {
    try {
      sessionStorage.setItem(
        FILE_KEY,
        JSON.stringify(state.files.map((file) => ({
          path: file.path,
          selected: file.selected !== false,
        })))
      );
    } catch {
      /* storage may be unavailable — restoring is only a convenience */
    }
  }

  async function restoreFiles() {
    if (state.files.length) return;
    let paths = [];
    const selectedByPath = new Map();
    try {
      const raw = JSON.parse(sessionStorage.getItem(FILE_KEY) || "[]");
      if (Array.isArray(raw)) {
        for (const item of raw) {
          if (typeof item === "string") {
            paths.push(item);
          } else if (item && typeof item.path === "string") {
            paths.push(item.path);
            selectedByPath.set(item.path, item.selected !== false);
          }
        }
      }
    } catch {
      return;
    }
    if (!paths.length) return;
    try {
      const result = await api("api/inspect", { method: "POST", body: { paths } });
      const files = result.files || [];
      if (!files.length) return;
      state.files = files.map((file) => ({
        ...file,
        selected: selectedByPath.has(file.path) ? selectedByPath.get(file.path) !== false : true,
      }));
      renderFiles();
      refreshSummary();
      syncStage();
    } catch {
      /* ignore: the file may have moved away */
    }
  }

  /* The library hands a PDF over as /?prepare=<abs path> (the `file` alias is
     accepted too). Loading it only preselects the file: the user still has to
     confirm the settings and press 开始翻译, so this never starts a job. A
     `job` parameter means the job-resume flow owns the page instead. */
  async function prepareFileFromUrl() {
    const params = new URLSearchParams(location.search);
    if (params.has("job")) return;
    const request = params.get("prepare") ?? params.get("file");
    if (request === null) return;
    const path = request || "";

    /* Clean the URL right away so a refresh does not reopen the same PDF. */
    params.delete("prepare");
    params.delete("file");
    const query = params.toString();
    history.replaceState(
      null,
      "",
      `${location.pathname}${query ? `?${query}` : ""}${location.hash}`
    );

    let files = [];
    if (path) {
      try {
        const result = await api("api/inspect", { method: "POST", body: { paths: [path] } });
        files = Array.isArray(result && result.files) ? result.files : [];
      } catch {
        files = [];
      }
    }
    if (!files.length) {
      toast("无法打开这篇 PDF，可能已被移动或删除", "bad");
      return;
    }

    /* Replace the restored session selection: the handed-over PDF wins. */
    state.files = files.map((file) => ({ ...file, selected: true }));
    /* The file was already chosen elsewhere, so reveal the work stage without
       the entry fade and keep the focus on 开始翻译. */
    showStage("work", { animate: false, force: true });
    renderFiles();
    refreshSummary();
    syncStage();
    persistFiles();
    toast("已载入 PDF，请确认翻译设置后点击「开始翻译」", "good");

    el.btnStart.scrollIntoView({
      block: "center",
      behavior: prefersReducedMotion() ? "auto" : "smooth",
    });
    el.btnStart.focus({ preventScroll: true });
  }

  async function pickFiles() {
    try {
      const result = await api("api/pick", { method: "POST", body: { mode: "files" } });
      const added = addFiles(result.files || []);
      if (!added && (result.files || []).length === 0) {
        /* user cancelled the dialog — stay quiet */
      }
    } catch (error) {
      toast(error.message, "bad");
    }
  }

  async function uploadFiles(fileList) {
    const pdfs = Array.from(fileList || []).filter((file) => /\.pdf$/i.test(file.name));
    if (!pdfs.length) {
      toast("只支持 PDF 文件", "bad");
      return;
    }
    const form = new FormData();
    pdfs.forEach((file) => form.append("files", file, file.name));
    try {
      const result = await api("api/upload", { method: "POST", body: form });
      addFiles(result.files || []);
    } catch (error) {
      toast(error.message, "bad");
    }
  }

  /* --------------------------------------------------------------- drag --
   * Dragging is tracked on the document so a file dropped anywhere over the
   * window still lands in whichever drop target is currently on screen. */
  let dragDepth = 0;
  let dragResetTimer = null;

  function endDrag() {
    dragDepth = 0;
    clearTimeout(dragResetTimer);
    setDragActive(false);
  }

  function hasFiles(event) {
    const transfer = event.dataTransfer;
    if (!transfer) return false;
    const types = transfer.types ? Array.from(transfer.types) : [];
    return types.includes("Files") || Boolean(transfer.files && transfer.files.length);
  }

  function setDragActive(active) {
    document.body.classList.toggle("is-drag", active);
    [el.heroDrop, el.dropZone].forEach((zone) => {
      if (zone) zone.classList.toggle("is-over", active);
    });
    if (el.heroDropTitle) {
      el.heroDropTitle.textContent = active ? "松开即可添加" : "拖拽 PDF 到此处";
    }
  }

  function activeDropZone() {
    return state.stage === "work" ? el.dropZone : el.heroDrop;
  }

  function handleDrop(event) {
    const files = event.dataTransfer && event.dataTransfer.files;
    if (!files || !files.length) return;
    const zone = activeDropZone();
    if (zone) {
      zone.classList.add("is-accept");
      setTimeout(() => zone.classList.remove("is-accept"), 520);
    }
    if (event.clientX || event.clientY) spawnRipple(event.clientX, event.clientY);
    uploadFiles(files);
  }

  function bindDropTarget() {
    document.addEventListener("dragenter", (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      dragDepth += 1;
      if (dragDepth === 1) setDragActive(true);
    });
    document.addEventListener("dragover", (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
      /* Fallback for dragleave not firing when the pointer leaves the window.
         Browsers re-fire dragover about every 350ms while a drag is active,
         so the window has to stay comfortably above that cadence. */
      clearTimeout(dragResetTimer);
      dragResetTimer = setTimeout(endDrag, 800);
    });
    document.addEventListener("dragleave", (event) => {
      if (!hasFiles(event)) return;
      dragDepth = Math.max(0, dragDepth - 1);
      if (!dragDepth) {
        clearTimeout(dragResetTimer);
        setDragActive(false);
      }
    });
    document.addEventListener("drop", (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      endDrag();
      handleDrop(event);
    });
    window.addEventListener("dragend", endDrag);
    window.addEventListener("blur", endDrag);
  }

  async function chooseOutputDir() {
    try {
      const result = await api("api/pick", { method: "POST", body: { mode: "dir" } });
      if (result.paths && result.paths.length) {
        el.outputDir.value = result.paths[0];
        scheduleSave();
      }
    } catch (error) {
      toast(error.message, "bad");
    }
  }

  async function testConnection() {
    el.testResult.textContent = "正在测试…";
    el.testResult.className = "test-result";
    try {
      const result = await api("api/test-connection", {
        method: "POST",
        body: {
          provider: el.provider.value,
          base_url: el.baseUrl.value.trim(),
          api_key: el.apiKey.value,
          model: el.model.value.trim(),
        },
      });
      if (result.ok) {
        el.testResult.textContent = `连接成功 · ${result.latency_ms} ms`;
        el.testResult.className = "test-result ok";
      } else {
        el.testResult.textContent = `连接失败：${result.message || result.status}`;
        el.testResult.className = "test-result bad";
      }
    } catch (error) {
      el.testResult.textContent = `连接失败：${error.message}`;
      el.testResult.className = "test-result bad";
    }
  }

  /* ---------------------------------------------------------------- jobs -- */
  function setRunning(running) {
    state.running = running;
    el.btnCancel.hidden = !running;
    if (running && el.btnRetryFailed) el.btnRetryFailed.hidden = true;
    el.progressBlock.hidden = !running && !state.jobId;
    renderFiles();
    refreshSummary();
  }

  function applyJob(job) {
    const progress = Number(job.progress) || 0;
    el.stage.textContent = job.stage || "运行中";
    el.percent.textContent = `${Math.round(progress)}%`;
    if (el.progressFill) el.progressFill.style.width = `${Math.max(0, Math.min(100, progress))}%`;
    el.jobCard.dataset.state =
      job.status === "succeeded"
        ? "done"
        : job.status === "failed"
          ? "failed"
          : job.status === "cancelled"
            ? "cancelled"
            : "running";
    renderJobCard(job);
    if (job.logs && job.logs.length) {
      el.log.textContent += job.logs.join("\n") + "\n";
      el.log.scrollTop = el.log.scrollHeight;
    }
    renderUsage(job);
  }

  /* The card mirrors the file being translated: name, size, percent and how
     long it has been running. */
  function renderJobCard(job) {
    const files = state.files || [];
    if (!files.length && Array.isArray(job.files) && job.files.length) {
      el.jobName.textContent = job.files.length === 1 ? job.files[0] : `${job.files.length} 个文件`;
      el.jobName.title = job.files.join("\n");
    } else if (files.length === 1) {
      el.jobName.textContent = files[0].name;
    } else if (files.length > 1) {
      el.jobName.textContent = `${files.length} 个文件`;
    }
    el.jobName.title = files.map((file) => file.name).join("\n");

    const totalBytes = files.reduce((sum, file) => sum + (Number(file.size) || 0), 0);
    const totalPages = files.reduce((sum, file) => sum + (Number(file.pages) || 0), 0);
    const bits = [];
    if (totalBytes) bits.push(formatSize(totalBytes));
    if (totalPages) bits.push(`${totalPages} 页`);
    el.jobMeta.textContent = bits.join(" · ");

    const seconds = jobSeconds(job);
    if (!seconds) {
      el.jobNote.textContent = "刚刚开始";
    } else {
      el.jobNote.textContent = `${job.finished_at ? "用时" : "已用"} ${formatDuration(seconds)}`;
    }
  }

  function jobSeconds(job) {
    const started = Number(job.started_at) || 0;
    if (!started) return 0;
    const end = job.finished_at ? Number(job.finished_at) : Date.now() / 1000;
    return Math.max(0, end - started);
  }

  function formatDuration(seconds) {
    const total = Math.max(0, Math.round(seconds));
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const rest = total % 60;
    const pad = (value) => String(value).padStart(2, "0");
    return hours ? `${hours}:${pad(minutes)}:${pad(rest)}` : `${minutes}:${pad(rest)}`;
  }

  function formatTokens(value) {
    const number = Number(value) || 0;
    if (number >= 10000) return `${(number / 1000).toFixed(1)}k`;
    if (number >= 1000) return `${(number / 1000).toFixed(2)}k`;
    return String(number);
  }

  function formatMoney(cost) {
    if (!cost || !cost.known) return "";
    const amount = Number(cost.amount) || 0;
    let text;
    if (amount >= 0.01) text = amount.toFixed(2);
    else if (amount >= 0.0001) text = amount.toFixed(4);
    else text = amount.toPrecision(2);
    return `${cost.symbol || ""}${text}`;
  }

  function renderUsage(job) {
    const usage = job.usage || {};
    if (!usage.total_tokens) {
      el.usageLine.hidden = true;
      return;
    }
    const money = formatMoney(job.cost);
    let html =
      `本次用量：输入 ${formatTokens(usage.prompt_tokens)} · ` +
      `输出 ${formatTokens(usage.completion_tokens)} tokens`;
    const termTokens =
      (Number(usage.term_prompt_tokens) || 0) +
      (Number(usage.term_completion_tokens) || 0);
    if (termTokens > 0) {
      html += ` · <span class="muted">其中术语提取 ${formatTokens(termTokens)}</span>`;
    }
    if (money) {
      const labels = {
        official: "官网同步价",
        official_api: "官网同步价",
        catalog: "官方目录价",
        table: "内置参考价",
        override: "手动单价",
        free: "免费",
      };
      let source = labels[job.cost.source] || "参考价";
      if (job.cost.stale) source += " · 缓存";
      html += ` · 预计花费 <span class="amount">${money}</span>` +
        ` <span class="muted">（${source}）</span>`;
    } else if (usage.total_tokens) {
      html += ' · <span class="muted">该模型未匹配到价格，可在设置中开启手动覆盖</span>';
    }
    html += ' · <a class="usage-ledger-link" href="billing">查看账单</a>';
    el.usageLine.innerHTML = html;
    el.usageLine.hidden = false;
  }

  /* "12,13,14,20" -> "12-14、20" for the blank-page advisory. */
  function formatPageRanges(pages) {
    const numbers = Array.from(
      new Set(
        (Array.isArray(pages) ? pages : [])
          .map((value) => Number(value))
          .filter((value) => Number.isInteger(value) && value > 0)
      )
    ).sort((a, b) => a - b);
    if (!numbers.length) return "";
    const parts = [];
    let start = numbers[0];
    let prev = numbers[0];
    for (let i = 1; i <= numbers.length; i += 1) {
      const value = numbers[i];
      if (value === prev + 1) {
        prev = value;
        continue;
      }
      parts.push(start === prev ? String(start) : `${start}-${prev}`);
      start = value;
      prev = value;
    }
    return parts.join("、");
  }

  /* Results may carry the blank-output QA fields from the backend
     (`warning` string + `blank_pages` number[]); both are optional. */
  function resultAdvisory(item) {
    const warning = typeof item.warning === "string" ? item.warning.trim() : "";
    if (warning) return warning;
    const ranges = formatPageRanges(item.blank_pages);
    if (!ranges) return "";
    return (
      `检测到第 ${ranges} 页译文可能大面积空白，` +
      "可在高级设置开启「兼容性优先（禁用富文本翻译）」后重译。"
    );
  }

  function renderResults(results) {
    if (!results || !results.length) {
      el.resultCard.hidden = true;
      return;
    }
    el.resultCard.hidden = false;
    el.resultList.innerHTML = results
      .map((item, index) => {
        const advisory = resultAdvisory(item);
        const canRetry =
          Array.isArray(item.blank_pages) && item.blank_pages.length > 0;
        return `
        <div class="result-item">
          <div class="result-main">
            <span class="result-kind">${escapeHtml(item.kind)}</span>
            <span class="result-name" title="${escapeHtml(item.path)}">${escapeHtml(item.name)}</span>
            <span class="result-size">${formatSize(item.size)}</span>
            <button class="btn btn-secondary" type="button" data-open="${index}">${
              /\.pdf$/i.test(item.name) ? "阅读" : "打开"
            }</button>
            <button class="btn btn-secondary" type="button" data-reveal="${index}">文件夹</button>
          </div>
          ${
            advisory
              ? `<p class="result-advisory"><span class="result-advisory-tag">提示</span>` +
                `<span class="result-advisory-text">${escapeHtml(advisory)}</span>` +
                (canRetry
                  ? '<button class="result-advisory-retry" type="button" data-retry="1">用兼容模式重译</button>'
                  : "") +
                "</p>"
              : ""
          }
        </div>`;
      })
      .join("");
    $$("[data-open]", el.resultList).forEach((button) => {
      button.addEventListener("click", () => {
        const item = results[Number(button.dataset.open)];
        if (/\.pdf$/i.test(item.name)) {
          location.href = `viewer?from=app&path=${encodeURIComponent(item.path)}`;
          return;
        }
        api("api/open", { method: "POST", body: { path: item.path } }).catch((error) =>
          toast(error.message, "bad")
        );
      });
    });
    $$("[data-reveal]", el.resultList).forEach((button) => {
      button.addEventListener("click", () => {
        const item = results[Number(button.dataset.reveal)];
        api("api/open", { method: "POST", body: { path: item.path } }).catch((error) =>
          toast(error.message, "bad")
        );
      });
    });
    $$("[data-retry]", el.resultList).forEach((button) => {
      button.addEventListener("click", retryWithCompat);
    });
  }

  /* One-click remediation for a result whose translated pages came out blank:
     turn on the compatibility fallback and run the same files again. */
  function retryWithCompat() {
    if (state.running) {
      toast("已有任务在运行", "bad");
      return;
    }
    if (!state.files.length) {
      toast("源文件已不在列表中，请重新添加后再翻译", "bad");
      return;
    }
    el.compatFirst.checked = true;
    toast("已开启兼容性优先，正在重新翻译…", "good");
    void startJob();
  }

  const BATCH_TERMINAL = new Set(["succeeded", "failed", "cancelled", "partial"]);
  const BATCH_ITEM_LABELS = {
    queued: "等待中", running: "翻译中", succeeded: "完成", failed: "失败", cancelled: "已取消",
  };

  function activeBatchItem(batch) {
    const items = (batch && batch.items) || [];
    return items.find((item) => item.status === "running") || null;
  }

  function renderBatchItems(batch) {
    const items = batch.items || [];
    if (!el.batchItems) return;
    if (items.length < 2) {
      el.batchItems.hidden = true;
      el.batchItems.innerHTML = "";
      return;
    }
    el.batchItems.hidden = false;
    el.batchItems.innerHTML = items
      .map((item) => {
        const status = item.status || "queued";
        const percent = status === "succeeded" ? 100 : Math.max(0, Math.min(100, Number(item.progress) || 0));
        let note = "";
        if (status === "running") note = `${Math.round(percent)}% · ${item.stage || "处理中"}`;
        else if (status === "succeeded") {
          const cost = item.cost && item.cost.known ? ` · ${formatMoney(item.cost)}` : "";
          note = `${item.result_count || 0} 个结果${cost}`;
        } else if (status === "failed") note = item.error || "翻译失败，可重试";
        else if (status === "cancelled") note = "已取消";
        else note = "等待前一篇完成";
        return `<div class="batch-item" data-status="${escapeHtml(status)}">
          <span class="batch-item-no">${String(item.index + 1).padStart(2, "0")}</span>
          <div class="batch-item-main">
            <div class="batch-item-top">
              <strong title="${escapeHtml(item.name || "")}">${escapeHtml(item.name || "未命名 PDF")}</strong>
              <span class="batch-item-badge">${escapeHtml(BATCH_ITEM_LABELS[status] || status)}</span>
            </div>
            <div class="batch-item-track" aria-hidden="true"><i style="width:${percent}%"></i></div>
            <p class="batch-item-note">${escapeHtml(note)}</p>
          </div>
        </div>`;
      })
      .join("");
  }

  function renderBatch(batch) {
    if (!batch) return;
    const items = batch.items || [];
    const total = Number(batch.total) || items.length;
    const done = Number(batch.done) || 0;
    const active = activeBatchItem(batch);
    const progress = Math.max(0, Math.min(100, Number(batch.progress) || 0));
    const terminal = BATCH_TERMINAL.has(batch.status);
    el.percent.textContent = `${Math.round(progress)}%`;
    if (el.progressFill) el.progressFill.style.width = `${progress}%`;
    el.jobCard.dataset.state =
      batch.status === "succeeded" ? "done"
        : batch.status === "failed" || batch.status === "partial" ? "failed"
          : batch.status === "cancelled" ? "cancelled" : "running";

    const pages = selectedFiles().reduce((sum, file) => sum + (Number(file.pages) || 0), 0);
    if (total > 1) {
      if (active) el.jobName.textContent = `第 ${Number(batch.current_index) + 1} / ${total} 篇 · ${active.name}`;
      else if (batch.status === "succeeded") el.jobName.textContent = `${total} 篇全部完成`;
      else if (batch.status === "cancelled") el.jobName.textContent = `已取消 · 已处理 ${done} / ${total} 篇`;
      else el.jobName.textContent = `${total} 篇批量翻译`;
      const bits = [`${done} / ${total} 篇已处理`];
      if (batch.failed) bits.push(`${batch.failed} 篇失败`);
      if (pages) bits.push(`共 ${pages} 页`);
      el.jobMeta.textContent = bits.join(" · ");
      el.jobName.title = items.map((item) => item.name || "").join("\n");
    } else {
      const one = items[0] || {};
      const singleName = one.name || (state.files[0] && state.files[0].name) || "PDF";
      el.jobName.textContent = singleName;
      el.jobName.title = singleName;
      const file = state.files.find((entry) => entry.path === one.path) || state.files[0];
      const bits = [];
      if (file && file.size) bits.push(formatSize(file.size));
      if (file && file.pages) bits.push(`${file.pages} 页`);
      el.jobMeta.textContent = bits.join(" · ");
    }
    el.jobNote.textContent = batch.elapsed_seconds
      ? `${terminal ? "用时" : "已用"} ${formatDuration(batch.elapsed_seconds)}`
      : "刚刚开始";
    el.stage.textContent = active
      ? (active.stage || "运行中")
      : batch.status === "succeeded" ? (total > 1 ? "批量翻译完成" : "翻译完成")
        : batch.status === "partial" ? `完成 ${batch.succeeded} 篇，失败 ${batch.failed} 篇`
          : batch.status === "cancelled" ? "已取消"
            : batch.status === "failed" ? "翻译失败" : "准备下一篇";
    renderUsage({ usage: batch.usage || {}, cost: batch.cost || {} });
    renderBatchItems(batch);
  }

  async function startJob() {
    if (state.running) return;
    const chosen = selectedFiles();
    if (!chosen.length) {
      toast("请先勾选要翻译的 PDF", "bad");
      return;
    }
    if (!el.model.value.trim()) {
      toast("请填写模型名称", "bad");
      return;
    }
    const storedKey = Boolean(((state.providers || {})[el.provider.value] || {}).api_key_set);
    if (
      !el.apiKey.value.trim() &&
      !storedKey &&
      !["google_free", "ollama"].includes(el.provider.value)
    ) {
      toast("请填写 API Key", "bad");
      return;
    }

    const payload = {
      ...collectSettings(),
      files: chosen.map((file) => file.path),
    };
    const typedKey = el.apiKey.value.trim();
    if (typedKey) payload.api_key = typedKey;

    try {
      await api("api/settings", { method: "POST", body: collectSettings() });
      const result = await api("api/batches", { method: "POST", body: payload });
      const batch = result.batch;
      state.batch = batch;
      state.batchId = batch.id;
      state.jobId = batch.current_job_id || "";
      state.logJobId = "";
      state.cursor = 0;
      if (state.jobId) localStorage.setItem("readpi-active-job", state.jobId);
      el.log.textContent = "";
      el.usageLine.hidden = true;
      el.resultCard.hidden = true;
      el.jobCard.dataset.state = "running";
      if (el.progressFill) el.progressFill.style.width = "0%";
      el.progressBlock.hidden = false;
      if (el.btnRetryFailed) el.btnRetryFailed.hidden = true;
      setRunning(true);
      renderBatch(batch);
      pollBatch();
    } catch (error) {
      toast(error.message, "bad");
    }
  }

  async function pollBatch() {
    if (!state.batchId) return;
    try {
      const data = await api(`api/batches/${encodeURIComponent(state.batchId)}`);
      const batch = data.batch;
      if (!batch) throw new Error("批量任务不存在");
      state.batch = batch;
      renderBatch(batch);
      const activeJob = batch.current_job_id || "";
      if (activeJob) {
        if (activeJob !== state.logJobId) {
          state.logJobId = activeJob;
          state.jobId = activeJob;
          state.cursor = 0;
        }
        try {
          const job = await api(`api/jobs/${encodeURIComponent(activeJob)}?cursor=${state.cursor}`);
          state.cursor = Number(job.cursor) || 0;
          if (job.logs && job.logs.length) {
            el.log.textContent += job.logs.join("\n") + "\n";
            el.log.scrollTop = el.log.scrollHeight;
          }
        } catch {
          /* The batch snapshot already carries the user-facing stage. */
        }
      }
      if (BATCH_TERMINAL.has(batch.status)) {
        finishBatch(batch);
        return;
      }
      state.timer = setTimeout(pollBatch, 700);
    } catch (error) {
      toast(`批量任务状态获取失败：${error.message}`, "bad");
      state.timer = setTimeout(pollBatch, 2000);
    }
  }

  async function resumeBatch(batch) {
    state.batch = batch;
    state.batchId = batch.id;
    state.jobId = batch.current_job_id || "";
    state.logJobId = "";
    state.cursor = 0;
    el.log.textContent = "";
    el.usageLine.hidden = true;
    el.resultCard.hidden = true;
    el.progressBlock.hidden = false;
    showStage("work", { animate: false });
    const terminal = BATCH_TERMINAL.has(batch.status);
    if (batch.current_job_id) localStorage.setItem("readpi-active-job", batch.current_job_id);
    setRunning(!terminal);
    renderBatch(batch);
    if (terminal) finishBatch(batch);
    else pollBatch();
  }

  async function poll() {
    if (!state.jobId) return;
    try {
      const job = await api(`api/jobs/${state.jobId}?cursor=${state.cursor}`);
      state.cursor = job.cursor;
      applyJob(job);
      if (["succeeded", "failed", "cancelled"].includes(job.status)) {
        finishJob(job);
        return;
      }
      state.timer = setTimeout(poll, 700);
    } catch (error) {
      toast(`任务状态获取失败：${error.message}`, "bad");
      state.timer = setTimeout(poll, 2000);
    }
  }

  async function resumeJobFromUrl() {
    const params = new URLSearchParams(location.search);
    let jobId = params.get("job");
    if (!jobId && !params.has("prepare") && !params.has("file")) {
      try {
        const data = await api("api/batches/current");
        const batch = data && data.batch;
        if (batch && !BATCH_TERMINAL.has(batch.status)) {
          history.replaceState(
            null,
            "",
            batch.current_job_id ? `./?job=${encodeURIComponent(batch.current_job_id)}${location.hash}` : `./${location.hash}`
          );
          await resumeBatch(batch);
          return;
        }
      } catch {
        /* batch endpoint may be absent on an older server; fall through */
      }
      try {
        const current = await api("api/jobs/current");
        const active = current && current.job;
        if (
          active &&
          active.id &&
          !["succeeded", "failed", "cancelled"].includes(active.status)
        ) {
          jobId = active.id;
          history.replaceState(
            null,
            "",
            `./?job=${encodeURIComponent(jobId)}${location.hash}`
          );
        }
      } catch {
        /* ignore background probe error on boot */
      }
    }
    if (!jobId) return;
    try {
      const job = await api(`api/jobs/${encodeURIComponent(jobId)}?cursor=0`);
      if (job.batch_id) {
        const data = await api(`api/batches/${encodeURIComponent(job.batch_id)}`);
        if (data && data.batch) {
          await resumeBatch(data.batch);
          return;
        }
      }
      state.jobId = jobId;
      if (!['succeeded', 'failed', 'cancelled'].includes(job.status)) {
        localStorage.setItem("readpi-active-job", jobId);
      }
      state.cursor = job.cursor;
      el.log.textContent = "";
      showStage("work", { animate: false });
      applyJob(job);
      if (["succeeded", "failed", "cancelled"].includes(job.status)) {
        finishJob(job);
      } else {
        setRunning(true);
        poll();
      }
    } catch (error) {
      toast(`无法打开翻译任务：${error.message}`, "bad");
    }
  }

  function finishJob(job) {
    clearTimeout(state.timer);
    state.timer = null;
    setRunning(false);
    renderUsage(job);
    renderJobCard(job);
    if (job.status === "succeeded") {
      el.jobCard.dataset.state = "done";
      el.percent.textContent = "100%";
      el.stage.textContent = "翻译完成";
      toast("翻译完成", "good");
      renderResults(job.results);
    } else if (job.status === "cancelled") {
      el.jobCard.dataset.state = "cancelled";
      el.stage.textContent = "已取消";
      toast("任务已取消");
    } else {
      el.jobCard.dataset.state = "failed";
      el.stage.textContent = "翻译失败";
      toast(job.error || "翻译失败，请查看日志", "bad");
      if (!el.log.hidden) el.log.scrollTop = el.log.scrollHeight;
    }
  }

  function finishBatch(batch) {
    clearTimeout(state.timer);
    state.timer = null;
    setRunning(false);
    renderBatch(batch);
    const total = Number(batch.total) || (batch.items || []).length;
    const failed = Number(batch.failed) || 0;
    if (batch.status === "succeeded") {
      el.jobCard.dataset.state = "done";
      el.percent.textContent = "100%";
      el.stage.textContent = total > 1 ? "批量翻译完成" : "翻译完成";
      toast(total > 1 ? `批量翻译完成，共 ${total} 篇` : "翻译完成", "good");
      renderResults(batch.results || []);
    } else if (batch.status === "cancelled") {
      el.jobCard.dataset.state = "cancelled";
      el.stage.textContent = "已取消";
      toast("批量任务已取消");
    } else {
      el.jobCard.dataset.state = "failed";
      el.stage.textContent = batch.status === "partial"
        ? `完成 ${batch.succeeded || 0} 篇，失败 ${failed} 篇`
        : "翻译失败";
      const reason = (batch.items || []).find((item) => item.status === "failed" && item.error);
      toast(reason ? `部分翻译失败：${reason.error}` : "翻译失败，请查看日志", "bad");
      if (batch.results && batch.results.length) renderResults(batch.results);
      if (!el.log.hidden) el.log.scrollTop = el.log.scrollHeight;
    }
    if (el.btnRetryFailed) el.btnRetryFailed.hidden = !(failed > 0 && !state.running);
  }

  function retryFailedBatch() {
    if (state.running || !state.batch) return;
    const failedPaths = new Set(
      (state.batch.items || []).filter((item) => item.status === "failed").map((item) => item.path)
    );
    if (!failedPaths.size) return;
    state.files.forEach((file) => { file.selected = failedPaths.has(file.path); });
    if (!selectedFiles().length) {
      toast("失败的文件已不在列表里，请重新添加后再翻译", "bad");
      return;
    }
    renderFiles();
    refreshSummary();
    persistFiles();
    toast(`已选中 ${failedPaths.size} 篇失败的文件，正在重试…`, "good");
    void startJob();
  }

  async function cancelJob() {
    if (state.batchId) {
      try {
        await api(`api/batches/${encodeURIComponent(state.batchId)}/cancel`, { method: "POST" });
      } catch (error) {
        toast(error.message, "bad");
      }
      return;
    }
    if (!state.jobId) return;
    try {
      await api(`api/jobs/${state.jobId}/cancel`, { method: "POST" });
    } catch (error) {
      toast(error.message, "bad");
    }
  }

  /* ----------------------------------------------------------- glossaries -- */
  async function loadGlossaries() {
    const result = await api("api/glossaries");
    state.glossaries = result.glossaries || [];
    renderGlossarySelect();
    renderGlossaryList();
  }

  /* ------------------------------------------------------------ presets -- */
  async function loadPresets() {
    try {
      const data = await api("api/presets");
      renderPresets(data.presets || []);
    } catch (error) {
      el.presetList.innerHTML = `<p class="hint">预设读取失败：${escapeHtml(error.message)}</p>`;
    }
  }

  function renderPresets(items) {
    if (!items.length) {
      el.presetList.innerHTML = '<p class="hint">暂时没有可用的预设术语库。</p>';
      return;
    }
    el.presetList.innerHTML = items
      .map(
        (item) => `
        <div class="preset-item">
          <div class="preset-main">
            <strong>${escapeHtml(item.name)}</strong>
            <span>${escapeHtml(item.description)}</span>
          </div>
          <span class="preset-count">${item.count} 条</span>
          <button class="btn btn-secondary small" type="button" data-preset="${escapeHtml(item.id)}"
                  ${item.installed ? "disabled" : ""}>${item.installed ? "已添加" : "添加"}</button>
        </div>`
      )
      .join("");
    $$("[data-preset]", el.presetList).forEach((button) => {
      button.addEventListener("click", () => installPreset(button.dataset.preset));
    });
  }

  async function installPreset(id) {
    try {
      const result = await api("api/presets/install", { method: "POST", body: { id } });
      state.glossaries = result.glossaries || state.glossaries;
      renderGlossarySelect();
      renderGlossaryList();
      renderPresets(result.presets || []);
      if (result.glossary) {
        el.glossary.value = result.glossary.id;
        scheduleSave();
        toast(`已添加「${result.glossary.name}」${result.glossary.count} 条术语`, "good");
      }
    } catch (error) {
      toast(error.message, "bad");
    }
  }

  function renderGlossaryList() {
    if (!state.glossaries.length) {
      el.glossaryList.innerHTML = '<p class="hint">还没有术语库，先在下面新建一个。</p>';
      return;
    }
    el.glossaryList.innerHTML = state.glossaries
      .map(
        (item, index) => `
        <div class="glossary-item">
          <span class="name">${escapeHtml(item.name)}</span>
          <span class="count">${item.count} 条</span>
          <button class="mini" type="button" data-edit="${index}">编辑</button>
          <button class="mini" type="button" data-delete="${index}">删除</button>
        </div>`
      )
      .join("");
    $$("[data-edit]", el.glossaryList).forEach((button) => {
      button.addEventListener("click", () => editGlossary(state.glossaries[Number(button.dataset.edit)]));
    });
    $$("[data-delete]", el.glossaryList).forEach((button) => {
      button.addEventListener("click", () => deleteGlossary(state.glossaries[Number(button.dataset.delete)]));
    });
  }

  async function editGlossary(item) {
    try {
      const detail = await api(`api/glossaries/${encodeURIComponent(item.id)}`);
      el.glossaryName.value = detail.name;
      el.glossaryEntries.value = (detail.entries || [])
        .map((entry) => `${entry.source}\t${entry.target}`)
        .join("\n");
      updateGlossaryCount();
    } catch (error) {
      toast(error.message, "bad");
    }
  }

  async function deleteGlossary(item) {
    if (!confirm(`删除术语库「${item.name}」？此操作不可撤销。`)) return;
    try {
      await api(`api/glossaries/${encodeURIComponent(item.id)}`, { method: "DELETE" });
      await loadGlossaries();
      toast("已删除术语库", "good");
    } catch (error) {
      toast(error.message, "bad");
    }
  }

  function parseGlossaryText(text) {
    return text
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean)
      .map((line) => {
        const parts = line.split(/\t|,|，/);
        return { source: (parts[0] || "").trim(), target: (parts[1] || "").trim() };
      })
      .filter((entry) => entry.source && entry.target);
  }

  function updateGlossaryCount() {
    const entries = parseGlossaryText(el.glossaryEntries.value);
    el.glossaryCount.textContent = `${entries.length} 条`;
  }

  async function saveGlossary() {
    const name = el.glossaryName.value.trim();
    const entries = parseGlossaryText(el.glossaryEntries.value);
    if (!name) {
      toast("请填写术语库名称", "bad");
      return;
    }
    if (!entries.length) {
      toast("请至少添加一条「原文<Tab>译文」", "bad");
      return;
    }
    try {
      const result = await api("api/glossaries", { method: "POST", body: { name, entries } });
      await loadGlossaries();
      el.glossary.value = result.id;
      scheduleSave();
      toast(`已保存 ${result.count} 条术语`, "good");
    } catch (error) {
      toast(error.message, "bad");
    }
  }

  async function importGlossary(file) {
    if (!file) return;
    const form = new FormData();
    form.append("file", file, file.name);
    try {
      const result = await api("api/glossaries/import", { method: "POST", body: form });
      await loadGlossaries();
      el.glossary.value = result.id;
      scheduleSave();
      toast(`已导入「${result.name}」${result.count} 条`, "good");
    } catch (error) {
      toast(error.message, "bad");
    }
  }

  function openGlossaryModal() {
    el.glossaryModal.hidden = false;
    loadGlossaries().catch((error) => toast(error.message, "bad"));
    loadPresets();
  }

  function closeGlossaryModal() {
    el.glossaryModal.hidden = true;
  }

  /* --------------------------------------------------------------- events -- */
  function bindEvents() {
    if (el.brandHome) {
      el.brandHome.addEventListener("click", (event) => {
        // Keep modifier/middle clicks as normal link behaviour (new tab etc.).
        if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
          return;
        }
        event.preventDefault();
        goHome();
      });
    }
    el.btnTheme.addEventListener("click", cycleTheme);
    bindModelCombos();
    bindHelpTips();
    if (el.btnSettingsEntry) el.btnSettingsEntry.addEventListener("click", openSettingsSheet);
    if (el.btnHeroSettings) el.btnHeroSettings.addEventListener("click", openSettingsSheet);
    if (el.zoteroConnectToggle) {
      el.zoteroConnectToggle.addEventListener("click", () => toggleZoteroPanel());
    }
    if (el.zoteroGenerateToken) {
      el.zoteroGenerateToken.addEventListener("click", () => { void generateZoteroToken(); });
    }
    if (el.zoteroRevokeToken) {
      el.zoteroRevokeToken.addEventListener("click", () => { void revokeZoteroTokens(); });
    }
    if (el.zoteroSettingsManage) {
      el.zoteroSettingsManage.addEventListener("click", manageZoteroConnections);
    }
    if (el.zoteroCallout) {
      el.zoteroCallout.addEventListener("click", async (event) => {
        const button = event.target.closest("[data-zotero-copy]");
        if (!button) return;
        const source = document.getElementById(button.dataset.zoteroCopy || "");
        const text = source ? String(source.textContent || "").trim() : "";
        if (!text) return;
        const label = button.textContent;
        try {
          await copyZoteroText(text);
          button.textContent = "已复制";
          toast(button.dataset.zoteroCopy === "zotero-token-value" ? "已复制连接码" : "已复制服务器地址", "good");
          setTimeout(() => { button.textContent = label; }, 1500);
        } catch (error) {
          toast(error.message, "bad");
        }
      });
    }
    el.btnChoose.addEventListener("click", (event) => {
      event.stopPropagation();
      pickFiles();
    });
    [el.heroDrop, el.dropZone].forEach((zone) => {
      if (!zone) return;
      zone.addEventListener("click", () => el.fileInput.click());
      zone.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          el.fileInput.click();
        }
      });
    });
    el.fileInput.addEventListener("change", () => {
      uploadFiles(el.fileInput.files);
      el.fileInput.value = "";
    });

    bindDropTarget();

    el.provider.addEventListener("change", switchProvider);
    el.quickProvider.addEventListener("change", () => {
      el.provider.value = el.quickProvider.value;
      switchProvider();
      el.quickModel.value = el.model.value;
      updateSettingsSummary();
    });
    el.quickModel.addEventListener("input", () => {
      el.model.value = el.quickModel.value;
      scheduleSave();
      queuePriceRefresh();
    });
    for (const [quick, modal] of [
      [el.quickLangIn, el.langIn],
      [el.quickLangOut, el.langOut],
      [el.quickDual, el.dualMode],
      [el.quickGlossary, el.glossary],
    ]) {
      quick.addEventListener("change", () => {
        modal.value = quick.value;
        scheduleSave();
        updateSettingsSummary();
      });
    }
    if (el.openSettings) el.openSettings.addEventListener("click", openSettingsSheet);
    if (el.quickKey) el.quickKey.addEventListener("click", openKeySettings);
    for (const node of [el.settingsClose, el.settingsCancel, el.settingsDone]) {
      if (node) node.addEventListener("click", closeSettingsSheet);
    }
    if (el.settingsModal) {
      const backdrop = el.settingsModal.querySelector("[data-settings-close]");
      if (backdrop) backdrop.addEventListener("click", closeSettingsSheet);
    }
    for (const control of [el.provider, el.langOut, el.langIn, el.dualMode, el.glossary]) {
      control.addEventListener("change", updateSettingsSummary);
    }
    el.model.addEventListener("input", updateSettingsSummary);
    el.model.addEventListener("change", updateSettingsSummary);
    el.model.addEventListener("input", () => queuePriceRefresh());
    el.model.addEventListener("change", () => queuePriceRefresh(0));
    if (el.priceManualEnabled) {
      el.priceManualEnabled.addEventListener("change", () => {
        syncManualPrice();
        scheduleSave();
      });
    }
    if (el.btnPriceRefresh) {
      el.btnPriceRefresh.addEventListener("click", async () => {
        el.btnPriceRefresh.disabled = true;
        el.btnPriceRefresh.textContent = "同步中…";
        try {
          await loadPrice(true);
        } finally {
          el.btnPriceRefresh.disabled = false;
          el.btnPriceRefresh.textContent = "刷新";
        }
      });
    }
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && el.settingsModal && !el.settingsModal.hidden) {
        closeSettingsSheet();
      }
    });
    el.model.addEventListener("change", scheduleSave);
    el.model.addEventListener("input", scheduleSave);
    el.baseUrl.addEventListener("input", scheduleSave);
    el.apiKey.addEventListener("input", () => {
      scheduleSave();
      updateKeyStatus();
    });
    el.rememberKey.addEventListener("change", () => {
      scheduleSave();
      updateKeyStatus();
    });
    el.langOut.addEventListener("change", scheduleSave);
    el.langIn.addEventListener("change", scheduleSave);
    el.dualMode.addEventListener("change", scheduleSave);
    el.watermark.addEventListener("change", scheduleSave);
    el.qps.addEventListener("change", scheduleSave);
    el.poolWorkers.addEventListener("change", scheduleSave);
    el.thinkingMode.addEventListener("change", scheduleSave);
    el.termModel.addEventListener("input", scheduleSave);
    el.customPrompt.addEventListener("input", scheduleSave);
    el.skipScanned.addEventListener("change", scheduleSave);
    el.ocrWorkaround.addEventListener("change", scheduleSave);
    el.compatFirst.addEventListener("change", scheduleSave);
    el.openWhenDone.addEventListener("change", scheduleSave);
    el.outputDir.addEventListener("input", scheduleSave);
    el.autoGlossary.addEventListener("change", scheduleSave);
    el.saveGlossary.addEventListener("change", scheduleSave);
    el.skipReferences.addEventListener("change", scheduleSave);
    el.referencePage.addEventListener("input", scheduleSave);
    el.priceInput.addEventListener("input", scheduleSave);
    el.priceOutput.addEventListener("input", scheduleSave);
    el.priceCurrency.addEventListener("change", scheduleSave);
    el.glossary.addEventListener("change", scheduleSave);

    el.pageMode.addEventListener("change", () => {
      el.pageRange.hidden = el.pageMode.value !== "custom";
      if (el.pageMode.value === "custom") el.pageRange.focus();
      scheduleSave();
    });
    el.pageRange.addEventListener("input", scheduleSave);

    el.btnOutput.addEventListener("click", chooseOutputDir);
    el.btnReveal.addEventListener("click", () => {
      const hidden = el.apiKey.type === "password";
      el.apiKey.type = hidden ? "text" : "password";
      el.btnReveal.textContent = hidden ? "隐藏" : "显示";
    });

    el.btnTest.addEventListener("click", testConnection);
    el.btnStart.addEventListener("click", startJob);
    el.btnCancel.addEventListener("click", cancelJob);
    if (el.btnRetryFailed) el.btnRetryFailed.addEventListener("click", retryFailedBatch);
    if (el.batchSelectAll) {
      el.batchSelectAll.addEventListener("change", () => {
        if (state.running) {
          el.batchSelectAll.checked = false;
          return;
        }
        for (const file of state.files) file.selected = el.batchSelectAll.checked;
        renderFiles();
        refreshSummary();
        persistFiles();
      });
    }

    el.btnAdvanced.addEventListener("click", () => {
      const expanded = el.btnAdvanced.getAttribute("aria-expanded") === "true";
      el.btnAdvanced.setAttribute("aria-expanded", String(!expanded));
      el.advanced.hidden = expanded;
    });

    el.btnLog.addEventListener("click", () => {
      const expanded = el.btnLog.getAttribute("aria-expanded") === "true";
      el.btnLog.setAttribute("aria-expanded", String(!expanded));
      el.log.hidden = expanded;
    });

    el.btnGlossary.addEventListener("click", openGlossaryModal);
    el.btnGlossaryClose.addEventListener("click", closeGlossaryModal);
    el.glossaryModal.addEventListener("click", (event) => {
      if (event.target === el.glossaryModal) closeGlossaryModal();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !el.glossaryModal.hidden) closeGlossaryModal();
    });
    el.btnGlossarySave.addEventListener("click", saveGlossary);
    el.btnQuit.addEventListener("click", async () => {
      if (state.running && !confirm("翻译仍在进行，退出会中断任务。确定退出吗？")) return;
      try {
        await api("api/quit", { method: "POST" });
      } catch {
        /* server exits before replying sometimes */
      }
      toast("已退出，可关闭此窗口");
      setTimeout(() => window.close(), 400);
    });
    el.glossaryEntries.addEventListener("input", updateGlossaryCount);
    el.glossaryImport.addEventListener("change", () => {
      importGlossary(el.glossaryImport.files[0]);
      el.glossaryImport.value = "";
    });
  }

  /* ----------------------------------------------------------------- boot -- */
  async function boot() {
    applyTheme(initialTheme());
    try {
      const data = await api("api/bootstrap");
      state.boot = data;
      if (data.public_shared) {
        const badgeText = $("#hero-badge-text");
        if (badgeText) badgeText.textContent = "公网共享版 · 请使用自己的 API 密钥";
        if (el.btnQuit) el.btnQuit.hidden = true;
      }
      state.providers = (data.settings && data.settings.providers) || {};
      state.glossaries = data.glossaries || [];
      await refreshZoteroIntegration({ quiet: true });

      renderLanguages();
      renderProviders();
      renderGlossariesIntoList();
      applySettings(data.settings);
      renderEngine(data.babeldoc);
      bindEvents();
      refreshSummary();
      renderFiles();

      await restoreFiles();
      await resumeJobFromUrl();
      await prepareFileFromUrl();
      if (state.stage === "entry") {
        el.stageEntry.classList.add("stage-enter");
        clearTimeout(entranceTimer);
        entranceTimer = setTimeout(() => el.stageEntry.classList.remove("stage-enter"), ENTRANCE_MS);
      }
      if (!zoteroUi.timer) {
        zoteroUi.timer = setInterval(() => {
          // Only poll while the install prompt is visible: once connected the
          // normal owner/desktop UI should cost nothing and make no prompt.
          if (!document.hidden && el.zoteroCallout && !el.zoteroCallout.hidden) {
            void refreshZoteroIntegration({ quiet: true });
          }
        }, 12000);
      }
    } catch (error) {
      toast(`初始化失败：${error.message}`, "bad");
      el.enginePill.classList.add("bad");
      el.engineText.textContent = "服务未就绪";
    }
  }

  function renderGlossariesIntoList() {
    renderGlossarySelect();
    renderGlossaryList();
  }

  boot();
})();
