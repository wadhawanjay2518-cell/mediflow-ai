import React, { useState } from 'react';
import { Bot, Calculator, Send, Sparkles, X } from 'lucide-react';
import type { CopilotResponse, StressTestParams } from '../types';
import { askCopilot } from '../api/client';

interface Message {
  role: 'user' | 'assistant';
  text: string;
  response?: CopilotResponse;
}

interface Props {
  open: boolean;
  onClose: () => void;
  stressParams: StressTestParams;
}

const SAMPLE_PROMPTS = [
  'Which PHCs will run out of ORS before Friday?',
  'What if the road to CHC-2 closes?',
  'Explain why Facility A needs Medicine X',
  'Find donors for Anti-Snake Venom',
];

export const CopilotDrawer: React.FC<Props> = ({ open, onClose, stressParams }) => {
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [showCalcIdx, setShowCalcIdx] = useState<Record<number, boolean>>({});
  const [messages, setMessages] = useState<Message[]>([
    {
      role: 'assistant',
      text: 'Ask MediFlow Copilot calls live forecasting, donor-search, and OR-Tools simulation functions. Every number is grounded in the current scenario state.',
    },
  ]);

  if (!open) return null;

  const sendQuestion = async (q: string) => {
    const trimmed = q.trim();
    if (!trimmed || loading) return;
    setMessages((prev) => [...prev, { role: 'user', text: trimmed }]);
    setInput('');
    setLoading(true);
    try {
      const res = await askCopilot(trimmed, stressParams);
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', text: res.answer, response: res },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: `Copilot error: ${err instanceof Error ? err.message : 'Unable to reach backend'}`,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const renderFormattedText = (text: string) => {
    const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
    return parts.map((part, i) => {
      if (part.startsWith('**') && part.endsWith('**')) {
        return <strong key={i}>{part.slice(2, -2)}</strong>;
      }
      if (part.startsWith('`') && part.endsWith('`')) {
        return (
          <code
            key={i}
            className="px-1 py-0.5 rounded bg-slate-200 dark:bg-slate-700 font-mono text-[11px]"
          >
            {part.slice(1, -1)}
          </code>
        );
      }
      return <React.Fragment key={i}>{part}</React.Fragment>;
    });
  };

  return (
    <aside className="fixed inset-y-0 right-0 z-50 w-full sm:w-[430px] bg-white dark:bg-slate-900 border-l border-slate-200 dark:border-slate-800 shadow-2xl flex flex-col">
      <div className="px-4 py-3.5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between bg-slate-900 text-white">
        <div className="flex items-center gap-2">
          <Bot className="w-5 h-5 text-cyan-400" />
          <div>
            <div className="text-sm font-bold">Ask MediFlow Copilot</div>
            <div className="text-[11px] text-slate-400">
              Tool-Calling · Scenario: {stressParams.scenario}
            </div>
          </div>
        </div>
        <button
          onClick={onClose}
          className="p-1 rounded-lg hover:bg-white/10"
          aria-label="Close Copilot"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      {/* Quick Prompts */}
      <div className="p-3 border-b border-slate-200 dark:border-slate-800 flex flex-wrap gap-1.5 bg-slate-50 dark:bg-slate-950/40">
        {SAMPLE_PROMPTS.map((sp) => (
          <button
            key={sp}
            onClick={() => sendQuestion(sp)}
            className="text-[11px] px-2.5 py-1 rounded-full bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 hover:border-cyan-500 text-slate-700 dark:text-slate-200 transition text-left"
          >
            {sp}
          </button>
        ))}
      </div>

      {/* Chat Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-3 text-xs">
        {messages.map((m, idx) => (
          <div
            key={idx}
            className={`rounded-xl p-3 ${
              m.role === 'user'
                ? 'bg-cyan-600 text-white ml-8'
                : 'bg-slate-100 dark:bg-slate-800/90 text-slate-800 dark:text-slate-100 mr-4'
            }`}
          >
            <div className="whitespace-pre-wrap leading-relaxed">{renderFormattedText(m.text)}</div>
            {m.response && (
              <div className="mt-2 pt-2 border-t border-slate-300/60 dark:border-slate-700 space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1 text-[10px] font-semibold uppercase text-cyan-700 dark:text-cyan-300">
                    <Sparkles className="w-3 h-3" />
                    {m.response.grounded_by} · {m.response.tool_calls.map((t) => t.tool_name).join(', ')}
                  </span>
                  <button
                    onClick={() =>
                      setShowCalcIdx((prev) => ({ ...prev, [idx]: !prev[idx] }))
                    }
                    className="inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600"
                  >
                    <Calculator className="w-3 h-3" />
                    {showCalcIdx[idx] ? 'Hide calculation' : 'Show calculation'}
                  </button>
                </div>
                {showCalcIdx[idx] && (
                  <div className="rounded-lg bg-slate-950 text-emerald-300 p-2.5 font-mono text-[10px] overflow-x-auto space-y-1">
                    {m.response.calculation_steps.map((s, si) => (
                      <div key={si}>{s}</div>
                    ))}
                    <pre className="text-slate-300 mt-1">
                      {JSON.stringify(m.response.tool_calls, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            )}
          </div>
        ))}
        {loading && (
          <div className="text-xs text-slate-500 animate-pulse">
            Running platform tool calls...
          </div>
        )}
      </div>

      {/* Input */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendQuestion(input);
        }}
        className="p-3 border-t border-slate-200 dark:border-slate-800 flex gap-2"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about stockouts, donors, road closures..."
          className="flex-1 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-cyan-500"
        />
        <button
          type="submit"
          disabled={loading}
          className="px-3.5 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white font-semibold text-xs inline-flex items-center gap-1 disabled:opacity-50"
        >
          <Send className="w-3.5 h-3.5" />
        </button>
      </form>
    </aside>
  );
};
