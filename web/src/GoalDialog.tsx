import { useState } from 'react'
import { useDialog } from './dialog'
import { clampDaily, DAILY_CHOICES, DAILY_MAX, DAILY_MIN, daysLeft, EXAMS, goalLines, pace, type Goal } from './goal'

// 考試倒數與每日目標（goal.ts）：校園地圖上方和一般模式題目上方的那一行，以及設定的對話框

/** 距離考試幾天、今天寫了幾題。整塊可以點，打開設定 */
export function GoalStatus({ goal, today, answeredToday, onOpen }: { goal: Goal; today: string; answeredToday: number; onOpen: () => void }) {
  const { exam, daily } = goalLines(goal, today, answeredToday)
  const unset = goal.examDate === null && goal.daily === null
  return (
    <button className="goal-status" onClick={onOpen} title="設定考試日期和每天的題數">
      <span>
        {exam && <strong>{exam}</strong>}
        {exam && '・'}
        {daily}
        {unset && '・設定目標'}
      </span>
      {goal.daily !== null && (
        <span className="goal-bar" aria-hidden>
          <span style={{ width: `${Math.min(100, (answeredToday / goal.daily) * 100)}%` }} />
        </span>
      )}
    </button>
  )
}

/** unseen：題庫還有幾題沒寫過，用來建議每天的題數 */
export function GoalDialog(props: { goal: Goal; today: string; unseen: number; onSave: (g: Goal) => void; onClose: () => void }) {
  const { today, unseen, onSave, onClose } = props
  const [examDate, setExamDate] = useState(props.goal.examDate ?? '')
  const [daily, setDaily] = useState(props.goal.daily?.toString() ?? '')
  const dialogRef = useDialog(onClose) // Esc、Tab、焦點（dialog.ts）

  const next: Goal = { examDate: examDate || null, daily: clampDaily(daily === '' ? null : Number(daily)) }
  const days = daysLeft(next, today)
  const perDay = days === null ? null : pace(unseen, days)
  const exams = EXAMS.filter((e) => e.date > today)
  const exam = exams.find((e) => e.date === examDate)

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal goal" role="dialog" aria-modal="true" aria-label="考試倒數與每日目標" ref={dialogRef} tabIndex={-1} onClick={(e) => e.stopPropagation()}>
        <h2>考試倒數與每日目標</h2>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            onSave(next)
          }}
        >
          <label className="goal-field">
            <span>我的考試日期</span>
            <input type="date" value={examDate} min={today} onChange={(e) => setExamDate(e.target.value)} />
          </label>
          {exams.length > 0 && (
            <div className="goal-chips">
              {exams.map((e) => (
                <button key={e.date} type="button" className="ghost small" aria-pressed={e.date === examDate} onClick={() => setExamDate(e.date)}>
                  {e.label}
                </button>
              ))}
            </div>
          )}
          {exam && <p className="goal-note">{exam.note}</p>}

          <label className="goal-field">
            <span>每天寫幾題</span>
            <input
              type="number"
              inputMode="numeric"
              min={DAILY_MIN}
              max={DAILY_MAX}
              placeholder="不設定"
              value={daily}
              onChange={(e) => setDaily(e.target.value)}
            />
          </label>
          <div className="goal-chips">
            {DAILY_CHOICES.map((n) => (
              <button key={n} type="button" className="ghost small" aria-pressed={daily === String(n)} onClick={() => setDaily(String(n))}>
                {n} 題
              </button>
            ))}
          </div>
          <p className="goal-note" role="status">
            題庫還有 {unseen} 題沒寫過。
            {perDay !== null && days !== null && `到考試還有 ${days} 天，每天約 ${perDay} 題可以全部寫過一次。`}
          </p>

          <div className="confirm-actions">
            {(props.goal.examDate !== null || props.goal.daily !== null) && (
              <button type="button" className="ghost small" onClick={() => onSave({ examDate: null, daily: null })}>
                清除設定
              </button>
            )}
            <button type="button" className="ghost small" onClick={onClose}>
              取消
            </button>
            <button type="submit" className="primary small">
              儲存
            </button>
          </div>
        </form>
        <p className="goal-note">設定只存在這台裝置。</p>
      </div>
    </div>
  )
}
