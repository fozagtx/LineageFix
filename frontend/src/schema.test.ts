import { describe, expect, it } from 'vitest'
import { parseSchemaColumns } from './schema'

describe('parseSchemaColumns', () => {
  it('accepts a valid schema array', () => {
    expect(parseSchemaColumns('[{"name":"id","data_type":"integer","nullable":false}]')).toEqual([
      { name: 'id', data_type: 'integer', nullable: false },
    ])
  })

  it('rejects non-array JSON', () => {
    expect(() => parseSchemaColumns('{"name":"id"}')).toThrow('Schema must be a JSON array.')
  })

  it('rejects incomplete columns', () => {
    expect(() => parseSchemaColumns('[{"name":"id","data_type":"integer"}]')).toThrow('nullable')
  })
})
