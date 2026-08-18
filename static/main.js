let lastText = "";
let lastPredBin = 0;
let lastPredLabel = "";
let chartIns = null;
let chartInsStat = null;

// =========标签页滑动切换==========
const navItems = document.querySelectorAll('.nav-item');
const tabPanels = document.querySelectorAll('.tab-panel');

navItems.forEach(item => {
    item.addEventListener('click', function () {
        const targetTabId = this.getAttribute("data-tab");
        navItems.forEach(nav => nav.classList.remove("active"));
        this.classList.add("active");
        tabPanels.forEach(panel => panel.classList.remove("active"));
        document.getElementById(targetTabId).classList.add("active");
        if(targetTabId === "tab-stat"){
            refreshStatForStatPage();
        }
    })
})

//反诈提示HTML
const fraudTipsHtml = `
<div class="alert-tips">
<h4>⚠️反诈预防提示</h4>
<ul style="padding-left:18px;margin-top:8px;">
<li>不要点击短信内陌生链接，不下载不明APP</li>
<li>绝不向陌生人透露验证码、银行卡密码</li>
<li>公检法机关不会通过短信办案，不会电话要求转账</li>
<li>可疑情况拨打96110反诈专线咨询</li>
</ul>
</div>
`;

// 打乱数组取n条样本
function getRandomItems(arr, n) {
    const copy = [...arr];
    copy.sort(() => Math.random() - 0.5);
    return copy.slice(0, n);
}

async function handlePredict(){
    const text = document.getElementById("sms-input").value.trim();
    if(!text){
        alert("请输入短信内容");
        return;
    }
    lastText = text;
    try{
        const res = await fetch("/predict",{
            method:"POST",
            headers:{"Content-Type":"application/json"},
            body:JSON.stringify({text})
        })
        const data = await res.json();
        console.log("后端返回完整数据：", data);

        // 【修正字段名，和后端返回严格对应】
        const proba0 = data.p_normal ?? 0;
        const proba1 = data.p_fraud ?? 0;
        const conf = data.conf_score ?? 0;
        lastPredBin = data.pred_bin ?? 0;
        lastPredLabel = data.pred_label ?? "未知";

        let resultHtml = `
        <div>正常概率：${proba0.toFixed(4)} &nbsp;&nbsp;诈骗概率：${proba1.toFixed(4)}</div>
        <div style="margin-top:10px;font-size:16px;" class="${lastPredBin===1?'text-red':'text-green'}">
            📝识别结果：${lastPredBin===1?"诈骗短信":"正常短信"}，类别：【${lastPredLabel}】，置信度：${conf.toFixed(4)}
        </div>
        `;
        if(lastPredBin ===1){
            resultHtml += fraudTipsHtml;
        }
        document.getElementById("result").innerHTML = resultHtml;
        document.getElementById("feedback-wrap").style.display = "block";
    }catch(err){
        console.error(err);
        alert("请求出错："+err.message);
    }
}

//刷新短信检测页面统计（初始加载）
async function refreshStat() {
    const resp = await fetch("/stat");
    const res = await resp.json();
    const { total, normal_cnt, fraud_cnt, sample_list, last_train_time } = res;
    const showSamples = getRandomItems(sample_list,5);
    let html = `
        <div class="stat-item"><strong>总样本数：</strong>${total}</div>
        <div class="stat-item"><strong>正常样本(0)：</strong>${normal_cnt}</div>
        <div class="stat-item"><strong>诈骗样本(1)：</strong>${fraud_cnt}</div>
        <div class="stat-item"><strong>最近训练时间：</strong>${last_train_time}</div>
        <div class="chart-wrap">
            <canvas id="statChart"></canvas>
        </div>
        <h4 style="margin-top:10px;font-size:15px;color:#00529B;">数据集随机预览(5条)</h4>
        <table>
            <tr><th>content</th><th>label</th><th>bin_label</th></tr>
    `;
    for(const item of showSamples){
        html += `<tr><td>${item.content}</td><td>${item.label}</td><td>${item.bin_label}</td></tr>`;
    }
    html += "</table>";
    document.getElementById("stat-info-stat").innerHTML = html;

    const ctx = document.getElementById('statChart').getContext('2d');
    if(chartIns) chartIns.destroy();
    chartIns = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: ['正常短信','诈骗短信'],
            datasets: [{
                label:'样本数量',
                data:[normal_cnt, fraud_cnt],
                backgroundColor:['#197c38','#c82423']
            }]
        },
        options:{
            responsive:true,
            maintainAspectRatio:false,
            plugins:{legend:{display:false}},
            scales:{y:{beginAtZero:true}}
        }
    })
}

//数据集统计tab页面刷新
async function refreshStatForStatPage(){
    await refreshStat();
}

//反馈：识别正确
async function sendFeedbackCorrect(){
    await fetch("/feedback",{
        method:"POST",
        headers:{"Content-Type":"application/json"},
        body:JSON.stringify({
            text:lastText,
            fb_type:"correct", // 后端需要fb_type
            pred_bin:lastPredBin,
            pred_label:lastPredLabel
        })
    })
    alert("反馈提交成功");
}

//弹窗操作
function openModal(){
    document.getElementById("modal").style.display = "block";
}
function closeModal(){
    document.getElementById("modal").style.display = "none";
}

//反馈错误样本
async function sendWrongFeedback(){
    const bin = Number(document.getElementById("true-bin").value);
    const lab = document.getElementById("true-label").value.trim();
    if(![0,1].includes(bin) || !lab){
        alert("请填写合法标签与类别");
        return;
    }
    await fetch("/feedback",{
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
    alert("错误样本反馈提交完成");
    closeModal();
}

//重新训练模型
async function retrainModel(){
    if(!confirm("确认重新训练模型？耗时较长")) return;
    const resp = await fetch("/retrain",{method:"POST"});
    const ret = await resp.json();
    alert(ret.msg);
    refreshStat();
}

//页面加载初始化
window.onload = function(){
    refreshStat();
}