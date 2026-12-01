/* 通用前端辅助函数 */

async function api(path, opts = {}) {
  const init = { ...opts, headers: { 'Content-Type': 'application/json' } };
  const res = await fetch(path, init);
  let data = {};
  try { data = await res.json(); } catch (e) { data = {}; }
  if (res.status === 401) { location.href = '/login'; throw new Error('未登录'); }
  if (!res.ok && !data.msg) data.msg = '请求失败 (' + res.status + ')';
  return data;
}

function showMsg(id, msg, ok = true) {
  const el = id ? document.getElementById(id) : null;
  if (!el) return;
  el.textContent = msg || '';
  el.style.color = ok === false ? '#c62828' : '#1a73e8';
}

/* 安全转义（模板内用户数据统一走这里，避免 XSS） */
function esc(s){ const d=document.createElement('div'); d.textContent=s==null?'':String(s); return d.innerHTML; }

/* 账号展示名：登录后显示"昵称（抖音号）"，未登录不显示账号 ID */
function accLabel(a){
  if(a.douyin_name || a.douyin_id) return (a.douyin_name||'?') + '（' + (a.douyin_id||'未识别') + '）';
  return '未登录';
}

async function logout() {
  await api('/api/logout', { method: 'POST' });
  location.href = '/login';
}
