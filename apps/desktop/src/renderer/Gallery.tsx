import { useState } from 'react'
import { Boxes, ChartNoAxesCombined, Code2, FunctionSquare, Images, Palette as PaletteIcon, Send, Sparkles, WandSparkles } from 'lucide-react'
import { Copy, Markdown, Modal, Result, useModus } from './ui'
import { Filter, queryKit, SearchBox, useCatalogue, useQuery, useShelf, type Recipe } from './figures'
import { Palettes } from './Palettes'
import { Templates, References, TemplateDetail, type Template } from './Templates'
import { Methods } from './Methods'
import './figures.css'

const tabs = [
  ['gallery.recipes', ChartNoAxesCombined, Recipes],
  ['gallery.palettes', PaletteIcon, Palettes],
  ['gallery.templates', Boxes, Templates],
  ['gallery.references', Images, References],
  ['gallery.methods', FunctionSquare, Methods],
] as const

export function Gallery() {
  const [tab, setTab] = useState(0)
  const [planning, plan] = useState(false)
  const { t, l, studio } = useModus()
  const Panel = tabs[tab]![2]
  return <div className="page figures">
    <div className="row fig-heading"><h1>{t('nav.gallery')}</h1>
      <div className="row">
        <button onClick={() => plan(true)}><Sparkles size={16}/>{l('按任务选图','Plan figures')}</button>
        <button className="primary" onClick={() => studio()}><WandSparkles size={16}/>{t('gallery.studio')}</button>
      </div>
    </div>
    <div className="tabs">{tabs.map(([key, Icon], i) =>
      <button key={key} className={tab === i ? 'active' : ''} aria-pressed={tab === i} onClick={() => setTab(i)}>
        <Icon size={16}/>{key === 'gallery.palettes' && t('gallery.layouts') + ' · '}{t(key)}
      </button>)}</div>
    <Panel/>
    {planning && <Planner close={() => plan(false)}/>}
  </div>
}

interface FigurePlan {
  triplet_blueprint: { roles: Record<string, string>; manifest_hint: string }
  recommended_palette?: { id:string; colors:string[] }
  recipes: (Recipe & { recipe:string })[]
  diagram_templates: Template[]
}
const planTools = ['plan_figure_pack','search_figure_recipes','search_figure_templates'] as const

function Planner({ close }: { close: () => void }) {
  const { t, l, compose, workspace } = useModus()
  const [goal, setGoal] = useState('')
  const [request, submit] = useState<{ mode: number; query: string }>()
  const [recipe, selectRecipe] = useState<Recipe>()
  const [template, selectTemplate] = useState<Template>()
  const palettes = useCatalogue('diagram_palettes')
  const { value, status } = useQuery(JSON.stringify(request) || '', async () => {
    if (!request) return
    const { mode, query } = request
    if (mode === 1) {
      const { data } = await queryKit<{items: FigurePlan['recipes']}>('search_figure_recipes', { query, limit:20, code_only:true }, workspace)
      return { recipes:data.items, templates:[] }
    }
    if (mode === 2) {
      const { data } = await queryKit<{items: Template[]}>('search_figure_templates', { query, limit:20 }, workspace)
      return { recipes:[], templates:data.items }
    }
    const { data, result } = await queryKit<FigurePlan>('plan_figure_pack', { query, include_contact_sheet:false }, workspace)
    return { recipes:data.recipes, templates:data.diagram_templates, plan:data, result }
  })
  const labels = [l('规划图组','Plan a figure set'),t('gallery.recipes'),t('gallery.templates')]
  return <Modal title={l('按任务选图','Plan figures')} wide onClose={close}>
    <div className="stack">
      <label>{l('任务目标或关键词','Goal or keywords')}
        <textarea rows={2} value={goal} onChange={e => setGoal(e.target.value)}
          placeholder={l('多目标路径优化、碳排放、灵敏度','Multi-objective routing, emissions, sensitivity')}/>
      </label>
      <div className="row">{planTools.map((id, mode) =>
        <button key={id} disabled={!goal.trim()} className={mode === (request?.mode ?? 0) ? 'primary' : ''}
          onClick={() => submit({ mode, query:goal.trim() })}>{labels[mode]}</button>)}</div>
      {request && status}
      {value && request && <>
        <h3>{request.query}</h3>
        {value.plan && <>
          {Object.entries(value.plan.triplet_blueprint.roles).map(([role, note]) =>
            <div key={role} className="row"><span className="badge">{role}</span>{note}</div>)}
          <p className="muted">{value.plan.triplet_blueprint.manifest_hint}</p>
          {value.plan.recommended_palette && <div className="row">{value.plan.recommended_palette.id}
            <span className="fig-swatches">{value.plan.recommended_palette.colors.map(color =>
              <span key={color} style={{ backgroundColor: color }} title={color}/>)}</span>
          </div>}
        </>}
        {!value.templates.length && !value.recipes.length && t('common.noResults')}
        <div className="grid2">
          {value.recipes.map(row => <button className="card fig-item" key={row.recipe} onClick={() => selectRecipe({ ...row, id:row.recipe })}>
            <strong>{row.recipe} · {l(row.name,row.en)}</strong><span>{row.when}</span><small>{row.needs}</small>
          </button>)}
          {value.templates.map(row => <button className="card fig-item" key={row.id} onClick={() => selectTemplate(row)}>
            <strong>{l(row.name,row.id)}</strong><span>{row.use}</span>
          </button>)}
        </div>
        {value.result && <details><summary>{t('common.details')}</summary><Result result={value.result}/></details>}
      </>}
      {recipe && <RecipeDetail recipe={recipe} close={() => selectRecipe(undefined)}
        send={() => compose([request?.query, 'get_figure_recipe',recipe.id,recipe.name,recipe.needs].join('\n'))}/>}
      {template && <TemplateDetail item={template} initial="ink" palettes={palettes.value ?? []} close={() => selectTemplate(undefined)}/>}
    </div>
  </Modal>
}

const goals: Record<string,string> = {
  '比大小': 'Compare', '看分布': 'Distribution', '看关系': 'Relationship', '看分群': 'Clusters',
  '看趋势': 'Trend', '看构成': 'Composition', '看地理': 'Geography', '看模型效果': 'Performance',
  '看效应和检验': 'Effects & tests', '其他': 'Other',
}

function Recipes() {
  const { t, l, studio, compose } = useModus()
  const [query, search] = useState('')
  const [fit, setFit] = useState('')
  const [group, setGroup] = useState('')
  const [selected, select] = useState<Recipe>()
  const purposes = useCatalogue('purposes')
  const groups = useCatalogue('groups')
  const { pager, items, thumbs } = useShelf<Recipe>('recipes', { query: query.trim(), fit, group })
  function send(recipe: Recipe) {
    compose(l('请用 get_figure_recipe 获取以下配方，根据实际数据核对条件后绘图', 'Use get_figure_recipe to adapt the following chart to the actual data after checking its requirements') +
      ' · ' + recipe.id + ' · ' + recipe.name + ' / ' + recipe.en + '\n' + recipe.needs + '\n' + recipe.when)
  }
  return <div className="stack">
    <div className="row fig-controls">
      <SearchBox value={query} change={search} label={l('搜索配方、中英文关键词或编号', 'Search recipes, keywords or ID')}/>
      <Filter value={fit} change={setFit} label={t('gallery.purpose') + (purposes.value ? ' · ' + purposes.value.length : '')}
        options={purposes.value?.map(item => ({ ...item, name: l(item.name, goals[item.id] ?? item.name) })) ?? []}/>
      <Filter value={group} change={setGroup} label={t('gallery.groups') + (groups.value ? ' · ' + groups.value.length : '')}
        options={groups.value?.map(item => ({ ...item, name: l(item.name, item.id.replaceAll('_', ' ')) })) ?? []}/>
      {pager}
    </div>
    {purposes.status || groups.status}
    <div className="fig-shelf">{items.map(recipe =>
      <article className="card fig-tile" key={recipe.id}>
        <button className="fig-thumb" onClick={() => select(recipe)} aria-label={recipe.name + ' · ' + recipe.en}>
          {thumbs?.get(recipe.id) ? <img src={thumbs.get(recipe.id)} alt=""/> : <Code2/>}
        </button>
        <div className="fig-content">
          <div className="row"><span className="badge">{l(recipe.fit, goals[recipe.fit] ?? recipe.fit)}</span><small className="muted">{recipe.id}</small></div>
          <h3>{l(recipe.name, recipe.en || recipe.name)}</h3>
          <p className="fig-summary" title={recipe.when}>{recipe.when}</p>
          <div className="row">
            <button onClick={() => select(recipe)}><Code2 size={15}/>{t('gallery.code')}</button>
            <button className="icon" onClick={() => studio(recipe.id)} aria-label={t('gallery.try')} title={t('gallery.try')}><WandSparkles size={16}/></button>
            <button className="icon" onClick={() => send(recipe)} aria-label={t('gallery.send')} title={t('gallery.send')}><Send size={15}/></button>
          </div>
        </div>
      </article>)}</div>
    {selected && <RecipeDetail recipe={selected} close={() => select(undefined)} send={() => send(selected)}/>}
  </div>
}

export function RecipeDetail({ recipe, close, send }: { recipe: Recipe; close: () => void; send?: () => void }) {
  const { t, l, studio } = useModus()
  // Gallery numbers span the whole collection. get_figure_recipe uses the local category number.
  const { value, status } = useQuery(recipe.id, () => queryKit<{ markdown: string }>('get_figure_recipe', {
    category: recipe.category, number: Number(recipe.id.split('#')[1]),
  }))
  const markdown = value?.data.markdown ?? ''
  const code = Array.from(markdown.matchAll(/\x60{3}(?:python|py)?\s*\n([\s\S]*?)\x60{3}/gi), m => m[1]).join('\n')
  return <Modal title={recipe.name + ' · ' + recipe.en + ' · ' + recipe.id} wide onClose={close}>
    <div className="stack">
      <div className="grid2">
        {value?.images[0] && <img className="fig-preview" alt={recipe.en} src={value.images[0]}/>}
        <div className="stack">
          <h3>{l('适用场景', 'When to use')}</h3>{recipe.when}
          <h3>{l('数据要求', 'Data requirements')}</h3>{recipe.needs}
          {recipe.caution && <div className="muted">{recipe.caution}</div>}
          {send && <div className="row"><button className="primary" onClick={() => studio(recipe.id)}>{t('gallery.try')}</button><button onClick={send}>{t('gallery.send')}</button></div>}
        </div>
      </div>
      {status || <><div className="row"><h3>Python</h3><Copy text={code || markdown}/></div><Markdown text={markdown}/></>}
    </div>
  </Modal>
}
