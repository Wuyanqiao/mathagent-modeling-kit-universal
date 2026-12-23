// @vitest-environment jsdom
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import katex from 'katex'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { t, type JsonObject, type ModusApi, type Workspace } from '@modus/shared'
import { Gallery } from '../renderer/Gallery'
import { formulaMarkdown } from '../renderer/Methods'
import { Studio } from '../renderer/Studio'
import { parseColors } from '../renderer/Palettes'
import { ModusContext, type UI } from '../renderer/ui'
import { mockApi } from './mock'

type Request = Parameters<ModusApi['kit']['call']>[0]
const ws: Workspace = { id:'test', name:'demo', path:'/demo', pinned:false, createdAt:'', lastOpenedAt:'' }
const recipe = { id:'advanced #2', number:47, fit:'比大小', group:'bar', name:'柱状图', en:'Bars', when:'比较', needs:'同单位', category:'advanced' }
const palette = { id:'soft', name:'Soft', category:'builtin', colors:['#123456','#EF9990'] }

function reply(data: JsonObject, images: string[] = []) {
  return { content: [{ type: 'text' as const, text: JSON.stringify({ ok:true, ...data }) },
    ...images.map(v => ({ type:'image' as const, mimeType:'image/png', data:v }))] }
}
function basicResponse({ name, arguments: args }: Request) {
  const items: Record<string, JsonObject[]> = {
    recipes:[recipe], styles:[{ id:'soft_grid', name:'网格' }], palettes:[palette],
    purposes:[{ id:'比大小', name:'比大小' }], groups:[{ id:'bar', name:'柱形' }],
    templates:[{ id:'overview', name:'总览图', engines:['html','drawio'], use:'概览' }],
    diagram_palettes:[{ id:'ink', name:'墨白' }], designs:[{ id:'trajectory', name:'轨迹' }],
    ai:[{ id:'paper1', name:'Test 1' }, { id:'paper2', name:'Test 2' }],
    cns:[{ id:'paper3', name:'Test 3', cc_by:false }],
  }
  if (name === 'browse_figure_gallery') {
    const rows = items[String(args.section)] ?? []
    return reply({ items:rows, image_ids:rows.map(r => r.id ?? ''), total: rows.length }, rows.map(() => 'eA=='))
  }
  if (name === 'get_figure_recipe') return reply({ markdown: '\x60\x60\x60python\nprint(1)\n\x60\x60\x60' })
  if (name === 'search_figure_recipes') return reply({ items:[{ ...recipe, recipe:recipe.id }] })
  if (name === 'search_figure_templates') return reply({ items:items.templates! })
  if (name === 'plan_figure_pack') return reply({ recipes:[{ ...recipe, recipe:recipe.id }], diagram_templates:items.templates!,
    triplet_blueprint:{ roles:{ RESULT:'Predictions', COMPARE:'Error', VALIDATE:'Residuals' } } })
  if (name === 'get_figure_template') return reply({ html_source:'<html><head></head><body>diagram</body></html>', drawio_source:'<diagram/>' })
  if (name === 'prepare_3d_grid_overlay') return reply({},['eA=='])
  if (name === 'recommend_modeling_methods') {
    if (args.mode === 'catalog') return reply({ domains:{ optimization:[{ id:'opt_lp', name:'LP', solver_tier:'T1' }] } })
    if (args.mode === 'algorithms') return reply({ items:[{ id:'fit', domain:'stats', summary:'OLS' }] })
    if (args.mode === 'laboratory') return reply({ functions:{ 'statistics.test':'Test' } })
    if (args.mode === 'get') return reply({ method:{ name:'LP', knowledge:{ formula:'min c^T x  s.t. Ax <= b', exclusions:'No integer constraints' } } })
    if (args.mode === 'topic_triage') return reply({ table:'| A | B |\n|---|---|\n| 1 | 2 |', shortlist:['A'] })
    return reply({ primary_candidates:[{ id:'opt_lp', name:'LP', conditions:'continuous' }] })
  }
  if (name === 'inspect_visual') return reply({ warnings:[], palette_audit:{
    contrast:{ review:[], minimum:3 }, color_vision:{ review_count:0 }, grayscale:{ review_count:1 },
  } })
  if (name === 'figure_studio' && args.action === 'consult') return reply({
    questions:['Confirm measurement units'], candidates:[
      { id:'joint', eligible:true, reason:'Paired data', caveat:'Check for outliers', panels:['Scatter'] },
      { id:'calibration', eligible:false },
    ],
  },['eA=='])
  if (name === 'figure_studio') return reply({ synthetic:true },['eA=='])
  if (name === 'run_python_script') return reply({ stdout:Array.isArray(args.args) && args.args[0] === 'export'
    ? 'figures/fig_demo.png' : JSON.stringify({ rows:2, x:'Year', y:['Y'] }) })
  if (name === 'select_figure_variant') return reply({ promoted_files:['figures/fig_a.png'], groups:[{
    authorized:true, valid:true, figure:'fig_a', errors:[], variants:[
      { index:1, label:'A', files:{ png:'1.png' } }, { index:2, label:'B', files:{ png:'2.png' } },
    ],
  }] })
  return reply({})
}

async function setup(studio = false) {
  const api = mockApi()
  vi.mocked(api.kit.call).mockImplementation(async request => basicResponse(request))
  vi.mocked(api.workspace.preview).mockResolvedValue({ kind:'image', mimeType:'image/png', bytes:new Uint8Array([1]) })
  vi.stubGlobal('URL', class extends URL {
    static override createObjectURL() { return 'blob:preview' }
    static override revokeObjectURL() {}
  })
  const ui: UI = {
    t:key => t('zh-CN',key), l:zh => zh, info:await api.app.info(), settings:await api.settings.get(),
    report:vi.fn(), toast:vi.fn(), openWorkspace:vi.fn(async () => ws), workspace:ws, workspaces:[ws],
    studio:vi.fn(), compose:vi.fn(), home:vi.fn(), configure:vi.fn(), update:vi.fn(),
  }
  render(<ModusContext.Provider value={ui}>{studio ? <Studio recipe={recipe.id}/> : <Gallery/>}</ModusContext.Provider>)
  return { api, ui, requests: () => vi.mocked(api.kit.call).mock.calls.map(([request]) => request) }
}

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

describe('Gallery', () => {
  it('typesets every formula in the eight offline method catalogs', () => {
    const directory = join(import.meta.dirname, '../../../../packages/mathagent-kit/scripts/methods')
    const rows = readdirSync(directory).filter(name => name.endsWith('.json')).flatMap(name =>
      JSON.parse(readFileSync(join(directory,name),'utf8')) as { id:string; knowledge:{ formula:string } }[])
    expect(rows).toHaveLength(96)
    for (const { id, knowledge } of rows) {
      const tex = formulaMarkdown(knowledge.formula).split('\n')[1]!
      expect(() => katex.renderToString(tex, { strict:false, trust:false }), id).not.toThrow()
    }
  })

  it('batches thumbnail requests, keeps missing-image positions and advances past row 12', async () => {
    const { api, requests } = await setup()
    vi.mocked(api.kit.call).mockImplementation(async request => {
      const { section, offset } = request.arguments
      if (section !== 'recipes') return basicResponse(request)
      const start = Number(offset)
      const rows = Array.from({ length: Math.min(4,13-start) }, (_,i) =>
        ({ ...recipe, id:'advanced #' + (i + start + 1), name:'Row ' + (i + start + 1) }))
      return reply({ items: rows, total:13, next_offset:start < 12 ? start+4 : null, image_ids:[rows.at(-1)!.id] },['eA=='])
    })
    await screen.findByText('Row 12')
    expect(screen.getByLabelText('Row 1 · Bars').querySelector('img')).toBeNull()
    expect(screen.getByLabelText('Row 4 · Bars').querySelector('img')).toHaveAttribute('src','data:image/png;base64,eA==')
    fireEvent.click(screen.getByLabelText('下一页'))
    await screen.findByText('Row 13')
    expect(requests().filter(r => r.arguments.section === 'recipes').map(r => r.arguments.offset)).toEqual([0,4,8,12])
  })

  it('plans a figure pack offline and opens ranked recipe or template searches', async () => {
    const { requests } = await setup()
    fireEvent.click(screen.getByText('按任务选图'))
    const dialog = within(screen.getByRole('dialog'))
    fireEvent.change(dialog.getByLabelText('任务目标或关键词'),{ target:{ value:'forecast' } })
    fireEvent.click(dialog.getByText('规划图组'))
    await dialog.findByText('VALIDATE')
    expect(requests()).toContainEqual(expect.objectContaining({ name:'plan_figure_pack', arguments:{ query:'forecast', include_contact_sheet:false } }))
    fireEvent.click(dialog.getByText('数据图配方'))
    await dialog.findByText(/advanced #2/)
    expect(requests().at(-1)?.name).toBe('search_figure_recipes')
    fireEvent.click(dialog.getByText('流程图与架构图模板'))
    await dialog.findByText('总览图')
    expect(requests().at(-1)?.name).toBe('search_figure_templates')
  })

  it('uses local recipe numbers, filters the gallery and sends a recipe to Studio or the agent', async () => {
    const { api, ui, requests } = await setup()
    await screen.findByText('柱状图')
    fireEvent.change(screen.getByLabelText(/表达目的/), { target:{ value:'比大小' } })
    fireEvent.change(screen.getByLabelText(/图型组/), { target:{ value:'bar' } })
    fireEvent.change(screen.getByRole('searchbox'), { target:{ value:'Bars' } })
    fireEvent.click(await screen.findByText('查看配方代码'))
    const dialog = await screen.findByRole('dialog')
    await waitFor(() => expect(dialog.querySelector('pre code')).toHaveTextContent('print(1)'))
    expect(requests()).toEqual(expect.arrayContaining([
      expect.objectContaining({ name:'browse_figure_gallery', arguments:expect.objectContaining({ fit:'比大小', group:'bar', query:'Bars' }) }),
      expect.objectContaining({ name:'get_figure_recipe', arguments:{ category:'advanced', number:2 } }),
    ]))
    fireEvent.click(within(dialog).getAllByLabelText('复制')[0]!)
    expect(api.app.copyText).toHaveBeenCalledWith('print(1)\n')
    fireEvent.click(within(dialog).getByText('在作图工坊试用'))
    expect(ui.studio).toHaveBeenCalledWith(recipe.id)
    fireEvent.click(within(dialog).getByText('发送到工作台'))
    expect(ui.compose).toHaveBeenCalledWith(expect.stringContaining(recipe.id))
  })

  it('validates custom palettes before audit and renders the isolated preview', async () => {
    expect(parseColors('#ff0011, #FF0011')).toEqual([])
    expect(parseColors('#fff aaa')).toEqual([])
    expect(parseColors('#abcdef，#123456')).toEqual(['#ABCDEF','#123456'])
    const { requests } = await setup()
    fireEvent.click(screen.getByRole('button',{ name:/版式.*色卡/ }))
    await screen.findByText(/WCAG/)
    fireEvent.click(screen.getByRole('button',{ name:'自定义色卡' }))
    fireEvent.change(screen.getByPlaceholderText('#RRGGBB #RRGGBB'), { target:{ value:'#112233 #445566' } })
    await screen.findByAltText('trajectory')
    expect(requests()).toContainEqual(expect.objectContaining({ name:'inspect_visual', arguments:{ colors:['#112233','#445566'] } }))
    expect(requests()).toContainEqual(expect.objectContaining({ name:'figure_studio', arguments:expect.objectContaining({ action:'sample' }) }))
  })

  it('renders offline HTML in an isolated frame and exports from the saved source', async () => {
    const { api, requests } = await setup()
    fireEvent.click(screen.getByText('流程图与架构图模板'))
    fireEvent.click(await screen.findByText('实时预览与导出'))
    await waitFor(() => expect(screen.getByTitle('总览图')).toHaveAttribute('sandbox',''))
    fireEvent.click(screen.getByText('导出可编辑 PPTX'))
    await waitFor(() => expect(api.workspace.reveal).toHaveBeenCalledWith(ws.id, expect.stringMatching(/\.pptx$/)))
    const file = vi.mocked(api.workspace.writeText).mock.calls[0]![0]
    expect(requests()).toContainEqual(expect.objectContaining({ name:'export_figure_pptx', arguments:{ html_file:file.relativePath }, workspaceId:ws.id }))
  })

  it('passes percentage coordinates from grid clicks to the vector overlay', async () => {
    const { requests } = await setup()
    fireEvent.click(screen.getByText('流程图与架构图模板'))
    fireEvent.click(screen.getByText('3D 分层机制图'))
    fireEvent.change(screen.getByPlaceholderText('或输入工作区图片路径'),{ target:{ value:'data/base.png' } })
    fireEvent.click(screen.getByText('叠加标尺'))
    const grid = (await screen.findByAltText('data/base.png')).parentElement!
    vi.spyOn(grid, 'getBoundingClientRect').mockReturnValue(new DOMRect(50,100,400,200))
    fireEvent.change(screen.getByLabelText('标注文字'),{ target:{ value:'Layer' } })
    fireEvent.click(grid,{ clientX:150, clientY:200 })
    fireEvent.click(screen.getByText('合成矢量标注并导出'))
    await waitFor(() => expect(requests()).toContainEqual(expect.objectContaining({
      name:'build_3d_mechanism_overlay', arguments:expect.objectContaining({
        spec:{ base_image:'data/base.png', labels:[{ pos:[25,50], text:'Layer', box:true }], arrows:[] },
      }),
    })))
  })

  it('collects multiple references across filters and uses each selected ID', async () => {
    const { requests } = await setup()
    fireEvent.click(screen.getByText('构图参考'))
    await screen.findByText('Test 2')
    fireEvent.click(screen.getAllByText('收集')[0]!)
    fireEvent.click(screen.getByText('收集'))
    fireEvent.click(screen.getByText('CNS 索引'))
    await screen.findByText('Test 3')
    expect(screen.queryByText('收集')).toBeNull()
    fireEvent.click(screen.getByText('应用至工作区'))
    await waitFor(() => expect(requests().filter(r => r.name === 'use_reference_figure').map(r => r.arguments.ref_id)).toEqual(['paper1','paper2']))
  })

  it('renders mathematical notation and submits a triage with explicit team skills', async () => {
    const { requests } = await setup()
    fireEvent.click(screen.getByText('建模方法与算法公式'))
    fireEvent.click(await screen.findByText('LP'))
    await screen.findByText('No integer constraints')
    expect(document.querySelector('.katex')).toBeTruthy()
    fireEvent.click(screen.getByLabelText('关闭'))
    fireEvent.click(screen.getByText('多题横评决策表'))
    for (const i of [1,2]) fireEvent.change(screen.getByLabelText('Topic ' + i),{ target:{ value:'topic ' + i } })
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button',{ name:'多题横评决策表' }))
    await screen.findByRole('table')
    expect(requests().at(-1)?.arguments).toMatchObject({ mode:'topic_triage', goal:'completion', team:{ writing:2 }, topics:[{ id:'A' },{ id:'B' }] })
  })
})

describe('Single figure studio', () => {
  it('previews synthetic samples and consults the kit with actual workspace data and column roles', async () => {
    const { api,requests } = await setup(true)
    await screen.findByText('同单位')
    fireEvent.click(screen.getByText('预览样图'))
    await screen.findByAltText('trajectory')
    expect(requests()).toContainEqual(expect.objectContaining({
      name:'figure_studio', arguments:expect.objectContaining({ action:'sample', include_images:true }),
    }))
    fireEvent.click(screen.getByLabelText('关闭'))
    fireEvent.change(screen.getByLabelText('粘贴数据'),{ target:{ value:'Year\tY\n2021\t2\n2022\t4' } })
    fireEvent.click(screen.getByText('生成候选图'))
    fireEvent.click(await screen.findByText('数据适用性检查'))
    const path = vi.mocked(api.workspace.writeText).mock.calls[0]![0].relativePath
    expect(path).toMatch(/data\.tsv$/)
    await screen.findByText('Confirm measurement units')
    expect(screen.getByText('Check for outliers')).toBeVisible()
    expect(screen.getByAltText('示意图 1')).toBeVisible()
    expect(screen.queryByText('calibration')).toBeNull()
    expect(requests().at(-1)).toMatchObject({
      name:'figure_studio', workspaceId:ws.id, arguments:{ action:'consult', include_images:true,
        payload:{ data:path, brief:{ x:'Year', y:'Y' } } },
    })
  })

  it('imports Excel via the attachment bridge and passes its workspace path in the Agent prompt', async () => {
    const { api, ui } = await setup(true)
    const file = new File(['Excel'], 'input.xlsx', { type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })
    const meta = { id:'excel', name:file.name, size:file.size, mimeType:file.type }
    vi.mocked(api.attachments.add).mockResolvedValue(meta)
    vi.mocked(api.attachments.import).mockResolvedValue({ ...meta, relativePath:'data/input.xlsx' })
    await screen.findByText('同单位')
    fireEvent.change(document.querySelector('input[type=file]')!,{ target:{ files:[file] } })
    fireEvent.click(screen.getByText('发送到工作台'))
    await waitFor(() => expect(ui.compose).toHaveBeenCalledWith(expect.stringContaining('data/input.xlsx'),ws))
    expect(api.attachments.import).toHaveBeenCalledWith(ws.id,meta.id)
  })

  it('saves inert CSV separately from the script and exports the chosen draft', async () => {
    const { api, ui, requests } = await setup(true)
    await screen.findByText('同单位')
    const text = 'Year,Y\n1,2\n2,4'
    fireEvent.change(screen.getByLabelText('粘贴数据'),{ target:{ value:text } })
    fireEvent.click(screen.getByText('生成候选图'))
    await screen.findByText('1 · 分组柱状图')
    const files = vi.mocked(api.workspace.writeText).mock.calls
    expect(files[0]![1]).toBe(text)
    expect(files[2]![1]).not.toContain(text)
    expect(files.every(call => call[2] === 'create')).toBe(true)
    fireEvent.click(screen.getAllByRole('button',{ name:'选用此图' })[1]!)
    fireEvent.click(screen.getByText('PNG'))
    await waitFor(() => expect(api.workspace.reveal).toHaveBeenCalledWith(ws.id,'figures/fig_demo.png'))
    expect(requests().at(-1)?.arguments.args).toEqual(['export','2','png'])
    expect(ui.report).not.toHaveBeenCalled()
  })

  it('promotes a project variant with the kit using a 1-based index', async () => {
    const { requests } = await setup(true)
    fireEvent.click(screen.getByText('项目候选图选稿'))
    await screen.findByText('fig_a')
    fireEvent.click(screen.getAllByText('选用此图')[1]!)
    await waitFor(() => expect(requests()).toContainEqual(expect.objectContaining({
      name:'select_figure_variant', arguments:{ figure_name:'fig_a', choice:'2' }, workspaceId:'test',
    })))
  })
})

