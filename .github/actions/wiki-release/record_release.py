#!/usr/bin/env python3
"""릴리스를 wiki.deboox.com 결정 원장에 자동 기록한다 (공통 composite action 본체).

myhome이 유일한 public 레포라 공통 action을 여기에 정의하고, private 프로젝트는
`deboox/myhome/.github/actions/wiki-release@<SHA>` 로 참조한다.

wiki REST는 Cloudflare Access 뒤라 워크플로에서 직접 못 부른다. MCP 엔드포인트
(https://wiki.deboox.com/mcp)는 Access Bypass + Bearer 토큰이라 Streamable HTTP로
initialize -> Mcp-Session-Id 유지 -> notifications/initialized -> tools/call 순서로 호출한다.

표준 라이브러리만 사용한다. 토큰은 환경변수로만 받고 로그에 남기지 않는다.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_MCP_URL = "https://wiki.deboox.com/mcp"
SUMMARY_MAX = 240          # add_decision summary 권장 상한
RATIONALE_MAX = 600        # add_decision rationale 권장 상한

# Watchtower 컨테이너 교체 중 wiki MCP가 502를 내는 구간이 있다(v0.4.0 릴리스에서
# 자동 기록이 그 타이밍에 걸려 실패). 일시 오류는 새 세션으로 재시도한다.
# 재시도마다 중복 조회를 먼저 하므로, 앞 시도가 서버에 닿아 기록까지 됐어도
# 중복 기록이 생기지 않는다. 총 대기 약 165초.
RETRY_DELAYS = (10, 20, 30, 45, 60)
TRANSIENT_HTTP_CODES = (429, 502, 503, 504)


def is_transient_error(error: object) -> bool:
    """재시도할 가치가 있는 일시 오류인지 판정한다 (5xx/429/연결 실패)."""
    message = str(error)
    if "MCP 요청 실패" in message:
        return True
    return any(f"MCP HTTP {code}" in message for code in TRANSIENT_HTTP_CODES)

# 라이브 wiki는 affects를 wiki 레포 트리 기준으로 검증한다(프로젝트 레포 상대경로 허용
# 완화는 wiki PR #80, 미릴리스). 그래서 기본 affects는 wiki 레포에 실제로 존재하는
# 프로젝트 페이지로만 채운다. 아래 목록은 2027-01-02 wiki 레포
# wiki/pages/projects/ 트리에서 확인한 페이지다. 페이지가 없는 프로젝트(temi, wealth,
# wiki 등)는 잘못된 경로로 검증 실패하는 대신 affects를 비워 기록하고, 완화 릴리스
# 이후에는 호출 측이 affects 입력으로 프로젝트 레포 경로를 넘기면 된다.
KNOWN_PROJECT_PAGES = {
    "deboox": "wiki/pages/projects/deboox.md",
    "infra": "wiki/pages/projects/infra.md",
    "myhome": "wiki/pages/projects/myhome.md",
    "rayev-monitor": "wiki/pages/projects/rayev-monitor.md",
    "supabot": "wiki/pages/projects/supabot.md",
}

# v1.6.0 / 0.7.13 / manager-v0.7.24 / bot-v0.5.8 / v1.0.0-rc.1 같은 릴리스 태그만 인정한다.
# 수동 실행에서 브랜치명(main 등)이 버전으로 들어오면 기록을 건너뛰기 위한 가드다.
RELEASE_TAG_RE = re.compile(
    r"^(?:[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*-)?v?\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$"
)
PR_REF_RE = re.compile(r"(?<![\w/])#(\d+)\b|/pull/(\d+)\b")


def is_release_tag(tag: str) -> bool:
    return bool(RELEASE_TAG_RE.match(tag.strip()))


def topic_for_tag(tag: str) -> str:
    """release-<tag slug>: 소문자 케밥. v1.6.0 -> release-v1-6-0."""
    slug = re.sub(r"[^a-z0-9]+", "-", tag.strip().lower()).strip("-")
    return f"release-{slug}"


def extract_prs(notes: str) -> list[str]:
    """릴리스 노트에서 PR 참조(#N, .../pull/N)를 순서 유지·중복 제거해 뽑는다."""
    seen: list[str] = []
    for match in PR_REF_RE.finditer(notes or ""):
        ref = f"#{match.group(1) or match.group(2)}"
        if ref not in seen:
            seen.append(ref)
    return seen


def default_affects(project: str, affects_input: str = "") -> list[str]:
    """affects 입력(줄바꿈/쉼표 구분)이 있으면 그걸, 없으면 알려진 프로젝트 페이지를 쓴다."""
    given = [p.strip() for p in re.split(r"[\n,]", affects_input or "") if p.strip()]
    if given:
        return given
    page = KNOWN_PROJECT_PAGES.get(project)
    return [page] if page else []


def _clean_notes(notes: str) -> str:
    """마크다운 장식을 걷어내고 한 줄 흐름으로 압축한다."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", notes or "")
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"(?m)^#{1,6}\s+", "", text)  # 제목 마커만 제거, #N PR 참조는 유지
    text = re.sub(r"[`*_>]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def build_summary(project: str, tag: str) -> str:
    return f"{project} {tag} 릴리스"[:SUMMARY_MAX]


def build_rationale(
    project: str,
    tag: str,
    notes: str,
    prs: list[str],
    release_url: str = "",
) -> str:
    """릴리스 노트 요약을 rationale 상한(600자) 안에 담는다. PR 목록·URL을 앞에 둔다."""
    head_parts = [f"{project} {tag} 릴리스가 GitHub에 게시되어 자동 기록한다."]
    if prs:
        head_parts.append(f"포함 PR: {', '.join(prs)}.")
    if release_url:
        head_parts.append(f"릴리스: {release_url}")
    head = " ".join(head_parts)
    body = _clean_notes(notes)
    if not body:
        return head[:RATIONALE_MAX]
    room = RATIONALE_MAX - len(head) - 1
    if room <= 0:
        return head[:RATIONALE_MAX]
    if len(body) > room:
        body = body[: room - 1].rstrip() + "…"
    return f"{head} {body}"


def parse_mcp_payload(payload: bytes | str, content_type: str, request_id: int) -> dict | None:
    """JSON 또는 SSE 응답에서 request_id에 맞는 JSON-RPC result를 꺼낸다.

    SSE에서 다른 id의 메시지(알림 등)는 건너뛰고, 맞는 메시지가 없으면 None.
    JSON-RPC error는 RuntimeError로 올린다.
    """
    if isinstance(payload, bytes):
        payload = payload.decode("utf-8", errors="replace")
    messages: list[str] = []
    if "text/event-stream" in (content_type or ""):
        data_lines: list[str] = []
        for line in payload.splitlines():
            if line.startswith("data:"):
                data_lines.append(line[5:].lstrip(" "))
            elif not line.strip() and data_lines:
                messages.append("\n".join(data_lines))
                data_lines = []
        if data_lines:
            messages.append("\n".join(data_lines))
    else:
        messages = [payload] if payload.strip() else []

    for raw in messages:
        try:
            message = json.loads(raw)
        except (ValueError, TypeError):
            continue
        if not isinstance(message, dict) or message.get("id") != request_id:
            continue
        if "error" in message:
            detail = message.get("error") or {}
            raise RuntimeError(
                f"MCP JSON-RPC error (code={detail.get('code')}): "
                f"{str(detail.get('message') or '')[:300]}"
            )
        result = message.get("result")
        if not isinstance(result, dict):
            raise RuntimeError("MCP 응답에 result 객체가 없습니다")
        return result
    return None


def tool_result_payload(result: dict) -> tuple[bool, object]:
    """tools/call result에서 (isError, content[0].text를 JSON으로 파싱한 값 또는 원문)을 꺼낸다."""
    is_error = bool(result.get("isError"))
    texts = [
        item.get("text", "")
        for item in result.get("content", [])
        if isinstance(item, dict) and item.get("type") == "text"
    ]
    text = "\n".join(texts).strip()
    if not text:
        return is_error, None
    try:
        return is_error, json.loads(text)
    except ValueError:
        return is_error, text


def find_duplicate(payload: object, project: str, topic: str) -> dict | None:
    """query_memory 결과에서 같은 project+topic 결정이 이미 있는지 찾는다."""
    if not isinstance(payload, dict):
        return None
    for item in payload.get("results", []):
        if not isinstance(item, dict):
            continue
        if item.get("kind") not in (None, "decision"):
            continue
        if item.get("project") == project and item.get("topic") == topic:
            return item
    return None


class McpClient:
    """Streamable HTTP MCP 클라이언트 (세션 헤더 유지, 리다이렉트 거부)."""

    def __init__(self, url: str, token: str, timeout: float = 45.0):
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError(f"MCP URL은 https여야 합니다: {url}")
        self.url = url
        self.token = token
        self.timeout = timeout
        self.session: str | None = None
        self.protocol = "2025-06-18"
        self.sequence = 0

        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                raise RuntimeError("MCP 엔드포인트가 리다이렉트했습니다")

        self.opener = urllib.request.build_opener(NoRedirect())

    def _send(self, method: str, params: dict, *, notification: bool = False) -> dict | None:
        self.sequence += 1
        request_id = None if notification else self.sequence
        body: dict = {"jsonrpc": "2.0", "method": method, "params": params}
        if request_id is not None:
            body["id"] = request_id
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": self.protocol,
            "Authorization": f"Bearer {self.token}",
            # Cloudflare가 Python-urllib 기본 UA를 1010으로 막는다.
            "User-Agent": "wiki-release-action/1.0 (github-actions)",
        }
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        request = urllib.request.Request(
            self.url, data=json.dumps(body).encode(), headers=headers, method="POST"
        )
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                session = response.headers.get("Mcp-Session-Id")
                if session:
                    self.session = session
                if notification:
                    return None
                payload = response.read()
                content_type = response.headers.get_content_type()
        except urllib.error.HTTPError as error:
            raise RuntimeError(f"MCP HTTP {error.code} ({method})") from None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise RuntimeError(f"MCP 요청 실패 ({method}): {error}") from None
        result = parse_mcp_payload(payload, content_type, request_id)
        if result is None:
            raise RuntimeError(f"MCP 응답에서 요청 id={request_id} 결과를 찾지 못했습니다")
        return result

    def initialize(self) -> None:
        result = self._send(
            "initialize",
            {
                "protocolVersion": self.protocol,
                "capabilities": {},
                "clientInfo": {"name": "wiki-release-action", "version": "1"},
            },
        )
        protocol = (result or {}).get("protocolVersion")
        if isinstance(protocol, str) and protocol:
            self.protocol = protocol
        self._send("notifications/initialized", {}, notification=True)

    def call_tool(self, name: str, arguments: dict) -> tuple[bool, object]:
        result = self._send("tools/call", {"name": name, "arguments": arguments})
        return tool_result_payload(result or {})


def fetch_github_release(
    repository: str, tag: str, github_token: str, timeout: float = 20.0
) -> tuple[str, str]:
    """GitHub API로 태그 릴리스 본문/URL을 조회한다. 실패하면 ('', '') — 기록은 계속한다."""
    if not repository or "/" not in repository:
        return "", ""
    url = (
        f"https://api.github.com/repos/{repository}/releases/tags/"
        f"{urllib.parse.quote(tag, safe='')}"
    )
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "wiki-release-action/1.0 (github-actions)",
    }
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception as error:  # 조회 실패는 기록을 막지 않는다
        print(f"::warning::GitHub 릴리스 조회 실패({error}) — 노트 없이 기록을 계속합니다")
        return "", ""
    return str(data.get("body") or ""), str(data.get("html_url") or "")


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def _truthy(value: str) -> bool:
    return value.strip().lower() in {"true", "1", "yes"}


def main() -> int:
    project = _env("WIKI_RELEASE_PROJECT")
    tag = _env("WIKI_RELEASE_VERSION")
    token = _env("WIKI_RELEASE_TOKEN")
    notes = os.environ.get("WIKI_RELEASE_NOTES", "")
    release_url = _env("WIKI_RELEASE_URL")
    github_token = _env("WIKI_RELEASE_GITHUB_TOKEN")
    repository = _env("WIKI_RELEASE_REPOSITORY")
    if not repository or "${{" in repository:
        repository = _env("GITHUB_REPOSITORY")
    dry_run = _truthy(_env("WIKI_RELEASE_DRY_RUN"))
    mcp_url = _env("WIKI_MCP_URL") or DEFAULT_MCP_URL

    if not project:
        print("::error::project 입력이 비어 있습니다")
        return 1
    if not tag or not is_release_tag(tag):
        print(f"::warning::버전 '{tag}'이(가) 릴리스 태그 형식이 아니라 wiki 기록을 건너뜁니다")
        return 0
    if not token:
        print(
            "::error::wiki 토큰이 비어 있습니다. 호출 레포 시크릿 WIKI_RELEASE_TOKEN을 "
            "등록하고 token 입력으로 넘기세요"
        )
        return 1

    if not notes.strip():
        fetched_notes, fetched_url = fetch_github_release(repository, tag, github_token)
        notes = fetched_notes or notes
        release_url = release_url or fetched_url

    topic = topic_for_tag(tag)
    prs = extract_prs(notes)
    arguments: dict = {
        "project": project,
        "topic": topic,
        "summary": build_summary(project, tag),
        "rationale": build_rationale(project, tag, notes, prs, release_url),
        "affects": default_affects(project, os.environ.get("WIKI_RELEASE_AFFECTS", "")),
        "tags": ["release", project],
        "prs": prs,
        "agent": "github-actions/wiki-release",
        "dry_run": dry_run,
    }
    if release_url:
        arguments["evidence"] = [release_url]

    payload = None
    for attempt in range(len(RETRY_DELAYS) + 1):
        client = McpClient(mcp_url, token)
        try:
            client.initialize()

            # 중복 방지: 같은 project+topic 결정이 이미 있으면 건너뛴다 (재실행 멱등).
            try:
                is_error, query_payload = client.call_tool(
                    "query_memory",
                    {
                        "project": [project],
                        "topic": [topic],
                        "layer": "decisions",
                        "status": "all",
                        "limit": 10,
                    },
                )
                if is_error:
                    raise RuntimeError(f"query_memory 오류: {str(query_payload)[:300]}")
                duplicate = find_duplicate(query_payload, project, topic)
            except RuntimeError as error:
                if is_transient_error(error):
                    raise
                print(f"::warning::중복 조회 실패({error}) — 기록을 계속 시도합니다")
                duplicate = None
            if duplicate is not None:
                print(
                    f"이미 기록된 릴리스입니다: {duplicate.get('id', '?')} "
                    f"({project}/{topic}) — 건너뜁니다"
                )
                return 0

            is_error, payload = client.call_tool("add_decision", arguments)
            if is_error:
                raise RuntimeError(f"add_decision 오류: {str(payload)[:500]}")
            break
        except RuntimeError as error:
            if is_transient_error(error) and attempt < len(RETRY_DELAYS):
                delay = RETRY_DELAYS[attempt]
                print(
                    f"::warning::wiki 기록 일시 오류({error}) — "
                    f"{delay}초 후 재시도합니다 ({attempt + 1}/{len(RETRY_DELAYS)})"
                )
                time.sleep(delay)
                continue
            print(f"::error::wiki 기록 실패: {error}")
            return 1
    label = "dry-run 검증 완료(저장 안 함)" if dry_run else "wiki 기록 완료"
    decision_id = ""
    if isinstance(payload, dict):
        decision_id = str(payload.get("id") or payload.get("decision_id") or "")
    print(f"{label}: {project} {tag} topic={topic}" + (f" id={decision_id}" if decision_id else ""))
    if payload:
        print(str(payload)[:500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
