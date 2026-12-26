/* Show the active translation while browsing results or reading a PDF. */
(() => {
  "use strict";
  const ACTIVE_KEY = "readpi-active-job";
  /* Remember which job the user minimized. Scoping the value to the job id
     keeps the compact card across library/reader navigation, but lets the
     next translation start expanded again. */
  const COLLAPSED_KEY = "readpi-monitor-collapsed-job";
  const terminal = new Set(["succeeded", "failed", "cancelled"]);
  let seenRunning = "";
  let notified = "";
  let timer = null;
  let currentJobId = "";
  let collapsed = false;
  let lastPercent = 0;

  const card = document.createElement("aside");
  card.className = "job-monitor";
  card.hidden = true;
  card.dataset.collapsed = "false";
  card.setAttribute("aria-live", "polite");
  card.innerHTML = `<div class="job-monitor-expanded" id="job-monitor-expanded">
    <div class="job-monitor-head">
      <div class="job-monitor-copy"><strong>正在翻译</strong>
        <span class="job-monitor-name"></span><span class="job-monitor-stage"></span>
      </div>
      <div class="job-monitor-side">
        <strong class="job-monitor-percent">0%</strong>
        <button class="job-monitor-collapse" type="button" aria-expanded="true"
                aria-controls="job-monitor-expanded" aria-label="收起翻译进度"
                title="收起翻译进度">
          <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor"
               stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"
               aria-hidden="true"><path d="m4 6.5 4 4 4-4"/></svg>
        </button>
      </div>
    </div>
    <div class="job-monitor-track" aria-hidden="true"><i></i></div>
    <a class="job-monitor-link" href="./">查看翻译进度 →</a>
  </div>
  <button class="job-monitor-restore" type="button" aria-expanded="false"
          aria-controls="job-monitor-expanded" aria-label="翻译中，点击展开翻译进度"
          title="展开翻译进度">
    <i class="job-monitor-pulse" aria-hidden="true"></i>
    <span>翻译中</span>
    <strong class="job-monitor-mini-percent">0%</strong>
    <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor"
         stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"
         aria-hidden="true"><path d="m4 9.5 4-4 4 4"/></svg>
  </button>`;
  document.body.appendChild(card);

  const collapseBtn = card.querySelector(".job-monitor-collapse");
  const restoreBtn = card.querySelector(".job-monitor-restore");
  const percentEl = card.querySelector(".job-monitor-percent");
  const miniPercentEl = card.querySelector(".job-monitor-mini-percent");

  /* Both views read from the same state; CSS only decides which one is shown,
     so collapsing never pauses polling or the translation itself. */
  function applyCollapsed() {
    card.dataset.collapsed = String(collapsed);
    collapseBtn.setAttribute("aria-expanded", String(!collapsed));
    restoreBtn.setAttribute("aria-expanded", String(!collapsed));
    restoreBtn.setAttribute(
      "aria-label",
      `翻译中 ${lastPercent}%，点击展开翻译进度`
    );
  }

  function setCollapsed(next) {
    if (collapsed === next) return;
    collapsed = next;
    if (currentJobId && collapsed) {
      sessionStorage.setItem(COLLAPSED_KEY, currentJobId);
    } else {
      sessionStorage.removeItem(COLLAPSED_KEY);
    }
    applyCollapsed();
  }

  function resetCard() {
    card.hidden = true;
    currentJobId = "";
    collapsed = false;
    lastPercent = 0;
    sessionStorage.removeItem(COLLAPSED_KEY);
    applyCollapsed();
  }

  collapseBtn.addEventListener("click", () => setCollapsed(true));
  restoreBtn.addEventListener("click", () => setCollapsed(false));

  const notice = document.createElement("div");
  notice.className = "job-complete-overlay";
  notice.hidden = true;
  notice.innerHTML = `<section class="job-complete-dialog" role="dialog" aria-modal="true"
      aria-labelledby="job-complete-title"><div class="job-complete-icon" aria-hidden="true">✓</div>
    <h2 id="job-complete-title">翻译完成</h2><p>译文已保存，可以在结果库中阅读。</p>
    <div class="job-complete-actions"><button type="button" data-close>稍后查看</button>
    <a href="library?source=results" data-library>打开结果库</a></div></section>`;
  document.body.appendChild(notice);
  const dismiss = () => { notice.hidden = true; };
  notice.querySelector("[data-close]").addEventListener("click", dismiss);
  notice.addEventListener("click", (event) => {
    if (event.target === notice) dismiss();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !notice.hidden) dismiss();
  });

  function showDone(job) {
    notified = job.id;
    sessionStorage.setItem(`readpi-notified-${job.id}`, "1");
    notice.hidden = false;
    notice.querySelector("[data-library]").href = "library?source=results";
    document.dispatchEvent(new CustomEvent("studio:job-complete", { detail: job }));
  }

  function syncReturnLinks(jobId) {
    const target = jobId ? `./?job=${encodeURIComponent(jobId)}` : "./";
    for (const link of document.querySelectorAll('a.pill-btn[href="./"], a#back-link[href="./"]')) {
      if (!link.dataset.baseHref) {
        const raw = link.getAttribute("href") || "";
        if (raw !== "./" && !raw.startsWith("./?job=")) continue;
        link.dataset.baseHref = "./";
      }
      if (link.dataset.baseHref === "./") link.href = target;
    }
  }

  async function update() {
    try {
      const data = await window.Studio.api("api/jobs/current");
      const job = data && data.job;
      if (!job) {
        resetCard();
        syncReturnLinks("");
        return;
      }
      if (!terminal.has(job.status)) {
        if (job.id !== currentJobId) {
          currentJobId = job.id;
          const saved = sessionStorage.getItem(COLLAPSED_KEY);
          collapsed = saved === job.id;
          if (saved && !collapsed) sessionStorage.removeItem(COLLAPSED_KEY);
          applyCollapsed();
        }
        seenRunning = job.id;
        localStorage.setItem(ACTIVE_KEY, job.id);
        const value = Math.max(0, Math.min(100, Number(job.progress) || 0));
        lastPercent = Math.round(value);
        card.hidden = false;
        card.querySelector(".job-monitor-name").textContent = (job.files || []).join("、") || "PDF";
        card.querySelector(".job-monitor-stage").textContent = job.stage || "运行中";
        percentEl.textContent = `${lastPercent}%`;
        miniPercentEl.textContent = `${lastPercent}%`;
        card.querySelector(".job-monitor-track i").style.width = `${value}%`;
        card.querySelector(".job-monitor-link").href = `./?job=${encodeURIComponent(job.id)}`;
        syncReturnLinks(job.id);
        /* Refresh the collapsed button's accessible name with the new percent. */
        applyCollapsed();
      } else {
        resetCard();
        syncReturnLinks("");
        const recent = Number(job.finished_at) > Date.now() / 1000 - 30;
        const tracked = seenRunning === job.id ||
          (recent && localStorage.getItem(ACTIVE_KEY) === job.id);
        if (job.status === "succeeded" && tracked && notified !== job.id &&
            !sessionStorage.getItem(`readpi-notified-${job.id}`)) showDone(job);
      }
    } catch (error) {
      /* Keep the job/collapsed state on a transient request failure so the
         next successful poll restores the same compact view. */
      card.hidden = true;
      syncReturnLinks("");
      console.warn("[ReadPI] 无法读取翻译进度", error);
    } finally {
      timer = window.setTimeout(update, document.hidden ? 5000 : 1400);
    }
  }
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) { clearTimeout(timer); update(); }
  });
  update();
})();
