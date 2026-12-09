// 놀러와 마이홈 검색 화면. 검색 규칙은 search.mjs 하나에 있다(카카오톡 봇과 같이 씀).
import { search, loadIndex, normalize } from './search.mjs';

const FIRST_BATCH = 40; // 한 묶음에 처음 그릴 카드 수, 나머지는 "더 보기"
const LIMIT = 1000; // search() 가 묶음마다 돌려줄 최대 개수
const CC_URL = 'https://creativecommons.org/licenses/by-nc-sa/2.0/kr/';
// normalize() 가 비교할 때 빼는 글자들(하이라이트용으로 글자 사이에 끼어도 되게)
const SEP = '[\\s·,.:()\\[\\]~\'"!]*';

const $ = (id) => document.getElementById(id);
const form = $('search');
const input = $('q');
const clearBtn = $('clear');
const statusEl = $('status');
const home = $('home');
const browse = $('browse');
const out = $('results');

let index = null; // loadIndex() 결과 = data/index.json 내용
const tableById = new Map();
const rowsByTable = new Map(); // 표 id → 행 목록
const pending = new Map(); // "더 보기" 로 남겨 둔 카드
let timer = 0;
let pushedTable = false; // 표 보기를 pushState 로 열었는지(그러면 "돌아가기" = 뒤로)

// ---------- 글자 다루기 ----------
const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ESC[c]);

// 받침 있으면 '이', 없으면 '가'
function iga(word) {
  const c = word.charCodeAt(word.length - 1);
  if (c >= 0xac00 && c <= 0xd7a3) return (c - 0xac00) % 28 ? '이' : '가';
  return '이(가)';
}

// 하이라이트: 검색어를 normalize 한 글자들 사이에 공백 · 문장부호가 끼어도 맞게, 대소문자 무시
function makeRe(q) {
  const chars = [...normalize(q)];
  if (!chars.length) return null;
  return new RegExp(chars.map((c) => c.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join(SEP), 'giu');
}

function hl(text, re) {
  const s = String(text ?? '');
  if (!re) return esc(s);
  let html = '';
  let last = 0;
  for (const m of s.matchAll(re)) {
    html += esc(s.slice(last, m.index)) + '<mark>' + esc(m[0]) + '</mark>';
    last = m.index + m[0].length;
  }
  return html + esc(s.slice(last));
}

const day = (v) => {
  const m = /^\d{4}-\d{2}-\d{2}/.exec(String(v || ''));
  return m ? m[0] : String(v || '');
};

// ---------- 카드 ----------
function card(row, table, re, matched, badge = true) {
  const headers = table.headers;
  const name = row.name || '';
  // 한 줄 전체가 합친 칸(예: 업그레이드 표 끝 "12렙 MAX")이면 칸마다 같은 값이라 이름만 보인다
  const whole = row.cells.length > 1 && row.cells.every((c) => c === row.cells[0]);
  let dl = '';
  headers.forEach((h, i) => {
    const v = row.cells[i] ?? '';
    if (whole || !v.trim()) return;
    if (i === table.name_col && normalize(v) === normalize(name)) return; // 이름은 위에 크게
    const hit = matched && matched.includes(i) && i !== table.name_col ? ' class="hit"' : '';
    dl += `<dt${hit}>${esc(h || `열 ${i + 1}`)}</dt><dd>${hl(v, re)}</dd>`;
  });
  // 업그레이드 표는 이름 칸이 "9→10" 같은 레벨이라 머리글을 붙여 보인다
  const label = headers[table.name_col] === '레벨' && /^\d+\s*→\s*\d+$/.test(name) ? '레벨 ' : '';
  return (
    '<article class="card">' +
    (badge
      ? `<a class="path" href="?t=${encodeURIComponent(table.id)}" data-t="${esc(table.id)}" title="이 표 전체 보기">${esc(table.path)}</a>`
      : '') +
    `<h3 class="name">${label}${name ? hl(name, re) : '(이름 없음)'}</h3>` +
    (dl ? `<dl class="kv">${dl}</dl>` : '') +
    (row.uncertain ? '<p class="warn">표가 어긋나 값이 틀릴 수 있음</p>' : '') +
    '</article>'
  );
}

// 카드 묶음. 많으면 처음 FIRST_BATCH 개만 그리고 "더 보기" 단추를 둔다.
function cards(hits, re, key, badge = true) {
  const head = hits.slice(0, FIRST_BATCH);
  const rest = hits.slice(FIRST_BATCH);
  let html = head.map((h) => card(h.row, h.table, re, h.matchedCols, badge)).join('');
  if (rest.length) {
    pending.set(key, { rest, re, badge });
    html += `<button type="button" class="more" data-more="${key}">나머지 ${rest.length}개 더 보기</button>`;
  }
  return html;
}

// ---------- 화면 ----------
function show(which) {
  document.documentElement.classList.remove('has-q');
  home.hidden = which !== 'home';
  out.hidden = which === 'home';
}

function showHome() {
  pending.clear();
  out.innerHTML = '';
  show('home');
  const g = index.generated_at ? ` · ${day(index.generated_at)} 정리` : '';
  statusEl.textContent = `표 ${index.tables.length}개 · 항목 ${index.rows.length}개${g}`;
}

function group(title, hits, total, re, key) {
  const cut = total > hits.length ? `<p class="none">앞쪽 ${hits.length}개만 보여 줍니다.</p>` : '';
  return (
    `<h2 class="sec">${title} <span class="n">(${total})</span></h2>` +
    (hits.length ? cards(hits, re, key) + cut : '<p class="none">없습니다.</p>')
  );
}

function showResults(q) {
  pending.clear();
  let r;
  try {
    r = search(index, q, { limit: LIMIT });
  } catch (e) {
    console.error(e);
    out.innerHTML = '';
    show('results');
    statusEl.textContent = '검색하다가 문제가 생겼습니다. 다른 말로 찾아보세요.';
    return;
  }
  const re = makeRe(q);
  const word = r.query || q;
  if (!r.total) {
    out.innerHTML =
      `<p class="none">‘${esc(word)}’${iga(word)} 들어간 것을 찾지 못했습니다. 글자를 줄이거나 다른 이름으로 찾아보세요.</p>` +
      '<div class="chips" role="group" aria-label="자주 찾는 말">' +
      home.querySelector('.chips').innerHTML +
      '</div>';
  } else {
    out.innerHTML =
      group(`이름에 ‘${esc(word)}’${iga(word)} 들어간 것`, r.nameHits, r.nameTotal ?? r.nameHits.length, re, 'n') +
      group('재료 · 설명에 나오는 것', r.otherHits, r.otherTotal ?? r.otherHits.length, re, 'o');
  }
  show('results');
  statusEl.textContent = r.total ? `${r.total}개 찾음` : '찾은 것 없음';
}

function showTable(id) {
  pending.clear();
  const t = tableById.get(id);
  if (!t) {
    history.replaceState(null, '', location.pathname);
    showHome();
    return;
  }
  const rows = rowsByTable.get(id);
  out.innerHTML =
    `<a class="back" href="./" data-home>← ${pushedTable ? '돌아가기' : '처음으로'}</a>` +
    `<h2 class="sec">${esc(t.path)} <span class="n">(${rows.length})</span></h2>` +
    cards(rows.map((row) => ({ row, table: t, matchedCols: [] })), null, 't', false);
  show('results');
  statusEl.textContent = `표 전체 보기 · ${rows.length}개`;
}

// 첫 화면 "표 모아 보기": 경로 첫 마디(재료 / 제작)로 묶는다
function renderBrowse() {
  const groups = new Map();
  for (const t of index.tables) {
    const [top, ...rest] = t.path.split(' › ');
    if (!groups.has(top)) groups.set(top, []);
    groups.get(top).push({ t, label: rest.join(' › ') || top });
  }
  let html = '';
  for (const [top, list] of groups) {
    html +=
      `<h3>${esc(top)}</h3><ul class="tables">` +
      list
        .map(
          ({ t, label }) =>
            `<li><a href="?t=${encodeURIComponent(t.id)}" data-t="${esc(t.id)}">` +
            `<span>${esc(label)}</span><span class="count">${rowsByTable.get(t.id).length}개</span></a></li>`,
        )
        .join('') +
      '</ul>';
  }
  browse.innerHTML = html || '<p class="muted">표가 없습니다.</p>';
}

function renderSources() {
  const list = index.sources.filter((s) => /^https?:\/\//i.test(s.url));
  if (!list.length) return;
  const lic = [...new Set(list.map((s) => s.license).filter(Boolean))].join(', ') || 'CC BY-NC-SA 2.0 KR';
  $('sources').innerHTML =
    '자료 출처: 나무위키 ' +
    list
      .map(
        (s) =>
          `<a href="${esc(s.url)}" target="_blank" rel="noopener">「${esc(s.title)}」</a>` +
          (s.last_modified ? ` <span class="lm">(${esc(day(s.last_modified))} 수정판)</span>` : ''),
      )
      .join(', ') +
    ` (<a href="${CC_URL}" target="_blank" rel="license noopener">${esc(lic)}</a>)`;
}

// ---------- 주소 · 입력 ----------
function setUrl(params, push) {
  const qs = new URLSearchParams(params).toString();
  const url = location.pathname + (qs ? `?${qs}` : '') + location.hash;
  if (url === location.pathname + location.search + location.hash) return;
  history[push ? 'pushState' : 'replaceState'](null, '', url);
}

function toggleClear() {
  clearBtn.hidden = !input.value;
}

function run() {
  clearTimeout(timer);
  const q = input.value.trim();
  setUrl(q ? { q } : {});
  pushedTable = false;
  if (!index) return; // 자료가 오면 route() 가 다시 그린다
  if (q) showResults(q);
  else showHome();
}

function route() {
  const p = new URLSearchParams(location.search);
  const q = (p.get('q') || '').trim();
  const t = p.get('t');
  input.value = p.get('q') || '';
  toggleClear();
  if (!index) return;
  if (q) showResults(q);
  else if (t) showTable(t);
  else showHome();
}

input.addEventListener('input', () => {
  toggleClear();
  clearTimeout(timer);
  timer = setTimeout(run, 150);
});
form.addEventListener('submit', (e) => {
  e.preventDefault();
  run();
  input.blur(); // 휴대폰 자판을 내려 결과가 보이게
});
clearBtn.addEventListener('click', () => {
  input.value = '';
  toggleClear();
  run();
  input.focus();
});
window.addEventListener('popstate', route);

document.addEventListener('click', (e) => {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  const el = e.target.closest('[data-q], [data-t], [data-home], [data-more]');
  if (!el) return;
  if (el.dataset.more) {
    const p = pending.get(el.dataset.more);
    pending.delete(el.dataset.more);
    if (p) el.insertAdjacentHTML('afterend', p.rest.map((h) => card(h.row, h.table, p.re, h.matchedCols, p.badge)).join(''));
    el.remove();
    return;
  }
  if (!index) return;
  e.preventDefault();
  if (el.dataset.q) {
    input.value = el.dataset.q;
    toggleClear();
    run();
    window.scrollTo(0, 0);
  } else if (el.dataset.t) {
    input.value = '';
    toggleClear();
    setUrl({ t: el.dataset.t }, true);
    pushedTable = true;
    showTable(el.dataset.t);
    window.scrollTo(0, 0);
  } else if (pushedTable) {
    history.back();
  } else {
    setUrl({});
    showHome();
  }
});

// ---------- 시작 ----------
(async function start() {
  toggleClear();
  const p = new URLSearchParams(location.search);
  if (!p.get('q') && !p.get('t')) input.focus({ preventScroll: true });
  try {
    const res = await fetch('data/index.json');
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    index = loadIndex(await res.json());
  } catch (e) {
    console.error(e);
    statusEl.textContent =
      location.protocol === 'file:'
        ? '파일로 열면 자료를 못 읽습니다. README 의 "내 PC 에서 미리 보기" 처럼 웹 서버로 여세요.'
        : '자료를 불러오지 못했습니다. 잠시 뒤 새로 고침해 주세요.';
    browse.innerHTML = '';
    return;
  }
  for (const t of index.tables) {
    tableById.set(t.id, t);
    rowsByTable.set(t.id, []);
  }
  for (const r of index.rows) rowsByTable.get(index.tables[r.t].id).push(r);
  renderBrowse();
  renderSources();
  route();
})();
