// 놀러와 마이홈 정보 검색 — 웹 페이지와 카카오톡 봇이 함께 쓰는 모듈.
// 의존성 없음. 브라우저(ES module)와 Node 22+ 에서 그대로 돈다.
// 자료: data/index.json (tools/build_index.py 가 만듦, 모양은 그 파일 머리 설명 참고).

export const PAGE_URL = "https://icetea-0224.github.io/myhome-guide/";

const MAX_QUERY = 30; // 검색어 최대 글자 수
const LINE_MAX = 160; // formatHitLine 최대 글자 수
const STRIP = /[\s·,.:()[\]~'"!]/gu;

/** 비교용 글자: NFC, 소문자, 모든 공백(줄바꿈 포함)과 ·,.:()[]~'"! 제거. */
export function normalize(s) {
  return String(s ?? "").normalize("NFC").toLowerCase().replace(STRIP, "");
}

// index 객체마다 정규화한 이름 · 칸을 한 번만 만들어 둔다.
const prepared = new WeakMap();

function prepare(index) {
  let p = prepared.get(index);
  if (!p) {
    p = index.rows.map((r) => ({ name: normalize(r.name), cells: r.cells.map(normalize) }));
    prepared.set(index, p);
  }
  return p;
}

/**
 * index.json 내용(객체 또는 JSON 글자)을 검사하고 돌려준다. 모양이 틀리면 Error.
 * @returns {{generated_at: string, sources: object[], tables: object[], rows: object[]}}
 */
export function loadIndex(json) {
  const ix = typeof json === "string" ? JSON.parse(json) : json;
  const fail = (msg) => {
    throw new Error(`index.json 형식 오류: ${msg}`);
  };
  const isStr = (v) => typeof v === "string";
  if (!ix || typeof ix !== "object" || Array.isArray(ix)) fail("최상위가 객체가 아님");
  if (!isStr(ix.generated_at)) fail("generated_at 이 없음");
  if (!Array.isArray(ix.sources)) fail("sources 가 배열이 아님");
  if (!Array.isArray(ix.tables)) fail("tables 가 배열이 아님");
  if (!Array.isArray(ix.rows)) fail("rows 가 배열이 아님");
  const srcIds = new Set();
  ix.sources.forEach((s, i) => {
    for (const k of ["id", "title", "url", "last_modified", "license"]) {
      if (!s || !isStr(s[k])) fail(`sources[${i}].${k}`);
    }
    srcIds.add(s.id);
  });
  ix.tables.forEach((t, i) => {
    for (const k of ["id", "source", "section", "title", "path"]) {
      if (!t || !isStr(t[k])) fail(`tables[${i}].${k}`);
    }
    if (!srcIds.has(t.source)) fail(`tables[${i}].source "${t.source}" 가 sources 에 없음`);
    if (!Array.isArray(t.headers) || !t.headers.length || !t.headers.every(isStr)) fail(`tables[${i}].headers`);
    if (!Number.isInteger(t.name_col) || t.name_col < 0 || t.name_col >= t.headers.length) {
      fail(`tables[${i}].name_col`);
    }
  });
  ix.rows.forEach((r, i) => {
    if (!r || !Number.isInteger(r.t) || r.t < 0 || r.t >= ix.tables.length) fail(`rows[${i}].t`);
    const t = ix.tables[r.t];
    if (!Array.isArray(r.cells) || r.cells.length !== t.headers.length || !r.cells.every(isStr)) {
      fail(`rows[${i}].cells (칸 수는 머리글과 같아야 함)`);
    }
    if (!isStr(r.name)) fail(`rows[${i}].name`);
    if (typeof r.uncertain !== "boolean") fail(`rows[${i}].uncertain`);
  });
  prepare(ix);
  return ix;
}

/**
 * @typedef {{row: object, table: object, rowIndex: number, matchedCols: number[]}} Hit
 * @param {object} index loadIndex 결과(또는 같은 모양의 객체)
 * @param {string} query 검색어(앞뒤 공백 빼고 30자까지만 씀)
 * @param {{limit?: number}} [opts] limit: nameHits · otherHits 를 각각 이 개수까지만 돌려줌
 * @returns {{query: string, total: number, nameTotal: number, otherTotal: number, nameHits: Hit[], otherHits: Hit[]}}
 *   nameHits: 이름에 검색어가 든 행(이름이 똑같은 것 → 짧은 이름 → 표 순서).
 *   otherHits: 이름 말고 다른 칸에 검색어가 든 행(표 순서). total 은 자르기 전 개수 합.
 */
export function search(index, query, { limit = Infinity } = {}) {
  const raw = Array.from(String(query ?? "").trim()).slice(0, MAX_QUERY).join("");
  const q = normalize(raw);
  const out = { query: raw, total: 0, nameTotal: 0, otherTotal: 0, nameHits: [], otherHits: [] };
  if (!q) return out;
  const prep = prepare(index);
  const names = [];
  const others = [];
  index.rows.forEach((row, i) => {
    const table = index.tables[row.t];
    const p = prep[i];
    const matchedCols = [];
    p.cells.forEach((c, ci) => {
      if (c.includes(q)) matchedCols.push(ci);
    });
    if (p.name.includes(q)) {
      names.push({ hit: { row, table, rowIndex: i, matchedCols }, exact: p.name === q, len: p.name.length });
    } else if (matchedCols.some((ci) => ci !== table.name_col)) {
      others.push({ row, table, rowIndex: i, matchedCols });
    }
  });
  names.sort((a, b) => b.exact - a.exact || a.len - b.len || a.hit.rowIndex - b.hit.rowIndex);
  const n = Number.isFinite(limit) ? Math.max(0, Math.floor(limit)) : Infinity;
  out.nameTotal = names.length;
  out.otherTotal = others.length;
  out.total = names.length + others.length;
  out.nameHits = names.slice(0, n).map((x) => x.hit);
  out.otherHits = others.slice(0, n);
  return out;
}

// 채팅 한 줄용 짧은 머리글
const SHORT = {
  "오픈 Lv. (유저/도구)": "오픈",
  "필요 재료 및 소비 골드": "재료",
  "필요 재료 및 골드": "재료",
  "제작 시간": "시간",
  "식사 인원": "식사",
  "빈그릇 보너스": "빈그릇",
  "로빈샵 구입 비용": "로빈샵",
  "업그레이드 조건": "조건",
  "업그레이드 시간": "시간",
  "필요 데코 증가량(총 데코량)": "데코",
  "획득 시 경험치": "경험치",
};
// 알려 주는 것이 없는 값: "", "?", "?/?", "?골드", "?골드(3)"
const NO_INFO = /^[?\s/]*(골드)?(\(\d+\))?$/u;

const flat = (s) =>
  String(s)
    .split("\n")
    .map((x) => x.trim())
    .filter(Boolean)
    .join(" ");

/**
 * 채팅용 한 줄 요약. 예)
 * "[제작 › 요리용 화덕] 딸기 쇼트 케이크 — 오픈 22/6 · 재료 생크림(2) 딸기 케이크(2) 달걀(5) 510 ~ ?골드 · 경험치 425 · …"
 * 빈 칸 · '?' 뿐인 칸은 뺌. 원문 표 오류로 고친 행은 이름 뒤에 "(확인 필요)". 160자가 넘으면 "…" 로 자름.
 */
export function formatHitLine(hit) {
  const { row, table } = hit;
  const pairs = [];
  table.headers.forEach((h, ci) => {
    if (ci === table.name_col) return;
    const v = flat(row.cells[ci] ?? "");
    if (!v || NO_INFO.test(v) || v === row.name) return;
    pairs.push(`${SHORT[h] ?? h} ${v}`);
  });
  let line = `[${table.path}] ${row.name}${row.uncertain ? " (확인 필요)" : ""}`;
  if (pairs.length) line += ` — ${pairs.join(" · ")}`;
  const chars = Array.from(line);
  if (chars.length > LINE_MAX) line = chars.slice(0, LINE_MAX - 1).join("").trimEnd() + "…";
  return line;
}
