import { describe, expect, expectTypeOf, it } from 'vitest'
import { DEFAULT_LOCALE, LOCALES, TRANSLATION_KEYS, intakeChoiceLabel, t } from '../index'
import type {
  ApprovalCard, CredentialKind, ExecutionPolicy, ExternalAgent, IntakeField, IntakeGroupId,
  LlmProvider, PyPiMirror, RunSource, RunStatus, StageId, StageStatus, Theme, TranslationKey,
  UpdaterState,
} from '../index'

describe('Modus localization', () => {
  it('defaults to simplified Chinese and supports US English', () => {
    expect(DEFAULT_LOCALE).toBe('zh-CN')
    expect(LOCALES).toEqual(['zh-CN', 'en-US'])
    expect(t(DEFAULT_LOCALE, 'nav.newTask')).toBe('新建模任务')
    expect(t('en-US', 'nav.newTask')).toBe('New modeling task')
  })

  it('translates all six modules', () => {
    const navigation = ['nav.workbench', 'nav.research', 'nav.gallery', 'nav.plugins', 'nav.runs', 'nav.settings'] as const
    expect(navigation.map(key => t('zh-CN', key))).toEqual([
      '工作台', '研究档案', '图库与公式', '插件市场', '运行记录', '设置',
    ])
    expect(navigation.map(key => t('en-US', key))).toEqual([
      'Workbench', 'Research archive', 'Figures & formulas', 'Plugin marketplace', 'Run history', 'Settings',
    ])
  })

  it('has a nonempty label in both languages for every key', () => {
    for (const key of TRANSLATION_KEYS) {
      for (const locale of LOCALES) {
        const label = t(locale, key)
        expect(label.trim(), key).not.toBe('')
        expect(label, key).not.toBe(key)
      }
      expect(t('en-US', key), key).not.toMatch(/[\u4e00-\u9fff]/)
    }
  })

  it('covers the eight intake groups and every question in the kit', () => {
    expect(TRANSLATION_KEYS.filter(key => key.startsWith('intake.group.'))).toHaveLength(8)
    expect(TRANSLATION_KEYS.filter(key => key.startsWith('intake.field.'))).toHaveLength(89)
    expectTypeOf<Extract<TranslationKey, `intake.group.${string}`>>()
      .toEqualTypeOf<`intake.group.${IntakeGroupId}`>()
    expectTypeOf<Extract<TranslationKey, `intake.field.${string}`>>()
      .toEqualTypeOf<`intake.field.${IntakeField}`>()
  })

  it('covers domain values available to the UI', () => {
    type DomainKey =
      | `stage.${StageId}` | `stageStatus.${StageStatus}`
      | `policy.${ExecutionPolicy}` | `theme.${Theme}`
      | `credential.${CredentialKind}` | `provider.${LlmProvider}` | `connector.${ExternalAgent}`
      | `approval.${ApprovalCard['kind']}` | `mirror.${PyPiMirror}`
      | `runSource.${RunSource}` | `runStatus.${RunStatus}`
      | `updater.${UpdaterState['status']}`
    expectTypeOf<DomainKey>().toExtend<TranslationKey>()
  })

  it('distinguishes the same choice across fields and handles future kit choices', () => {
    expect(intakeChoiceLabel('zh-CN', 'figure_language', 'follow_preset')).toBe('跟随赛制默认语言（推荐）')
    expect(intakeChoiceLabel('zh-CN', 'figure_layout', 'single_and_multipanel')).toBe('单图与多面板组合自动搭配')
    expect(intakeChoiceLabel('zh-CN', 'figure_palette', 'auto_cns')).toBe('按学科自动匹配顶刊配色')
    expect(intakeChoiceLabel('en-US', 'problem_scope', 'all')).toBe('All subproblems')
    expect(intakeChoiceLabel('en-US', 'deliverables', 'paper')).toBe('Final paper')
    expect(intakeChoiceLabel('en-US', 'submission_channel', 'paper')).toBe('Printed submission')
    expect(intakeChoiceLabel('zh-CN', 'bigdata', true)).toBe('大数据模式')
    const hints = { new_palette: '新配色', future_option: 'See future_option' }
    expect(intakeChoiceLabel('zh-CN', 'figure_palette', 'new_palette', hints)).toBe('新配色')
    expect(intakeChoiceLabel('en-US', 'figure_palette', 'new_palette', hints)).toBe('New palette')
    expect(intakeChoiceLabel('en-US', 'figure_style', 'future_option', hints)).toBe('See future option')
  })
})
