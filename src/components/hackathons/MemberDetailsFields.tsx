'use client';

import React from 'react';
import type { MemberAnswerValue, MemberAnswers, MemberQuestion, StepTeamDetailsBlock } from '@/lib/types';
import { answerText, questionsFor } from '@/lib/memberDetails';

type Block = Pick<StepTeamDetailsBlock, 'questions' | 'members'>;

interface FieldClasses {
  input: string;
  label: string;
}

interface MemberDetailsFieldsProps {
  idPrefix: string;
  block: Block;
  value: MemberAnswers;
  onChange: (next: MemberAnswers) => void;
  classes: FieldClasses;
  disabled?: boolean;
  /** Marks required questions; organizers editing a team's details are not held to them. */
  markRequired?: boolean;
}

/** One card per member with the questions that member is asked (a stay only for members from outside the host college). */
export function MemberDetailsFields({ idPrefix, block, value, onChange, classes, disabled, markRequired = true }: MemberDetailsFieldsProps) {
  const setAnswer = (userId: number, key: string, answer: MemberAnswerValue) => {
    onChange({ ...value, [String(userId)]: { ...(value[String(userId)] ?? {}), [key]: answer } });
  };

  return (
    <div className="space-y-3">
      {block.members.map((member) => {
        const mine = value[String(member.user_id)] ?? {};
        const asked = questionsFor(block.questions, member.outside, mine);
        return (
          <fieldset key={member.user_id} className="space-y-2 rounded-lg border border-current/10 p-3" disabled={disabled}>
            <legend className="px-1 text-sm font-bold">
              {member.name}
              {member.outside && <span className="ml-2 text-[11px] font-semibold opacity-70">from another college</span>}
            </legend>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {asked.map((question) => (
                <QuestionField
                  key={question.key}
                  id={`${idPrefix}-${member.user_id}-${question.key}`}
                  question={question}
                  value={mine[question.key]}
                  onChange={(answer) => setAnswer(member.user_id, question.key, answer)}
                  classes={classes}
                  markRequired={markRequired}
                />
              ))}
            </div>
          </fieldset>
        );
      })}
    </div>
  );
}

function QuestionField({ id, question, value, onChange, classes, markRequired }: {
  id: string; question: MemberQuestion; value: MemberAnswerValue | undefined; onChange: (value: MemberAnswerValue) => void;
  classes: FieldClasses; markRequired: boolean;
}) {
  const label = <>{question.label}{markRequired && question.required && <span aria-hidden="true" className="text-rose-500"> *</span>}</>;
  if (question.type === 'checkbox') {
    return (
      <label htmlFor={id} className="flex items-center gap-2 text-sm">
        <input id={id} type="checkbox" checked={value === true} onChange={(e) => onChange(e.target.checked)} className="accent-[#FF7A00]" />
        {label}
      </label>
    );
  }
  const text = typeof value === 'string' ? value : '';
  const common = { id, value: text, className: classes.input, 'aria-required': markRequired && question.required };
  let control: React.ReactNode;
  if (question.type === 'select') {
    control = (
      <select {...common} onChange={(e) => onChange(e.target.value)}>
        <option value="">Choose…</option>
        {(question.options ?? []).map((option) => <option key={option} value={option}>{option}</option>)}
      </select>
    );
  } else if (question.type === 'textarea') {
    control = <textarea {...common} rows={2} maxLength={1000} onChange={(e) => onChange(e.target.value)} />;
  } else {
    const type = { datetime: 'datetime-local', number: 'number', url: 'url', text: 'text' }[question.type] ?? 'text';
    control = <input {...common} type={type} maxLength={type === 'text' ? 1000 : undefined} onChange={(e) => onChange(e.target.value)} />;
  }
  return (
    <div className="space-y-1">
      <label htmlFor={id} className={classes.label}>{label}</label>
      {control}
    </div>
  );
}

/** The answers as a table, one row per member, for anyone who may only read them. */
export function MemberDetailsTable({ block, answers, caption }: { block: Block; answers: MemberAnswers; caption: string }) {
  const columns = block.questions.filter((q) => block.members.some((m) => questionsFor([q], m.outside, answers[String(m.user_id)] ?? {}).length));
  if (columns.length === 0) return null;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-max text-xs">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="text-left opacity-70">
            <th scope="col" className="py-1 pr-3 font-bold">Member</th>
            {columns.map((q) => <th key={q.key} scope="col" className="py-1 pr-3 font-bold">{q.label}</th>)}
          </tr>
        </thead>
        <tbody>
          {block.members.map((member) => {
            const mine = answers[String(member.user_id)] ?? {};
            return (
              <tr key={member.user_id} className="border-t border-current/10">
                <th scope="row" className="py-1.5 pr-3 text-left font-semibold">{member.name}</th>
                {columns.map((q) => <td key={q.key} className="py-1.5 pr-3">{answerText(q, mine[q.key]) || '-'}</td>)}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
