# 숫자로 보는 — databrew 인물 인포그래픽 연재

숫자 여섯 개로 읽는 오늘의 인물. GitHub Pages 에서 도는 정적 사이트(서버·DB 없음).

## 매일 쓰는 법

Claude Code 에 이렇게 말하면 된다(작업 원칙은 `CLAUDE.md`, 순서는 스킬 `people-daily`).

| 말 | 하는 일 |
|---|---|
| "오늘의 숫자로 보는 콘텐츠를 제작해줘" + 입력 JSON·사진 | 초안 → 검사 → 배경 제거 → PNG → 사이트 미리보기 → 승인 대기 |
| "오른쪽 위 TMI 숫자를 수정해줘", "사진을 10% 키워줘" … | 해당 필드만 고쳐 다시 미리보기 |
| "승인. 발행해줘" | 최종 PNG → 발행 → 커밋·push → 배포 대기 → 운영 URL 확인 |

직접 할 때:

```
python scripts/new_draft.py 입력.json --photo 사진.jpg --credit "사진 출처" --rights "이용 조건"
python scripts/preview.py 2026-12-05-hong-gildong
python scripts/discover.py 2026-12-05-hong-gildong --image 공유용.png --review 공개출처.json
python scripts/publish.py 2026-12-05-hong-gildong --approve --approve-discover <SHA256>  # 두 이미지 승인 후에만
python studio/server.py                                           # 제작 화면 http://127.0.0.1:8792/
python -m unittest discover tests                                 # 시험
```

가로 이미지의 출처·권리 기록, 기존 사진 활용 및 미확보 시 별도 승인 방법은 [Discover 검수](docs/discover.md#신규-발행-전-검수)를 따른다.

입력 형식은 `schemas/person.schema.json`, 편집 원칙은 `docs/editorial.md`.

## 구조

| 경로 | 내용 |
|---|---|
| `content/published/*.json` | 발행본(사이트는 여기만 읽음) |
| `content/drafts/` | 초안 — 공개 저장소 제외 |
| `images/` | 발행된 인포그래픽 원본(1080×1080). 덮어쓰지 않는다 |
| `portraits/` | 원본 사진·배경 제거본 — 공개 저장소 제외 |
| `templates/` | 고정 인포그래픽 템플릿·글꼴, 공유 미리보기 이미지(`og.html` → `assets/og.png`) |
| `scripts/` | 제작 도구(Playwright·rembg 필요, 로컬에서만) |
| `studio/` | 로컬 제작 화면(발행 기능 없음) |
| `build.py` | 표준 라이브러리만 쓰는 생성기 → `_site/` (Actions 에서 실행) |

생성물(`_site/`, git 제외): 메인, 인물별 `YYYY/MM/DD/<slug>/`, `sitemap.xml`, `feed.xml`(RSS), `robots.txt`, `404.html`, `api/people.json`(허브 연동: `items[0]` = 최신 날짜의 대표 인물).

제작 도구 설치(한 번): `pip install playwright "rembg[cpu]" jsonschema pillow` · `python -m playwright install chromium`

## 로컬 미리보기

```
python build.py
python -m http.server 8790 -d _site
```

## 배포

`raspos/people` main 에 push 하면 Actions 가 빌드·배포한다. 주소 https://people.databrew.co.kr (GitHub Pages 사용자 도메인, Cloudflare DNS).

## DataBrew 메인 연동

- `https://<site_url>/api/people.json` — 최신순 목록(이름·발행일·부제·설명·URL·이미지 절대 주소). 허브에서 최신 1~3건 카드를 그릴 때 fetch.
- 허브 카드 썸네일은 허브 양식(`thumbs/magazine/`)을 따로 만든다.
