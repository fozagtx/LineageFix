export const DECISIONS = ['safe', 'conflicted', 'needs_review', 'unsafe', 'no_repair'] as const
export type Decision = (typeof DECISIONS)[number]

export type Fact = {
  source: string
  label: string
  value: string
  status?: string
  confidence?: string | number
}

export type ArbitrationView = {
  decision: Decision | string
  reason: string
  blocked: boolean
  conflicts: string[]
  facts: Fact[]
}

const record = (value: unknown): Record<string, unknown> | undefined =>
  typeof value === 'object' && value !== null && !Array.isArray(value) ? value as Record<string, unknown> : undefined

const text = (value: unknown): string | undefined => {
  if (typeof value === 'string' && value.trim()) return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  return undefined
}

const factList = (value: unknown, fallbackSource: string): Fact[] => {
  if (!Array.isArray(value)) return []
  return value.flatMap((item, index) => {
    const itemRecord = record(item)
    if (!itemRecord) return []
    const source = text(itemRecord.source) ?? text(itemRecord.source_label) ?? fallbackSource
    const label = text(itemRecord.label) ?? text(itemRecord.name) ?? text(itemRecord.fact) ?? `Fact ${index + 1}`
    const factValue = text(itemRecord.value) ?? text(itemRecord.detail) ?? text(itemRecord.evidence)
    if (!factValue) return []
    return [{ source, label, value: factValue, status: text(itemRecord.status), confidence: text(itemRecord.confidence) }]
  })
}

export function normalizeArbitration(payload: unknown): ArbitrationView {
  const root = record(payload) ?? {}
  const repair = record(root.repair) ?? {}
  const arbitration = record(root.arbitration) ?? {}
  const decision = text(arbitration.decision) ?? text(repair.decision) ?? text(root.decision) ?? text(root.status) ?? 'needs_review'
  const reason = text(arbitration.reason) ?? text(repair.reason) ?? text(root.detail) ?? 'No decision reason was returned.'
  const rawConflicts = arbitration.conflicts ?? root.conflicts ?? repair.conflicts
  const conflicts = Array.isArray(rawConflicts)
    ? rawConflicts.map((item) => text(record(item)?.detail) ?? text(record(item)?.reason) ?? text(item)).filter((item): item is string => Boolean(item))
    : []
  const evidence = record(root.evidence) ?? {}
  const facts = [
    ...factList(arbitration.facts, 'Arbitrator'),
    ...factList(root.facts, 'Analysis'),
    ...factList(evidence.datahub ?? root.datahub_facts, 'DataHub'),
    ...factList(evidence.dbt ?? root.dbt_contract_facts, 'dbt contract'),
    ...factList(evidence.repository ?? root.repository_usage, 'Repository'),
  ]
  const blockedFlag = arbitration.automatic_repair_blocked ?? repair.blocked ?? root.automatic_repair_blocked
  const blocked = typeof blockedFlag === 'boolean'
    ? blockedFlag
    : decision !== 'safe' || conflicts.length > 0
  return { decision, reason, blocked, conflicts, facts }
}

export function parseOptionalFacts(value: string, label: string): unknown[] | undefined {
  if (!value.trim()) return undefined
  const parsed: unknown = JSON.parse(value)
  if (!Array.isArray(parsed)) throw new Error(`${label} must be a JSON array.`)
  return parsed
}
