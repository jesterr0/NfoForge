// How a saved release reads.
import type { JobListing } from './api'

export function title(job: Pick<JobListing, 'name' | 'summary'>): string {
  const { title, year } = job.summary
  return title ? `${title}${year ? ` (${year})` : ''}` : job.name
}

export function when(iso: string): string {
  const date = new Date(iso)
  return isNaN(date.getTime()) ? iso : date.toLocaleString()
}
