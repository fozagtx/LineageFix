export type SchemaColumn = {
  name: string
  data_type: string
  nullable: boolean
}

export function parseSchemaColumns(value: string): SchemaColumn[] {
  const parsed: unknown = JSON.parse(value)
  if (!Array.isArray(parsed)) throw new Error('Schema must be a JSON array.')
  return parsed.map((column, index) => {
    if (typeof column !== 'object' || column === null) throw new Error(`Column ${index + 1} must be an object.`)
    const candidate = column as Record<string, unknown>
    if (typeof candidate.name !== 'string' || candidate.name.length === 0) throw new Error(`Column ${index + 1} requires a name.`)
    if (typeof candidate.data_type !== 'string' || candidate.data_type.length === 0) throw new Error(`Column ${index + 1} requires a data_type.`)
    if (typeof candidate.nullable !== 'boolean') throw new Error(`Column ${index + 1} requires a boolean nullable value.`)
    return { name: candidate.name, data_type: candidate.data_type, nullable: candidate.nullable }
  })
}
