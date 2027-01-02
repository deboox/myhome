import { existsSync, readFileSync } from "node:fs";
import { join, dirname } from "node:path";

export function generateDedupeKey(
  lawdCode: string,
  apartmentName: string,
  dealDate: string,
  areaM2: number | undefined,
  floor: number | undefined
): string {
  return [lawdCode, apartmentName, dealDate, areaM2 ?? "", floor ?? ""].join("|");
}

/**
 * Promise.all의 병렬 작업 처리를 동시성 한도(limit) 내에서 실행하도록 제한하는 헬퍼 함수.
 * 외부 API에 대한 Rate Limit이나 커넥션 고갈을 예방합니다.
 */
export async function mapLimit<T, R>(
  items: T[],
  limit: number,
  fn: (item: T) => Promise<R>
): Promise<R[]> {
  const results: R[] = new Array(items.length);
  let index = 0;

  const workers = Array.from({ length: Math.min(limit, items.length) }, async () => {
    while (index < items.length) {
      const currentIndex = index++;
      results[currentIndex] = await fn(items[currentIndex]);
    }
  });

  await Promise.all(workers);
  return results;
}

/** 볼트 유지 키 — 로컬 .env에서 읽지 않고 볼트/DB 설정 fallback으로 공급한다. */
export const VAULT_ENV_KEYS = new Set(["GOOGLE_CLIENT_SECRET", "GEMINI_API_KEY"]);

const LEGACY_ENV_ALIASES: Record<string, string> = {
  CF_API_TOKEN: "CLOUDFLARE_API_TOKEN",
  CF_ACCOUNT_ID: "CLOUDFLARE_ACCOUNT_ID",
  CF_ZONE_ID: "CLOUDFLARE_ZONE_ID",
  CLOUDFLARE_ACCESS_CLIENT_ID: "CF_ACCESS_CLIENT_ID",
  CLOUDFLARE_ACCESS_CLIENT_SECRET: "CF_ACCESS_CLIENT_SECRET",
  WIKI_CF_CLIENT_ID: "CF_ACCESS_CLIENT_ID",
  WIKI_CF_CLIENT_SECRET: "CF_ACCESS_CLIENT_SECRET",
  GH_TOKEN: "GITHUB_TOKEN",
};

/**
 * .env 우선순위 로더 (전 프로젝트 공통 규격).
 * 비어 있지 않은 .env 값이 target의 기존 값을 덮는다. 빈 값·누락·볼트 키는
 * 건너뛰어 기존 프로세스 환경변수/DB 설정 fallback을 유지한다.
 * 반환: 실제로 적용한 키 목록(값은 반환/로그하지 않음).
 */
export function loadEnvFilePriority(
  envPath: string,
  target: Record<string, string | undefined> = process.env
): string[] {
  let text: string;
  try {
    text = readFileSync(envPath, "utf-8");
  } catch {
    return [];
  }
  const values = new Map<string, string>();
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    const body = line.startsWith("export ") ? line.slice(7).trimStart() : line;
    const eq = body.indexOf("=");
    if (eq <= 0) continue;
    const key = body.slice(0, eq).trim();
    if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(key)) continue;
    let value = body.slice(eq + 1).trim();
    if (value.length >= 2 && value[0] === value[value.length - 1] && (value[0] === '"' || value[0] === "'")) {
      value = value.slice(1, -1);
    } else if (value.includes(" #")) {
      value = value.split(" #")[0].trim();
    }
    if (value) values.set(key, value);
  }
  for (const [alias, canonical] of Object.entries(LEGACY_ENV_ALIASES)) {
    if (values.has(alias) && !values.has(canonical)) values.set(canonical, values.get(alias)!);
  }
  if (!values.has("WIKI_API_TOKEN") && values.has("WIKI_SYNC_API_KEY")) {
    values.set("WIKI_API_TOKEN", values.get("WIKI_SYNC_API_KEY")!);
  }
  // Cloudflare 용도별 키 우선, 비어 있으면 공통 fallback 키를 쓴다.
  for (const purposeKey of ["CLOUDFLARE_DNS_API_TOKEN", "CLOUDFLARE_PAGES_API_TOKEN"]) {
    if (!values.has(purposeKey) && values.has("CLOUDFLARE_API_TOKEN")) {
      values.set(purposeKey, values.get("CLOUDFLARE_API_TOKEN")!);
    }
  }
  const applied: string[] = [];
  for (const [key, value] of values) {
    if (VAULT_ENV_KEYS.has(key)) continue;
    target[key] = value;
    applied.push(key);
  }
  const genericCf = target.CLOUDFLARE_API_TOKEN;
  if (genericCf) {
    for (const purposeKey of ["CLOUDFLARE_DNS_API_TOKEN", "CLOUDFLARE_PAGES_API_TOKEN"]) {
      if (!target[purposeKey]) {
        target[purposeKey] = genericCf;
        if (!applied.includes(purposeKey)) applied.push(purposeKey);
      }
    }
  }
  return applied;
}

/**
 * 상위 디렉터리를 탐색하며 .env 파일을 자동으로 탐색하고 로드합니다.
 * 비어 있지 않은 .env 값이 우선하고, 빈 값/누락/볼트 키는 기존 환경변수로 fallback합니다.
 */
export function findAndLoadEnv(): string | null {
  const currentDir = process.cwd();
  const fileDir = dirname(new URL(import.meta.url).pathname).replace(/^\/([a-zA-Z]:)/, "$1");
  const dirsToSearch = [currentDir, fileDir];

  for (const startDir of dirsToSearch) {
    let dir = startDir;
    while (true) {
      const envPath = join(dir, ".env");
      if (existsSync(envPath)) {
        loadEnvFilePriority(envPath);
        return envPath;
      }
      const parent = dirname(dir);
      if (parent === dir) break;
      dir = parent;
    }
  }
  return null;
}
