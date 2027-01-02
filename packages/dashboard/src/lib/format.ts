export function classNames(...values: Array<string | false | undefined | null>) {
  return values.filter(Boolean).join(" ");
}

/**
 * 날짜 포맷팅 (YYYY.MM.DD HH:mm 또는 MM.DD HH:mm)
 */
export function formatDate(value?: string | null) {
  if (!value) return "-";
  try {
    const d = new Date(value);
    if (isNaN(d.getTime())) return value;
    return new Intl.DateTimeFormat("ko-KR", {
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false
    }).format(d);
  } catch {
    return value || "-";
  }
}

/**
 * 거래년월 포맷팅 (YYYYMM -> YYYY.MM)
 */
export function formatYearMonth(ym?: string | number | null): string {
  if (!ym) return "-";
  const s = String(ym).trim();
  if (s.length === 6) {
    return `${s.slice(0, 4)}.${s.slice(4, 6)}`;
  }
  return s;
}

/**
 * 숫자 표시 규격 (전 프로젝트 공통, docs/05_DESIGN.md §3):
 * - 건수·개수·금액·세대수 등 화면 표시 숫자는 반드시 아래 포매터를 거쳐 천단위 콤마(ko-KR)를 적용한다.
 * - 연도·버전·ID·전화번호·날짜·페이지 번호·순위·층수·비율/소수(%)·면적/좌표는 콤마 대상이 아니다.
 * - 컴포넌트에서 `.toLocaleString()`을 직접 호출하지 않는다 (날짜 포맷 제외).
 */
export function formatNumber(
  value?: number | null,
  options?: Intl.NumberFormatOptions
): string {
  if (value === undefined || value === null || isNaN(value)) return "0";
  return value.toLocaleString("ko-KR", options);
}

/** 건수·개수 (정수). 예: formatCount(12345) === "12,345" */
export function formatCount(value?: number | null): string {
  return formatNumber(value, { maximumFractionDigits: 0 });
}

/**
 * 원 단위 금액 포맷터 (경매 감정가·최저입찰가 등).
 * ko: "12억 3,456만원" / "12억원" / "3,456만원", en: "12.35 Eok"
 */
export function formatWonPrice(
  price?: number | null,
  locale: "ko" | "en" = "ko"
): string {
  if (!price || price <= 0) return "-";
  if (locale === "en") {
    return `${formatNumber(price / 100000000, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })} Eok`;
  }
  const eok = Math.floor(price / 100000000);
  const man = Math.floor((price % 100000000) / 10000);
  if (eok > 0 && man > 0) return `${formatCount(eok)}억 ${formatCount(man)}만원`;
  if (eok > 0) return `${formatCount(eok)}억원`;
  return `${formatCount(man)}만원`;
}

/**
 * 억 단위 금액 포맷터 (0.01억 = 100만원 정밀도 반영, 소수점 최대 2자리)
 * @example formatPrice(15.5) -> "15.5억"
 * @example formatPrice(0.85) -> "8,500만"
 */
export function formatPrice(eok?: number | null, locale: "ko" | "en" = "ko"): string {
  if (eok === undefined || eok === null || isNaN(eok)) return "-";
  if (eok === 0) return locale === "ko" ? "0원" : "0";

  if (locale === "en") {
    return `${eok.toFixed(2)} Eok`;
  }

  // 1억 미만인 경우 만원 단위 표기
  if (Math.abs(eok) < 1) {
    const manwon = Math.round(eok * 10000);
    return `${formatCount(manwon)}만`;
  }

  // 소수점이 00인 경우 정수만, 있는 경우 소수점 최대 2자리까지
  const fixed = eok.toFixed(2);
  const trimmed = fixed.endsWith(".00") ? fixed.slice(0, -3) : fixed.endsWith("0") ? fixed.slice(0, -1) : fixed;
  return `${formatNumber(Number(trimmed), { maximumFractionDigits: 2 })}억`;
}

/**
 * 평형/전용면적 환산 포맷터
 * @param areaM2 ㎡ 단위 면적
 * @param unit 'pyeong' 또는 'm2'
 * @param showUnit 단위 문자열 포함 여부
 */
export function formatArea(
  areaM2?: number | null,
  unit: "pyeong" | "m2" = "pyeong",
  showUnit: boolean = true
): string {
  if (areaM2 === undefined || areaM2 === null || isNaN(areaM2)) return "-";

  if (unit === "pyeong") {
    const pyeong = Math.round(areaM2 / 3.30578);
    return showUnit ? `${formatCount(pyeong)}평` : formatCount(pyeong);
  }
  const fixed = areaM2.toFixed(1).replace(/\.0$/, "");
  return showUnit ? `${fixed}㎡` : fixed;
}

/**
 * 평단가 포맷터 (만원/평)
 */
export function formatPpy(ppy?: number | null): string {
  if (ppy === undefined || ppy === null || isNaN(ppy)) return "-";
  return `${formatCount(Math.round(ppy))}만/평`;
}

/**
 * 전년동월비 및 변동률 포맷터 (+12.3% / -5.1% / 0.0%)
 */
export function formatPercent(rate?: number | null): string {
  if (rate === undefined || rate === null || isNaN(rate)) return "-";
  const sign = rate > 0 ? "+" : "";
  return `${sign}${rate.toFixed(1)}%`;
}

/**
 * 대법원 API 등 외부 문자열에 포함된 <br/> HTML 줄바꿈 태그를 공백으로 정리
 */
export function stripHtmlBreaks(value?: string | null): string {
  if (!value) return "";
  return value
    .replace(/<br\s*\/?>/gi, " ")
    .replace(/\s+/g, " ")
    .trim();
}
