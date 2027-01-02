# myhome — Agent 진입점

## 🖥️ 작업 환경 — MiniPC + `git worktree` (필수)
- **위치**: 개발·테스트·빌드는 MiniPC(`antony-minipc`)의 `/home/antony/projects/myhome`에서 한다(클라우드·노트북 아님).
- **본체 직접 수정 금지**: `/home/antony/projects/myhome`(main 체크아웃)에서 바로 커밋하지 않는다. 본체에 로컬 변경이 남아 있으면 손대지 않는다.
- **작업 단위**: `origin/main` 기준 임시 worktree를 만들어 브랜치를 파고, 수정·테스트·빌드는 전부 그 안에서 한다. 완료하면 `main` 머지 후 worktree·브랜치를 지운다.
- **오래 걸리는 작업**: `/tmp` 대신 `/home/antony/projects/myhome-<slug>`에 worktree를 두고, 끝나면 같은 절차로 정리한다.
- **지침 파일 단일화**: 에이전트 지침은 이 `AGENTS.md` 하나만 둔다. `CLAUDE.md`·`GEMINI.md` 같은 별도 진입점 파일을 새로 만들지 않는다(2026-12-29 통일).

```bash
# 1) 작업 시작 — origin/main 기준 worktree + 브랜치
cd /home/antony/projects/myhome && git fetch origin main
git worktree add -b <type>/<slug> /tmp/wt-myhome-<slug> origin/main
cd /tmp/wt-myhome-<slug>          # 수정·테스트·빌드는 전부 여기서

# 2) 완료 — PR → CI green → 머지 → worktree·브랜치 정리 → 본체 최신화
gh pr create --fill && gh pr merge <PR> --merge --delete-branch
cd /home/antony/projects/myhome
git worktree remove /tmp/wt-myhome-<slug> && git branch -D <type>/<slug>
git pull --ff-only                # 본체가 clean·main일 때만
```

## 필수 규칙
- **대화**: 한국어 진행.
- **모호 요청**: 임의 해석 금지, 확인 필수.
- **i18n**: 사용자 노출 문자열 항상 i18n 처리 (한국어/English).
- **프론트엔드**: 모바일 퍼스트 — 390px 모바일·태블릿·데스크톱 검증.
- **병렬 작업**: 독립 가능 작업 한정 subagent 병렬 진행.

## 🦀 Rust 우선 원칙
- **대상**: 실거래 대량 집계·다차원 통계 연산(평형·층수 분포, 시계열 집계)·공간/역세권 계산처럼 데이터량·연산량이 큰 경로 → 신규 TypeScript/Python 구현 전 Rust(네이티브 바이너리·WASM·napi/PyO3) 우선 검토, 이득 확인 시 Rust 개발.
- **유지**: 단순 Glue·CRUD·라우팅·UI 컴포넌트 → 기존 Node/TypeScript 유지.
- **경계**: 호출부 시그니처 고정, Rust 미설치·빌드 실패 시 기존 구현 폴백. Docker 멀티스테이지 빌드로 런타임 이미지 경량 유지.
- **기록**: 채택·미채택 근거(측정값·복잡도) PR 본문 한 줄.

## 모듈러 아키텍처 규칙 (v0.3.5 이후)
- **DB 계층**: 2,000줄 이상의 거대 단일 `db.ts` 대신 `packages/shared/src/db/` 하위 전용 도메인 모듈(`transactions.ts`, `analytics.ts`, `regions.ts` 등)에 기능 추가. `db.ts`는 하위 호환 re-export 배럴로 유지.
- **서버 라우팅**: `server/routes.ts` 단일 파일에 비즈니스 로직을 누적하지 않고 `server/routes/` 하위 도메인 라우터(`ruleRoutes`, `configRoutes`, `transactionRoutes`, `logRoutes`)에 분리 배치.
- **프론트엔드 차트**: Recharts 커스텀 도형 및 스타일은 `src/components/charts/` 공통 모듈 재사용.
- **SQL 쿼리 작성**: 컬럼에 함수식을 씌우지 않는 SARGable 범위 비교 준수, N+1 상관 서브쿼리 지양(Window Function 또는 일괄 조인 활용).

## 안드레 카파시(Andrej Karpathy) AI 협업 4대 원칙
1. **읽기 우선 (Read before write)**: 코드 작성·수정 전 기존 소스 동작·맥락 완벽 파악.
2. **작고 점진적인 변경 (Small, incremental changes)**: 방대한 아키텍처 일괄 수정 금지, 빌드·동작 확인 가능 최소 단위 점진 수정.
3. **검증 및 테스트 우선 (Validate and Test)**: 수정 코드 정상 가동 검증 단위 테스트·실행 확인 절차 준수.
4. **제약 및 컨텍스트 준수 (Respect constraints)**: 정의된 규칙·시스템 가이드 범위 내 안전 수정.

## 지식 조회 및 문서 관리 (Wiki & Docs Rule)
1. **위키 우선 조회 (Wiki Consultation)**: 시스템 아키텍처, 국토부/부동산원 API 규격, 캐시 정책, 타 프로젝트 연동 규격, 과거 의사결정 이력 확인 시 코드 탐색 전 반드시 통합 허브 `wiki.deboox.com`(`deboox/wiki`, REST·MCP)에서 이 프로젝트(`myhome`)의 결정(`Decision`)·스펙(`Doc`)을 먼저 조회한다. 전체 마크다운 무작정 열람 금지, 관련 결과만 확인.
   - `GET https://wiki.deboox.com/api/query?project=myhome&q=<키워드>` (또는 MCP `query_memory`)
   - 구 `antny-bot/llm-wiki`는 통합 허브로 대체됨 — llm-wiki 조회·기록 금지.
   - **환경변수 주입 환경(Antigravity 클라우드 등)**: 아래 변수와 헤더로 `wiki.deboox.com` API를 호출한다. 시크릿 원문은 절대 커밋하지 않는다(환경변수·로컬 설정만).
     - `WIKI_API_URL` — 기본값 `https://wiki.deboox.com`
     - `Authorization: Bearer $WIKI_API_TOKEN` — 앱 Bearer 키
     - `CF-Access-Client-Id: $CF_ACCESS_CLIENT_ID` / `CF-Access-Client-Secret: $CF_ACCESS_CLIENT_SECRET` — Cloudflare Access 서비스 토큰
     - 예시(조회): `curl -sf -H "Authorization: Bearer $WIKI_API_TOKEN" -H "CF-Access-Client-Id: $CF_ACCESS_CLIENT_ID" -H "CF-Access-Client-Secret: $CF_ACCESS_CLIENT_SECRET" "$WIKI_API_URL/api/query?project=myhome&q=<키워드>"`
     - 예시(기록): 같은 헤더로 `POST "$WIKI_API_URL/api/decisions"`
2. **결정 기록 기준 (Decision Log)**: 매 대화·단순 버그 수정마다 기록하지 않는다. 아키텍처·설계·정책·운영 규칙·우선순위가 새로 확정되거나 기존 결정이 바뀔 때만 1건 기록한다.
   - `POST https://wiki.deboox.com/api/decisions` (또는 MCP `add_decision`): `project`·`topic`·`summary`·`rationale` 필수, 앞선 결정을 뒤집으면 `supersedes` 지정. API 키는 커밋 금지(환경변수·로컬 설정).
3. **세부 명세 원본 참조**: OpenAPI 명세, 지역코드 매핑, DB 스키마 등 특정 모듈의 상세 구현 명세가 필요한 경우 `docs/` 디렉터리 내 해당 원본 문서를 참고한다.
4. **문서 동기화 의무 (Documentation Sync)**: API 스펙, DB 스키마, 캐시 정책, 수집 스케줄러 등 외부 인터페이스 및 구조 변경 시 작업 완료 후 반드시 `docs/` 내 관련 문서를 최신화한다. (코드 라인 단위 세부사항 지양, 아키텍처·데이터 흐름·스펙·배경 위주 간결 갱신)

## 🗺️ 코드 구조 지도 (Graphify)
- **역할 구분**: Graphify는 코드 구조 지도(호출 관계·영향 범위·모듈 경계), wiki(`wiki.deboox.com`)는 결정·이력이다. 서로 대체하지 않고 병행한다.
- **설치**: `uv tool install graphifyy` (PyPI 패키지명은 `graphifyy`, 명령은 `graphify`). MiniPC에는 설치돼 있다.
- **업데이트/원본 유지**: 공식 패키지 원본 그대로 사용한다 — 포크·벤더링·로컬 코드 수정 금지(업데이트 추종 목적). 업데이트는 `uv tool upgrade graphifyy`.
- **생성**: `graphify extract . --code-only` — 로컬 AST만 사용해 LLM/API 키가 필요 없고, 문서 의미추출은 제외한다.
- **질의**: `graphify query "..."`, `graphify explain "X"`, `graphify path "A" "B"`, `graphify affected "X"`, `graphify def|callers|callees|importers|outline ...`
- **갱신**: 코드가 바뀌면 `graphify update .`로 갱신한다. `graphify-out/`은 커밋 해시·캐시를 포함한 생성물이라 커밋하지 않는다(`.gitignore` 등록). 필요할 때 재생성한다.
- **언제 쓰나**: 호출 관계·영향 범위·구조 파악이 필요하면 코드 전체를 읽기 전에 먼저 Graphify에 질의한다. 의도·규칙·과거 결정은 이 `AGENTS.md`와 `docs/`, wiki를 본다.
- **wiki 연결**: wiki 결정의 `affects`는 프로젝트 상대 경로로 적고, 이는 Graphify 노드의 `source_file`과 같은 기준이다. wiki 그래프의 File 노드를 경유해 결정 → 파일 → 코드 구조로 추적한다.

## 🔐 환경변수·토큰 (.env)
- **템플릿**: 루트 `.env.example`과 `.env.sample`은 내용 동일하게 유지(키·설명만, 실제 값 절대 금지). 키 추가·변경 시 두 파일과 이 절을 같은 PR에서 갱신. 로컬 준비는 `cp .env.example .env && chmod 600 .env`, `.env`·`.env.*`(템플릿 예외)는 `.gitignore`로 커밋 금지. 값은 보고·로그·PR 본문에도 넣지 않는다.
- **공통 키 15개(전 프로젝트 동일 이름·순서)**: `CLOUDFLARE_DNS_API_TOKEN`, `CLOUDFLARE_PAGES_API_TOKEN`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_ZONE_ID`, `CF_ACCESS_CLIENT_ID`, `CF_ACCESS_CLIENT_SECRET`, `GITHUB_TOKEN`, `WIKI_API_URL`, `WIKI_API_TOKEN`, `WIKI_PAT`, `WIKI_RELEASE_TOKEN`, `WIKI_SYNC_API_KEY`, `WATCHTOWER_URL`, `WATCHTOWER_TOKEN`. 프로젝트 고유 키도 대문자 스네이크 케이스로 통일한다.
- **분류**: 로컬 `.env` 대상은 비밀이 아닌 설정과 권한이 좁은 기능 토큰뿐이다. CI 전용 키스토어·Play 서비스 계정·관리자 비밀번호·암호화/세션 서명 키·OAuth 시크릿·마스터/과금 키처럼 민감한 값은 **볼트 유지** — 볼트/GitHub Secrets/운영 호스트 비밀 파일에 두고 런타임 환경변수로 주입하며, 레포 로컬 `.env`에 넣지 않는다. 템플릿의 `[볼트 유지]` 키는 주석으로만 선언한다. 공통 키도 넓은 권한(관리자 PAT, 전체 계정 토큰, admin 스코프)이면 볼트 유지, 최소 권한으로 발급한 경우만 `.env` 대상이다.
- **우선순위/fallback**: 비어 있지 않은 `.env` 값이 우선한다. 빈 값·누락·`[볼트 유지]` 키는 로더가 건너뛰고 기존 프로세스 환경변수/설정 파일/시크릿 파일/GitHub Secrets로 fallback한다(기존 동작 유지). Cloudflare는 용도별 키(`CLOUDFLARE_DNS_API_TOKEN`=DNS 편집·deboox.com 존 제한, `CLOUDFLARE_PAGES_API_TOKEN`=Pages 배포)를 우선하고 비어 있으면 `CLOUDFLARE_API_TOKEN`(구/공통 fallback)을 쓴다. 용도별 키를 채웠으면 공통 키는 비워 둔다.
- **구 이름 폴백**: `CF_API_TOKEN`→`CLOUDFLARE_API_TOKEN`, `CF_ACCOUNT_ID`→`CLOUDFLARE_ACCOUNT_ID`, `CF_ZONE_ID`→`CLOUDFLARE_ZONE_ID`, `CLOUDFLARE_ACCESS_CLIENT_ID`/`SECRET`·`WIKI_CF_CLIENT_ID`/`SECRET`→`CF_ACCESS_CLIENT_ID`/`SECRET`, `WIKI_SYNC_API_KEY`→`WIKI_API_TOKEN`(문서 동기화), `GH_TOKEN`→`GITHUB_TOKEN`. 워크플로는 정식 Secret명을 우선 읽고 구 이름을 폴백으로 유지한다. 새 이름은 정식 이름만 쓴다.
- **발급처(공통)**: Cloudflare 토큰은 대시보드 > My Profile > API Tokens(범위 축소), 계정/존 ID는 대시보드 개요, Access 서비스 토큰은 Zero Trust > Access > Service Auth, `GITHUB_TOKEN`/`WIKI_PAT`는 GitHub Personal access tokens(fine-grained 최소 권한, 로컬은 `gh auth login` 우선·Actions 자동 토큰 수동 등록 금지), wiki 토큰은 wiki.deboox.com에서 최소 스코프로 발급, `WATCHTOWER_*`는 운영 호스트 설정값과 동일하게 GitHub Secrets에 등록.
- **프로젝트 볼트 키**: `GOOGLE_CLIENT_SECRET`(OAuth 시크릿), `GEMINI_API_KEY`(과금 키). 볼트/운영 호스트 비밀 주입 또는 DB 시스템 설정 fallback으로 공급한다. 공공데이터·카카오·텔레그램 키는 기능 범위가 좁은 토큰만 `.env` 대상이다.
- **fallback 지점**: `packages/shared/src/utils.ts` `findAndLoadEnv()`가 루트 `.env`를 우선 적용하고 빈 값/누락/볼트 키는 프로세스 환경변수로 fallback한다. `packages/dashboard/server/storage.ts` DB 시스템 설정은 `.env`/프로세스 환경변수에 값이 없을 때만 fallback으로 채우며, 관리자 화면 명시 저장은 즉시 반영한다. 포트 fallback은 `PORT` → YAML 설정 → 4174.
- **발급처(프로젝트)**: `DATA_GO_KR_API_KEY`/`BLD_RGST_API_KEY`는 공공데이터포털, 카카오 키는 Kakao Developers, `JUSO_CONFM_KEY`는 도로명주소 개발자센터, `GOOGLE_CLIENT_ID`는 Google Cloud OAuth(리디렉션 URI 동일 등록), 텔레그램 봇 토큰은 BotFather.

