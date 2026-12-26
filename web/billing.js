/* ReadPI — 翻译账单。Vanilla JS, no build step. */
(() => {
  "use strict";

  const { $, $$, api, toast, escapeHtml, download, bindTheme } = window.Studio;
  const el = {
    currency: $("#bill-currency"),
    refresh: $("#bill-refresh"),
    exportBtn: $("#bill-export"),
    notice: $("#bill-notice"),
    error: $("#bill-error"),
    errorText: $("#bill-error-text"),
    retry: $("#bill-retry"),
    content: $("#bill-content"),
    monthLabel: $("#bill-month-label"),
    monthTitle: $("#bill-month-title"),
    pace: $("#bill-pace"),
    spent: $("#stat-spent"),
    paceLabel: $("#stat-pace-label"),
    paceValue: $("#stat-pace"),
    projected: $("#stat-projected"),
    budgetLabel: $("#stat-budget-label"),
    budgetValue: $("#stat-budget"),
    chart: $("#bill-chart"),
    chartNote: $("#bill-chart-note"),
    budgetForm: $("#bill-budget-form"),
    budgetInput: $("#bill-budget-input"),
    budgetSymbol: $("#bill-budget-symbol"),
    budgetHint: $("#bill-budget-hint"),
    tokenTotal: $("#bill-token-total"),
    tokenSub: $("#bill-token-sub"),
    barIn: $("#bill-bar-in"),
    barCached: $("#bill-bar-cached"),
    barOut: $("#bill-bar-out"),
    tokenIn: $("#bill-token-in"),
    tokenCached: $("#bill-token-cached"),
    tokenOut: $("#bill-token-out"),
    cacheNote: $("#bill-cache-note"),
    activityRequests: $("#bill-activity-requests"),
    activityJobs: $("#bill-activity-jobs"),
    logCount: $("#bill-log-count"),
    filters: $("#bill-filters"),
    search: $("#bill-search-input"),
    records: $("#bill-records"),
    empty: $("#bill-empty"),
    emptyTitle: $("#bill-empty-title"),
    emptyText: $("#bill-empty-text"),
    emptyAction: $("#bill-empty-action"),
  };

  const state = {
    records: [],
    budgetByCurrency: {},
    activity: {},
    currency: "CNY",
    paceDays: 7,
    status: "all",
    query: "",
    expanded: new Set(),
    loadedAt: 0,
    loading: false,
  };

  const SYMBOLS = { CNY: "¥", USD: "$", EUR: "€", JPY: "¥" };
  const STATUS_LABELS = { succeeded: "成功", failed: "失败", cancelled: "已取消" };
  const PROVIDER_LABELS = {
    zhipu: "智谱",
    deepseek: "DeepSeek",
    qwen: "通义千问",
    moonshot: "Moonshot",
    openai: "OpenAI",
    openrouter: "OpenRouter",
    gemini: "Gemini",
    google_free: "Google 免费",
    ollama: "Ollama",
    custom: "自定义",
  };

  const intFmt = new Intl.NumberFormat("zh-CN");

  function symbolFor(code) {
    return SYMBOLS[code] || `${code} `;
  }

  function formatInteger(value) {
    return intFmt.format(Math.max(0, Math.round(Number(value) || 0)));
  }

  function formatTokens(value) {
    const n = Math.max(0, Number(value) || 0);
    if (n >= 100000000) return `${(n / 100000000).toFixed(2)} 亿`;
    if (n >= 10000) return `${(n / 10000).toFixed(n >= 100000 ? 1 : 2)} 万`;
    return formatInteger(n);
  }

  function formatMoney(amount, currency = state.currency) {
    const value = Number(amount) || 0;
    const digits = value > 0 && Math.abs(value) < 0.01 ? 4 : 2;
    const symbol = symbolFor(currency);
    const number = new Intl.NumberFormat("zh-CN", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }).format(Math.abs(value));
    return `${value < 0 ? "−" : ""}${symbol}${number}`;
  }

  function formatTick(value, currency) {
    const n = Number(value) || 0;
    const symbol = symbolFor(currency);
    if (n >= 10000) return `${symbol}${(n / 10000).toFixed(1)}万`;
    if (n >= 1) return `${symbol}${n.toFixed(n >= 100 ? 0 : 1).replace(/\.0$/, "")}`;
    if (n === 0) return `${symbol}0`;
    return `${symbol}${n.toFixed(3).replace(/0+$/, "").replace(/\.$/, "")}`;
  }

  function formatDuration(seconds) {
    const total = Math.max(0, Math.round(Number(seconds) || 0));
    if (total < 60) return `${total} 秒`;
    const minutes = Math.floor(total / 60);
    const rest = total % 60;
    if (minutes < 60) return `${minutes} 分 ${String(rest).padStart(2, "0")} 秒`;
    const hours = Math.floor(minutes / 60);
    return `${hours} 小时 ${minutes % 60} 分`;
  }

  function formatDateTime(seconds, detailed = false) {
    if (!seconds) return "—";
    const date = new Date(Number(seconds) * 1000);
    if (Number.isNaN(date.getTime())) return "—";
    const now = new Date();
    const clock = `${String(date.getHours()).padStart(2, "0")}:${String(date.getMinutes()).padStart(2, "0")}`;
    if (detailed) {
      return `${date.getFullYear()}/${String(date.getMonth() + 1).padStart(2, "0")}/${String(date.getDate()).padStart(2, "0")} ${clock}`;
    }
    if (date.toDateString() === now.toDateString()) return `今天 ${clock}`;
    const yesterday = new Date(now);
    yesterday.setDate(now.getDate() - 1);
    if (date.toDateString() === yesterday.toDateString()) return `昨天 ${clock}`;
    return `${date.getMonth() + 1}月${date.getDate()}日 ${clock}`;
  }

  function recordAmount(record) {
    const cost = record && record.cost;
    return cost && cost.known ? Math.max(0, Number(cost.amount) || 0) : 0;
  }

  function recordCurrency(record) {
    return String((record && record.cost && record.cost.currency) || "CNY").toUpperCase();
  }

  function recordTokens(record) {
    const usage = (record && record.usage) || {};
    return Number(usage.total_tokens) || (Number(usage.prompt_tokens) || 0) + (Number(usage.completion_tokens) || 0);
  }

  function recordStatus(record) {
    return ["succeeded", "failed", "cancelled"].includes(record.status) ? record.status : "failed";
  }

  function providerLabel(id) {
    return PROVIDER_LABELS[id] || id || "未知服务";
  }

  function currenciesInData() {
    const set = new Set(["CNY"]);
    for (const code of Object.keys(state.budgetByCurrency || {})) set.add(code);
    for (const record of state.records) set.add(recordCurrency(record));
    const order = ["CNY", "USD", "EUR", "JPY"];
    return Array.from(set).sort((a, b) => {
      const ia = order.indexOf(a);
      const ib = order.indexOf(b);
      if (ia >= 0 && ib >= 0) return ia - ib;
      if (ia >= 0) return -1;
      if (ib >= 0) return 1;
      return a.localeCompare(b);
    });
  }

  function currencyRecords(currency = state.currency) {
    return state.records.filter((record) => recordCurrency(record) === currency);
  }

  function filteredRecords() {
    const needle = state.query.trim().toLowerCase();
    return currencyRecords().filter((record) => {
      if (state.status !== "all" && record.status !== state.status) return false;
      if (!needle) return true;
      const haystack = [
        ...(record.files || []),
        record.model,
        record.provider,
        providerLabel(record.provider),
        record.id,
        record.batch_id,
        record.error,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return haystack.includes(needle);
    });
  }

  function dayKey(date) {
    return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
  }

  function dayStart(date) {
    return new Date(date.getFullYear(), date.getMonth(), date.getDate());
  }

  function daysInMonth(date) {
    return new Date(date.getFullYear(), date.getMonth() + 1, 0).getDate();
  }

  function computeSummary(currency = state.currency) {
    const now = new Date();
    const today = dayStart(now);
    const year = now.getFullYear();
    const month = now.getMonth();
    const totalDays = daysInMonth(now);
    const todayDay = now.getDate();
    const records = currencyRecords(currency);
    const unpriced = records.filter((record) => recordTokens(record) > 0 && !(record.cost && record.cost.known)).length;
    const monthDaily = new Map();
    const windowStart = new Date(today);
    windowStart.setDate(windowStart.getDate() - (state.paceDays - 1));
    let paceSum = 0;

    for (const record of records) {
      const stamp = Number(record.finished_at || record.started_at);
      if (!stamp) continue;
      const date = new Date(stamp * 1000);
      const amount = recordAmount(record);
      if (date.getFullYear() === year && date.getMonth() === month) {
        const key = dayKey(date);
        monthDaily.set(key, (monthDaily.get(key) || 0) + amount);
      }
      const d = dayStart(date);
      if (d >= windowStart && d <= today) {
        // The window spans whole calendar days; only finished jobs in it count
        // toward the pace (failed attempts that consumed tokens are included).
        paceSum += amount;
      }
    }

    const daily = [];
    let running = 0;
    for (let day = 1; day <= totalDays; day += 1) {
      const date = new Date(year, month, day);
      running += monthDaily.get(dayKey(date)) || 0;
      daily.push(running);
    }
    const spent = running;
    const pace = paceSum / Math.max(1, state.paceDays);
    const remaining = Math.max(0, totalDays - todayDay);
    const projected = Math.round((spent + pace * remaining) * 1e6) / 1e6;
    const budgetRaw = Number(state.budgetByCurrency[currency] || 0);
    const budget = Number.isFinite(budgetRaw) && budgetRaw > 0 ? budgetRaw : 0;
    return {
      now, year, month, todayDay, totalDays, spent, pace, projected, budget, daily,
      remaining, unpriced,
      monthLabel: `${year}年${month + 1}月`,
    };
  }

  function niceCeil(value) {
    const n = Math.max(0, Number(value) || 0);
    if (n <= 0) return 1;
    const exponent = Math.floor(Math.log10(n));
    const base = Math.pow(10, exponent);
    const unit = n / base;
    const nice = unit <= 1 ? 1 : unit <= 2 ? 2 : unit <= 2.5 ? 2.5 : unit <= 5 ? 5 : 10;
    return nice * base;
  }

  function renderChart(summary) {
    const compact = window.innerWidth <= 600;
    const W = compact ? 390 : 760;
    const H = compact ? 238 : 260;
    const left = compact ? 42 : 54;
    const right = compact ? 8 : 18;
    const top = compact ? 14 : 16;
    const bottom = compact ? 28 : 34;
    const innerW = W - left - right;
    const innerH = H - top - bottom;
    const { totalDays, todayDay, spent, projected, budget, daily, currency, now } = { ...summary, currency: state.currency };
    const maxValue = niceCeil(Math.max(spent, projected, budget, 0.01) * 1.12);
    const x = (day) => left + ((day - 1) / Math.max(1, totalDays - 1)) * innerW;
    const y = (value) => top + innerH - (Math.max(0, value) / maxValue) * innerH;
    const parts = [];
    parts.push('<defs><linearGradient id="bill-area-fill" x1="0" y1="0" x2="0" y2="1">'
      + '<stop offset="0" style="stop-color:var(--accent);stop-opacity:.22"></stop>'
      + '<stop offset="1" style="stop-color:var(--accent);stop-opacity:.01"></stop>'
      + '</linearGradient></defs>');

    for (let i = 0; i <= 4; i += 1) {
      const value = (maxValue / 4) * i;
      const py = y(value);
      parts.push(`<line class="${i === 0 ? "bill-axis-line" : "bill-grid-line"}" x1="${left}" y1="${py.toFixed(1)}" x2="${W - right}" y2="${py.toFixed(1)}"></line>`);
      parts.push(`<text x="${left - 8}" y="${(py + 3.5).toFixed(1)}" text-anchor="end">${escapeHtml(formatTick(value, currency))}</text>`);
    }

    const actualPoints = [];
    for (let day = 1; day <= todayDay; day += 1) {
      actualPoints.push([x(day), y(daily[day - 1] || 0)]);
    }
    if (actualPoints.length === 1) actualPoints.unshift([x(1), actualPoints[0][1]]);
    const linePath = actualPoints.map((pt, idx) => `${idx ? "L" : "M"}${pt[0].toFixed(1)} ${pt[1].toFixed(1)}`).join(" ");
    parts.push(`<path class="bill-area" d="${linePath} L ${x(todayDay).toFixed(1)} ${y(0).toFixed(1)} L ${x(1).toFixed(1)} ${y(0).toFixed(1)} Z"></path>`);
    parts.push(`<path class="bill-actual-line" d="${linePath}"></path>`);

    if (todayDay < totalDays) {
      parts.push(`<path class="bill-projected-line" d="M${x(todayDay).toFixed(1)} ${y(spent).toFixed(1)} L${x(totalDays).toFixed(1)} ${y(projected).toFixed(1)}"></path>`);
      parts.push(`<circle class="bill-projected-point" cx="${x(totalDays).toFixed(1)}" cy="${y(projected).toFixed(1)}" r="4"></circle>`);
    } else {
      parts.push(`<circle class="bill-projected-point" cx="${x(todayDay).toFixed(1)}" cy="${y(spent).toFixed(1)}" r="4"></circle>`);
    }

    parts.push(`<line class="bill-today-line" x1="${x(todayDay).toFixed(1)}" y1="${top}" x2="${x(todayDay).toFixed(1)}" y2="${y(0).toFixed(1)}"></line>`);
    if (todayDay < totalDays) {
      parts.push(`<text class="bill-today-label" x="${Math.min(W - right, x(todayDay) + 6).toFixed(1)}" y="${top + 12}">今天 · ${now.getMonth() + 1}/${now.getDate()}</text>`);
    }

    if (budget > 0) {
      const by = y(Math.min(budget, maxValue));
      parts.push(`<line class="bill-budget-line" x1="${left}" y1="${by.toFixed(1)}" x2="${W - right}" y2="${by.toFixed(1)}"></line>`);
      parts.push(`<text class="bill-budget-label" x="${W - right}" y="${Math.max(12, by - 6).toFixed(1)}" text-anchor="end">预算 ${escapeHtml(formatMoney(budget, currency))}</text>`);
    }

    const ticks = Array.from(new Set([1, Math.round(1 + (totalDays - 1) * 0.25), Math.round(1 + (totalDays - 1) * 0.5), Math.round(1 + (totalDays - 1) * 0.75), totalDays])).filter((d) => d >= 1 && d <= totalDays);
    for (const day of ticks) {
      parts.push(`<text x="${x(day).toFixed(1)}" y="${H - 10}" text-anchor="${day === 1 ? "start" : day === totalDays ? "end" : "middle"}">${day}日</text>`);
    }

    el.chart.setAttribute("viewBox", `0 0 ${W} ${H}`);
    el.chart.innerHTML = `<title id="bill-chart-title">${escapeHtml(summary.monthLabel)}累计支出与月末预测</title>`
      + `<desc id="bill-chart-desc">${escapeHtml(chartDescription(summary))}</desc>` + parts.join("");
  }

  function chartDescription(summary) {
    if (!summary.spent && !summary.projected && !summary.budget) return "本月暂无支出数据。";
    return `截至${summary.monthLabel}${summary.todayDay}日，累计支出 ${formatMoney(summary.spent, state.currency)}，月末预计 ${formatMoney(summary.projected, state.currency)}${summary.budget ? `，预算 ${formatMoney(summary.budget, state.currency)}` : ""}。`;
  }

  function renderSummary() {
    const summary = computeSummary();
    const { spent, projected, budget, pace, todayDay, totalDays, monthLabel } = summary;
    el.monthLabel.textContent = `本月支出 · ${monthLabel}`;
    el.monthTitle.textContent = "支出预测";
    el.spent.textContent = formatMoney(spent);
    el.paceLabel.textContent = `近 ${state.paceDays} 天日均`;
    el.paceValue.textContent = formatMoney(pace);
    el.projected.textContent = formatMoney(projected);
    el.projected.classList.toggle("over", budget > 0 && projected > budget);
    el.projected.classList.remove("ok", "neutral");

    if (budget > 0) {
      const balance = budget - spent;
      if (balance >= 0) {
        el.budgetLabel.textContent = "预算余额";
        el.budgetValue.textContent = formatMoney(balance);
        el.budgetValue.className = "ok";
      } else {
        el.budgetLabel.textContent = "已超预算";
        el.budgetValue.textContent = formatMoney(balance);
        el.budgetValue.className = "over";
      }
    } else {
      el.budgetLabel.textContent = "预算";
      el.budgetValue.textContent = "未设置";
      el.budgetValue.className = "neutral";
    }

    let note = "";
    let cls = "";
    if (todayDay >= totalDays) {
      note = spent ? "本月最后一天，预计即当前实际支出。" : "本月最后一天，目前还没有可计价的翻译费用。";
    } else if (!spent && !pace) {
      note = budget > 0 ? `预算 ${formatMoney(budget)}，本月还没有可计价的翻译费用。` : "本月还没有可计价的翻译费用，下一次翻译完成后会出现实际曲线。";
    } else if (budget > 0 && projected > budget) {
      note = `按近 ${state.paceDays} 天日均外推，预计月末 ${formatMoney(projected)}，将超出预算 ${formatMoney(projected - budget)}。`;
      cls = "warn";
    } else if (budget > 0) {
      note = `按近 ${state.paceDays} 天日均外推，预计月末 ${formatMoney(projected)}，预算还剩 ${formatMoney(budget - projected)}。`;
      cls = "ok";
    } else {
      note = `按近 ${state.paceDays} 天日均外推，预计月末 ${formatMoney(projected)}；还没有设置预算。`;
    }
    if (summary.unpriced > 0) note += ` 另有 ${summary.unpriced} 笔未匹配到模型单价，金额未计入。`;
    el.chartNote.textContent = note;
    el.chartNote.className = `bill-chart-note ${cls}`.trim();
    renderChart(summary);

    const code = state.currency;
    el.budgetSymbol.textContent = symbolFor(code);
    const currentBudget = Number(state.budgetByCurrency[code] || 0);
    if (document.activeElement !== el.budgetInput) el.budgetInput.value = currentBudget > 0 ? String(currentBudget) : "";
    el.budgetInput.setAttribute("aria-label", `${code} 本月预算`);
  }

  function renderTokens() {
    let prompt = 0;
    let cached = 0;
    let completion = 0;
    let total = 0;
    for (const record of state.records) {
      const usage = record.usage || {};
      prompt += Number(usage.prompt_tokens) || 0;
      cached += Number(usage.cached_tokens) || 0;
      completion += Number(usage.completion_tokens) || 0;
      total += recordTokens(record);
    }
    el.tokenTotal.textContent = total ? formatTokens(total) : "0";
    el.tokenTotal.title = `${formatInteger(total)} tokens`;
    el.tokenSub.textContent = total ? `共 ${formatInteger(total)} tokens · ${state.records.length} 笔翻译` : "等待第一笔翻译账单";
    const denom = Math.max(1, prompt + completion);
    const inPct = Math.min(100, (prompt / denom) * 100);
    const cachedPct = Math.min(inPct, (Math.min(cached, prompt) / denom) * 100);
    const outPct = Math.max(0, 100 - inPct);
    el.barIn.style.width = `${Math.max(0, inPct - cachedPct).toFixed(2)}%`;
    el.barCached.style.width = `${cachedPct.toFixed(2)}%`;
    el.barOut.style.width = `${outPct.toFixed(2)}%`;
    el.tokenIn.textContent = formatInteger(prompt);
    el.tokenCached.textContent = formatInteger(cached);
    el.tokenOut.textContent = formatInteger(completion);
    if (total) {
      const rate = prompt > 0 ? (Math.min(cached, prompt) / prompt) * 100 : 0;
      el.cacheNote.textContent = `输入中 ${rate.toFixed(1)}% 命中了缓存；缓存 Token 已包含在输入里，不重复相加。`;
    } else {
      el.cacheNote.textContent = "输入包含缓存命中。命中缓存的部分通常按更低的缓存单价估算。";
    }
  }

  function renderActivity() {
    const activity = state.activity || {};
    el.activityRequests.textContent = activity.requests != null ? formatInteger(activity.requests) : "—";
    el.activityJobs.textContent = activity.jobs_started != null ? formatInteger(activity.jobs_started) : "—";
  }

  function renderCurrencies() {
    const codes = currenciesInData();
    if (!codes.includes(state.currency)) state.currency = codes[0] || "CNY";
    el.currency.innerHTML = codes
      .map((code) => `<option value="${escapeHtml(code)}">${escapeHtml(symbolFor(code).trim())} ${escapeHtml(code)}</option>`)
      .join("");
    el.currency.value = state.currency;
  }

  function safeDomId(id) {
    return String(id || "").replace(/[^a-zA-Z0-9_-]/g, "");
  }

  function statusBadge(status) {
    return `<span class="bill-row-status ${escapeHtml(status)}">${escapeHtml(STATUS_LABELS[status] || status)}</span>`;
  }

  function detailHtml(record) {
    const usage = record.usage || {};
    const cost = record.cost || {};
    const files = record.files || [];
    const known = Boolean(cost.known);
    const priceBits = [];
    if (cost.input_price != null) priceBits.push(`输入 ${formatPricePerM(cost.input_price)}`);
    if (cost.output_price != null) priceBits.push(`输出 ${formatPricePerM(cost.output_price)}`);
    if (cost.cached_price != null) priceBits.push(`缓存 ${formatPricePerM(cost.cached_price)}`);
    const priceLine = priceBits.length ? `${priceBits.join(" · ")} / 百万 tokens` : "—";
    const lang = [record.lang_in, record.lang_out].filter(Boolean).join(" → ") || "—";
    const cheapBits = [
      ["输入 Token", formatInteger(usage.prompt_tokens)],
      ["缓存命中", formatInteger(usage.cached_tokens)],
      ["输出 Token", formatInteger(usage.completion_tokens)],
      ["总 Token", formatInteger(recordTokens(record))],
      ["结算单价", priceLine],
      ["计价来源", `${cost.source_label || (known ? "参考价" : "未知")}${cost.stale ? "（缓存价）" : ""}`],
      ["翻译方向", lang],
      ["翻译结果", record.result_count ? `${record.result_count} 个文件` : "—"],
    ];
    const term = (Number(usage.term_prompt_tokens) || 0) + (Number(usage.term_completion_tokens) || 0);
    return `<dl class="bill-detail-grid">${cheapBits
      .map(([label, value]) => `<div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd></div>`)
      .join("")}</dl>`
      + (files.length ? `<p class="bill-detail-files"><strong>文件</strong>${files.map(escapeHtml).join("、")}</p>` : "")
      + (term ? `<p class="bill-detail-meta">其中术语提取约 ${formatInteger(term)} tokens（已计入总用量，不重复相加）。</p>` : "")
      + (record.error ? `<p class="bill-detail-error">${escapeHtml(record.error)}</p>` : "")
      + `<p class="bill-detail-meta">任务 ${escapeHtml(record.id)}${record.batch_id ? ` · 批次 ${escapeHtml(record.batch_id)}` : " · 单篇任务"} · 开始 ${escapeHtml(formatDateTime(record.started_at, true))} · 结束 ${escapeHtml(formatDateTime(record.finished_at, true))}</p>`;
  }

  function formatPricePerM(value) {
    const n = Number(value) || 0;
    if (n === 0) return "0";
    const digits = n < 0.01 ? 4 : n < 1 ? 3 : 2;
    return `${symbolFor(state.currency)}${n.toFixed(digits).replace(/\.?0+$/, "")}`;
  }

  function rowHtml(record) {
    const status = recordStatus(record);
    const files = record.files || [];
    const title = files[0] || "未知文件";
    const subtitle = files.length > 1 ? `等 ${files.length} 个文件` : `${files.length || 0} 个文件`;
    const model = record.model || "未知模型";
    const provider = providerLabel(record.provider);
    const tokens = recordTokens(record);
    const costKnown = Boolean(record.cost && record.cost.known);
    const amount = recordAmount(record);
    const key = safeDomId(record.id);
    const opened = state.expanded.has(record.id);
    return `<article class="bill-row" role="listitem" data-id="${escapeHtml(record.id)}">
      <button class="bill-row-main" type="button" data-record="${escapeHtml(record.id)}"
              aria-expanded="${opened}" aria-controls="bill-detail-${key}">
        <span class="bill-row-time"><strong>${escapeHtml(formatDateTime(record.finished_at))}</strong>${statusBadge(status)}</span>
        <span class="bill-row-title"><strong title="${escapeHtml(title)}">${escapeHtml(title)}</strong><span>${escapeHtml(status === "succeeded" ? subtitle : (record.error ? record.error : subtitle))}</span></span>
        <span class="bill-row-model" title="${escapeHtml(provider + " · " + model)}">${escapeHtml(model)}<small>${escapeHtml(provider)}</small></span>
        <span class="bill-row-tokens" title="${escapeHtml(formatInteger(tokens) + " tokens")}">${tokens ? escapeHtml(formatTokens(tokens)) : "—"}</span>
        <span class="bill-row-duration">${escapeHtml(formatDuration(record.duration_seconds))}</span>
        <span class="bill-row-cost ${costKnown ? "" : "unknown"}">${costKnown ? escapeHtml(formatMoney(amount, recordCurrency(record))) : "未定价"}</span>
        <span class="bill-row-chev" aria-hidden="true"><svg viewBox="0 0 12 12" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="m2.4 4.4 3.6 3.6 3.6-3.6"/></svg></span>
      </button>
      <div class="bill-row-detail" id="bill-detail-${key}" ${opened ? "" : "hidden"}>${detailHtml(record)}</div>
    </article>`;
  }

  function renderRecords() {
    const all = currencyRecords();
    const visible = filteredRecords();
    el.logCount.textContent = `${formatInteger(visible.length)} 笔`;
    if (!visible.length) {
      el.records.innerHTML = "";
      el.empty.hidden = false;
      if (!state.records.length) {
        el.emptyTitle.textContent = "还没有翻译账单";
        el.emptyText.textContent = "下一次翻译完成后，这里会列出输入、缓存、输出 Token 与预估费用。旧版只记录请求次数，无法补算历史金额。";
        el.emptyAction.hidden = false;
      } else if (!all.length) {
        el.emptyTitle.textContent = `还没有 ${state.currency} 账单`;
        el.emptyText.textContent = "切换币种可以查看其他服务的翻译账单。";
        el.emptyAction.hidden = true;
      } else {
        el.emptyTitle.textContent = "没有匹配的账单";
        el.emptyText.textContent = "换个关键词，或清空状态筛选后再试。";
        el.emptyAction.hidden = true;
      }
      return;
    }
    el.empty.hidden = true;
    el.records.innerHTML = visible.map(rowHtml).join("");
  }

  function render() {
    renderCurrencies();
    renderSummary();
    renderTokens();
    renderActivity();
    renderRecords();
    updateNotice();
    el.content.setAttribute("aria-busy", "false");
  }

  function updateNotice() {
    if (state.records.length > 0) {
      el.notice.hidden = true;
      return;
    }
    const activity = state.activity || {};
    if (Number(activity.jobs_started) > 0) {
      el.notice.hidden = false;
      el.notice.textContent = `旧版记录了 ${formatInteger(activity.jobs_started)} 次翻译、${formatInteger(activity.requests)} 次接口请求，但没有保存逐次 Token 明细，无法补算历史金额。新版账单会从下一次翻译开始自动累计。`;
    } else {
      el.notice.hidden = true;
    }
  }

  function showError(error) {
    el.error.hidden = false;
    el.errorText.textContent = error && error.message ? error.message : "无法读取账单，请检查服务是否正常。";
    el.content.setAttribute("aria-busy", "false");
  }

  async function loadData(manual = false) {
    if (state.loading) return;
    state.loading = true;
    el.error.hidden = true;
    if (manual) {
      el.refresh.disabled = true;
      el.refresh.textContent = "刷新中…";
    }
    try {
      const data = await api("api/billing");
      state.records = Array.isArray(data.records) ? data.records : [];
      state.budgetByCurrency = data.budget && typeof data.budget === "object" ? data.budget : {};
      state.activity = data.activity && typeof data.activity === "object" ? data.activity : {};
      state.loadedAt = Date.now();
      // If the default currency has no ledger entries yet but the account has
      // USD (or other) records, land on the currency that actually has data.
      const hasCurrent = state.records.some((record) => recordCurrency(record) === state.currency)
        || Number(state.budgetByCurrency[state.currency] || 0) > 0;
      if (!hasCurrent && state.records.length) {
        const counts = new Map();
        for (const record of state.records) {
          const code = recordCurrency(record);
          counts.set(code, (counts.get(code) || 0) + 1);
        }
        const best = Array.from(counts.entries()).sort((a, b) => b[1] - a[1])[0];
        if (best) state.currency = best[0];
      }
      if (data.currency && !currenciesInData().includes(state.currency)) state.currency = data.currency;
      render();
      if (manual) toast("账单已刷新", "good");
    } catch (error) {
      showError(error);
      if (manual) toast(error.message || "账单刷新失败", "bad");
    } finally {
      state.loading = false;
      if (manual) {
        el.refresh.disabled = false;
        el.refresh.textContent = "刷新";
      }
    }
  }

  function setPace(days) {
    if (![3, 7, 30].includes(days)) return;
    state.paceDays = days;
    for (const button of $$("button[data-days]", el.pace)) {
      const on = Number(button.dataset.days) === days;
      button.classList.toggle("on", on);
      button.setAttribute("aria-pressed", String(on));
    }
    try { localStorage.setItem("readpi-billing-pace", String(days)); } catch { /* convenience only */ }
    renderSummary();
  }

  function setStatus(status) {
    if (!["all", "succeeded", "failed", "cancelled"].includes(status)) return;
    state.status = status;
    for (const button of $$("button[data-status]", el.filters)) {
      const on = button.dataset.status === status;
      button.classList.toggle("on", on);
      button.setAttribute("aria-pressed", String(on));
    }
    renderRecords();
  }

  async function saveBudget(event) {
    event.preventDefault();
    const raw = el.budgetInput.value.trim();
    const amount = raw === "" ? 0 : Number(raw);
    if (!Number.isFinite(amount) || amount < 0) {
      el.budgetHint.textContent = "请输入不小于 0 的预算金额。";
      el.budgetHint.className = "bill-budget-hint bad";
      el.budgetInput.focus();
      return;
    }
    try {
      const data = await api("api/billing/budget", {
        method: "POST",
        body: { currency: state.currency, amount },
      });
      state.budgetByCurrency = data.budget && typeof data.budget === "object" ? data.budget : {};
      el.budgetHint.textContent = amount > 0 ? `已保存 ${formatMoney(amount)} 本月预算。` : "已移除本月预算。";
      el.budgetHint.className = "bill-budget-hint ok";
      renderSummary();
      toast(amount > 0 ? "预算已保存" : "预算已移除", "good");
    } catch (error) {
      el.budgetHint.textContent = error.message || "预算保存失败";
      el.budgetHint.className = "bill-budget-hint bad";
    }
  }

  function csvCell(value) {
    const text = String(value == null ? "" : value).replace(/\r?\n/g, " ");
    return /[",]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  }

  function exportCsv() {
    const records = filteredRecords();
    if (!records.length) {
      toast("当前没有可导出的账单", "bad");
      return;
    }
    const header = [
      "完成时间", "状态", "文件", "服务商", "模型", "输入Tokens", "缓存命中Tokens",
      "输出Tokens", "总Tokens", "预估费用", "币种", "计价来源", "耗时秒", "任务编号", "批次编号", "错误信息",
    ];
    const lines = records.map((record) => {
      const usage = record.usage || {};
      const cost = record.cost || {};
      return [
        formatDateTime(record.finished_at, true),
        STATUS_LABELS[recordStatus(record)] || record.status,
        (record.files || []).join(" | "),
        providerLabel(record.provider),
        record.model || "",
        usage.prompt_tokens || 0,
        usage.cached_tokens || 0,
        usage.completion_tokens || 0,
        recordTokens(record),
        cost.known ? recordAmount(record).toFixed(6) : "",
        recordCurrency(record),
        cost.source_label || "",
        record.duration_seconds || 0,
        record.id || "",
        record.batch_id || "",
        record.error || "",
      ].map(csvCell).join(",");
    });
    const stamp = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    const filename = `readpi-billing-${stamp.getFullYear()}${pad(stamp.getMonth() + 1)}${pad(stamp.getDate())}-${pad(stamp.getHours())}${pad(stamp.getMinutes())}.csv`;
    download(filename, `\ufeff${header.join(",")}\r\n${lines.join("\r\n")}\r\n`, "text/csv");
    toast(`已导出 ${records.length} 笔账单`, "good");
  }

  function initEvents() {
    el.currency.addEventListener("change", () => {
      state.currency = el.currency.value || "CNY";
      state.expanded.clear();
      renderSummary();
      renderRecords();
      el.budgetHint.textContent = "预算只保存在你的 ReadPI 数据里，用来画预警线。";
      el.budgetHint.className = "bill-budget-hint";
    });
    el.refresh.addEventListener("click", () => loadData(true));
    el.retry.addEventListener("click", () => loadData(true));
    el.exportBtn.addEventListener("click", exportCsv);
    el.pace.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-days]");
      if (button) setPace(Number(button.dataset.days));
    });
    el.filters.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-status]");
      if (button) setStatus(button.dataset.status);
    });
    el.search.addEventListener("input", () => {
      state.query = el.search.value || "";
      renderRecords();
    });
    el.budgetForm.addEventListener("submit", saveBudget);
    el.records.addEventListener("click", (event) => {
      const button = event.target.closest(".bill-row-main");
      if (!button) return;
      const id = button.dataset.record;
      const detail = document.getElementById(`bill-detail-${safeDomId(id)}`);
      if (!detail) return;
      const open = button.getAttribute("aria-expanded") !== "true";
      button.setAttribute("aria-expanded", String(open));
      detail.hidden = !open;
      if (open) state.expanded.add(id);
      else state.expanded.delete(id);
    });
    el.records.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        const button = event.target.closest(".bill-row-main");
        if (button && button.getAttribute("aria-expanded") === "true") {
          button.click();
          button.focus();
        }
      }
    });
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible" && Date.now() - state.loadedAt > 30000) loadData(false);
    });
    bindTheme($("#btn-theme"));
  }

  function boot() {
    try {
      const saved = Number(localStorage.getItem("readpi-billing-pace"));
      if ([3, 7, 30].includes(saved)) state.paceDays = saved;
    } catch { /* ignore */ }
    for (const button of $$("button[data-days]", el.pace)) {
      const on = Number(button.dataset.days) === state.paceDays;
      button.classList.toggle("on", on);
      button.setAttribute("aria-pressed", String(on));
    }
    initEvents();
    loadData(false);
  }

  boot();
})();
