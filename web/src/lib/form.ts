import type { SettingField, SettingGroup } from './api'

/** What every settings section is given. */
export type SectionProps = { profile: string; group: SettingGroup; edits: Record<string, unknown> }

export const fieldsOf = (group: SettingGroup): SettingField[] => [...group.fields, ...group.groups.flatMap(fieldsOf)]

/** A section's settings by the last part of their path (`mvr_token`). */
export const byKey = (group: SettingGroup): Record<string, SettingField> =>
  Object.fromEntries(fieldsOf(group).map((field) => [field.key, field]))

/** A setting as it stands: changed and not saved yet, or as the profile holds it. */
export const valueOf = (field: SettingField | undefined, edits: Record<string, unknown>): unknown =>
  field && (field.path in edits ? edits[field.path] : field.value)

/** How a `<select>` looks everywhere. */
export const selectClass = 'w-full rounded-md border border-input bg-transparent px-2 py-1.5 dark:bg-input/30'

/** How a box of text looks: as tall as its text, up to a limit. */
export const textClass =
  'field-sizing-content block w-full rounded-md border border-input bg-transparent px-2.5 py-1.5 font-mono dark:bg-input/30'
