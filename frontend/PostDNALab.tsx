import { useState, useEffect, useCallback } from 'react'
import {
  Dna, FlaskConical, ArrowRight, Play, RotateCcw, CheckCircle2, XCircle,
  AlertTriangle, Code2, FileText, Eye, GripHorizontal, RefreshCw,
} from 'lucide-react'
import { cn } from '../lib/utils'

// ── YAML syntax highlight helper ──

function highlightYaml(src: string): string {
  return src
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/^(#.*)$/gm, '<span style="color:#6b7280">$1</span>')
    .replace(/^(\s*)([\w-]+)(:)/gm, '$1<span style="color:#93c5fd">$2</span>$3')
    .replace(/: "([^"]*)"/gm, ': <span style="color:#6ee7b7">"$1"</span>')
    .replace(/: (\d+(\.\d+)?)\s*$/gm, ': <span style="color:#f9a8d4">$1</span>')
    .replace(/: (true|false)\s*$/gm, ': <span style="color:#f9a8d4">$1</span>')
    .replace(/^(\s*)- /gm, '$1<span style="color:#fbbf24">- </span>')
    .replace(/(\{[^}]+\})/g, '<span style="color:#c4b5fd">$1</span>')
}

// ── types ──

interface AlignmentSpan {
  span: string; kind: string; lock: string
}
interface SlotData {
  value: string; alternatives: string[]; constraint: string
}
interface SentenceData {
  id: string; raw: string; template: string; role: string; hook_type: string; emotional_function?: string
  slots: Record<string, SlotData>
  align: Record<string, AlignmentSpan>
  echo_targets: string[]
}
interface DnaData {
  dna_id: string; topic: string
  sentences: SentenceData[]
  kind_registry?: Record<string, { label?: string; color?: string }>
  viral_drivers?: { ambiguity_gap: string; shock_contrast: string; comment_trigger: string; rhythm?: string; hook_type?: string }
  engine_and_fuel?: { engine: string; fuel_factors: Array<{ factor_name: string; concrete_value: string; implied_meaning: string; replace_risk: string }> }
  narrative_guardrails?: { perspective_mode: string; no_spoilers: boolean; style: string }
  relation_graph?: {
    coref_edges: Array<{ entity_name: string; slot_paths: string[] }>
    progression_edges: Array<{ from_sentence: string; to_sentence: string; function: string }>
    echo_edges: Array<{ source_sentence: string; target_sentence: string; description: string }>
  }
}
interface VariantData {
  index: number; text: string; errors: string[]; warnings: string[]; passed: boolean
}
interface LibraryItem {
  id: string; topic: string; sentence_count: number; file: string
}

// ── page ──

export default function PostDNALab() {
  const [step, setStep] = useState<'input' | 'deconstructing' | 'viewing' | 'generating'>('input')
  const [inputText, setInputText] = useState('')
  const [dna, setDna] = useState<DnaData | null>(null)
  const [yamlSource, setYamlSource] = useState('')
  const [library, setLibrary] = useState<LibraryItem[]>([])
  const [selectedDnaId, setSelectedDnaId] = useState('')
  const [variants, setVariants] = useState<VariantData[]>([])
  const [genCount, setGenCount] = useState(5)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [selectedSentence, setSelectedSentence] = useState<string>('S01')
  const [alignmentAllPassed, setAlignmentAllPassed] = useState(false)
  const [alignmentResults, setAlignmentResults] = useState<Array<{sentence_id: string; passed: boolean; detail: string}>>([])
  const [editingSlot, setEditingSlot] = useState<string | null>(null)

  // ── fetch helpers ──

  const fetchJson = useCallback(async (url: string, opts?: RequestInit) => {
    const r = await fetch(url, { credentials: 'same-origin', ...opts })
    if (!r.ok) {
      const t = await r.text()
      throw new Error(`${r.status}: ${t}`)
    }
    return r.json()
  }, [])

  // ── load library on mount + auto-open first template ──

  useEffect(() => {
    (async () => {
      try {
        const lib = await fetchJson('/api/post_dna/library')
        setLibrary(lib.templates || [])
        if (lib.templates?.length > 0) {
          const first = lib.templates[0]
          setSelectedDnaId(first.id)
          // 自动加载，打开页面立刻看到对齐视图
          setLoading(true)
          const data = await fetchJson(`/api/post_dna/library/${first.id}`)
          setDna(data.dna)
          setYamlSource(data.yaml_source || '')
          setAlignmentResults(data.alignment_results || [])
          setAlignmentAllPassed(data.alignment_all_passed)
          setStep('viewing')
          setLoading(false)
        }
      } catch { setLoading(false) }
    })()
  }, [fetchJson])

  // ── actions ──

  const handleDeconstruct = async () => {
    if (!inputText.trim()) return
    setLoading(true); setError(''); setStep('deconstructing')
    try {
      const data = await fetchJson('/api/post_dna/deconstruct', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: inputText.trim() }),
      })
      setDna(data.dna)
      setYamlSource(data.yaml_source || '')
      setAlignmentResults(data.alignment_results || [])
      setAlignmentAllPassed(!!data.alignment_all_passed)
      if (data.validation && !data.validation.passed) {
        setError('LLM 拆解结果未通过校验：' + (data.validation.errors || []).join('; '))
      }
      setStep('viewing')
    } catch (e: any) {
      setError(e.message)
      setStep('input')
    } finally { setLoading(false) }
  }

  const handleLoadFromLibrary = async (id: string) => {
    setLoading(true); setError('')
    try {
      const data = await fetchJson(`/api/post_dna/library/${id}`)
      setDna(data.dna)
      setYamlSource(data.yaml_source || '')
      setAlignmentResults(data.alignment_results || [])
      setAlignmentAllPassed(data.alignment_all_passed)
      setSelectedDnaId(id)
      setStep('viewing')
    } catch (e: any) { setError(e.message)
    } finally { setLoading(false) }
  }

  const handleGenerate = async () => {
    const id = dna?.dna_id || selectedDnaId
    if (!id) return
    setLoading(true); setStep('generating')
    try {
      const data = await fetchJson('/api/post_dna/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ dna_id: id, count: genCount }),
      })
      setVariants(data.variants || [])
    } catch (e: any) { setError(e.message)
    } finally { setLoading(false) }
  }

  const handleReset = () => {
    setInputText(''); setDna(null); setVariants([])
    setStep('input'); setError(''); setSelectedSentence('S01')
    setAlignmentResults([]); setAlignmentAllPassed(false)
  }

  // ── debounced regen on slot edit (just visual, no API) ──

  // ── render ──

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96">
        <RefreshCw className="w-6 h-6 animate-spin text-indigo-400" />
      </div>
    )
  }

  return (
    <div className="space-y-4 animate-fade-in">
      {/* ── Header ── */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold flex items-center gap-2">
            <Dna className="w-5 h-5 text-indigo-400" />
            Post DNA Lab
          </h1>
          <p className="text-sm text-zinc-500 mt-0.5">
            帖子 → 结构拆解 → 逐词对齐 → 变量配置 → 批量复刻
          </p>
        </div>
        <div className="flex items-center gap-2">
          {step !== 'input' && (
            <button onClick={handleReset} className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-md bg-zinc-900 hover:bg-zinc-800 text-zinc-400 border border-zinc-800">
              <RotateCcw className="w-3.5 h-3.5" /> 重置
            </button>
          )}
          <span className="flex items-center gap-1.5 text-xs text-zinc-600">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
            共指传播 / 短称派生 / 四道防线
          </span>
        </div>
      </div>

      {/* ── Pipeline stepper ── */}
      <StepsBar step={step} />

      {/* ── Error ── */}
      {error && (
        <div className="p-3 rounded-lg bg-red-950/50 border border-red-800/50 text-red-400 text-sm">{error}</div>
      )}

      {/* ═══ Step 1: Input ═══ */}
      {step === 'input' && (
        <InputPanel
          inputText={inputText}
          setInputText={setInputText}
          library={library}
          selectedDnaId={selectedDnaId}
          setSelectedDnaId={setSelectedDnaId}
          onDeconstruct={handleDeconstruct}
          onLoadLibrary={handleLoadFromLibrary}
        />
      )}

      {/* ═══ Step 2+: Viewing results ═══ */}
      {(step === 'viewing' || step === 'generating') && dna && (
        <ViewPanel
          dna={dna}
          yamlSource={yamlSource}
          selectedSentence={selectedSentence}
          setSelectedSentence={setSelectedSentence}
          alignmentResults={alignmentResults}
          alignmentAllPassed={alignmentAllPassed}
          variants={variants}
          genCount={genCount}
          setGenCount={setGenCount}
          onGenerate={handleGenerate}
          generating={step === 'generating'}
        />
      )}
    </div>
  )
}

// ═══════════════════════════════════════════════════════════════
// Sub-components
// ═══════════════════════════════════════════════════════════════

function StepsBar({ step }: { step: string }) {
  const steps = [
    { id: 'input', label: '输入帖子', icon: FileText },
    { id: 'deconstructing', label: '结构拆解', icon: Code2 },
    { id: 'viewing', label: '逐词对齐', icon: Eye },
    { id: 'generating', label: '批量复刻', icon: FlaskConical },
  ]
  const idx = steps.findIndex(s => s.id === step)
  return (
    <div className="flex items-center gap-1 p-4 bg-zinc-900/50 rounded-xl border border-zinc-800/50">
      {steps.map((s, i) => {
        const active = i <= idx
        const Icon = s.icon
        return (
          <div key={s.id} className="flex items-center gap-1 flex-1">
            <div className={cn(
              'flex items-center gap-2 px-3 py-2 rounded-lg text-sm flex-1',
              active ? 'bg-indigo-500/10 text-indigo-300 border border-indigo-500/30' : 'text-zinc-600',
            )}>
              <Icon className={cn('w-4 h-4', active && 'text-indigo-400')} />
              <span className="hidden sm:inline">{i + 1}. {s.label}</span>
            </div>
            {i < steps.length - 1 && <ArrowRight className="w-3 h-3 text-zinc-700 shrink-0" />}
          </div>
        )
      })}
    </div>
  )
}

function InputPanel({ inputText, setInputText, library, selectedDnaId, setSelectedDnaId, onDeconstruct, onLoadLibrary }: {
  inputText: string; setInputText: (s: string) => void
  library: LibraryItem[]; selectedDnaId: string; setSelectedDnaId: (s: string) => void
  onDeconstruct: () => void; onLoadLibrary: (id: string) => void
}) {
  const [deconConfig, setDeconConfig] = useState<{ model: string; system_prompt: string } | null>(null)

  useEffect(() => {
    fetch('/api/post_dna/deconstructor-config', { credentials: 'same-origin' })
      .then(r => r.json())
      .then(d => setDeconConfig(d))
      .catch(() => {})
  }, [])

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      {/* Left: paste input */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-zinc-300">📝 粘贴帖子原文</h2>
          <span className="text-xs text-zinc-600">{inputText.replace(/\s/g, '').length} 字</span>
        </div>
        <textarea
          value={inputText}
          onChange={e => setInputText(e.target.value)}
          placeholder="粘贴一条爆款帖子...&#10;&#10;例如：&#10;人可以后知后觉到什么程度&#10;朋友说女儿的舞蹈老师经常搭他顺风车..."
          className="w-full h-48 p-4 bg-zinc-950 border border-zinc-800 rounded-lg text-sm text-zinc-200 placeholder-zinc-700 resize-none focus:outline-none focus:border-indigo-500/50 font-mono leading-relaxed"
        />
        <button
          onClick={onDeconstruct}
          disabled={!inputText.trim()}
          className="w-full flex items-center justify-center gap-2 py-2.5 bg-indigo-600 hover:bg-indigo-500 disabled:bg-zinc-800 disabled:text-zinc-600 text-white rounded-lg text-sm font-medium transition-colors"
        >
          <Code2 className="w-4 h-4" /> 拆解为 DNA
        </button>
        {deconConfig && (
          <details className="text-xs">
            <summary className="text-zinc-600 cursor-pointer hover:text-zinc-400 select-none">
              ⚙️ 拆解器配置：模型 {deconConfig.model}
            </summary>
            <pre className="mt-2 p-3 bg-zinc-950 border border-zinc-800 rounded-lg text-[11px] text-zinc-500 whitespace-pre-wrap max-h-64 overflow-y-auto font-mono leading-relaxed">
{deconConfig.system_prompt}
            </pre>
          </details>
        )}
      </div>

      {/* Right: library */}
      <div className="space-y-3">
        <h2 className="text-sm font-semibold text-zinc-300">📚 已保存的 DNA 模板</h2>
        <div className="space-y-1 max-h-48 overflow-y-auto pr-1">
          {library.length === 0 && (
            <p className="text-xs text-zinc-600 p-4 text-center">暂无模板，请先拆解并保存</p>
          )}
          {library.map(item => (
            <button
              key={item.id}
              onClick={() => { setSelectedDnaId(item.id); onLoadLibrary(item.id) }}
              className={cn(
                'w-full text-left p-3 rounded-lg border transition-colors text-sm',
                selectedDnaId === item.id
                  ? 'bg-indigo-500/10 border-indigo-500/30 text-indigo-300'
                  : 'bg-zinc-950 border-zinc-800 text-zinc-400 hover:border-zinc-700',
              )}
            >
              <div className="font-medium truncate">{item.topic}</div>
              <div className="flex items-center gap-3 mt-1 text-xs text-zinc-600">
                <span>{item.sentence_count} 句</span>
                <span>{item.id}</span>
              </div>
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}

function ViewPanel({ dna, selectedSentence, setSelectedSentence, alignmentResults, alignmentAllPassed, variants, genCount, setGenCount, onGenerate, generating, yamlSource }: {
  dna: DnaData
  selectedSentence: string; setSelectedSentence: (s: string) => void
  alignmentResults: Array<{sentence_id: string; passed: boolean; detail: string}>
  alignmentAllPassed: boolean
  variants: VariantData[]
  genCount: number; setGenCount: (n: number) => void
  onGenerate: () => void; generating: boolean
  yamlSource: string
}) {
  return (
    <div className="space-y-4">
      {/* ── Meta info bar ── */}
      <MetaBar dna={dna} />

      {/* ═══ 全篇原帖（醒目）═══ */}
      <div className="p-4 bg-zinc-900/50 rounded-xl border border-zinc-700/50">
        <div className="flex items-center gap-2 mb-2">
          <FileText className="w-4 h-4 text-amber-400" />
          <span className="text-xs font-semibold text-amber-300 uppercase tracking-wider">原始帖子原文</span>
        </div>
        <div className="text-sm text-zinc-200 leading-relaxed font-serif">
          {dna.sentences.map((s, i) => (
            <span key={s.id}>
              {s.raw}
              {i < dna.sentences.length - 1 && <br />}
            </span>
          ))}
        </div>
      </div>

      {/* ═══ 全篇逐词对齐表（5句纵向排列，不上 tab）═══ */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-zinc-300">
            🔍 逐词对齐对照 <span className="text-zinc-600 font-normal">— 原帖每个字对应哪个变量</span>
          </h2>
          <span className={cn(
            'flex items-center gap-1 text-xs px-2 py-0.5 rounded',
            alignmentAllPassed ? 'bg-emerald-950/50 text-emerald-400' : 'bg-red-950/50 text-red-400'
          )}>
            {alignmentAllPassed ? <CheckCircle2 className="w-3 h-3" /> : <XCircle className="w-3 h-3" />}
            {alignmentAllPassed ? '5/5 还原一致' : '存在不一致'}
          </span>
        </div>

        {dna.sentences.map(s => (
          <FullAlignmentRow
            key={s.id}
            sentence={s}
            alignResult={alignmentResults.find(r => r.sentence_id === s.id)}
            kindRegistry={dna.kind_registry || {}}
          />
        ))}
      </div>

      {/* ── Right: DNA structure overview ── */}
      <DNAOverview dna={dna} selectedSentence={selectedSentence} />

      {/* ── Relation graph ── */}
      {dna.relation_graph && (
        <RelationGraphPanel graph={dna.relation_graph} sentences={dna.sentences} />
      )}

      {/* ── Generate panel ── */}
      <GeneratePanel
        genCount={genCount}
        setGenCount={setGenCount}
        onGenerate={onGenerate}
        generating={generating}
        variants={variants}
      />

      {/* YAML 源码 */}
      {yamlSource && (
        <details className="group" open>
          <summary className="text-sm font-semibold text-zinc-300 cursor-pointer hover:text-zinc-200 select-none flex items-center gap-2">
            <FileText className="w-4 h-4 text-amber-400" />
            YAML 配置源码
            <span className="text-[10px] text-zinc-600 font-normal">({yamlSource.split('\n').length} 行)</span>
          </summary>
          <div className="mt-3 p-4 bg-zinc-950 border border-zinc-800 rounded-lg overflow-x-auto">
            <pre className="text-xs leading-relaxed font-mono" style={{ color: '#b0b0b0' }}
              dangerouslySetInnerHTML={{ __html: highlightYaml(yamlSource) }}
            />
          </div>
        </details>
      )}
    </div>
  )
}

// ═════════════════════════════════════════════════════════
// Full Alignment Row: one sentence = raw + code + variable table
// ═════════════════════════════════════════════════════════

function FullAlignmentRow({ sentence, alignResult, kindRegistry }: {
  sentence: SentenceData
  alignResult?: { sentence_id: string; passed: boolean; detail: string }
  kindRegistry: Record<string, { label?: string; color?: string }>
}) {
  // 动态构建 label / color 映射（从 DNA 的 kind_registry 读取）
  const kindLabel: Record<string, string> = {}
  const kindColors: Record<string, string> = {}
  for (const [k, v] of Object.entries(kindRegistry)) {
    if (v.label) kindLabel[k] = v.label
    if (v.color) kindColors[k] = v.color
  }

  // Build colored raw text: split raw into segments matching align spans
  const alignEntries = Object.entries(sentence.align || {})
  const rawSegments: Array<{ text: string; variable?: string; kind?: string }> = []
  let remaining = sentence.raw
  // Sort by position in raw text
  const sorted = alignEntries
    .map(([varName, s]) => ({ varName, span: s.span, kind: s.kind, pos: sentence.raw.indexOf(s.span) }))
    .filter(a => a.pos >= 0)
    .sort((a, b) => a.pos - b.pos)

  let cursor = 0
  for (const a of sorted) {
    if (a.pos > cursor) {
      rawSegments.push({ text: remaining.slice(0, a.pos - cursor) })
      remaining = remaining.slice(a.pos - cursor)
      cursor = a.pos
    }
    rawSegments.push({ text: a.span, variable: a.varName, kind: a.kind })
    remaining = remaining.slice(a.span.length)
    cursor += a.span.length
  }
  if (remaining) rawSegments.push({ text: remaining })

  return (
    <div className="rounded-lg border border-zinc-800/50 overflow-hidden">
      {/* Header */}
      <div className="flex items-center gap-3 px-3 py-2 bg-zinc-900/70 border-b border-zinc-800/50">
        <span className="text-xs font-bold text-zinc-400">{sentence.id}</span>
        <span className="text-xs text-zinc-500">{sentence.role}</span>
        <span className="text-[10px] text-zinc-600">{sentence.hook_type}</span>
        {sentence.emotional_function && (
          <span className="text-[10px] text-rose-400/70">{sentence.emotional_function}</span>
        )}
        {alignResult && (
          <span className={cn('ml-auto text-[10px]', alignResult.passed ? 'text-emerald-400' : 'text-red-400')}>
            {alignResult.passed ? '✅' : '❌'}
          </span>
        )}
      </div>

      {/* 原文行 — 清晰可读的原始文本 */}
      <div className="px-4 py-3 bg-zinc-950 border-b border-zinc-800/30">
        <div className="text-[10px] text-zinc-600 mb-1.5 uppercase tracking-wider">原文</div>
        <div className="text-base text-zinc-100 leading-relaxed tracking-wide">
          {rawSegments.map((seg, i) => {
            if (seg.variable) {
              const colors = kindColors[seg.kind || ''] || 'bg-zinc-700/30 text-zinc-300'
              return (
                <span key={i} className={cn('rounded px-0.5', colors.replace(/border-\S+/g, ''))}>
                  {seg.text}
                </span>
              )
            }
            return <span key={i}>{seg.text}</span>
          })}
        </div>
      </div>

      {/* 变量对照行 — 每个变量名居中显示在对应文字下方 */}
      <div className="px-4 py-2 bg-zinc-900/50 border-b border-zinc-800/30">
        <div className="text-[10px] text-zinc-600 mb-1.5 uppercase tracking-wider">变量 ↕ 原文一字一对应</div>
        <div className="flex flex-wrap items-end gap-x-0 leading-none" style={{ lineHeight: '1.8' }}>
          {rawSegments.map((seg, i) => {
            if (seg.variable) {
              const colors = kindColors[seg.kind || ''] || 'bg-zinc-500/20 text-zinc-300 border-zinc-500/30'
              const label = kindLabel[seg.kind || ''] || ''
              return (
                <span key={i} className="inline-flex flex-col items-center mx-0.5" style={{ minWidth: seg.text.length * 14 + 4 }}>
                  <span className={cn(
                    'text-[11px] font-mono font-bold px-1.5 py-0.5 rounded border leading-tight whitespace-nowrap',
                    colors
                  )}>
                    {`{${seg.variable}}`}
                  </span>
                  {label && (
                    <span className="text-[8px] text-amber-400/60 mt-0.5 whitespace-nowrap">{label}</span>
                  )}
                </span>
              )
            }
            // 非变量文本：占位空格
            return (
              <span key={i} style={{ width: seg.text.length * 14 }}>
                {'\u00A0'}
              </span>
            )
          })}
        </div>
      </div>

      {/* 变量详情 — 可折叠，默认展开 */}
      <details className="px-4 py-2 bg-zinc-900/30 group" open>
        <summary className="text-[10px] text-zinc-500 cursor-pointer hover:text-zinc-400 uppercase tracking-wider select-none">
          变量详情 · 约束与备选
        </summary>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 mt-2">
          {Object.entries(sentence.align || {}).map(([varName, a]) => {
            const slot = sentence.slots?.[varName]
            const colors = kindColors[a.kind || ''] || 'bg-zinc-500/10 text-zinc-300'
            const label = kindLabel[a.kind || ''] || ''
            return (
              <div key={varName} className="flex items-start gap-2 text-xs p-2 rounded hover:bg-zinc-800/30 bg-zinc-950/50">
                <code className={cn('px-1.5 py-0.5 rounded text-[10px] font-mono shrink-0', colors)}>
                  {`{${varName}}`}
                </code>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-zinc-200 font-medium">"{a.span}"</span>
                    {label && (
                      <span className="text-[9px] text-amber-400/70 bg-amber-400/10 px-1 rounded">{label}</span>
                    )}
                  </div>
                  <div className="text-[10px] text-zinc-500 mt-0.5 leading-relaxed">{a.lock}</div>
                  {slot?.alternatives && slot.alternatives.length > 0 && (
                    <div className="flex items-center gap-1 mt-1 flex-wrap">
                      <span className="text-[9px] text-zinc-700">备选:</span>
                      {slot.alternatives.map((alt, j) => (
                        <span key={j} className="text-[9px] text-zinc-500 bg-zinc-800 px-1 rounded">{alt}</span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      </details>
    </div>
  )
}

// ═════════════════════════════════════════════════════════
// Alignment Table: raw ↔ code ↔ slots (保留旧的 tab 版本，给 InputPanel 用)
// ═════════════════════════════════════════════════════════

function AlignmentTable({ sentence, alignResult }: {
  sentence: SentenceData
  alignResult?: { sentence_id: string; passed: boolean; detail: string }
}) {
  return (
    <div className="space-y-3">
      {/* raw row */}
      <div className="p-3 bg-zinc-950 rounded-lg border border-zinc-800/50">
        <div className="text-[10px] text-zinc-600 mb-1 uppercase tracking-wider">原始文本 raw</div>
        <div className="text-sm text-zinc-200 font-mono leading-relaxed">{sentence.raw}</div>
      </div>

      {/* code row */}
      <div className="p-3 bg-indigo-950/20 rounded-lg border border-indigo-800/30">
        <div className="text-[10px] text-indigo-400 mb-1 uppercase tracking-wider">代码模板 code</div>
        <div className="text-sm font-mono leading-relaxed">
          {sentence.template.split(/(\{[^}]+\})/).map((part, i) => {
            if (part.startsWith('{') && part.endsWith('}')) {
              const varName = part.slice(1, -1)
              const span = sentence.align?.[varName]
              return (
                <span key={i} className="relative group">
                  <code className="bg-indigo-600/30 text-indigo-300 px-1 rounded text-xs cursor-help">
                    {part}
                  </code>
                  {span && <VarTooltip varName={varName} span={span} />}
                </span>
              )
            }
            return <span key={i} className="text-zinc-400">{part}</span>
          })}
        </div>
      </div>

      {/* align slots */}
      <div className="p-3 bg-zinc-900/50 rounded-lg border border-zinc-800/50">
        <div className="text-[10px] text-zinc-500 mb-2 uppercase tracking-wider">变量映射 align</div>
        <div className="space-y-1.5">
          {Object.entries(sentence.align || {}).map(([varName, s]) => (
            <div key={varName} className="flex items-start gap-3 text-xs py-1.5 px-2 rounded hover:bg-zinc-800/30 group">
              <code className="bg-indigo-600/20 text-indigo-300 px-1.5 py-0.5 rounded shrink-0 w-[90px] text-center font-mono">
                {`{${varName}}`}
              </code>
              <span className="text-emerald-400 font-medium shrink-0 w-[80px]">"{s.span}"</span>
              <span className="text-zinc-600 shrink-0 w-[80px] text-[10px]">[{s.kind}]</span>
              <span className="text-zinc-500 leading-relaxed flex-1 min-w-0">{s.lock}</span>
            </div>
          ))}
        </div>
      </div>

      {/* alignment verification */}
      {alignResult && (
        <div className={cn(
          'p-2 rounded text-xs flex items-center gap-2',
          alignResult.passed ? 'bg-emerald-950/30 text-emerald-400' : 'bg-red-950/30 text-red-400'
        )}>
          {alignResult.passed ? <CheckCircle2 className="w-3.5 h-3.5" /> : <XCircle className="w-3.5 h-3.5" />}
          {alignResult.detail}
        </div>
      )}
    </div>
  )
}

function VarTooltip({ varName, span }: { varName: string; span: AlignmentSpan }) {
  return (
    <div className="absolute -top-2 left-1/2 -translate-x-1/2 -translate-y-full hidden group-hover:block z-50">
      <div className="bg-zinc-800 border border-zinc-700 rounded-lg p-2 text-xs shadow-xl whitespace-nowrap">
        <div className="text-indigo-300 font-mono mb-1">{`{${varName}}`}</div>
        <div className="text-zinc-400"><span className="text-zinc-600">span:</span> "{span.span}"</div>
        <div className="text-zinc-400"><span className="text-zinc-600">kind:</span> {span.kind}</div>
        <div className="text-zinc-500 max-w-[200px] whitespace-normal">{span.lock}</div>
      </div>
    </div>
  )
}

// ═════════════════════════════════════════════════════════
// Meta bar
// ═════════════════════════════════════════════════════════

function MetaBar({ dna }: { dna: DnaData }) {
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2">
      <MetaChip label="DNA ID" value={dna.dna_id} />
      <MetaChip label="句子数" value={String(dna.sentences.length)} />
      <MetaChip label="引擎" value={dna.engine_and_fuel?.engine?.slice(0, 20) + '…' || '-'} />
      <MetaChip label="视角" value={dna.narrative_guardrails?.perspective_mode || '-'} />
      <MetaChip label="红线" value={dna.narrative_guardrails?.no_spoilers ? '不点明' : '-'} />
    </div>
  )
}

function MetaChip({ label, value }: { label: string; value: string }) {
  return (
    <div className="p-2.5 bg-zinc-900/50 rounded-lg border border-zinc-800/50">
      <div className="text-[10px] text-zinc-600 mb-0.5">{label}</div>
      <div className="text-xs text-zinc-300 font-mono truncate">{value}</div>
    </div>
  )
}

// ═════════════════════════════════════════════════════════
// DNA Overview (right panel)
// ═════════════════════════════════════════════════════════

function DNAOverview({ dna, selectedSentence }: { dna: DnaData; selectedSentence: string }) {
  return (
    <div className="space-y-3">
      <h2 className="text-sm font-semibold text-zinc-300">🧬 DNA 结构总览</h2>

      {/* Narrative arc */}
      <div className="p-3 bg-zinc-900/50 rounded-lg border border-zinc-800/50">
        <div className="text-[10px] text-zinc-500 mb-2 uppercase tracking-wider">叙事弧线</div>
        <div className="space-y-0.5">
          {dna.sentences.map((s, i) => (
            <div
              key={s.id}
              className={cn(
                'flex items-center gap-2 px-2 py-1 rounded text-xs transition-colors cursor-pointer',
                selectedSentence === s.id
                  ? 'bg-indigo-500/20 text-indigo-300 border border-indigo-500/30'
                  : 'text-zinc-400 hover:bg-zinc-800/50',
              )}
            >
              <span className={cn(
                'w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-bold shrink-0',
                selectedSentence === s.id ? 'bg-indigo-600 text-white' : 'bg-zinc-800 text-zinc-500'
              )}>{i + 1}</span>
              <span className="font-medium">{s.role}</span>
              <span className="text-zinc-600 text-[10px] ml-auto">{s.hook_type}</span>
            </div>
          ))}
        </div>
      </div>

      {/* Viral drivers */}
      {dna.viral_drivers && (
        <div className="p-3 bg-zinc-900/50 rounded-lg border border-zinc-800/50">
          <div className="text-[10px] text-zinc-500 mb-2 uppercase tracking-wider">爆款引擎三维</div>
          <div className="space-y-1.5">
            <DriverRow label="好奇缺口" value={dna.viral_drivers.ambiguity_gap} color="indigo" />
            <DriverRow label="反差震惊" value={dna.viral_drivers.shock_contrast} color="amber" />
            <DriverRow label="评论钩子" value={dna.viral_drivers.comment_trigger} color="emerald" />
          </div>
        </div>
      )}

      {/* Fuel factors */}
      {dna.engine_and_fuel?.fuel_factors && (
        <div className="p-3 bg-zinc-900/50 rounded-lg border border-zinc-800/50">
          <div className="text-[10px] text-zinc-500 mb-2 uppercase tracking-wider">燃料要素（不可打折）</div>
          <div className="space-y-1.5">
            {dna.engine_and_fuel.fuel_factors.map((f, i) => (
              <div key={i} className="text-xs">
                <div className="flex items-center gap-2">
                  <span className="text-zinc-300 font-medium">{f.factor_name}</span>
                  <code className="text-indigo-400 text-[11px]">{f.concrete_value}</code>
                </div>
                <div className="text-zinc-600 mt-0.5 pl-0">{f.implied_meaning}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

function DriverRow({ label, value, color }: { label: string; value: string; color: string }) {
  const colors: Record<string, string> = {
    indigo: 'bg-indigo-500/20 text-indigo-400',
    amber: 'bg-amber-500/20 text-amber-400',
    emerald: 'bg-emerald-500/20 text-emerald-400',
  }
  return (
    <div className="flex items-start gap-2 text-xs">
      <span className={cn('px-1.5 py-0.5 rounded text-[10px] font-medium shrink-0', colors[color] || colors.indigo)}>{label}</span>
      <span className="text-zinc-400 leading-relaxed">{value.slice(0, 80)}</span>
    </div>
  )
}

// ═════════════════════════════════════════════════════════
// Relation Graph
// ═════════════════════════════════════════════════════════

function RelationGraphPanel({ graph, sentences }: {
  graph: NonNullable<DnaData['relation_graph']>
  sentences: SentenceData[]
}) {
  return (
    <div className="p-3 bg-zinc-900/50 rounded-lg border border-zinc-800/50">
      <div className="text-[10px] text-zinc-500 mb-3 uppercase tracking-wider">关系图谱</div>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
        {/* Coref edges */}
        <div>
          <div className="text-[10px] text-indigo-400 mb-1.5 font-medium">共指绑定</div>
          <div className="space-y-1">
            {graph.coref_edges.map((e, i) => (
              <div key={i} className="text-xs bg-zinc-950 rounded p-1.5 border border-zinc-800/50">
                <div className="text-zinc-300 font-medium">{e.entity_name}</div>
                <div className="flex items-center gap-1 mt-0.5 flex-wrap">
                  {e.slot_paths.map((p, j) => (
                    <span key={j} className="flex items-center gap-0.5">
                      <code className="bg-indigo-600/20 text-indigo-300 px-1 rounded text-[10px]">{p}</code>
                      {j < e.slot_paths.length - 1 && <span className="text-zinc-700">=</span>}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Progression */}
        <div>
          <div className="text-[10px] text-amber-400 mb-1.5 font-medium">递进关系</div>
          <div className="space-y-1">
            {graph.progression_edges.map((e, i) => (
              <div key={i} className="text-xs bg-zinc-950 rounded p-1.5 border border-zinc-800/50">
                <div className="flex items-center gap-1">
                  <code className="text-zinc-400">{e.from_sentence}</code>
                  <span className="text-zinc-600">→</span>
                  <code className="text-zinc-400">{e.to_sentence}</code>
                </div>
                <div className="text-zinc-500 mt-0.5">{e.function}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Echo */}
        <div>
          <div className="text-[10px] text-emerald-400 mb-1.5 font-medium">前后呼应</div>
          <div className="space-y-1">
            {graph.echo_edges.map((e, i) => (
              <div key={i} className="text-xs bg-zinc-950 rounded p-1.5 border border-zinc-800/50">
                <div className="flex items-center gap-1">
                  <code className="text-zinc-400">{e.source_sentence}</code>
                  <span className="text-zinc-600">↩</span>
                  <code className="text-zinc-400">{e.target_sentence}</code>
                </div>
                <div className="text-zinc-500 mt-0.5">{e.description}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}

// ═════════════════════════════════════════════════════════
// Generate Panel
// ═════════════════════════════════════════════════════════

function GeneratePanel({ genCount, setGenCount, onGenerate, generating, variants }: {
  genCount: number; setGenCount: (n: number) => void
  onGenerate: () => void; generating: boolean
  variants: VariantData[]
}) {
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-4">
        <h2 className="text-sm font-semibold text-zinc-300">🚀 批量复刻</h2>
        <div className="flex items-center gap-2">
          <label className="text-xs text-zinc-500">数量</label>
          <input
            type="number"
            min={1} max={50}
            value={genCount}
            onChange={e => setGenCount(Math.min(50, Math.max(1, Number(e.target.value) || 1)))}
            className="w-16 px-2 py-1 bg-zinc-950 border border-zinc-800 rounded text-xs text-zinc-300 text-center"
          />
        </div>
        <button
          onClick={onGenerate}
          disabled={generating}
          className="flex items-center gap-2 px-4 py-1.5 bg-indigo-600 hover:bg-indigo-500 disabled:bg-zinc-800 text-white rounded-lg text-sm font-medium transition-colors"
        >
          {generating ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
          生成
        </button>
      </div>

      {/* Variant results */}
      {variants.length > 0 && (
        <div className="space-y-2">
          <div className="text-xs text-zinc-500">
            {variants.filter(v => v.passed).length}/{variants.length} 通过四道防线校验
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {variants.map(v => (
              <div
                key={v.index}
                className={cn(
                  'p-3 rounded-lg border text-sm leading-relaxed',
                  v.passed
                    ? 'bg-emerald-950/10 border-emerald-800/30 text-zinc-300'
                    : 'bg-red-950/10 border-red-800/30 text-zinc-400',
                )}
              >
                <div className="flex items-center justify-between mb-1.5">
                  <span className="text-xs text-zinc-600">#{v.index}</span>
                  <span className={cn(
                    'flex items-center gap-1 text-[10px]',
                    v.passed ? 'text-emerald-400' : 'text-red-400'
                  )}>
                    {v.passed ? <CheckCircle2 className="w-3 h-3" /> : <XCircle className="w-3 h-3" />}
                    {v.passed ? '通过' : v.errors.join(', ')}
                  </span>
                </div>
                {v.text.split('\n').map((line, i) => (
                  <p key={i} className="mb-0.5">{line}</p>
                ))}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}