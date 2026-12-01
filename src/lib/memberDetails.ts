/**
 * Member details on a payment step (apps/hackathons/payment_step_details.py): which questions a member is asked, and
 * how answers are cleaned and shown. The server applies the same rules; these keep the forms honest before sending.
 */
import type { MemberAnswerValue, MemberAnswers, MemberDetailsConfig, MemberQuestion, StepTeamDetailsBlock } from '@/lib/types';

const NAIVE_DATETIME = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/;

/** A date and time typed in a datetime-local box ("2026-12-17T21:30", event time, no zone) as people read it. */
export function formatEventTime(value: string): string {
  const parts = NAIVE_DATETIME.exec(value);
  if (!parts) return value;
  const [, year, month, day, hour, minute] = parts.map(Number);
  return new Date(Date.UTC(year, month - 1, day, hour, minute)).toLocaleString('en-IN', {
    day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'UTC',
  });
}

export const DEFAULT_TSHIRT_SIZES = ['XS', 'S', 'M', 'L', 'XL', 'XXL', '3XL'];

export const EMPTY_MEMBER_DETAILS: Required<MemberDetailsConfig> = {
  tshirt: { enabled: false, required: true, sizes: DEFAULT_TSHIRT_SIZES },
  accommodation: { enabled: false, required: true },
  questions: [],
};

/** The questions this member is asked: their audience, and the dependent ones only once the answer they hang on fits. */
export function questionsFor(questions: MemberQuestion[], outside: boolean, answers: Record<string, MemberAnswerValue>): MemberQuestion[] {
  return questions.filter((q) => (q.audience === 'all' || outside) && (!q.show_if || answers[q.show_if.key] === q.show_if.equals));
}

const isEmpty = (value: MemberAnswerValue | undefined) => value === undefined || value === '' || value === false;

/** Only the answers each member is still asked, without blanks, ready to send. */
export function cleanAnswers(block: Pick<StepTeamDetailsBlock, 'questions' | 'members'>, answers: MemberAnswers): MemberAnswers {
  const cleaned: MemberAnswers = {};
  for (const member of block.members) {
    const mine = answers[String(member.user_id)] ?? {};
    const kept: Record<string, MemberAnswerValue> = {};
    for (const q of questionsFor(block.questions, member.outside, mine)) {
      const value = mine[q.key];
      if (!isEmpty(value)) kept[q.key] = typeof value === 'string' ? value.trim() : value;
    }
    cleaned[String(member.user_id)] = kept;
  }
  return cleaned;
}

/** "Label (Member)" for every required answer still missing. */
export function missingAnswers(block: Pick<StepTeamDetailsBlock, 'questions' | 'members'>, answers: MemberAnswers): string[] {
  const missing: string[] = [];
  for (const member of block.members) {
    const mine = answers[String(member.user_id)] ?? {};
    for (const q of questionsFor(block.questions, member.outside, mine)) {
      if (q.required && isEmpty(mine[q.key])) missing.push(`${q.label} (${member.name})`);
    }
  }
  return missing;
}

/** An answer as people read it. */
export function answerText(question: MemberQuestion, value: MemberAnswerValue | undefined): string {
  if (isEmpty(value)) return '';
  if (question.type === 'checkbox') return value ? 'Yes' : 'No';
  if (question.type === 'datetime') return formatEventTime(String(value));
  return String(value);
}
