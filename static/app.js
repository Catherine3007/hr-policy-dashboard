const metricsBody = document.querySelector("#metricsBody");
const policyList = document.querySelector("#policyList");
const refreshBtn = document.querySelector("#refreshBtn");
const freshness = document.querySelector("#freshness");
const reviewCount = document.querySelector("#reviewCount");
const policyCount = document.querySelector("#policyCount");
const notice = document.querySelector("#notice");
const logs = document.querySelector("#logs");

const seenKey = "seenShanghaiPolicyHashes";
const accessTokenKey = "dashboardAccessToken";

function seenPolicies() {
  try {
    return new Set(JSON.parse(localStorage.getItem(seenKey) || "[]"));
  } catch {
    return new Set();
  }
}

function saveSeenPolicies(values) {
  localStorage.setItem(seenKey, JSON.stringify([...values]));
}

function text(value, fallback = "待核验") {
  return value === null || value === undefined || value === "" ? fallback : value;
}

function formatDate(value) {
  if (!value) return "待核验";
  return String(value).replace("T", " ").slice(0, 19);
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function metricCell(metric) {
  if (!metric) return `<span class="badge warn">待核验</span>`;
  const value = escapeHtml(text(metric.value));
  const unit = escapeHtml(text(metric.unit, ""));
  const statusClass = metric.status === "auto_collected" || metric.status === "manual_verified" ? "" : "warn";
  const title = escapeHtml(text(metric.source_title, "查看来源"));
  const url = escapeHtml(metric.source_url || "");
  const source = metric.source_url
    ? `<a class="source-link" href="${url}" target="_blank" rel="noreferrer">打开公告原文</a>`
    : `<span class="metric-meta">${title}</span>`;
  const linkedValue = metric.source_url
    ? `<a class="metric-value metric-link" href="${url}" target="_blank" rel="noreferrer" title="${title}">${value}${metric.value ? ` ${unit}` : ""}</a>`
    : `<span class="metric-value">${value}${metric.value ? ` ${unit}` : ""}</span>`;
  return `
    ${linkedValue}
    <span class="metric-meta">生效：${escapeHtml(text(metric.effective_date))} · <span class="badge ${statusClass}">${escapeHtml(metric.status_label)}</span></span>
    <span class="metric-meta">${title}</span>
    ${source}
  `;
}

function renderMetrics(data) {
  const rows = data.cities.map((city) => {
    const m = city.metrics || {};
    return `
      <tr>
        <td><span class="city-name">${city.city}</span>${city.needs_review ? `<div class="metric-meta">有指标待核验</div>` : ""}</td>
        <td>${metricCell(m.social_base_min)}</td>
        <td>${metricCell(m.social_base_max)}</td>
        <td>${metricCell(m.avg_salary)}</td>
        <td>${metricCell(m.min_wage_monthly)}</td>
        <td>${metricCell(m.min_wage_hourly)}</td>
        <td>${formatDate(city.updated_at)}</td>
      </tr>
    `;
  }).join("");
  metricsBody.innerHTML = rows;
  const waiting = data.cities.filter((city) => city.needs_review).length;
  reviewCount.textContent = waiting ? `${waiting} 个城市待核验` : "全部已更新";
  freshness.textContent = `数据生成时间：${formatDate(data.generated_at)}`;
  renderLogs(data.logs || []);
}

function renderPolicies(data) {
  const seen = seenPolicies();
  const nextSeen = new Set(seen);
  let unseenCount = 0;
  if (!data.policies.length) {
    policyList.textContent = "暂无政策记录";
    policyCount.textContent = "0 条";
    return;
  }
  const groups = [
    { key: "expand", title: "扩岗补助", items: [] },
    { key: "stable", title: "稳岗补贴", items: [] },
    { key: "other", title: "其他补助", items: [] },
  ];
  data.policies.forEach((policy) => {
    const joined = `${policy.title || ""} ${(policy.tags || []).join(" ")}`;
    if (joined.includes("扩岗") || joined.includes("吸纳就业")) {
      groups[0].items.push(policy);
    } else if (joined.includes("稳岗") || joined.includes("稳岗返还")) {
      groups[1].items.push(policy);
    } else {
      groups[2].items.push(policy);
    }
  });

  function policyCard(policy) {
    const isUnseen = !seen.has(policy.content_hash);
    if (isUnseen) unseenCount += 1;
    nextSeen.add(policy.content_hash);
    const tags = (policy.tags || []).map((tag) => `<span class="badge ${tag.includes("待") ? "warn" : ""}">${escapeHtml(tag)}</span>`).join("");
    const title = escapeHtml(policy.title);
    const date = escapeHtml(text(policy.published_date, "发布日期待核验"));
    const sourceUrl = escapeHtml(policy.source_url || "");
    return `
      <article class="policy-card ${isUnseen ? "unseen" : ""}">
        <div class="policy-title-row">
          <h3>${title}</h3>
          ${isUnseen ? `<span class="badge">新</span>` : ""}
        </div>
        <div class="policy-meta">
          <span class="metric-meta">${date}</span>
          ${tags}
          <a class="source-link" href="${sourceUrl}" target="_blank" rel="noreferrer">打开官方来源</a>
        </div>
      </article>
    `;
  }

  policyList.innerHTML = groups.map((group) => `
    <section class="policy-group policy-group-${group.key}">
      <div class="policy-group-head">
        <h3>${group.title}</h3>
        <span>${group.items.length} 条</span>
      </div>
      ${group.items.length ? group.items.map(policyCard).join("") : `<div class="empty-group">暂无记录</div>`}
    </section>
  `).join("");
  policyCount.textContent = `${data.policies.length} 条`;
  if (unseenCount) {
    showNotice(`发现 ${unseenCount} 条新的上海就业补贴政策记录。`);
    setTimeout(() => saveSeenPolicies(nextSeen), 1500);
  }
}

function renderLogs(items) {
  logs.innerHTML = items.map((item) => `
    <div class="log-item">
      <span>${item.source} · ${item.result}${item.error ? ` · ${item.error}` : ""}</span>
      <span>${formatDate(item.run_at)}</span>
    </div>
  `).join("") || "暂无采集日志";
}

function showNotice(message) {
  notice.textContent = message;
  notice.classList.remove("hidden");
}

function hideNotice() {
  notice.classList.add("hidden");
}

async function loadAll() {
  const [metricsRes, policiesRes] = await Promise.all([
    fetch("/api/city-metrics"),
    fetch("/api/shanghai-employment-policies"),
  ]);
  renderMetrics(await metricsRes.json());
  renderPolicies(await policiesRes.json());
}

function refreshHeaders() {
  const token = localStorage.getItem(accessTokenKey);
  return token ? { "X-Access-Token": token } : {};
}

async function requestRefresh() {
  return fetch("/api/refresh", { method: "POST", headers: refreshHeaders() });
}

refreshBtn.addEventListener("click", async () => {
  refreshBtn.disabled = true;
  refreshBtn.textContent = "刷新中...";
  hideNotice();
  try {
    let res = await requestRefresh();
    let data = await res.json();
    if (data.requires_token) {
      const token = prompt("请输入刷新数据访问口令");
      if (!token) throw new Error("已取消刷新");
      localStorage.setItem(accessTokenKey, token.trim());
      res = await requestRefresh();
      data = await res.json();
      if (data.requires_token) {
        localStorage.removeItem(accessTokenKey);
      }
    }
    if (!data.ok) throw new Error(data.error || "刷新失败");
    await loadAll();
    const result = data.result || {};
    const policyCreated = result.policy_new_records || 0;
    const policyUpdated = result.policy_updated_records || 0;
    const policyFound = result.policy_records || 0;
    const metricCreated = result.metric_new_records || 0;
    const metricUpdated = result.metric_updated_records || 0;
    const metricFound = result.metric_records || 0;
    const metricFailed = result.metric_failed_groups || 0;
    if (policyCreated || policyUpdated || metricCreated || metricUpdated) {
      showNotice(`刷新完成：指标解析 ${metricFound} 项，新增 ${metricCreated} 项，更新 ${metricUpdated} 项；政策发现 ${policyFound} 条，新增 ${policyCreated} 条，更新 ${policyUpdated} 条。`);
    } else {
      const suffix = metricFailed ? `；${metricFailed} 组指标因官网限制或页面结构变化沿用旧值` : "";
      showNotice(`刷新完成：已检查官方指标和上海政策源，本次未发现新增或变更${suffix}。`);
    }
  } catch (err) {
    showNotice(`刷新失败：${err.message}`);
  } finally {
    refreshBtn.disabled = false;
    refreshBtn.textContent = "刷新数据";
  }
});

loadAll().catch((err) => {
  metricsBody.innerHTML = `<tr><td colspan="7">加载失败：${err.message}</td></tr>`;
});
