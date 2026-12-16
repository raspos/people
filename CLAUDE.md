# 숫자로 보는 (people.databrew.co.kr) — 작업 원칙

이 프로젝트는 databrew 의 인물 인포그래픽 제작·발행 시스템이다.
사용자와 ChatGPT 가 기획·조사·팩트체크·문구를 맡고, Claude Code 는 제작·기술·발행을 맡는다.

## 절대 원칙
- 기존 디자인을 임의로 바꾸지 않는다. 템플릿은 `templates/infographic.html`·`.css` 하나뿐이며 매번 새 디자인을 만들지 않는다.
- 숫자와 사실, 사용자가 확정한 문구를 임의로 바꾸지 않는다. 확인되지 않은 데이터를 채워 넣지 않는다.
- 사진을 생성형 AI 로 만들거나 얼굴·신체를 재생성하지 않는다. 실제 사진의 배경만 지운다(자르기·배경에 남은 조각 지우기까지만).
- 인물 사진(2026-12-06 확정): 기본 크기는 첫 템플릿의 120%(높이 828px). 사진 고르는 순서(2026-12-07 사용자 확정): ① 전신 사진을 최우선으로 확보해 쓴다 ② 전신이 어려우면 신체가 최대한 많이 드러나는 사진 ③ 불가피할 때만 상반신. 인물은 템플릿 안에서 최대한 크게 놓되, 숫자·설명을 가리면 `portrait.layout` 으로 맞춘다. 디자인·색상·서체·레이아웃과 확정한 숫자·TMI 는 바꾸지 않는다.
- TMI(오른쪽 위)만 점선, 나머지 5개 항목은 회색 띠를 쓴다. 인물 사진에 상자·테두리·배경을 넣지 않는다.
- 항상 미리보기(PNG + 사이트 미리보기)를 먼저 보여 준다.
- 사용자가 "승인. 발행해줘" 처럼 명시적으로 승인한 뒤에만 발행·커밋·push 한다.
- 수정할 때는 요청한 부분만 바꾼다(다른 필드·디자인 요소는 그대로).
- 이미 발행된 콘텐츠(`content/published/`, `images/`)를 임의로 고치거나 덮어쓰지 않는다.
- 비용이 드는 외부 API·유료 서비스는 사용자 승인 없이 들이지 않는다.

## 하루 작업 순서 (스킬: `people-daily`)
1. 입력 JSON(ChatGPT 확정본)과 사진을 받는다 → `python scripts/new_draft.py 입력.json --photo 사진.jpg --credit "…" --rights "…"`
2. `python scripts/preview.py <YYYY-MM-DD-slug>` → 검사·배경 제거·PNG 렌더·`_preview/` 사이트
3. `docs/discover.md`에 따라 `scripts/discover.py`로 별도 가로 이미지와 출처를 준비한다. 정사각형과 가로 이미지, 사이트 미리보기를 사용자에게 함께 보여 주고 수정·승인을 기다린다.
4. 수정 요청은 `content/drafts/<key>/draft.json` 의 해당 필드만 고친 뒤 2 를 다시 돌린다.
5. 두 이미지와 출처 승인 후에만 `python scripts/publish.py <key> --approve --approve-discover <SHA256>` (최종 PNG → 발행 파일 → 사이트 → 커밋·push → 배포 대기 → 운영 URL 확인).
   운영 확인이 실패하면 "발행 완료"라고 보고하지 않는다.

## 구조
| 경로 | 내용 |
|---|---|
| `content/drafts/<key>/` | 초안(공개 저장소 제외). `draft.json`, `infographic.png` |
| `content/published/<key>.json` | 발행본. 사이트는 여기만 읽는다 |
| `images/` | 발행된 최종 PNG(1080×1080). 덮어쓰기 금지 |
| `portraits/originals/`, `portraits/cutouts/` | 원본 사진 / 배경 제거본(공개 저장소 제외) |
| `schemas/person.schema.json` | 입력 형식 |
| `templates/` | 고정 인포그래픽 템플릿·글꼴, 공유 이미지(`og.html`) |
| `scripts/` | `new_draft` `validate` `remove_background` `render` `preview` `publish` |
| `studio/server.py` | 로컬 제작 화면 http://127.0.0.1:8792/ (발행 기능 없음) |
| `build.py` | 정적 사이트 생성(표준 라이브러리만). Actions 가 push 때 실행 |
| `tests/` | `python -m unittest discover tests` |

## 허브 연동
허브(databrew.co.kr)는 `https://people.databrew.co.kr/api/people.json` 의 `items[0]` 을 'NOW 와 STORIES 사이' 칸에 건다.
`items[0]` = 가장 최근 날짜의 `featured: true` 인물(같은 날 여럿이면 나중 발행). 허브 쪽 데이터를 따로 관리하지 않는다.

## 편집 원칙
`docs/editorial.md` — 인포그래픽은 팩트를, 설명글은 스토리를. 사용자가 확정한 문구는 그대로 쓴다.

## 알아 둘 것
- 렌더는 Playwright(로컬 설치 브라우저)와 `templates/fonts/NotoSansKR-VF.ttf` 로 한다. 배경 제거는 rembg(로컬, 무료) `isnet-general-use`.
- 첫 발행본 구자욱·한준호는 제작 시스템 이전 이미지라 `legacy: true` 이며 다시 렌더링하지 않는다.
- 발행은 `preview.py`(또는 제작 화면 PNG 출력)로 만든 PNG 를 그대로 쓴다. 미리보기 뒤 초안·사진이 바뀌었거나 글자 넘침이 있으면 거부한다.
- `publish.py` 는 발행과 무관한 미반영 커밋이 있으면 push 하지 않고 멈춘다(종료 코드 5).
- 렌더 대조 시험의 기준값은 `tests/fixtures/`(발행본에서 옮겨 적은 값, 시험 전용)다.
