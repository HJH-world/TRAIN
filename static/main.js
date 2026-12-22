let lastText = "";
let lastPredBin = 0;
let lastPredLabel = "";
let chartIns = null;
let adminMode = false;
let adminKey = "";
// logo点击计数（隐藏管理员入口）
let logoClickCount = 0;
let logoClickTimer = null;

// =========标签页滑动切换==========
const navItems = document.querySelectorAll('.nav-item');
const tabPanels = document.querySelectorAll('.tab-panel');

function switchTab(targetTabId) {
    navItems.forEach(nav => nav.classList.remove("active"));
    const navEl = document.querySelector(`[data-tab="${targetTabId}"]`);
    if (navEl) navEl.classList.add("active");
    tabPanels.forEach(panel => panel.classList.remove("active"));
    const panel = document.getElementById(targetTabId);
    if (panel) panel.classList.add("active");
    if(targetTabId === "tab-stat"){
        refreshStatForStatPage();
    }
    if(targetTabId === "tab-admin" && adminMode){
        loadPendingFeedback();
    }
    closeMobileMenu();
}

navItems.forEach(item => {
    item.addEventListener('click', function () {
        const targetTabId = this.getAttribute("data-tab");
        switchTab(targetTabId);
    })
})

// =========移动端汉堡菜单==========
function toggleMobileMenu() {
    const menu = document.getElementById("nav-menu");
    menu.classList.toggle("open");
}
function closeMobileMenu() {
    const menu = document.getElementById("nav-menu");
    if (menu) menu.classList.remove("open");
}

// =========隐藏管理员入口（点击logo 5次）==========
function handleLogoClick() {
    logoClickCount++;
    clearTimeout(logoClickTimer);
    logoClickTimer = setTimeout(() => { logoClickCount = 0; }, 2000);

    if (logoClickCount >= 5) {
        logoClickCount = 0;
        if (!adminMode) {
            // 首次进入管理员模式，要求输入管理密钥
            openAdminKeyModal("enter");
        } else {
            // 已在管理员模式，切换到管理中心
            switchTab("tab-admin");
        }
    }
}

// =========管理密钥验证==========
let adminKeyCallback = null;

function openAdminKeyModal(callbackType) {
    adminKeyCallback = callbackType;
    document.getElementById("admin-key-modal").style.display = "block";
    document.getElementById("admin-key-error").style.display = "none";
    document.getElementById("admin-key-input").value = "";
    setTimeout(() => document.getElementById("admin-key-input").focus(), 100);
}

function closeAdminKeyModal() {
    document.getElementById("admin-key-modal").style.display = "none";
    adminKeyCallback = null;
}

async function confirmAdminKey() {
    const key = document.getElementById("admin-key-input").value.trim();
    const errorEl = document.getElementById("admin-key-error");

    if (!key) {
        errorEl.textContent = "请输入管理密钥";
        errorEl.style.display = "block";
        return;
    }

    // 验证管理密钥（通过请求一个管理员接口测试）
    try {
        const res = await fetch("/admin/feedback", {
            headers: {"X-Admin-Key": key}
        });
        if (res.status === 403) {
            errorEl.textContent = "管理密钥错误";
            errorEl.style.display = "block";
            return;
        }
        // 验证成功
        adminKey = key;
        adminMode = true;
        closeAdminKeyModal();

        if (adminKeyCallback === "enter") {
            // 显示管理员入口
            document.querySelectorAll(".admin-only").forEach(el => el.style.display = "");
            switchTab("tab-admin");
            alert("✅ 已进入管理员模式");
        } else if (adminKeyCallback === "retrain") {
            retrainModelConfirmed();
        } else if (adminKeyCallback === "approve") {
            // 审核通过的回调在 approveFeedback 中处理
        }
    } catch(err) {
        errorEl.textContent = "网络错误：" + err.message;
        errorEl.style.display = "block";
    }
}

// 管理密钥请求封装
async function adminFetch(url, options = {}) {
    options.headers = options.headers || {};
    options.headers["X-Admin-Key"] = adminKey;
    return fetch(url, options);
}

// =========管理员子tab切换==========
function switchAdminTab(tabName) {
    document.querySelectorAll(".admin-tab").forEach(t => t.classList.remove("active"));
    document.querySelectorAll(".admin-panel").forEach(p => p.classList.remove("active"));
    event.target.classList.add("active");
    document.getElementById("admin-" + tabName).classList.add("active");

    if (tabName === "feedback") loadPendingFeedback();
    if (tabName === "access") loadAccessLogs();
    if (tabName === "model") loadModelInfo();
}

// =========反馈审核==========
async function loadPendingFeedback() {
    const listEl = document.getElementById("feedback-list");
    listEl.innerHTML = '<div class="loading-text">加载中</div>';
    try {
        const res = await adminFetch("/admin/feedback");
        if (res.status === 403) {
            listEl.innerHTML = '<div class="empty-state"><div class="icon">🔒</div><div>管理密钥无效，请重新进入管理员模式</div></div>';
            return;
        }
        const data = await res.json();
        document.getElementById("pending-badge").textContent = data.total;

        if (data.total === 0) {
            listEl.innerHTML = `
                <div class="feedback-empty">
                    <div class="icon">🎉</div>
                    <div style="font-size:16px;font-weight:600;margin-bottom:6px;">暂无待审核反馈</div>
                    <div style="color:var(--text-light);font-size:13px;">所有用户反馈均已处理完毕</div>
                </div>`;
            return;
        }

        let html = "";
        data.items.forEach(item => {
            const typeText = item.fb_type === "correct" ? "识别正确" : "识别错误";
            const predText = item.pred_bin === 1 ? "诈骗" : "正常";
            const trueText = item.true_bin !== null && item.true_bin !== undefined
                ? (item.true_bin === 1 ? "诈骗" : "正常")
                : "同预测";
            const trueLabel = item.true_label || item.pred_label;

            html += `
            <div class="feedback-item" data-id="${item.id}">
                <div class="fb-header">
                    <span class="fb-type ${item.fb_type}">${typeText}</span>
                    <span class="fb-time">⏰ ${item.time} | IP: ${item.ip}</span>
                </div>
                <div class="fb-text">${escapeHtml(item.text)}</div>
                <div class="fb-meta">
                    <span>预测结果：<strong>${predText}（${escapeHtml(item.pred_label)}）</strong></span>
                    <span>用户标注：<strong>${trueText}（${escapeHtml(trueLabel)}）</strong></span>
                </div>
                <div class="fb-actions">
                    <button class="btn-green btn-sm" onclick="approveFeedback('${item.id}')">✅ 审核通过</button>
                    <button class="btn-red btn-sm" onclick="rejectFeedback('${item.id}')">❌ 拒绝</button>
                </div>
            </div>`;
        });
        listEl.innerHTML = html;
    } catch(err) {
        listEl.innerHTML = '<div class="empty-state"><div class="icon">❌</div><div>加载失败：' + err.message + '</div></div>';
    }
}

async function approveFeedback(id) {
    if (!confirm("确认审核通过？该样本将写入训练集")) return;
    try {
        const res = await adminFetch("/admin/feedback/approve", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({id})
        });
        const data = await res.json();
        alert(data.msg);
        loadPendingFeedback();
    } catch(err) {
        alert("操作失败：" + err.message);
    }
}

async function rejectFeedback(id) {
    if (!confirm("确认拒绝该反馈？")) return;
    try {
        const res = await adminFetch("/admin/feedback/reject", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({id})
        });
        const data = await res.json();
        alert(data.msg);
        loadPendingFeedback();
    } catch(err) {
        alert("操作失败：" + err.message);
    }
}

// =========访问监控==========
async function loadAccessLogs() {
    const listEl = document.getElementById("access-list");
    const summaryEl = document.getElementById("access-summary");
    listEl.innerHTML = '<div class="loading-text">加载中</div>';
    try {
        const res = await adminFetch("/admin/access_logs");
        if (res.status === 403) {
            listEl.innerHTML = '<div class="empty-state"><div class="icon">🔒</div><div>管理密钥无效</div></div>';
            summaryEl.innerHTML = "";
            return;
        }
        const data = await res.json();

        summaryEl.innerHTML = `
            <div class="log-summary-card">
                <div class="num">${data.total_ips}</div>
                <div class="label">活跃IP数</div>
            </div>
            <div class="log-summary-card success">
                <div class="num" style="font-size:18px;padding-top:6px;">${data.rate_limit}</div>
                <div class="label">全局限流</div>
            </div>
            <div class="log-summary-card fail">
                <div class="num" style="font-size:18px;padding-top:6px;">${data.predict_limit}</div>
                <div class="label">预测接口限流</div>
            </div>`;

        if (data.top_ips.length === 0) {
            listEl.innerHTML = '<div class="empty-state"><div class="icon">📊</div><div>暂无访问记录</div></div>';
            return;
        }

        let html = '<table class="logs-table"><tr><th>排名</th><th>IP地址</th><th>近1分钟请求数</th><th>状态</th></tr>';
        data.top_ips.forEach((item, idx) => {
            const isHigh = item.requests > 80;
            const statusText = isHigh ? "⚠️ 高频" : "正常";
            const statusClass = isHigh ? "fail" : "success";
            html += `<tr>
                <td>${idx + 1}</td>
                <td class="log-ip">${item.ip}</td>
                <td><strong>${item.requests}</strong> 次</td>
                <td><span class="log-status ${statusClass}">${statusText}</span></td>
            </tr>`;
        });
        html += "</table>";
        listEl.innerHTML = html;
    } catch(err) {
        listEl.innerHTML = '<div class="empty-state"><div class="icon">❌</div><div>加载失败：' + err.message + '</div></div>';
    }
}

// =========模型管理==========
async function loadModelInfo() {
    try {
        const res = await fetch("/stat");
        const data = await res.json();
        document.getElementById("last-train-info").innerHTML =
            `<strong>最近训练：</strong>${data.last_train_time || '尚未训练'}`;
    } catch(e) {}
}

// =========工具函数==========
function escapeHtml(text) {
    if (!text) return "";
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

//反诈提示HTML
const fraudTipsHtml = `
<div class="alert-tips">
<h4>⚠️ 反诈预防提示</h4>
<ul>
<li>不要点击短信内陌生链接，不下载不明 APP</li>
<li>绝不向陌生人透露验证码、银行卡密码</li>
<li>公检法机关不会通过短信办案，不会电话要求转账</li>
<li>可疑情况拨打 96110 反诈专线咨询</li>
</ul>
</div>
`;

// 打乱数组取n条样本
function getRandomItems(arr, n) {
    const copy = [...arr];
    copy.sort(() => Math.random() - 0.5);
    return copy.slice(0, n);
}

// 概率进度条动画
function animateProbBar(elementId, targetPercent) {
    setTimeout(() => {
        const bar = document.getElementById(elementId);
        if(bar) bar.style.width = targetPercent + "%";
    }, 100);
}

async function handlePredict(){
    const text = document.getElementById("sms-input").value.trim();
    if(!text){
        alert("请输入短信内容");
        return;
    }
    lastText = text;

    document.getElementById("result").innerHTML = `
        <div class="result-card" style="text-align:center;padding:40px;">
            <div style="font-size:40px;margin-bottom:12px;">🔄</div>
            <div style="color:var(--text-sub);font-size:15px;">AI 模型正在分析中，请稍候...</div>
        </div>
    `;

    try{
        const res = await fetch("/predict",{
            method:"POST",
            headers:{"Content-Type":"application/json"},
            body:JSON.stringify({text})
        })
        if (res.status === 429) {
            document.getElementById("result").innerHTML = `
                <div class="result-card fraud" style="text-align:center;">
                    <div style="font-size:40px;margin-bottom:12px;">⏱️</div>
                    <div style="color:var(--danger-red);font-size:16px;">请求过于频繁</div>
                    <div style="color:var(--text-sub);font-size:13px;margin-top:8px;">请稍后再试，系统已启用IP频率限制</div>
                </div>`;
            return;
        }
        const data = await res.json();

        const proba0 = data.p_normal ?? 0;
        const proba1 = data.p_fraud ?? 0;
        const conf = data.conf_score ?? 0;
        lastPredBin = data.pred_bin ?? 0;
        lastPredLabel = data.pred_label ?? "未知";
        const modelUsed = data.model_used || "xgb";
        const isFraud = lastPredBin === 1;

        const normalPercent = (proba0 * 100).toFixed(1);
        const fraudPercent = (proba1 * 100).toFixed(1);

        let resultHtml = `
        <div class="result-card ${isFraud ? 'fraud' : 'safe'}">
            <div class="result-title ${isFraud ? 'fraud' : 'safe'}">
                ${isFraud ? '🚨 检测结果：诈骗短信' : '✅ 检测结果：正常短信'}
            </div>

            <div class="prob-section">
                <div class="prob-row">
                    <span class="prob-label">正常概率</span>
                    <div class="prob-bar-wrap">
                        <div class="prob-bar safe" id="bar-normal" style="width:0%">${normalPercent}%</div>
                    </div>
                    <span class="prob-value" style="color:var(--safe-green)">${proba0.toFixed(4)}</span>
                </div>
                <div class="prob-row">
                    <span class="prob-label">诈骗概率</span>
                    <div class="prob-bar-wrap">
                        <div class="prob-bar fraud" id="bar-fraud" style="width:0%">${fraudPercent}%</div>
                    </div>
                    <span class="prob-value" style="color:var(--danger-red)">${proba1.toFixed(4)}</span>
                </div>
            </div>

            <div class="result-detail">
                <div class="detail-row">
                    <span class="detail-label">识别类别</span>
                    <span class="detail-value ${isFraud ? 'fraud' : 'safe'}">${lastPredLabel}</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label">置信度</span>
                    <span class="detail-value">${(conf * 100).toFixed(2)}%</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label">使用模型</span>
                    <span class="detail-value">
                        <span class="model-tag">${modelUsed}</span>
                        ${data.rule_hit ? '<span class="rule-tag">规则引擎命中</span>' : ''}
                    </span>
                </div>
            </div>
        </div>
        `;

        if(isFraud && data.similar_cases && data.similar_cases.length > 0){
            resultHtml += `<div class="similar-cases"><h4>🔍 相似历史诈骗案例</h4>`;
            data.similar_cases.forEach((c, i) => {
                const typeLabel = c.type === 'knowledge' ? '反诈知识' : '诈骗案例';
                const typeColor = c.type === 'knowledge' ? '#197c38' : '#c82423';
                resultHtml += `
                <div class="case-item">
                    <div class="case-header">
                        <span class="case-type" style="background:${typeColor}">${typeLabel}</span>
                        <span class="case-cat">${c.category || ''}</span>
                        <span class="case-score">相似度 ${(c.score*100).toFixed(1)}%</span>
                    </div>
                    <div class="case-content">${c.content.substring(0, 150)}${c.content.length>150?'...':''}</div>
                </div>`;
            });
            resultHtml += `</div>`;
        }

        if(isFraud){
            resultHtml += fraudTipsHtml;
        }

        document.getElementById("result").innerHTML = resultHtml;
        document.getElementById("feedback-wrap").style.display = "block";

        animateProbBar("bar-normal", normalPercent);
        animateProbBar("bar-fraud", fraudPercent);

    }catch(err){
        console.error(err);
        document.getElementById("result").innerHTML = `
            <div class="result-card fraud" style="text-align:center;">
                <div style="font-size:40px;margin-bottom:12px;">❌</div>
                <div style="color:var(--danger-red);font-size:16px;">请求出错：${err.message}</div>
                <div style="color:var(--text-sub);font-size:13px;margin-top:8px;">请检查服务是否正常运行</div>
            </div>
        `;
    }
}

//刷新数据集统计
async function refreshStat() {
    try {
        const resp = await fetch("/stat");
        const res = await resp.json();
        const { total, normal_cnt, fraud_cnt, sample_list, last_train_time } = res;
        const showSamples = getRandomItems(sample_list || [], 8);

        let html = `
        <div class="stat-cards">
            <div class="stat-card">
                <div class="stat-icon">📚</div>
                <div class="stat-number">${total}</div>
                <div class="stat-label">总样本数</div>
            </div>
            <div class="stat-card safe">
                <div class="stat-icon">✅</div>
                <div class="stat-number">${normal_cnt}</div>
                <div class="stat-label">正常短信</div>
            </div>
            <div class="stat-card fraud">
                <div class="stat-icon">🚨</div>
                <div class="stat-number">${fraud_cnt}</div>
                <div class="stat-label">诈骗短信</div>
            </div>
            <div class="stat-card">
                <div class="stat-icon">⚡</div>
                <div class="stat-number" style="font-size:16px;padding-top:8px;">${last_train_time || '尚未训练'}</div>
                <div class="stat-label">最近训练时间</div>
            </div>
        </div>

        <div class="chart-section">
            <h4>📊 样本分布统计</h4>
            <div class="chart-wrap">
                <canvas id="statChart"></canvas>
            </div>
        </div>

        <div class="table-section">
            <h4>📋 数据集随机预览（8条）</h4>
            <table>
                <tr><th style="width:60%">短信内容</th><th style="width:25%">细分类别</th><th style="width:15%">标签</th></tr>
        `;
        for(const item of showSamples){
            const isFraud = item.bin_label === 1;
            const content = item.content.length > 80 ? item.content.substring(0, 80) + '...' : item.content;
            html += `<tr>
                <td>${escapeHtml(content)}</td>
                <td>${escapeHtml(item.label || '-')}</td>
                <td><span class="label-badge ${isFraud ? 'fraud' : 'safe'}">${isFraud ? '诈骗' : '正常'}</span></td>
            </tr>`;
        }
        html += "</table></div>";

        document.getElementById("stat-info-stat").innerHTML = html;

        setTimeout(() => {
            const ctx = document.getElementById('statChart');
            if(ctx) {
                if(chartIns) chartIns.destroy();
                chartIns = new Chart(ctx, {
                    type: 'bar',
                    data: {
                        labels: ['正常短信', '诈骗短信'],
                        datasets: [{
                            label: '样本数量',
                            data: [normal_cnt, fraud_cnt],
                            backgroundColor: [
                                'rgba(25, 124, 56, 0.8)',
                                'rgba(200, 36, 35, 0.8)'
                            ],
                            borderColor: [
                                'rgba(25, 124, 56, 1)',
                                'rgba(200, 36, 35, 1)'
                            ],
                            borderWidth: 2,
                            borderRadius: 8,
                            barPercentage: 0.5
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                            legend: { display: false },
                            tooltip: {
                                backgroundColor: 'rgba(0, 82, 155, 0.9)',
                                padding: 12,
                                titleFont: { size: 14 },
                                bodyFont: { size: 13 }
                            }
                        },
                        scales: {
                            y: {
                                beginAtZero: true,
                                grid: { color: 'rgba(0,0,0,0.05)' },
                                ticks: { font: { size: 12 } }
                            },
                            x: {
                                grid: { display: false },
                                ticks: { font: { size: 13, weight: '600' } }
                            }
                        }
                    }
                })
            }
        }, 100);

    } catch(err) {
        console.error(err);
        document.getElementById("stat-info-stat").innerHTML = `
            <div style="text-align:center;padding:40px;color:var(--danger-red);">
                <div style="font-size:40px;margin-bottom:12px;">❌</div>
                <div>数据加载失败：${err.message}</div>
            </div>
        `;
    }
}

async function refreshStatForStatPage(){
    await refreshStat();
}

//反馈：识别正确
async function sendFeedbackCorrect(){
    try {
        const res = await fetch("/feedback",{
            method:"POST",
            headers:{"Content-Type":"application/json"},
            body:JSON.stringify({
                text:lastText,
                fb_type:"correct",
                pred_bin:lastPredBin,
                pred_label:lastPredLabel
            })
        })
        const data = await res.json();
        alert(data.msg);
    } catch(err) {
        alert("反馈提交失败：" + err.message);
    }
}

//弹窗操作
function openModal(){
    document.getElementById("modal").style.display = "block";
}
function closeModal(){
    document.getElementById("modal").style.display = "none";
}

document.addEventListener('click', function(e){
    const modal = document.getElementById("modal");
    const adminKeyModal = document.getElementById("admin-key-modal");
    if(e.target === modal) closeModal();
    if(e.target === adminKeyModal) closeAdminKeyModal();
});

//回车键确认管理密钥
document.addEventListener('keydown', function(e){
    if(e.key === 'Enter' && document.getElementById("admin-key-modal").style.display === "block"){
        confirmAdminKey();
    }
});

//反馈错误样本
async function sendWrongFeedback(){
    const bin = Number(document.getElementById("true-bin").value);
    const lab = document.getElementById("true-label").value.trim();
    if(![0,1].includes(bin) || !lab){
        alert("请填写合法标签与类别");
        return;
    }
    try {
        const res = await fetch("/feedback",{
            method:"POST",
            headers:{"Content-Type":"application/json"},
            body:JSON.stringify({
                text:lastText,
                fb_type:"wrong",
                pred_bin:lastPredBin,
                pred_label:lastPredLabel,
                true_bin:bin,
                true_label:lab
            })
        })
        const data = await res.json();
        alert(data.msg);
        closeModal();
        document.getElementById("true-bin").value = "";
        document.getElementById("true-label").value = "";
    } catch(err) {
        alert("反馈提交失败：" + err.message);
    }
}

//重新训练模型
async function retrainModel(){
    if (!adminMode || !adminKey) {
        openAdminKeyModal("retrain");
        return;
    }
    retrainModelConfirmed();
}

async function retrainModelConfirmed(){
    if(!confirm("确认重新训练模型？耗时较长，期间服务可能响应变慢")) return;

    const btn = event.target;
    const originalText = btn.innerHTML;
    btn.innerHTML = "⏳ 训练中...";
    btn.disabled = true;

    try {
        const resp = await adminFetch("/retrain", {method:"POST"});
        if (resp.status === 403) {
            alert("⛔ 管理密钥无效");
            return;
        }
        const ret = await resp.json();
        alert(ret.msg || "训练完成");
        refreshStat();
    } catch(err) {
        alert("训练失败：" + err.message);
    } finally {
        btn.innerHTML = originalText;
        btn.disabled = false;
    }
}

// 修改管理员密码
async function changeAdminPassword(){
    const oldPwd = document.getElementById("old-password").value.trim();
    const newPwd = document.getElementById("new-password").value.trim();
    const confirmPwd = document.getElementById("confirm-password").value.trim();
    const msgEl = document.getElementById("pwd-msg");

    if (!oldPwd || !newPwd) {
        msgEl.style.color = "#e53935";
        msgEl.textContent = "请填写完整";
        return;
    }
    if (newPwd !== confirmPwd) {
        msgEl.style.color = "#e53935";
        msgEl.textContent = "两次输入的新密码不一致";
        return;
    }
    if (newPwd.length < 4) {
        msgEl.style.color = "#e53935";
        msgEl.textContent = "新密码至少4位";
        return;
    }

    try {
        const resp = await adminFetch("/admin/change_password", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({old_key: oldPwd, new_key: newPwd})
        });
        const ret = await resp.json();
        if (resp.status === 200) {
            msgEl.style.color = "#2e7d32";
            msgEl.textContent = ret.msg || "✅ 修改成功";
            // 更新内存里的 adminKey，后续操作不用重新登录
            adminKey = newPwd;
            document.getElementById("old-password").value = "";
            document.getElementById("new-password").value = "";
            document.getElementById("confirm-password").value = "";
        } else {
            msgEl.style.color = "#e53935";
            msgEl.textContent = ret.error || "修改失败";
        }
    } catch(err) {
        msgEl.style.color = "#e53935";
        msgEl.textContent = "请求失败：" + err.message;
    }
}

//页面加载初始化
window.onload = function(){
    // 检查URL参数是否有 admin=1（备用入口）
    const urlParams = new URLSearchParams(window.location.search);
    if (urlParams.get("admin") === "1") {
        setTimeout(() => {
            openAdminKeyModal("enter");
        }, 500);
    }
}
