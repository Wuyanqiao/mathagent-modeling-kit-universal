import { useState } from 'react'
import { Copy, Modal, Result, useModus } from './ui'
import { browse, Filter, queryKit, useCatalogue, useQuery, type Palette } from './figures'

export function parseColors(raw: string) {
  const values = raw.trim().split(/[,，\s]+/).map(c => c.toUpperCase())
  return values.length >= 2 && values.length <= 32 && values.every(c => /^#[A-F0-9]{6}$/.test(c))
    && new Set(values).size === values.length ? values : []
}

export function useStyle() {
  const { t, l } = useModus()
  const styles = useCatalogue('styles')
  const palettes = useCatalogue<Palette>('palettes')
  const [layout, setLayout] = useState(() => sessionStorage.getItem('studio.layout') || 'soft_grid')
  const [palette, setPalette] = useState(() => sessionStorage.getItem('studio.palette') || 'soft')
  const [raw, setRaw] = useState(() => sessionStorage.getItem('studio.colors') || '#146783 #D96033 #23866D #7559A1')
  const selected = palettes.value?.find(p => p.id === palette)
  const colors = palette === 'custom' ? parseColors(raw) : selected?.colors ?? []
  function persist() {
    sessionStorage.setItem('studio.layout', layout)
    sessionStorage.setItem('studio.palette', palette)
    sessionStorage.setItem('studio.colors', raw)
  }
  const controls = <>
    {styles.status || palettes.status}
    <div className="grid2">
      <label>{t('gallery.layouts')}<select value={layout} onChange={e => setLayout(e.target.value)}>
        {styles.value?.map(s => <option key={s.id} value={s.id}>{l(s.name, s.id.replaceAll('_', ' '))}</option>)}
      </select></label>
      <label>{t('gallery.palettes')}<select value={palette} onChange={e => setPalette(e.target.value)}>
        <option value="custom">{t('gallery.customPalette')}</option>
        {palettes.value?.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select></label>
    </div>
    {palette === 'custom' && <>
      <label>{t('gallery.customPalette')}<input spellCheck={false} value={raw} onChange={e => setRaw(e.target.value)} placeholder="#RRGGBB #RRGGBB"/></label>
      {!colors.length && <span className="error">{l('请输入 2–32 个不同的 #RRGGBB 色值，以空格或逗号分隔。', 'Enter 2–32 unique #RRGGBB colors, separated by spaces or commas.')}</span>}
    </>}
    <Swatches colors={colors}/>
  </>
  return { layout, colors, controls, palette, setPalette, palettes, persist, selected }
}

function Swatches({ colors }: { colors: string[] }) {
  return <span className="fig-swatches">{colors.map((color, i) =>
    <span key={i} style={{ backgroundColor: color }} title={color}/>)}</span>
}

type Audit = {
  warnings: string[]
  palette_audit: {
    contrast: { review: unknown[]; minimum: number }
    grayscale: { review_count: number }
    color_vision: { review_count: number }
  }
}

export function StyleSample({ layout, colors, palette }: { layout: string; colors: string[]; palette: string }) {
  const { t, l } = useModus()
  const [design, setDesign] = useState('trajectory')
  const lang = l('zh', 'en')
  const designs = useCatalogue('designs')
  const options = palette === 'custom' ? { colors } : { palette }
  const preferences = { figure_style: layout, figure_language: lang, figure_palette: palette,
    ...(palette === 'custom' && { figure_colors: colors }) }
  const audit = useQuery(JSON.stringify(options), () => queryKit<Audit>('inspect_visual', options), 130)
  const sample = useQuery(JSON.stringify([design, preferences]), () => queryKit('figure_studio', {
    action: 'sample', payload: { design, preferences }, include_images: true,
  }), 350)
  const report = audit.value?.data.palette_audit
  return <>
    <div className="row"><h3>{l('模拟数据样图', 'Synthetic preview')}</h3>
      <select aria-label={l('样图类型', 'Sample type')} value={design} onChange={e => setDesign(e.target.value)}>
        {designs.value?.map(d => <option key={d.id} value={d.id}>{l(d.name, d.id)}</option>)}
      </select>
    </div>
    {designs.status || sample.status || <img className="fig-preview" alt={design} src={sample.value?.images[0]}/>}
    <h3>{t('gallery.colorAudit')}</h3>
    {audit.status || report && <>
      <div className="row">{[
        ['WCAG ≥ ' + report.contrast.minimum + '∶1', report.contrast.review.length],
        [l('色觉', 'Color vision'), report.color_vision.review_count],
        [l('灰度', 'Grayscale'), report.grayscale.review_count],
      ].map(([label, count]) => <span className={'badge ' + (count ? '' : 'success')} key={label}>{label} · {count} {l('项需检查', 'to review')}</span>)}</div>
      {audit.value?.data.warnings.map(warning => <div key={warning} className="muted">{warning}</div>)}
      <details><summary>{t('common.details')}</summary>{audit.value && <Result result={audit.value.result}/>}</details>
    </>}
  </>
}

function Guide({ section, close }: { section: string; close: () => void }) {
  const { t } = useModus()
  const { value, status } = useQuery(section, () => browse(section, { include_images: true }))
  const title = t(section === 'styles' ? 'gallery.layouts' : 'gallery.palettes')
  return <Modal title={title} wide onClose={close}>
    {status || <img className="fig-preview" src={value?.images[0]} alt={title}/>}
  </Modal>
}

function CnsDetails({ palette }: { palette: string }) {
  const { value, status } = useQuery(palette, () => queryKit<{ palette: { roles: Record<string, string | string[]>; source_id: string } }>(
    'get_cns_palette', { palette_id: palette }))
  return status || <div className="stack">
    <small>{value?.data.palette.source_id}</small>
    {Object.entries(value?.data.palette.roles ?? {}).map(([role, colors]) =>
      <div key={role} className="row"><span>{role}</span><Swatches colors={Array.isArray(colors) ? colors : [colors]}/></div>)}
  </div>
}

export function Palettes() {
  const { t, l, studio } = useModus()
  const { selected, layout, colors, controls, palette, setPalette, palettes, persist } = useStyle()
  const [category, filter] = useState('')
  const [guide, open] = useState('')
  return <div className="grid2 fig-panels">
    <div className="stack card">
      <div className="row"><h2>{t('gallery.layouts')} · {t('gallery.palettes')}</h2>
        <button onClick={() => open('styles')}>{l('版式总览', 'Style guide')}</button>
        <button onClick={() => open('palettes')}>{l('色卡总览', 'Palette guide')}</button>
      </div>
      {controls}
      {!!colors.length && <>
        <div className="row"><code className="fig-colors">{colors.join(' ')}</code><Copy text={colors.join(' ')}/></div>
        {selected?.category === 'cns' && <CnsDetails palette={palette}/>}
        <button className="primary" onClick={() => { persist(); studio() }}>{t('gallery.try')}</button>
        <StyleSample layout={layout} colors={colors} palette={palette}/>
      </>}
      {guide && <Guide section={guide} close={() => open('')}/>}
    </div>
    <div className="stack">
      <div className="row">
        <Filter label={t('common.all') + ' · ' + (palettes.value?.length ?? '')} value={category} change={filter}
          options={[{ id: 'builtin', name: l('内置色卡', 'Built-in') }, { id: 'cns', name: 'CNS' }]}/>
        <button onClick={() => setPalette('custom')}>{t('gallery.customPalette')}</button>
      </div>
      <div className="fig-palette-grid">
        {palettes.value?.filter(p => !category || p.category === category).map(p =>
          <button key={p.id} aria-pressed={palette === p.id} className="card fig-palette" onClick={() => setPalette(p.id)}>
            <Swatches colors={p.colors}/><span>{p.name}</span>
          </button>)}
      </div>
    </div>
  </div>
}
