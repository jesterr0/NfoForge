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
