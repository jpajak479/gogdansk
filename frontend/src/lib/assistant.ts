import type { AssistantProposal } from '../api/types'
import { formatClock, formatDuration } from './time'

/** Jedna linia o najlepszym połączeniu propozycji (czasy z planera, nie z modelu). */
export function proposalSummary(proposal: AssistantProposal): string {
  const summary = proposal.summary
  if (!summary) return 'Brak połączenia w najbliższych 45 min'
  const transfers = summary.transfers === 0 ? 'bez przesiadek' : `przesiadki: ${summary.transfers}`
  const lines = summary.lines.length > 0 ? ` · linie ${summary.lines.join(', ')}` : ''
  return `Wyjście ${formatClock(summary.leave_at)} · ${formatDuration(summary.duration_minutes)}${lines} · ${transfers}`
}
