/**
 * provenance.ts — общие утилиты для отображения уровня достоверности.
 *
 * Используется в EntityCard, temporal, search, world-explorer
 * — обеспечивает единую цветовую карту и согласованный UI.
 */

/** Цвет по source_level. Идентичен EntityCard.levelColor. */
export function levelColor(level: string | null | undefined): string {
  switch (level) {
    case 'CANON': return '#4ade80';
    case 'AUTHOR_INTERPRETATION': return '#60a5fa';
    case 'HISTORICAL': return '#60a5fa';
    case 'MYTHOLOGICAL': return '#facc15';
    case 'SCIENTIFIC': return '#facc15';
    case 'SYSTEM_INTERPRETATION': return '#fb923c';
    case 'USER_HYPOTHESIS': return '#f87171';
    default: return '#94a3b8';
  }
}

/** Цвет confidence percentage. */
export function confColor(conf: number | null | undefined): string {
  if (conf == null) return '#94a3b8';
  if (conf >= 0.7) return '#4ade80';
  if (conf >= 0.5) return '#facc15';
  return '#f87171';
}

/** Возвращает true если source_level показывает предупреждение (⚠).
 *  Как в EntityCard.LevelBadge: без предупреждения только CANON и HISTORICAL. */
export function isWarningLevel(level: string | null | undefined): boolean {
  return Boolean(level) && level !== 'CANON' && level !== 'HISTORICAL';
}

/**
 * Цвет provenance факта OS (book_os: source|derived|interpretation|external|hypothesis).
 * Шкала PROVENANCE_PRECEDENCE (provenance_validator.py): source=5 … hypothesis=1.
 */
export function factProvenanceColor(p: string | null | undefined): string {
  switch (p) {
    case 'source': return '#4ade80';
    case 'derived': return '#60a5fa';
    case 'interpretation': return '#facc15';
    case 'external': return '#fb923c';
    case 'hypothesis': return '#f87171';
    default: return '#94a3b8';
  }
}

/** Человеческая подпись provenance факта. */
export function factProvenanceLabel(p: string | null | undefined): string {
  switch (p) {
    case 'source': return 'Из текста книги';
    case 'derived': return 'Выведено из текста';
    case 'interpretation': return 'Интерпретация';
    case 'external': return 'Внешний источник';
    case 'hypothesis': return 'Гипотеза';
    default: return p || 'Происхождение неизвестно';
  }
}

/** Факт, происхождение которого требует осторожности (⚠), — не source/derived. */
export function isFactProvenanceWarning(p: string | null | undefined): boolean {
  return Boolean(p) && p !== 'source' && p !== 'derived';
}

// ── Статус доказательства (Evidence status) ────────────────────────────────

/** Читаемые статуси доказательства, построенные из backend SourceLevel. */
export type EvidenceStatusValue =
  | 'CONFIRMED'
  | 'HYPOTHESIS'
  | 'INTERPRETATION'
  | 'HISTORICAL'
  | 'SCIENTIFIC'
  | 'MYTHOLOGICAL'
  | 'UNKNOWN';

export interface EvidenceStatus {
  status: EvidenceStatusValue;
  label: string;
  warning: boolean;
}

const EVIDENCE_STATUS_LABELS: Record<string, string> = {
  CONFIRMED: 'Подтверждено',
  HYPOTHESIS: 'Гипотеза',
  INTERPRETATION: 'Интерпретация',
  HISTORICAL: 'Историческое свидетельство',
  SCIENTIFIC: 'Научное свидетельство',
  MYTHOLOGICAL: 'Мифологическое свидетельство',
  UNKNOWN: 'Статус источника неизвестен',
};

/**
 * Статус доказательства утверждения, выводимый из backend source_level.
 * Frontend не присваивает статусы сам — переводит значения SourceLevel
 * (narrative_engine/source_levels.py) в читаемые состояния Evidence.
 * WARNING (⚠) — по общим правилам provenance.ts: без него только CANON и HISTORICAL.
 */
export function evidenceStatusFromSourceLevel(level: string | null | undefined): EvidenceStatus | null {
  switch (level) {
    case 'CANON':
      return { status: 'CONFIRMED', label: EVIDENCE_STATUS_LABELS.CONFIRMED, warning: false };
    case 'HISTORICAL':
      return { status: 'HISTORICAL', label: EVIDENCE_STATUS_LABELS.HISTORICAL, warning: false };
    case 'HYPOTHESIS':
      return { status: 'HYPOTHESIS', label: EVIDENCE_STATUS_LABELS.HYPOTHESIS, warning: true };
    case 'USER_HYPOTHESIS':
      return { status: 'HYPOTHESIS', label: 'Гипотеза читателя', warning: true };
    case 'AUTHOR_INTERPRETATION':
      return { status: 'INTERPRETATION', label: EVIDENCE_STATUS_LABELS.INTERPRETATION, warning: true };
    case 'SYSTEM_INTERPRETATION':
      return { status: 'INTERPRETATION', label: 'Интерпретация системы', warning: true };
    case 'SCIENTIFIC':
      return { status: 'SCIENTIFIC', label: EVIDENCE_STATUS_LABELS.SCIENTIFIC, warning: true };
    case 'MYTHOLOGICAL':
      return { status: 'MYTHOLOGICAL', label: EVIDENCE_STATUS_LABELS.MYTHOLOGICAL, warning: true };
    default:
      return null;
  }
}
