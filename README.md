# 숫자로 보는 — DataBrew 인물 인포그래픽 연재

숫자 여섯 개로 읽는 오늘의 인물. GitHub Pages 에서 도는 정적 사이트(서버·DB 없음).

## 구조

| 경로 | 내용 |
|---|---|
| `content/people.json` | 콘텐츠 원장 (여기만 고치면 됨) |
| `images/` | 인포그래픽 원본(1080×1080). 변환·압축하지 않고 그대로 둔다 |
| `site.json` | 사이트 제목·주소·허브 주소. 서브도메인 연결 때 `site_url`·`cname` 수정 |
| `assets/` | `style.css`, `app.js`(검색·카테고리·연월 아카이브·정렬·더보기 12개 단위·확대·공유), `favicon.svg` |
| `build.py` | 표준 라이브러리만 쓰는 생성기 → `_site/` |
| `.github/workflows/pages.yml` | main 에 push 하면 빌드·배포 |

생성물(`_site/`, git 제외): 메인 `index.html`, 인물별 `YYYY/MM/DD/<slug>/index.html`(고유 URL·OG 태그), `sitemap.xml`, `robots.txt`, `404.html`, `api/people.json`(허브 연동용).

## 새 인물 추가

제목·설명은 [편집 원칙](docs/editorial.md)을 따른다 — 인포그래픽은 팩트를, 설명글은 스토리를(존댓말, 세 문장 100~150자 안팎).

1. 이미지를 `images/<slug>-YYYYMMDD.png` 로 넣는다(원본 그대로, 1:1).
2. `content/people.json` 배열 끝에 항목을 추가한다. 주소는 `/<date 의 YYYY/MM/DD>/<slug>/` 가 된다.

```json
{
  "slug": "hong-gildong",
  "name": "홍길동",
  "date": "2026-12-05",
  "title": "콘텐츠 제목",
  "category": "정치",
  "image": "images/hong-gildong-20261205.png",
  "descriptions": ["문장 1.", "문장 2.", "문장 3."],
  "keywords": ["검색에 걸릴 말"],
  "source": "자료 출처",
  "photo_source": "사진 출처(없으면 빈 문자열 — 화면에서 줄이 빠짐)"
}
```

카테고리는 `정치 / 경제·기업 / 스포츠 / 문화·연예 / 사회 / 국제` 중 하나(가운뎃점은 `·`).

3. `python build.py --check` 로 검사(필수 항목·문장 3개·카테고리·같은 날 slug 중복·이미지 존재·1:1 비율).
4. 커밋·push → Actions 가 메인 목록·개별 페이지·사이트맵을 다시 만든다.

정렬: 발행일 최신순, 같은 날이면 배열에서 나중에 넣은 항목이 앞.
시험: `python build.py --content 시험용.json` 으로 다른 원장을 넣어 더보기·아카이브를 확인할 수 있다(끝나면 `python build.py` 로 되돌림).

## 로컬 미리보기

```
python build.py
python -m http.server 8790 -d _site
```

## 배포 (처음 한 번)

1. GitHub 저장소 `raspos/people` 생성 후 push.
2. Settings → Pages → Source: **GitHub Actions**.
3. 주소: `https://raspos.github.io/people/` (`site.json` 의 `site_url` 기본값).

## people.databrew.co.kr 연결 (나중에)

1. Cloudflare DNS: `people` CNAME → `raspos.github.io` (DNS only). `databrew-control/registry/domains.json` 에 등록.
2. DNS 가 실제로 풀리는 것을 확인한 뒤에 `site.json` 에 `"site_url": "https://people.databrew.co.kr"`, `"cname": "people.databrew.co.kr"` 를 넣고 push.
3. Settings → Pages → Custom domain 에 `people.databrew.co.kr` 입력(Actions 배포는 CNAME 파일을 읽지 않으므로 여기서 지정해야 함) → 인증서 발급 뒤 HTTPS 강제.

DNS 가 풀리기 전에 도메인을 지정하면 인증서 발급이 막힐 수 있으니 순서를 지킨다. 내부 링크는 모두 상대 경로라 주소가 바뀌어도 화면은 그대로이고, `site_url` 은 canonical·OG·사이트맵에만 쓰인다.

## DataBrew 메인 연동

- `https://<site_url>/api/people.json` — 최신순 목록(이름·발행일·부제·설명·URL·이미지 절대 주소). 허브에서 최신 1~3건 카드를 그릴 때 fetch.
- 허브 카드 썸네일은 허브 양식(`thumbs/magazine/`)을 따로 만든다.
