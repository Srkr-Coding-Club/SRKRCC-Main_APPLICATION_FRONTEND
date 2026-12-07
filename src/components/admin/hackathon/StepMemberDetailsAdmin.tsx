'use client';

import React, { useState } from 'react';
import { BedDouble, Pencil, Shirt } from 'lucide-react';
import type {
  MemberAnswers, MemberDetailsConfig, MemberDetailsSummary, MemberQuestionAudience, RegistrationQuestionType,
  StepPaymentQueue, StepPaymentQueueRow,
} from '@/lib/types';
import { apiErrorMessage, hackathonApi } from '@/lib/api/hackathons';
import { DEFAULT_TSHIRT_SIZES, EMPTY_MEMBER_DETAILS, cleanAnswers, formatEventTime } from '@/lib/memberDetails';
import { useToast } from '@/context/ToastContext';
import { Switch } from '@/components/ui/Switch';
import { TagInput } from '@/components/ui/TagInput';
import { MemberDetailsFields, MemberDetailsTable } from '@/components/hackathons/MemberDetailsFields';
import { ObjectListEditor, type ListField } from './ObjectListEditor';
import { QUESTION_TYPES } from './RegistrationControlsTab';
import { BTN_GHOST, BTN_PRIMARY, INPUT, LABEL } from './shared';

const MAX_QUESTIONS = 15;
const ADMIN_FIELDS = { input: INPUT, label: LABEL };

interface QuestionDraft {
  key: string;
  label: string;
  type: RegistrationQuestionType;
  required: boolean;
  optionsText: string;
  audience: MemberQuestionAudience;
}

const QUESTION_FIELDS: ListField<QuestionDraft>[] = [
  { key: 'label', label: 'Question', wide: true, placeholder: 'e.g. Food preference' },
  { key: 'type', label: 'Answer type', type: 'select', options: QUESTION_TYPES },
  { key: 'audience', label: 'Ask', type: 'select', options: [{ value: 'all', label: 'Every member' }, { value: 'outside', label: 'Only members from other colleges' }] },
  { key: 'required', label: 'Required', type: 'checkbox' },
  { key: 'optionsText', label: 'Options (comma separated, for "Pick one")', wide: true, placeholder: 'Veg, Non-veg' },
];

/** The organizers' setup, as the editor holds it (custom questions with their options as text). */
export interface MemberDetailsDraft {
  tshirt: { enabled: boolean; required: boolean; sizes: string[] };
  accommodation: { enabled: boolean; required: boolean };
  questions: QuestionDraft[];
}

export function toMemberDetailsDraft(config: MemberDetailsConfig | undefined): MemberDetailsDraft {
  return {
    tshirt: { ...EMPTY_MEMBER_DETAILS.tshirt, ...(config?.tshirt ?? {}) },
    accommodation: { ...EMPTY_MEMBER_DETAILS.accommodation, ...(config?.accommodation ?? {}) },
    questions: (config?.questions ?? []).map((q) => ({
      key: q.key ?? '', label: q.label, type: q.type, required: q.required, optionsText: (q.options ?? []).join(', '), audience: q.audience,
    })),
  };
}

export function fromMemberDetailsDraft(draft: MemberDetailsDraft): MemberDetailsConfig {
  return {
    tshirt: draft.tshirt,
    accommodation: draft.accommodation,
    questions: draft.questions.map((q) => ({
      ...(q.key ? { key: q.key } : {}), label: q.label.trim(), type: q.type, required: q.required, audience: q.audience,
      ...(q.type === 'select' ? { options: q.optionsText.split(',').map((option) => option.trim()).filter(Boolean) } : {}),
    })),
  };
}

/** What the leader is asked about each member when paying: T-shirt, a stay for outside members, and custom questions. */
export function MemberDetailsConfigEditor({ value, onChange }: { value: MemberDetailsDraft; onChange: (next: MemberDetailsDraft) => void }) {
  return (
    <fieldset className="space-y-3 rounded-lg border border-slate-200 p-3 dark:border-slate-800">
      <legend className="px-1 text-sm font-bold text-[#1A1A2E] dark:text-white">Member details the leader fills in</legend>
      <Switch
        label="T-shirt size for every member"
        checked={value.tshirt.enabled}
        onChange={(enabled) => onChange({ ...value, tshirt: { ...value.tshirt, enabled } })}
      />
      {value.tshirt.enabled && (
        <div className="space-y-2 pl-1">
          <p className={LABEL}>Sizes offered</p>
          <TagInput aria-label="T-shirt sizes" value={value.tshirt.sizes} maxTags={12} maxLength={20}
            onChange={(sizes) => onChange({ ...value, tshirt: { ...value.tshirt, sizes } })} suggestions={DEFAULT_TSHIRT_SIZES} placeholder="Type a size and press Enter" />
          <label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={value.tshirt.required} className="accent-[#FF7A00]"
            onChange={(e) => onChange({ ...value, tshirt: { ...value.tshirt, required: e.target.checked } })} /> Required</label>
        </div>
      )}
      <Switch
        label="Stay the night before, for members from other colleges"
        description="Members whose college differs from the host college (Registration controls) are asked. If they need one, they also give their gender and arrival time."
        checked={value.accommodation.enabled}
        onChange={(enabled) => onChange({ ...value, accommodation: { ...value.accommodation, enabled } })}
      />
      {value.accommodation.enabled && (
        <label className="flex items-center gap-2 pl-1 text-xs"><input type="checkbox" checked={value.accommodation.required} className="accent-[#FF7A00]"
          onChange={(e) => onChange({ ...value, accommodation: { ...value.accommodation, required: e.target.checked } })} /> Required</label>
      )}
      <div className="space-y-2">
        <p className={LABEL}>Your own questions</p>
        <ObjectListEditor<QuestionDraft>
          items={value.questions}
          onChange={(questions) => onChange({ ...value, questions })}
          fields={QUESTION_FIELDS}
          blank={() => ({ key: '', label: '', type: 'text', required: false, optionsText: '', audience: 'all' })}
          addLabel="Add question"
          itemLabel={(question, index) => question.label || `Question ${index + 1}`}
          max={MAX_QUESTIONS}
          emptyText="No questions of your own."
        />
      </div>
    </fieldset>
  );
}

/** Counts for ordering T-shirts and booking rooms: over every payment that is in, or only the verified ones. */
export function MemberDetailsSummaryView({ summary }: { summary: NonNullable<StepPaymentQueue['summary']> }) {
  const [scope, setScope] = useState<'submitted' | 'verified'>('submitted');
  const shown: MemberDetailsSummary = summary[scope];
  return (
    <section aria-label="Member details summary" className="space-y-3 rounded-xl border border-slate-200 p-4 dark:border-slate-800">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="flex items-center gap-2 text-sm font-bold text-[#1A1A2E] dark:text-white"><Shirt className="h-4 w-4 text-journey-accent" /> Member details</h4>
        <div role="tablist" aria-label="Which payments" className="flex gap-1.5">
          {([['submitted', 'Paid (incl. to check)'], ['verified', 'Verified only']] as const).map(([value, label]) => (
            <button key={value} type="button" role="tab" aria-selected={scope === value} onClick={() => setScope(value)}
              className={`rounded-full border px-3 py-1 text-xs font-bold ${scope === value ? 'border-[#FF7A00] bg-[#FF7A00]/10 text-orange-800 dark:text-[#FF9A4A]' : 'border-slate-200 text-slate-500 dark:border-slate-700 dark:text-slate-400'}`}>
              {label}
            </button>
          ))}
        </div>
      </div>
      <p className="text-xs text-slate-500 dark:text-slate-400">
        {shown.teams} team{shown.teams === 1 ? '' : 's'}, {shown.members} member{shown.members === 1 ? '' : 's'}
        {shown.incomplete_teams > 0 && <span className="font-semibold text-amber-600 dark:text-amber-400"> · {shown.incomplete_teams} with details missing</span>}
      </p>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {shown.questions.map((question) => (
          <div key={question.key} className="rounded-lg bg-slate-50 p-3 dark:bg-slate-900/60">
            <p className="text-xs font-bold text-slate-600 dark:text-slate-300">{question.label}</p>
            <ul className="mt-1 space-y-0.5 text-sm">
              {question.counts.map((count) => (
                <li key={count.option} className="flex justify-between gap-3 text-[#1A1A2E] dark:text-white">
                  <span>{count.option}</span><span className="font-bold tabular-nums">{count.count}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
        {shown.arrivals.length > 0 && (
          <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-900/60">
            <p className="flex items-center gap-1.5 text-xs font-bold text-slate-600 dark:text-slate-300"><BedDouble className="h-3.5 w-3.5" /> Arrivals (stay)</p>
            <ul className="mt-1 space-y-0.5 text-sm">
              {shown.arrivals.map((arrival) => (
                <li key={arrival.hour} className="flex justify-between gap-3 text-[#1A1A2E] dark:text-white">
                  <span>{formatEventTime(arrival.hour)}</span><span className="font-bold tabular-nums">{arrival.count}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </section>
  );
}

/** A team's member details in the payment queue: organizers read them, and add or correct them at any time. */
export function TeamDetailsEditor({ slug, stepId, row, onSaved }: {
  slug: string; stepId: number; row: StepPaymentQueueRow; onSaved: (queue: StepPaymentQueue) => void;
}) {
  const { toast } = useToast();
  const details = row.details;
  const [editing, setEditing] = useState(false);
  const [answers, setAnswers] = useState<MemberAnswers>({});
  const [busy, setBusy] = useState(false);
  if (!details) return null;

  const save = async () => {
    setBusy(true);
    try {
      onSaved(await hackathonApi.admin.saveTeamStepDetails(slug, stepId, row.team_id, cleanAnswers(details, answers)));
      toast.success(`${row.team_name}: details saved`);
      setEditing(false);
    } catch (err) {
      toast.error('Could not save the details', apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-2 rounded-lg bg-slate-50 p-3 dark:bg-slate-900/60">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs font-bold uppercase text-slate-500 dark:text-slate-400">
          Member details{!details.complete && <span className="ml-2 normal-case text-amber-600 dark:text-amber-400">some missing</span>}
        </p>
        {!editing && (
          <button type="button" onClick={() => { setAnswers(details.answers); setEditing(true); }} className={BTN_GHOST}>
            <Pencil className="h-3.5 w-3.5" /> {Object.keys(details.answers).length ? 'Edit details' : 'Add details'}
          </button>
        )}
      </div>
      {editing ? (
        <>
          <MemberDetailsFields idPrefix={`team-${row.team_id}-details`} block={details} value={answers} onChange={setAnswers}
            classes={ADMIN_FIELDS} disabled={busy} markRequired={false} />
          <p className="text-[11px] text-slate-500 dark:text-slate-400">Organizers can save partial details; the team sees your changes.</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => void save()} disabled={busy} className={BTN_PRIMARY}>{busy ? 'Saving…' : 'Save details'}</button>
            <button type="button" onClick={() => setEditing(false)} disabled={busy} className={BTN_GHOST}>Cancel</button>
          </div>
        </>
      ) : (
        <div className="text-[#1A1A2E] dark:text-white"><MemberDetailsTable block={details} answers={details.answers} caption={`${row.team_name} member details`} /></div>
      )}
    </div>
  );
}
