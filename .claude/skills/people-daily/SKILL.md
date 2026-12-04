---
name: people-daily
description: DataBrew '숫자로 보는'(people.databrew.co.kr) 인물 인포그래픽 제작·수정·발행. "오늘의 숫자로 보는 콘텐츠를 제작해줘", "오른쪽 위 TMI 숫자를 수정해줘", "사진을 10% 키워줘", "왼쪽 두 번째 설명 문구만 바꿔줘", "제목을 조금 더 짧게", "승인. 발행해줘" 같은 요청에 쓴다.
---

# 숫자로 보는 — 매일 제작

프로젝트: `C:\Users\kimwo\OneDrive\바탕 화면\_Projects\people` (먼저 그 폴더의 `CLAUDE.md` 를 읽고 원칙을 따른다).
모든 명령은 그 폴더에서 `python scripts/...` 로 실행한다.

## 1. 제작 — "오늘의 숫자로 보는 콘텐츠를 제작해줘"
1. 입력 JSON 과 사진을 찾는다. 사용자가 붙여 넣은 JSON 은 그대로 파일로 저장(내용 수정 금지). 사진 경로·사진 출처·이용 조건을 확인하고, 없으면 사용자에게 묻는다(사진을 만들어 내지 않는다).
2. `python scripts/new_draft.py <입력.json> --photo <사진> --credit "<출처>" --rights "<이용 조건>"`
3. `python scripts/preview.py <YYYY-MM-DD-slug>` — 검사·배경 제거·렌더·사이트 미리보기.
   오류가 나면 무엇이 빠졌는지 사용자에게 알린다. 숫자·출처를 추측해 채우지 않는다.
4. `content/drafts/<key>/infographic.png` 를 Read 로 직접 보고 넘침·사진 위치·띠·점선을 확인한 뒤 사용자에게 보여 준다(SendUserFile).
   제목·설명 3문장도 함께 보여 준다. 편집 원칙(`docs/editorial.md`)에 어긋나 보이면 제안만 하고 바꾸지 않는다.
5. 수정 또는 승인을 기다린다. 발행하지 않는다.

## 2. 수정 — 요청한 요소만
`content/drafts/<key>/draft.json` 의 해당 필드만 바꾸고 `preview.py` 를 다시 돌린다.
- 위치 이름: 왼쪽 위/가운데(두 번째)/아래 = `left-top` `left-middle` `left-bottom`, 오른쪽 위(TMI)/가운데/아래 = `right-top` `right-middle` `right-bottom`
- 숫자 `value`, 단위 `unit`, 소제목 `label`, 설명 두 줄 `lines[0]` `lines[1]`
- 사진 크기·위치: `portrait.layout.scale`(1 = 기본, "10% 키워줘" → 현재값×1.1), `offset_x`(+오른쪽), `offset_y`(+아래) px
- 웹 제목 `article_title`, 설명 `description[0..2]`, 인포그래픽 부제 `subtitle`
- 사용자가 문구를 직접 주지 않고 "더 짧게" 등을 요청하면 후보를 제시하고 고른 것만 넣는다.

## 3. 발행 — 사용자가 "승인. 발행해줘" 라고 명시했을 때만
`python scripts/publish.py <key> --approve` (긴 작업이므로 백그라운드로 실행해도 된다 — 배포 대기 최대 15분)
- 순서: 발행 기준 검사(사진 출처·이용 조건 필수) → 최종 PNG(`images/`) → `content/published/` → 사이트(상세·아카이브·검색·사이트맵·RSS·OG·허브용 api) → 커밋·push → Actions 완료 대기 → 운영 URL 한 번 확인.
- 종료 코드 0 과 "발행 완료" 를 본 경우에만 발행 완료라고 보고한다. 4 면 배포·운영 확인 실패로 보고한다.
- 다른 커밋되지 않은 변경이 있으면 함께 커밋하지 않는다(스크립트는 발행 파일 두 개만 add 한다).

## 제작 화면
`python studio/server.py` → http://127.0.0.1:8792/ (바탕 화면 `.claude/launch.json` 의 `people-studio`). 사용자가 직접 고칠 때 쓴다. 발행 버튼은 없다.
