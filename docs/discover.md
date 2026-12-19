# 숫자로 보는 인물 공유 이미지와 기사 검수

## 발행 근거

발행 본문과 1080×1080 인포그래픽, 허브 대표 이미지와 다운로드 파일은 원본을 유지한다. 작성자 개인 이름은 근거에 없으므로 발행 브랜드 databrew를 조직 저자로 표기한다. 개별 출처의 이름과 원문, 기준일은 `sources`에서 읽는다. 이전 자료에 없는 기준일이나 검증 상태를 추측하지 않는다.

- `published_at`은 실제 발행일이다. 날짜를 원본보다 더 정밀하게 추정하지 않는다.
- 내용이나 이미지가 실제로 바뀐 날에만 `modified_at`을 기록한다. 과거 수정 6건은 `scripts/editorial.py`의 파일별 Git 커밋과 날짜를 근거로 한다. 수정 근거가 없는 기사에는 수정일을 넣지 않는다.
- `ai_usage`와 `verification`은 공개 가능한 실제 사용 범위와 검수 근거를 직접 기록한다. 공란은 각각 사용 내역 미기록, 별도 검증 기록 없음으로 표시한다.
- 2026-12-04 초기 2건은 개별 출처 목록이 없어 기존 자료 문구만 유지한다. 새 발행은 제작 도구의 초안 검사, 미리보기 승인, 기존 발행 승인 절차를 거친다.

## Discover 및 SNS

별도 사진의 기본 크기는 1600×900이다. 승인할 수 있는 최소 너비는 1200픽셀이며 가로세로 비율은 16:9이다. 미확보 시 `discover_image`와 `discover_review`를 모두 생략한다. 화면에 미확보를 표기하고 기존 정사각형 이미지를 메타데이터에 보존한다. 정사각형 파일을 확대하거나 잘라 가로 사진으로 변환하지 않는다. 노출과 검색 등록을 보장하지 않는다.

1. 사진의 출처 URL, 권리자 및 이용 조건을 확인한다. 법적 허락이 불분명한 사진은 채택하지 않는다.
2. 인물과 기사 내용의 일치, 인물 잘림, 과도한 문구·로고, 사진 설명을 직접 확인한다. 별도 승인한 JPEG 또는 PNG 파일을 `images/`에 둔다. 초안이나 검토용 파일은 이 공개 폴더에 두지 않는다.
3. `discover_image`에 상대 경로를 기록한다. `discover_review`에는 `source_url`, `credit`, `alt`, `rights`, `rights_evidence`, `sha256`, `approved`, `relevant`, `minimal_text`를 기록한다. 권리 근거에는 공개 가능한 간략한 설명만 쓴다. 허가 문서나 연락처는 저장소에 올리지 않는다.
4. 검토한 파일의 SHA-256과 실제 파일이 다르면 빌드를 거절한다. 별도 사진이 있으면 기사 구조화 데이터의 첫 이미지, Open Graph와 X 카드가 해당 파일을 사용한다. 이미지 사이트맵에는 승인된 가로 사진과 본문 인포그래픽을 함께 기록한다. 사진이 없으면 본문 이미지만 한 번 기록한다.
5. `python scripts/check_articles.py`로 발행본 전체를 검사한다. Pages 배포 뒤 `python scripts/check_articles.py --live`로 모든 상세 HTML과 대표 이미지 HTTP 200, 메타데이터, 파일 해시를 확인한다. 스크립트는 지정한 운영 호스트의 정적 파일만 읽으며 리다이렉트를 따라가지 않는다. 자바스크립트를 실행하거나 카운터 API를 호출하지 않는다.

기본 빌드는 공개할 HTML, 사이트맵과 복사된 이미지 파일을 다시 읽는다. 발행일과 수정일, canonical, 구조화 데이터, 미리보기 URL·해상도·대체 텍스트, SDK, 이미지 원본이 맞지 않으면 배포 전에 중단한다. 발행 스크립트는 배포 후 새 인물의 운영 HTML과 이미지, 사이트맵 및 허브용 API를 확인한다. 검색 색인과 Discover 실적은 별도 확인한다.


## 별도 배포용 가로 이미지

기존 기사에 추가하는 공유용 파일은 편집 승인 후 `content/discover.json`에 `YYYY-MM-DD-slug`별로 기록한다. 각 항목은 `discover_image`와 `discover_review`만 허용한다. 본문 인포그래픽과 허브 대표 이미지, 기사 작성일·수정일은 원본을 유지한다. 사진의 원문과 출처, 변경 사항, 적용 라이선스를 본문 제작 정보에 표시한다. 공개 사진을 재사용할 수 없는 경우 해당 기사의 수치에 맞춰 새 도해를 제작한다. 도해와 배포용 배치는 자동화 도구를 사용해 구성하며 얼굴이나 신체를 새로 만들지 않는다. 검토 전 시안과 개인 자료는 공개 저장소에 두지 않는다.

## 신규 발행 전 검수

1. 기존 `python scripts/preview.py <key>` 또는 제작 화면으로 인포그래픽 미리보기를 만든다. 원본과 허브 이미지는 정사각형을 유지한다.
2. 권리와 출처를 확인한 뒤 공개할 정보만 `content/drafts/<key>/credit.json`에 작성한다. 필수 항목은 `source_url`(원문 웹 주소), `credit`(저작자 및 변경 표기), `rights`(`owned`, `permission`, `licensed`, `public-domain` 중 하나), `rights_evidence`(허용 범위와 근거), `alt`(이미지 설명)다. 해당하면 `license_url`에 CC BY 또는 BY-SA 라이선스 원문을 넣는다. 공개에 부적절한 인증 값이나 허가서 원본, 연락처를 넣지 않는다.
3. 기사에 맞는 다음 방법 중 하나를 선택한다. 아래 명령의 `<key>`와 `<SHA256>`은 실제 값으로 바꾼다.

```text
python scripts/discover.py <key> --image 공유용.png --review content/drafts/<key>/credit.json
python scripts/discover.py <key> --metric left-middle --review content/drafts/<key>/credit.json
```

첫 명령은 별도 JPEG 또는 PNG를 확대하거나 자르지 않고 그대로 쓴다. 둘째 명령은 가로 재편집·배포가 허용된 기존 배경 제거 사진과 지정한 칸의 원문 수치를 1600×900으로 배치한다. 사진 원본에 없던 얼굴이나 신체를 생성하지 않는다. 수치·단위·제목이 길어 넘치면 다른 수치나 별도 이미지를 사용한다.

4. 초안 폴더의 `discover.png` 또는 `discover.jpg`, `discover-preview.json`과 기존 인포그래픽 및 사이트 미리보기를 사용자에게 함께 보여 준다. 기사 관련성, 인물 잘림, 과도한 텍스트·로고, 출처와 이용 조건을 검토하고 함께 발행한다는 명시적인 승인을 받은 경우에만 해당 검수 때 출력된 지문으로 진행한다. 지문은 전자 서명이 아니며 승인 의사를 대신하지 않는다.

```text
python scripts/publish.py <key> --dry-run --approve-discover <SHA256>
python scripts/publish.py <key> --approve --approve-discover <SHA256>
```

2026-12-18부터 기본 발행은 가로 썸네일 없이 `python scripts/publish.py <key> --approve --skip-discover`로 한다(사유 `editorial-skip`). 발행 권리 미확인 또는 적합한 이미지 부재 시 `python scripts/discover.py <key> --missing rights-unconfirmed` 또는 `--missing no-suitable-image`로 예외안을 준비할 수 있다. 사용자가 미확보 상태로 발행할 것을 명시적으로 승인한 경우에만 `python scripts/publish.py <key> --approve --approve-missing <SHA256>`을 사용한다. 이때 가로 이미지 미확보로 표시하고 기존 정사각형을 유지한다.

초안·인포그래픽·가로 이미지·출처가 달라지면 다시 검수하고 승인을 받는다. 직접 수정할 때도 같은 검수 절차를 거친다. 기본 빌드가 기사 구조화 데이터, canonical, 이미지 사이트맵 및 승인 지문을 대조한다. 실제 배포 후 상세 HTML과 이미지 원본, 사이트맵, 허브 API를 확인한다. 검수 도입 전 발행된 2026년 12월 16일 전길남·정경선 두 건은 이전 미확보 상태를 보존한다.
