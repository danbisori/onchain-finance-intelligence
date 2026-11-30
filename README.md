# Onchain Finance Intelligence — V0.2
한국디지털자산연구소 독립 공개 리서치 플랫폼 프로토타입. 기존 웹사이트는 변경하지 않습니다.

## 미리보기
index.html을 브라우저에서 열 수 있습니다. 브라우저의 파일 접근·CORS 정책에 따라 실제 API 요청은 제한될 수 있습니다. 로컬 HTTP 테스트: `python -m http.server 8000` 후 http://localhost:8000 접속.

## GitHub Pages 배포
1. GitHub에서 새 공개 저장소 `onchain-finance-intelligence`를 생성합니다. 기존 저장소와 분리합니다.
2. 이 ZIP을 해제해 숨김 폴더 `.github`를 포함한 모든 파일을 main 브랜치에 업로드합니다. Git CLI를 쓰면 숨김 폴더도 포함됩니다.
3. Settings > Pages > Build and deployment > Source를 GitHub Actions로 선택합니다.
4. Actions > Collect official sources and deploy research site > Run workflow 실행. 완료 후 Pages에서 실제 주소 확인.
5. 매일 07:17 KST 수집 및 재배포가 예약됩니다(실행 시각 지연 가능). GitHub Actions 권한과 일정 활성화 여부를 확인하세요. 공개 저장소 일정은 장기 비활동 시 비활성화될 수 있습니다.

## 운영
- 공개 무료 DefiLlama API 4종 호출; 가격, TVL, USD 연동 스테이블코인 유통량, 체인별 TVL. 시장의 관측 일시와 수집 시각은 구분합니다. 공급원 이용조건과 재배포 조건은 정식 공개 전에 확인합니다.
- BIS, ECB, SEC 공식 RSS에서 키워드 관련 제목과 원문 링크만 수집합니다. 자동 수집은 사실 검증 또는 AI 작성 기사가 아닙니다. 일부 공급원 접근 제한/형식 변경/키워드 누락 가능.
- data/articles.json에 편집 검토를 마친 원고만 추가합니다. 형식: {"items":[{"category":"온체인뱅킹","title":"제목","summary":"요약","body":"출처 근거 및 분석","url":"https://공식-원문-주소","status":"approved"}]}. 저장소 main 브랜치 반영 후 자동 배포. 실제 원고의 검증은 편집 책임자가 수행합니다.
- 최초 화면의 8개 글은 기획 의제이며 보도기사/검증 완료 보고서가 아닙니다. 기존 8대 신뢰 기둥 원본은 미변경·미연동. RWA 데이터, 로그인, 결제, AI 기사 초안 생성, 다국어, 독립 도메인 등은 후속 개발 범위.
- 워크플로는 스냅샷을 배포 아티팩트에 포함하며 저장소에 자동 커밋하지 않습니다. 직전 배포의 스냅샷을 영구 보관하는 기능은 아직 없습니다. 실패한 데이터는 표시하지 않습니다.
- GitHub Pages 공개 연구용으로 시작하되 상업 서비스는 별도 상업 호스팅 검토.

## 참고
https://api-docs.defillama.com/ · https://www.bis.org/rss · https://www.sec.gov/files/about/secrss.shtml · https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site

## V0.2 전문 터미널
- terminal.html: BTC/ETH 가격, DeFi TVL, USD 연동 스테이블코인 공급량, 체인별 TVL, 30/90/120일 차트, 5분 간격 브라우저 갱신, 항목별 오류 및 출처 시각 표시. 실제 API 및 이용조건은 배포 환경에서 확인 필요.
- 임시 신뢰평가: 8개 검토 항목별 근거 HTTPS URL, 점수, 메모를 수동 입력. 근거 및 메모가 있는 항목만 단순평균; 평가 커버리지 별도 표시. 로컬 브라우저 저장/JSON 내보내기. 기존 공식 8대 신뢰 기둥 기준은 미연동.
- 공개 저장소에는 승인된 공개 자료만 반영; 내부 평가 파일이나 API 키는 업로드 금지. 모닝 리서치는 별도 ChatGPT 작업으로 전달되며 자동으로 게시되지 않습니다.


## V0.4
- archive.html: 승인 기사 전용 날짜·카테고리·키워드 검색, 정렬, JSON 내보내기.
- flows.html: USD 페그 공급량 1/7/30일 변화(정확한 관측일이 있을 때만), 공급량 추세, 토큰·체인 분포. 공급 변화는 실제 순자금 이동을 의미하지 않음.
- RWA: 선택적 DefiLlama API plan. 별도 이용권 및 공개 재배포 조건 확인 후 Settings > Secrets and variables > Actions 에 DEFILLAMA_API_KEY 저장. 키를 소스/브라우저에 넣지 않음. 미연동 또는 실패는 미확인 표시. 유료 구독은 자동 생성하지 않음.
- editor.html: 공개 로컬 원고 작성 도구. 실제 게시 권한은 GitHub 인증으로 통제. 승인 JSON 생성 후 GitHub 편집 화면에서 최신 변경 확인 및 최종 커밋. 내부 원고·개인정보·키를 공개 저장소에 올리지 않음. AI 자동 발행은 미구현.


## V0.5–0.8
- regulation.html: 6개 관할 공식 규제 문서 비교, 날짜·상태·업무 범위·검색·JSON. 기준일 2026-11-30의 선별 자료; 최종 법률 적합성 판정이나 자동 법률 모니터링 아님.
- trust.html: KDARI 2026-11-02 표준 보고서의 8기둥·가중치·0~3 척도·Tier 구간·확인된 Red Flag 우선 적용. 프로젝트별 로컬 저장, 비교, JSON, 텍스트 보고서 및 인쇄/PDF. 기존 210점 Tyler 원전과 별개. 로그인/서버 저장 없음.
- ai-desk.html: 공식 RSS 자료 선택 및 검증 프롬프트 복사. ai-drafts.yml은 명시적 opt-in (Variables OFI_AI_ENABLED=true, OFI_AI_MODEL, Secret OPENAI_API_KEY) 필요. 비용 발생 가능, 기본 비활성. 공개 자료만 처리, RSS 전문 아님, 미승인 초안은 홈페이지 게시하지 않음. 공개 저장소 Actions 결과물에 기밀정보 금지.
- scripts/build_public.py: 편집 승인 기사별 독립 HTML, canonical, Article JSON-LD, OG PNG 추상 일러스트, sitemap.xml 생성. 검색엔진 등록·순위 보장 아님. Google Search Console/Naver Search Advisor는 별도 소유권 확인 필요. 프로젝트 하위 경로는 도메인 루트 robots.txt를 제어하지 않음.


## 크립토 신뢰도 현미경 (척도 초안 v0.1)
- trust.html: 김주상 교수 제공 8개 기둥 32문항, 각 0/2/3/5점, 160점 원점수, 100점 환산, 85/70/55 경계. 하드 폴 5개 중 근거 확인된 조건이 있으면 최종 4티어(원점수/환산 보존). 미확인 0점; 미조사와 구분. 양수 점수는 근거+HTTPS URL 필요, 미확인 하드 폴은 잠정 판정. 기준에 명시되지 않은 1/4점은 미사용.
- 검토자가 실제 출처를 확인 후 승인. JSON 가져오기/내보내기, 로컬 저장·비교, Markdown 및 브라우저 PDF. 정적 사이트 자체는 웹 검색하지 않음. ChatGPT 검색 요청 복사 또는 선택적 수동 GitHub Actions workflow (OFI_TRUST_ENABLED=true, OFI_AI_MODEL, OPENAI_API_KEY). API 유료·기본 비활성, 공개 프로젝트만 조사. 미승인 결과는 artifact로만 제공하며 자동 발행 금지. 검색 출처 정확성은 별도 원문 검토 필요.
- 기존 100점 가중 모형은 trust-legacy.html에 보존하며 이전 로컬 저장 키 유지. 서로 다른 척도 간 비교 금지. 원형 David Horsager, Trust Edge. 사용자 제공 척도 초안의 검증되지 않은 투자 성과 예측을 주장하지 않음.


## V1.0 research edition
- intelligence.html integrates CTM (unchanged), FII (5×4 equal-weight questions), FTI (8×4 questions, weights 15/20/15/15/10/10/10/5), OCI. FII/FTI are draft rubrics; separate scores, evidence-gated manual assessment, no auto recommendation. FTI 6 severe risks override normal category; incomplete review = hold. Local browser storage only; no private data.
- OCI collects read-only BSC data from BNB Chain and PublicNode at the same lagged block daily on the existing Pages workflow (07:17 KST target; scheduling can delay). Distinguishes single, matched, conflict, unavailable; individual probes not full ABI validation. History attempts to carry public prior JSON (120 attempts); no guaranteed archival continuity. No wallet or paid API. No claim of beneficial ownership or full event audit. Failure explicitly shown, prior observation labeled.
- FII/FTI comparison reports are prepared separately and must not auto-publish unapproved research.


## 2026-12-01 콘텐츠 정비
8개 기획 의제를 실제 공식 자료 기반 연구기사로 대체. article diagram은 HTML 접근 가능 도식, 출처는 개별 문서 URL. publications.html은 언론사 게재 원문 링크 10건 및 GFFTR 발간 전 검토본 소개. 원문 PDF 공개 연결은 별도 완료 필요.
