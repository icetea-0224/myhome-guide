// node --test tests/search.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { normalize, search, formatHitLine, loadIndex, PAGE_URL } from "../search.mjs";

const RAW = readFileSync(new URL("../data/index.json", import.meta.url), "utf8");
const ix = loadIndex(RAW);
const label = (h) => `${h.row.name} @ ${h.table.path}`;

test("normalize: NFC · 소문자 · 공백과 문장부호 제거", () => {
  assert.equal(normalize("초콜릿 베리 무스 케이크"), normalize("초콜릿베리무스케이크"));
  assert.equal(normalize("딸기 쇼트\n케이크"), "딸기쇼트케이크");
  assert.equal(normalize(" A·b,c.d:e(f)[g]~h'i\"j!k \t"), "abcdefghijk");
  assert.equal(normalize("가"), "가"); // NFD 자모 → NFC
  assert.equal(normalize(null), "");
  assert.equal(normalize(undefined), "");
});

test("index.json 모양: 표 29개 · 모든 행 칸 수 = 머리글 수", () => {
  assert.equal(ix.tables.length, 29);
  assert.deepEqual(ix.sources.map((s) => s.id), ["jaeryo", "jejak"]);
  for (const r of ix.rows) assert.equal(r.cells.length, ix.tables[r.t].headers.length);
  assert.equal(PAGE_URL, "https://icetea-0224.github.io/myhome-guide/");
});

test("'케이크' 이름 검색: 재료 · 제작 양쪽 딸기 케이크 등", () => {
  const r = search(ix, "케이크");
  const names = r.nameHits.map(label);
  for (const want of [
    "딸기 케이크 @ 재료 › 기타 › 빈그릇 치우기",
    "딸기 케이크 @ 제작 › 요리용 화덕",
    "딸기 쇼트 케이크 @ 제작 › 요리용 화덕",
    "메이플 모닝 팬케이크 @ 제작 › 요리용 화덕",
    "바닐라 케이크팝 @ 재료 › 기타 › 빈그릇 치우기",
    "초콜릿베리 무스 케이크 @ 제작 › 요리용 화덕",
  ]) {
    assert.ok(names.includes(want), `nameHits 에 ${want} 없음: ${names.join(" | ")}`);
  }
  // 짧은 이름이 먼저
  const lens = r.nameHits.map((h) => normalize(h.row.name).length);
  assert.deepEqual(lens, [...lens].sort((a, b) => a - b));
  assert.equal(r.nameHits[0].row.name, "딸기 케이크");
  // nameHits 의 matchedCols 에는 이름 칸이 들어 있음
  for (const h of r.nameHits) assert.ok(h.matchedCols.includes(h.table.name_col));
});

test("'케이크' 다른 칸 검색: 베리베리 타르트 기타 등", () => {
  const r = search(ix, "케이크");
  const tart = r.otherHits.find((h) => h.row.name === "베리베리 타르트" && h.table.id === "jejak:2.2");
  assert.ok(tart, "베리베리 타르트(제작 › 요리용 화덕) 가 otherHits 에 없음");
  assert.deepEqual(tart.matchedCols, [tart.table.headers.indexOf("기타")]);
  // 이름 칸이 아닌 곳에서 맞았고, nameHits 와 겹치지 않음
  const nameIdx = new Set(r.nameHits.map((h) => h.rowIndex));
  for (const h of r.otherHits) {
    assert.ok(!nameIdx.has(h.rowIndex));
    assert.ok(h.matchedCols.length > 0 && !h.matchedCols.includes(h.table.name_col));
  }
  assert.equal(r.total, r.nameHits.length + r.otherHits.length);
  // 표 순서
  const idx = r.otherHits.map((h) => h.rowIndex);
  assert.deepEqual(idx, [...idx].sort((a, b) => a - b));
});

test("'밀': 이름이 똑같은 행이 맨 앞", () => {
  const r = search(ix, "밀");
  assert.equal(r.nameHits[0].row.name, "밀");
  assert.equal(r.nameHits[0].table.path, "재료 › 농작물");
  assert.ok(r.nameHits.some((h) => h.row.name === "밀짚끈"));
  assert.ok(r.otherHits.some((h) => h.row.name === "빵"));
});

test("띄어쓰기 · 줄바꿈과 상관없이 찾음", () => {
  const a = search(ix, "초콜릿 베리 무스 케이크");
  const b = search(ix, "초콜릿베리무스케이크");
  assert.deepEqual(a.nameHits.map(label), b.nameHits.map(label));
  assert.ok(a.nameHits.some((h) => h.row.name === "초콜릿베리 무스 케이크"));
  assert.ok(a.nameHits.some((h) => h.row.name === "초콜릿 베리 무스 케이크"));
  const c = search(ix, "딸기쇼트케이크");
  assert.ok(c.nameHits.length >= 2);
  // "딸기 쇼트\n케이크 재료" 처럼 칸 안에서 줄이 바뀐 글자도 찾음
  assert.ok(c.otherHits.some((h) => h.row.name === "딸기 케이크" && h.table.id === "jejak:2.2"));
});

test("빈 검색어 · 길이 제한 · limit", () => {
  for (const q of ["", "   ", "\n\t", null, undefined, "·,."]) {
    const r = search(ix, q);
    assert.equal(r.total, 0);
    assert.deepEqual(r.nameHits, []);
    assert.deepEqual(r.otherHits, []);
  }
  const long = search(ix, "가".repeat(100));
  assert.equal(long.query.length, 30);
  const all = search(ix, "케이크");
  const few = search(ix, "케이크", { limit: 3 });
  assert.equal(few.total, all.total);
  assert.ok(few.nameHits.length <= 3 && few.otherHits.length <= 3);
  assert.deepEqual(few.nameHits.map(label), all.nameHits.slice(0, 3).map(label));
});

test("formatHitLine: 한 줄 · 160자 이하 · 머리글 붙은 값", () => {
  const hit = search(ix, "딸기 쇼트 케이크").nameHits.find((h) => h.table.id === "jejak:2.2");
  const line = formatHitLine(hit);
  assert.ok(
    line.startsWith(
      "[제작 › 요리용 화덕] 딸기 쇼트 케이크 — 오픈 22/6 · 재료 생크림(2) 딸기 케이크(2) 달걀(5) 510 ~ ?골드 · 경험치 425",
    ),
    line,
  );
  // 모든 행에 대해: 줄바꿈 없음, 160자 이하, 길면 … 로 끝남
  ix.rows.forEach((row, rowIndex) => {
    const l = formatHitLine({ row, table: ix.tables[row.t], rowIndex, matchedCols: [] });
    assert.ok(!l.includes("\n"), l);
    assert.ok(Array.from(l).length <= 160, l);
    assert.ok(l.startsWith(`[${ix.tables[row.t].path}] ${row.name}`), l);
  });
  const longest = ix.rows
    .map((row, i) => formatHitLine({ row, table: ix.tables[row.t], rowIndex: i, matchedCols: [] }))
    .sort((a, b) => b.length - a.length)[0];
  assert.ok(longest.endsWith("…"));
});

test("원문 표 오류로 고친 행은 uncertain · (확인 필요)", () => {
  const bad = ix.rows.filter((r) => r.uncertain).map((r) => `${r.name} @ ${ix.tables[r.t].id}`);
  assert.deepEqual(bad, ["가봉을 마친 트위스트 후드 바지 @ jejak:2.3", "해피바스 리본 스트랩 러그 @ jejak:2.5"]);
  const h = search(ix, "가봉을 마친 트위스트 후드 바지").nameHits[0];
  assert.match(formatHitLine(h), /\(확인 필요\)/);
});

test("loadIndex: 글자 · 객체 모두 받고, 모양이 틀리면 오류", () => {
  const obj = JSON.parse(RAW);
  assert.equal(loadIndex(obj), obj);
  const broken = JSON.parse(RAW);
  broken.rows[0].cells.pop();
  assert.throws(() => loadIndex(broken), /cells/);
  assert.throws(() => loadIndex({ ...obj, tables: null }), /tables/);
  assert.throws(() => loadIndex("[]"), /객체/);
});
