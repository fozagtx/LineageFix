import { useEffect, useState } from 'react'
import { Activity, ArrowRight, CircleAlert, Database, FileSearch, GitPullRequest, RefreshCw, ShieldAlert, Sparkles, Scale } from 'lucide-react'
import { parseSchemaColumns } from './schema'
import { normalizeArbitration, parseOptionalFacts, type ArbitrationView } from './arbitration'
import './styles.css'

type Readiness = { ready: boolean; detail: string }
type ReadinessResponse = { status: string; datahub?: Readiness; github?: Readiness; dbt?: Readiness; [key: string]: unknown }
type Change = { column: string; kind: string; severity: string; old_type?: string; new_type?: string }
type Analysis = { status: string; detail?: string; diff?: { dataset_urn?: string; changes?: Change[] }; impact?: { downstream_urns?: string[]; truncated?: boolean }; repair?: Record<string, unknown>; [key: string]: unknown }
type Collection = { status: string; dataset_name?: string; dbt_contracts?: unknown[]; repository_usages?: unknown[]; notes?: string[]; detail?: string }
type Theme = 'glass-light' | 'default-light' | 'brutalism-light' | 'mouve-light'
const API_URL = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000'

async function getReadiness(): Promise<ReadinessResponse> { const response = await fetch(`${API_URL}/readiness`); if (!response.ok) throw new Error(`Readiness request failed with ${response.status}`); return response.json() }
async function postCollect(datasetUrn: string): Promise<Collection> { const response = await fetch(`${API_URL}/collect`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ dataset_urn: datasetUrn }) }); if (!response.ok) throw new Error(`Collection request failed with ${response.status}`); return response.json() }
function StatusPill({ ready, children }: { ready: boolean; children: React.ReactNode }) { return <span className={`status-pill ${ready ? 'ready' : 'blocked'}`}><span className="status-dot" />{children}</span> }

function App() {
  const [theme, setTheme] = useState<Theme>('glass-light'), [datasetUrn, setDatasetUrn] = useState(''), [beforeJson, setBeforeJson] = useState(''), [afterJson, setAfterJson] = useState('')
  const [dbtFacts, setDbtFacts] = useState(''), [repositoryUsage, setRepositoryUsage] = useState('')
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null), [analysis, setAnalysis] = useState<Analysis | null>(null), [arbitration, setArbitration] = useState<ArbitrationView | null>(null), [loading, setLoading] = useState(false), [error, setError] = useState('')
  const [collection, setCollection] = useState<Collection | null>(null), [collecting, setCollecting] = useState(false)
  useEffect(() => { document.documentElement.dataset.theme = theme }, [theme])
  const refresh = async () => { setError(''); try { setReadiness(await getReadiness()) } catch (err) { setError(err instanceof Error ? err.message : 'Could not reach the backend.') } }
  const collectEvidence = async () => {
    setCollecting(true); setError(''); setCollection(null)
    try {
      const result = await postCollect(datasetUrn)
      setCollection(result)
      if (result.status === 'collected') { setDbtFacts(JSON.stringify(result.dbt_contracts ?? [], null, 2)); setRepositoryUsage(JSON.stringify(result.repository_usages ?? [], null, 2)) }
    } catch (err) { setError(err instanceof Error ? err.message : 'Could not collect dbt evidence.') } finally { setCollecting(false) }
  }
  const runAnalysis = async () => {
    setLoading(true); setError(''); setAnalysis(null); setArbitration(null)
    try {
      const body: Record<string, unknown> = { before: { dataset_urn: datasetUrn, columns: parseSchemaColumns(beforeJson) }, after: { dataset_urn: datasetUrn, columns: parseSchemaColumns(afterJson) }, max_downstream_nodes: 100 }
      const optional = [['dbt_contracts', dbtFacts, 'dbt contract facts'], ['repository_usages', repositoryUsage, 'repository usage']] as const
      for (const [key, value, label] of optional) { const parsed = parseOptionalFacts(value, label); if (parsed) body[key] = parsed }
      const response = await fetch(`${API_URL}/analyze`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      if (!response.ok) throw new Error(`Analysis request failed with ${response.status}`)
      const result = await response.json() as Analysis; setAnalysis(result); setArbitration(normalizeArbitration(result))
    } catch (err) { setError(err instanceof Error ? err.message : 'Could not run analysis.') } finally { setLoading(false) }
  }
  const configured = readiness?.status === 'ready', hasInput = Boolean(datasetUrn && beforeJson && afterJson), changes = analysis?.diff?.changes ?? [], downstream = analysis?.impact?.downstream_urns ?? []
  const decision = arbitration?.decision ?? analysis?.status ?? 'Pending'
  const datahubDetail = readiness?.datahub?.detail ?? 'DataHub readiness has not been checked.'
  const githubDetail = readiness?.github?.detail ?? 'Repository connector status is unavailable.'
  const dbtReadyDetail = readiness?.dbt?.detail ?? 'Set LINEAGEFIX_DBT_PROJECT_DIR to collect dbt evidence automatically.'
  return <div className="app-shell">
    <header className="topbar glass-surface"><div className="brand"><span className="brand-mark">LF</span><div><strong>LineageFix</strong><span>Change-contract arbitration</span></div></div><div className="topbar-actions"><StatusPill ready={Boolean(configured)}>Backend {readiness ? readiness.status : 'unknown'}</StatusPill><label className="theme-control" htmlFor="theme-select">Theme<select id="theme-select" value={theme} onChange={(event) => setTheme(event.target.value as Theme)}><option value="glass-light">Glass</option><option value="default-light">Default</option><option value="brutalism-light">Brutalism</option><option value="mouve-light">Mouve</option></select></label><button className="icon-button" onClick={refresh} aria-label="Refresh readiness"><RefreshCw size={17} /></button></div></header>
    <main className="main-content"><section className="intro"><div><p className="eyebrow">LINEAGE REVIEW WORKSPACE</p><h1>Arbitrate a change before it reaches production.</h1><p className="lede">LineageFix compares schema intent with DataHub, dbt contract, and repository evidence. A repair is proposed only when the change contract is supported.</p></div><button className="primary-button" onClick={runAnalysis} disabled={loading || !hasInput}>{loading ? 'Reviewing change…' : 'Run arbitration'}<ArrowRight size={17} /></button></section>
      <section className="action-grid"><ActionCard icon={<Database size={19} />} label="01 / Contract" value={analysis ? `${changes.length} classified` : 'Waiting for input'} detail="Reads the submitted before and after schemas." /><ActionCard icon={<Scale size={19} />} label="02 / Evidence" value={downstream.length ? `${downstream.length} assets` : 'Needs sources'} detail="Cross-checks DataHub, dbt, and repository usage." /><ActionCard icon={<GitPullRequest size={19} />} label="03 / Decision" value={String(decision)} detail="Blocks automatic repair when evidence conflicts." /></section>
      {error && <div className="alert error glass-surface"><CircleAlert size={18} /><div><strong>Request stopped</strong><p>{error}</p></div></div>}
      <section className="gate-card glass-surface"><div className="status-icon"><ShieldAlert size={18} /></div><div className="gate-copy"><p className="panel-label">Current gate</p><strong>{configured ? 'Connections ready for arbitration' : 'Connect real services before arbitration'}</strong><p>{datahubDetail} {githubDetail}</p></div><button className="secondary-button" onClick={refresh}><RefreshCw size={15} />Check readiness</button></section>
      <section className="panel glass-surface input-panel"><PanelHeading label="Live input" title="Change contract and evidence" /><label htmlFor="dataset-urn">Dataset URN</label><input id="dataset-urn" value={datasetUrn} onChange={(event) => setDatasetUrn(event.target.value)} placeholder="urn:li:dataset:(...)" /><div className="input-grid"><JsonInput id="before-schema" label="Before, JSON array" value={beforeJson} onChange={setBeforeJson} placeholder='[{"name":"customer_id","data_type":"integer","nullable":false}]' /><JsonInput id="after-schema" label="After, JSON array" value={afterJson} onChange={setAfterJson} placeholder='[{"name":"customer_id","data_type":"bigint","nullable":false}]' /></div><div className="evidence-toolbar"><button className="secondary-button" onClick={collectEvidence} disabled={collecting || !datasetUrn}><FileSearch size={15} />{collecting ? 'Reading dbt project…' : 'Collect from dbt project'}</button><span>{dbtReadyDetail}</span></div>{collection && <CollectionSummary collection={collection} />}<div className="input-grid evidence-inputs"><JsonInput id="dbt-facts" label="dbt contract facts, optional" value={dbtFacts} onChange={setDbtFacts} placeholder='[{"model":"analytics.orders","column":"order_total_cents","expected_type":"integer","enforced":true}]' /><JsonInput id="repository-usage" label="Repository usage, optional" value={repositoryUsage} onChange={setRepositoryUsage} placeholder='[{"file_path":"models/order_totals.sql","model":"analytics.orders","column":"order_total_cents","reference_count":1}]' /></div></section>
      <section className="workspace-grid"><div className="panel glass-surface"><PanelHeading label="Contract diff" title={analysis?.diff?.dataset_urn || 'Awaiting live analysis'} />{analysis ? <div className="change-list">{changes.length ? changes.map((change) => <div className="change-row" key={`${change.column}-${change.kind}`}><span className={`change-kind ${change.severity}`}>{change.severity}</span><code>{change.column}</code><span>{change.kind.replaceAll('_', ' ')}</span>{change.old_type && <span>{change.old_type} → {change.new_type}</span>}</div>) : <EmptyState icon={<Sparkles size={22} />} title="No schema changes" detail="The submitted schemas have no classified differences." />}</div> : <EmptyState icon={<ShieldAlert size={22} />} title="No contract evidence" detail="Submit real before and after schemas to see a deterministic diff." />}</div><div className="panel glass-surface impact-panel"><PanelHeading label="Repository and lineage" title={analysis?.impact ? `${downstream.length} assets found` : 'Awaiting live analysis'} />{analysis?.impact ? <div className="asset-list">{downstream.map((urn) => <div className="asset-row" key={urn}><Activity size={16} /><span>{urn}</span></div>)}</div> : <EmptyState icon={<Database size={22} />} title="No lineage loaded" detail="A configured DataHub connection is required to show affected assets." />}</div></section>
      {analysis && arbitration ? <DecisionPanel arbitration={arbitration} /> : <section className="empty-run glass-surface"><p>Run arbitration to populate the evidence trail.</p><span>No impact, validation, or pull request data is generated ahead of a live request.</span></section>}
    </main></div>
}
function JsonInput({ id, label, value, onChange, placeholder }: { id: string; label: string; value: string; onChange: (value: string) => void; placeholder: string }) { return <div><label htmlFor={id}>{label}</label><textarea id={id} value={value} onChange={(event) => onChange(event.target.value)} placeholder={placeholder} /></div> }
function DecisionPanel({ arbitration }: { arbitration: ArbitrationView }) { const tone = arbitration.decision === 'safe' ? 'safe' : 'blocked'; return <section className="panel glass-surface result-panel"><PanelHeading label="Arbitration decision" title={arbitration.decision} /><div className="decision-copy"><span className={`decision-badge ${tone}`}>{arbitration.decision}</span><div><p>{arbitration.reason}</p>{arbitration.blocked && <div className="blocked-callout"><ShieldAlert size={16} /><strong>Automatic repair blocked</strong><span>{arbitration.conflicts.length ? `Sources disagree: ${arbitration.conflicts.join(' ')}` : 'The returned evidence does not support an automatic repair.'}</span></div>}</div></div>{arbitration.facts.length > 0 && <div className="fact-grid">{arbitration.facts.map((fact, index) => <div className="fact-card" key={`${fact.source}-${fact.label}-${index}`}><div className="fact-meta"><span>{fact.source}</span>{fact.confidence && <small>confidence {fact.confidence}</small>}</div><strong>{fact.label}</strong><p>{fact.value}</p>{fact.status && <em>{fact.status}</em>}</div>)}</div>}</section> }
function CollectionSummary({ collection }: { collection: Collection }) {
  const ready = collection.status === 'collected'
  const contracts = collection.dbt_contracts?.length ?? 0, usages = collection.repository_usages?.length ?? 0
  return <div className={`collection-summary ${ready ? 'ready' : 'blocked'}`}>
    <div className="collection-head"><FileSearch size={15} /><strong>{ready ? `${collection.dataset_name}: ${contracts} contract, ${usages} usage facts` : 'No dbt evidence collected'}</strong></div>
    {collection.detail && <p>{collection.detail}</p>}
    {collection.notes && collection.notes.length > 0 && <ul>{collection.notes.map((note) => <li key={note}>{note}</li>)}</ul>}
  </div>
}
function ActionCard({ icon, label, value, detail }: { icon: React.ReactNode; label: string; value: string; detail: string }) { return <article className="action-card glass-surface"><div className="action-icon">{icon}</div><p className="panel-label">{label}</p><strong>{value}</strong><span>{detail}</span></article> }
function PanelHeading({ label, title }: { label: string; title: string }) { return <div className="panel-heading"><div><p className="panel-label">{label}</p><h2>{title}</h2></div></div> }
function EmptyState({ icon, title, detail }: { icon: React.ReactNode; title: string; detail: string }) { return <div className="empty-state"><div className="empty-icon">{icon}</div><strong>{title}</strong><p>{detail}</p></div> }
export default App
