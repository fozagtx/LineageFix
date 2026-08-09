import { describe, expect, it } from 'vitest'
import { normalizeArbitration, parseOptionalFacts } from './arbitration'

describe('normalizeArbitration', () => {
  it('preserves source labels, confidence, status, and conflicts', () => {
    const result = normalizeArbitration({
      arbitration: { decision: 'conflicted', reason: 'Contract and usage disagree.', conflicts: ['dbt allows removal', 'repository still uses column'] },
      evidence: { datahub: [{ label: 'Lineage', value: 'two consumers', source_label: 'DataHub live', confidence: 0.9, status: 'verified' }] },
    })
    expect(result).toMatchObject({ decision: 'conflicted', blocked: true, conflicts: ['dbt allows removal', 'repository still uses column'] })
    expect(result.facts[0]).toEqual({ source: 'DataHub live', label: 'Lineage', value: 'two consumers', confidence: '0.9', status: 'verified' })
  })

  it('handles a sparse legacy response without throwing', () => {
    expect(normalizeArbitration({ status: 'needs_review' })).toMatchObject({ decision: 'needs_review', blocked: true, facts: [] })
  })
})

describe('parseOptionalFacts', () => {
  it('omits blank input and validates supplied arrays', () => {
    expect(parseOptionalFacts('', 'Facts')).toBeUndefined()
    expect(parseOptionalFacts('[{"value":"real"}]', 'Facts')).toEqual([{ value: 'real' }])
    expect(() => parseOptionalFacts('{}', 'Facts')).toThrow('Facts must be a JSON array.')
  })
})
