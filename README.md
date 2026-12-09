# 놀러와 마이홈 작물 · 제작 검색

모바일 게임 「놀러와 마이홈」의 작물 · 채집 수확 시간, 제작 시간과 필요한 재료(레시피)를
이름으로 바로 찾는 정적 웹 페이지입니다. **비영리 팬 페이지이며 게임사와 관련이 없습니다.**

- 주소: <https://icetea-0224.github.io/myhome-guide/>
- 바로 검색: <https://icetea-0224.github.io/myhome-guide/?q=케이크> (카카오톡 봇도 이 모양의 주소로 이어 줍니다)
- 표 하나 전체 보기: `?t=<표 id>` (예: `?t=jejak:2.2` → 제작 › 요리용 화덕)

자료는 나무위키 「놀러와 마이홈/재료」, 「놀러와 마이홈/제작」 문서의 표를 그대로 옮긴 것입니다.
재오픈(2026-11-26) 전 자료라 실제 게임과 다를 수 있습니다.

## 쓰는 법

- 검색창에 이름 일부를 넣으면 입력하는 대로 찾습니다. 띄어쓰기 · 대소문자 · `·,.:()[]~'"!` 차이는 무시합니다.
- 결과는 두 묶음으로 나옵니다: **이름에 그 말이 들어간 것** → **재료 · 설명(다른 칸)에 나오는 것**.
- 카드 위의 경로(예: `제작 › 요리용 화덕`)를 누르면 그 표 전체를 봅니다.
- 검색창을 비우면 자주 찾는 말 단추와 표 목록이 나옵니다.
- `?` 나 빈 칸은 원문 그대로입니다. "표가 어긋나 값이 틀릴 수 있음" 표시는 원문 표의 칸이 어긋나 있어
  추출할 때 칸을 맞춘 줄입니다.

## 파일

| 파일 | 하는 일 |
| --- | --- |
| `index.html` · `style.css` · `app.js` | 화면. 빌드 단계 없음, 외부 CDN · 글꼴 · 통계 없음(한 번 열면 오프라인에서도 동작) |
| `favicon.svg` | 탭 아이콘 |
| `search.mjs` | 검색 규칙. 웹 페이지와 카카오톡 봇이 같이 씀 |
| `data/index.json` | 검색용 자료(`tools/build_index.py` 가 만듦) |
| `data/namu-*.json` | 나무위키 문서에서 표를 뽑은 원본 |
| `tools/` | 자료를 만드는 스크립트 |
| `tests/` | 시험 |
| `.nojekyll` | GitHub Pages 가 Jekyll 처리 없이 파일을 그대로 내보내게 함 |

## 자료 고치기

1. 나무위키 표를 다시 뽑습니다 — `tools/extract_namu_tables.py` (받는 방법과 인자는 파일 머리말 참고).
2. 검색용 자료를 다시 만듭니다.

   ```sh
   python -I tools/build_index.py           # data/index.json 을 다시 씀
   python -I tools/build_index.py --check   # 지금 파일과 같은지만 확인
   ```

3. 시험을 돌립니다.

   ```sh
   node --test tests/search.test.mjs
   python -m unittest discover -s tests
   ```

4. 아래 "내 PC 에서 미리 보기"로 확인한 뒤 커밋 · 푸시하면 GitHub Pages 에 반영됩니다.

`data/index.json` 의 모양을 바꾸면 `search.mjs`, `app.js`, 카카오톡 봇을 같이 고쳐야 합니다
(모양 설명은 `tools/build_index.py` 머리말).

## 내 PC 에서 미리 보기

저장소 폴더에서 웹 서버를 띄우고 <http://127.0.0.1:8000/> 을 엽니다.
`index.html` 을 파일로 바로 열면(`file://`) 브라우저가 자료 읽기를 막아 동작하지 않습니다.

```sh
python -m http.server 8000 --bind 127.0.0.1
```

Windows 에서 화면이 "자료를 불러오는 중…"에 멈추면, 그 PC 설정(레지스트리)이 `.mjs` 파일을
`text/plain` 으로 내보내서 브라우저가 `search.mjs` 를 거부한 것입니다. 그럴 땐 이 명령을 씁니다.

```sh
python -c "import http.server as h; h.SimpleHTTPRequestHandler.extensions_map['.mjs']='text/javascript'; h.test(h.SimpleHTTPRequestHandler, port=8000, bind='127.0.0.1')"
```

GitHub Pages 는 `.mjs` 를 JavaScript 로 내보내므로 이 문제가 없습니다.

## GitHub Pages 설정

Settings → Pages → Build and deployment → Source: **Deploy from a branch**, Branch: **master** / **(root)**.

## 라이선스

- **코드**(HTML · CSS · JavaScript · Python): MIT — [`LICENSE`](LICENSE)
- **자료**(`data/` 와 화면에 나오는 표 내용): 나무위키 기여자, **CC BY-NC-SA 2.0 KR** — [`LICENSE-DATA.md`](LICENSE-DATA.md)

자료를 다시 쓰려면 출처 표시 · 비영리 · 같은 라이선스로 배포 조건을 지켜야 합니다.
