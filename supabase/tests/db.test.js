// 資料庫測試：權限（Row Level Security）、作答判分、暱稱、排行榜、帳號密碼註冊。
// 執行：npm run test:db
import { before, describe, test } from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { answer, applyMigration, applySeed, as, createDb, createUser, migrations, readSeed, seeds, syncedOnTime, tryAs } from './helpers.js'

const ROGER = '11111111-1111-4111-8111-111111111111' // 排行榜上線前就登入過的使用者
const A = '22222222-2222-4222-8222-222222222222'
const B = '33333333-3333-4333-8333-333333333333'

let db
let keys // 只有單一正解、非送分的題目，用來造作答資料

/** 直接設定寫入額度用掉多少（per：'hour' 或 'day'），不用真的寫幾千筆 */
const setUsed = (name, per, used) =>
  db.query(
    `insert into public.rate_limits (name, window_start, used)
     values ($1, case $2 when 'hour' then date_trunc('hour', now())
                 else date_trunc('day', now() at time zone 'Asia/Taipei') at time zone 'Asia/Taipei' end, $3)
     on conflict (name, window_start) do update set used = excluded.used`,
    [name, per, used],
  )

before(async () => {
  db = await createDb()
  // 先套第一個 migration，造一筆「舊版就存在」的使用者與作答，再套其餘的 migration 和正解
  await applyMigration(db, migrations[0])
  await createUser(db, ROGER, 'Roger Yang')
  await as(
    db,
    ROGER,
    `insert into public.answers (id, question_id, picked, correct, answered_at)
     values ('aaaaaaaa-0000-4000-8000-000000000001', '115090_1_001', 'A', true, now() - interval '1 hour')`,
  )
  for (const file of migrations.slice(1)) await applyMigration(db, file)
  await applySeed(db)
  await createUser(db, A, '真名甲')
  await createUser(db, B, '真名乙')
  keys = (
    await db.query(
      `select question_id, answers[1] as a from public.question_keys
       where not free_point and cardinality(answers) = 1 order by question_id limit 80`,
    )
  ).rows
})

describe('正解匯入與重新判分', () => {
  test('seed 檔名的雜湊和內容一致：檔名沒變的話，db:push 不會執行改過的內容', () => {
    assert.equal(seeds.length, 1, `seed 應該只有一個檔：${seeds.join('、')}`)
    const hash = createHash('sha256').update(readSeed(seeds[0]).replaceAll('\r\n', '\n')).digest('hex').slice(0, 8)
    assert.equal(seeds[0], `question_keys.${hash}.sql`, '重跑 python pipeline/export_keys.py')
  })

  test('正解表有題目', async () => {
    const r = await db.query(`select count(*)::int as n from public.question_keys`)
    assert.ok(r.rows[0].n > 2000, `只有 ${r.rows[0].n} 題`)
  })

  test('匯入正解前就同步上來的作答會被重新判分', async () => {
    // 115090_1_001 正解是 C；舊紀錄選 A 卻宣稱答對
    const r = await db.query(`select correct, graded from public.answers where id = 'aaaaaaaa-0000-4000-8000-000000000001'`)
    assert.deepEqual(r.rows[0], { correct: false, graded: true })
  })
})

describe('作答由資料庫判分', () => {
  test('答對但前端送 false，資料庫改成 true', async () => {
    assert.deepEqual(await answer(db, A, '115090_1_001', 'C', false), { correct: true, graded: true })
  })

  test('答錯但前端送 true，資料庫改成 false', async () => {
    assert.deepEqual(await answer(db, A, '115090_1_002', 'A', true), { correct: false, graded: true })
  })

  test('一題多解：115090_1_063 選 B 或 D 都算對', async () => {
    assert.equal((await answer(db, A, '115090_1_063', 'D', false)).correct, true)
  })

  test('一律給分：115090_1_066 任何選項都算對', async () => {
    assert.equal((await answer(db, A, '115090_1_066', 'A', false)).correct, true)
  })

  test('沒有正解的題目：收下但不列入排行榜', async () => {
    assert.equal((await answer(db, A, '999999_1_001', 'A', true)).graded, false)
  })

  test('題目 id 格式不對會被拒絕', async () => {
    await assert.rejects(answer(db, A, 'not-a-question', 'A'))
  })
})

describe('權限', () => {
  test('登入者和未登入者都讀不到正解表', async () => {
    for (const user of [A, null]) {
      const t = await tryAs(db, user, `select * from public.question_keys limit 1`)
      assert.ok(!t.ok || t.res.rows.length === 0, `${user ?? '未登入'} 讀到了正解`)
    }
  })

  test('登入者不能新增或修改正解', async () => {
    assert.equal((await tryAs(db, A, `insert into public.question_keys values ('115090_1_001', '{A}', false)`)).ok, false)
    const t = await tryAs(db, A, `update public.question_keys set answers = '{A}'`)
    assert.ok(!t.ok || t.res.affectedRows === 0)
  })

  test('不能修改或刪除作答紀錄（只增不改）', async () => {
    for (const sql of [`update public.answers set correct = true`, `delete from public.answers`]) {
      const t = await tryAs(db, A, sql)
      assert.ok(!t.ok || t.res.affectedRows === 0, sql)
    }
  })

  test('看不到別人的作答', async () => {
    const r = await as(db, B, `select count(*)::int as n from public.answers where user_id <> $1`, [B])
    assert.equal(r.rows[0].n, 0)
  })

  test('不能替別人新增作答', async () => {
    const t = await tryAs(
      db,
      A,
      `insert into public.answers (id, user_id, question_id, picked, correct, answered_at)
       values ('cccccccc-0000-4000-8000-000000000001', $1, '115090_1_001', 'C', true, now())`,
      [B],
    )
    assert.equal(t.ok, false)
  })

  test('未登入不能讀寫作答紀錄', async () => {
    assert.equal((await as(db, null, `select count(*)::int as n from public.answers`)).rows[0].n, 0)
    assert.equal((await tryAs(db, null, `insert into public.answers (id, question_id, picked, correct, answered_at)
      values ('cccccccc-0000-4000-8000-000000000002', '115090_1_001', 'C', true, now())`)).ok, false)
  })

  test('未登入不能看排行榜', async () => {
    assert.equal((await tryAs(db, null, `select * from public.leaderboard_weekly()`)).ok, false)
    assert.equal((await tryAs(db, null, `select * from public.leaderboard_streaks()`)).ok, false)
  })
})

describe('暱稱', () => {
  test('新使用者的預設暱稱不是 Google 真名', async () => {
    const r = await db.query(`select display_name from public.profiles where id = $1`, [A])
    assert.match(r.rows[0].display_name, /^同學[0-9A-F]{4}$/)
  })

  test('排行榜上線前的使用者暱稱維持原樣', async () => {
    const r = await db.query(`select display_name from public.profiles where id = $1`, [ROGER])
    assert.equal(r.rows[0].display_name, 'Roger Yang')
  })

  test('可以改自己的暱稱、不能改別人的', async () => {
    const mine = await as(db, A, `update public.profiles set display_name = '小甲' where id = $1 returning display_name`, [A])
    assert.equal(mine.rows[0].display_name, '小甲')
    const other = await tryAs(db, A, `update public.profiles set display_name = '駭客' where id = $1`, [B])
    assert.ok(!other.ok || other.res.affectedRows === 0)
  })

  test('看不到別人的暱稱，只看得到自己的', async () => {
    const r = await as(db, A, `select id from public.profiles`)
    assert.deepEqual(r.rows.map((x) => x.id), [A])
  })

  test('暱稱不能有控制字元、零寬字元、方向控制字元，頭尾不能是空白', async () => {
    for (const name of ['\u202Eabc', '小\u200B甲', '\uFEFF小甲', '小甲\u2066', '   ', ' 小甲', '小甲 ', '\u3000小甲', '小\n甲', '\u3164']) {
      const t = await tryAs(db, A, `update public.profiles set display_name = $1 where id = $2`, [name, A])
      assert.equal(t.ok, false, JSON.stringify(name))
    }
    const ok = await as(db, A, `update public.profiles set display_name = '小 甲' where id = $1 returning display_name`, [A])
    assert.equal(ok.rows[0].display_name, '小 甲')
  })

  test('只能改暱稱，不能改 hidden、建立時間、id', async () => {
    for (const set of [`hidden = true`, `created_at = '1999-01-01'`, `id = '${B}'`]) {
      const t = await tryAs(db, A, `update public.profiles set ${set} where id = $1`, [A])
      assert.equal(t.ok, false, set)
    }
  })

  test('暱稱長度限制 1–30 字', async () => {
    assert.equal((await tryAs(db, A, `update public.profiles set display_name = '' where id = $1`, [A])).ok, false)
    assert.equal((await tryAs(db, A, `update public.profiles set display_name = repeat('長', 31) where id = $1`, [A])).ok, false)
  })
})

describe('排行榜', () => {
  let weekly

  before(async () => {
    // A：本週 60 題，前 45 題答對、後 15 題答錯，答錯的同一天又全部重做答對
    for (let i = 0; i < 60; i++) {
      const pick = i < 45 ? keys[i].a : keys[i].a === 'A' ? 'B' : 'A'
      await answer(db, A, keys[i].question_id, pick, true, `${i} seconds`)
    }
    for (let i = 45; i < 60; i++) await answer(db, A, keys[i].question_id, keys[i].a, true, '0 seconds')
    // B：本週只有 20 題全對（未達門檻）；另有一筆上週的作答
    for (let i = 0; i < 20; i++) await answer(db, B, keys[i].question_id, keys[i].a, true, `${i} seconds`)
    await answer(db, B, keys[70].question_id, keys[70].a, true, '8 days')
    weekly = (await as(db, A, `select * from public.leaderboard_weekly(50)`)).rows
  })

  test('週榜：達門檻的排前面，並標出自己', () => {
    assert.ok(weekly[0].is_me && weekly[0].qualified)
  })

  test('週榜：同一題只算本週第一次，重做錯題不會刷高正確率；送分題不算', () => {
    const me = weekly.find((r) => r.is_me)
    // A 的題目：前面判分測試的 001 對、002 錯、063 對（066 是送分題不算）＋ 60 題（45 對）
    assert.equal(me.answered, 63)
    assert.equal(me.correct, 47)
  })

  test('週榜：未達 50 題不排名', () => {
    const b = weekly.find((r) => !r.is_me && r.answered === 20)
    assert.ok(b && !b.qualified)
  })

  test('排行榜不回傳 user id', () => {
    assert.ok(!('user_id' in weekly[0]))
  })

  test('連續天數：今天往前算，中間斷一天就重算', async () => {
    // B：前 1–3 天每天 10 題（加上今天 20 題 → 連續 4 天）；前 5–6 天的另一段不算
    for (const day of [1, 2, 3, 5, 6]) {
      for (let i = 0; i < 10; i++) await answer(db, B, keys[i].question_id, keys[i].a, true, `${day} days`)
    }
    await syncedOnTime(db, B) // 當成每天都有連上網路、當天就同步
    const rows = (await as(db, B, `select * from public.leaderboard_streaks(10)`)).rows
    assert.equal(rows.find((r) => r.is_me)?.streak, 4)
    assert.ok(rows.some((r) => !r.is_me && r.streak === 1), 'A 今天有作答，應該是連續 1 天')
  })

  test('連續天數：一天不到 10 題不算', async () => {
    const C = '44444444-4444-4444-8444-444444444444'
    await createUser(db, C, '真名丙')
    for (let i = 0; i < 9; i++) await answer(db, C, keys[i].question_id, keys[i].a, true, `${i} seconds`)
    const rows = (await as(db, C, `select * from public.leaderboard_streaks(10)`)).rows
    assert.ok(!rows.some((r) => r.is_me))
  })
})

describe('排行榜防偽造', () => {
  const D = '77777777-7777-4777-8777-000000000001'
  const E = '77777777-7777-4777-8777-000000000002'
  let seq = 0
  const id = () => `77777777-0000-4000-8000-${String(++seq).padStart(12, '0')}`

  before(async () => {
    await createUser(db, D, '真名丁')
    await createUser(db, E, '真名戊')
  })

  test('同步時間由資料庫決定，前端送的會被蓋掉', async () => {
    const r = await as(
      db,
      D,
      `insert into public.answers (id, question_id, picked, correct, answered_at, synced_at)
       values ($1, '115090_1_001', 'C', true, now(), '1990-01-01') returning synced_at > now() - interval '1 minute' as fresh`,
      [id()],
    )
    assert.equal(r.rows[0].fresh, true)
  })

  test('回填 3 天前以前的作答：收下，但不列入連續天數', async () => {
    // 一次請求寫入過去 30 天、每天 10 題（今天沒有作答）
    const rows = []
    for (let d = 4; d <= 30; d++) for (let i = 0; i < 10; i++) rows.push(`('${id()}', '${keys[i].question_id}', '${keys[i].a}', true, now() - interval '${d} days')`)
    await as(db, D, `insert into public.answers (id, question_id, picked, correct, answered_at) values ${rows.join(',')}`)
    const stored = await db.query(`select count(*)::int as n, count(*) filter (where ranked)::int as ranked from public.answers where user_id = $1 and answered_at < now() - interval '3 days'`, [D])
    assert.deepEqual(stored.rows[0], { n: 270, ranked: 0 })
    const rows2 = (await as(db, D, `select * from public.leaderboard_streaks(10)`)).rows
    assert.ok(!rows2.some((r) => r.is_me))
  })

  test('預先寫入未來的作答：不列入排行榜，時間到了也不算', async () => {
    const r = await as(
      db,
      D,
      `insert into public.answers (id, question_id, picked, correct, answered_at)
       values ($1, '115090_1_002', 'B', true, now() + interval '2 days') returning ranked`,
      [id()],
    )
    assert.equal(r.rows[0].ranked, false)
  })

  test('3 天內的離線作答之後才同步，照常列入連續天數', async () => {
    for (const d of [0, 1, 2]) for (let i = 0; i < 10; i++) await answer(db, E, keys[i].question_id, keys[i].a, true, `${d} days`)
    const rows = (await as(db, E, `select * from public.leaderboard_streaks(10)`)).rows
    assert.equal(rows.find((r) => r.is_me)?.streak, 3)
  })

  test('週榜：本週先答錯、之後重做答對，只算第一次（隔天重做也一樣）', async () => {
    const F = '77777777-7777-4777-8777-000000000003'
    await createUser(db, F, '真名己')
    // 本週一開始時答錯 keys[79]，現在重做答對；其餘 50 題答對；再做一題送分題
    const wrong = keys[79].a === 'A' ? 'B' : 'A'
    await as(
      db,
      F,
      `insert into public.answers (id, question_id, picked, correct, answered_at)
       values ($1, $2, $3, false, date_trunc('week', now() at time zone 'Asia/Taipei') at time zone 'Asia/Taipei' + interval '1 minute')`,
      [id(), keys[79].question_id, wrong],
    )
    await syncedOnTime(db, F)
    await answer(db, F, keys[79].question_id, keys[79].a)
    for (let i = 0; i < 50; i++) await answer(db, F, keys[i].question_id, keys[i].a)
    await answer(db, F, '115090_1_066', 'A')
    const me = (await as(db, F, `select * from public.leaderboard_weekly(50)`)).rows.find((r) => r.is_me)
    assert.deepEqual([me.answered, me.correct], [51, 50])
  })
})

describe('模擬考', () => {
  let mockSeq = 0
  const P = '115090_2' // 有 5 題一律給分、1 題一題多解
  let paperKeys

  /** 以使用者身分交一次模擬考：started 是多久以前開始，minutes 是作答幾分鐘 */
  const submit = (userId, paperId, picks, started = '3 hours', minutes = 100) =>
    tryAs(
      db,
      userId,
      `insert into public.mock_exams (id, paper_id, started_at, submitted_at, picks)
       values ($1, $2, now() - $3::interval, now() - $3::interval + make_interval(mins => $4), $5)`,
      [`dddddddd-0000-4000-8000-${String(++mockSeq).padStart(12, '0')}`, paperId, started, minutes, JSON.stringify(picks)],
    )

  // 前 n 題（不含送分題）答對、其餘答錯；回傳 picks 和預期分數
  const attempt = (n) => {
    const picks = {}
    let score = 0
    let i = 0
    for (const k of paperKeys) {
      if (k.free_point) {
        score++
        continue
      }
      const ok = i++ < n
      picks[k.question_id] = ok ? k.answers[0] : ['A', 'B', 'C', 'D'].find((l) => !k.answers.includes(l))
      if (ok) score++
    }
    return { picks, score }
  }

  // 這份考卷寫 n 題，全部答錯
  const wrongPicks = async (paperId, n) =>
    Object.fromEntries(
      (
        await db.query(`select question_id, answers from public.question_keys where paper_id = $1 and not free_point order by 1 limit $2`, [paperId, n])
      ).rows.map((k) => [k.question_id, ['A', 'B', 'C', 'D'].find((l) => !k.answers.includes(l))]),
    )

  const board = async (userId, paper = null) =>
    (await as(db, userId, `select * from public.leaderboard_mock($1)`, [paper])).rows

  before(async () => {
    paperKeys = (
      await db.query(`select question_id, answers, free_point from public.question_keys where question_id like $1 order by 1`, [`${P}_%`])
    ).rows
  })

  test('分數依正解現算：送分題不論有沒有作答都給分，滿分 100', async () => {
    const { picks, score } = attempt(60)
    assert.equal((await submit(A, P, picks)).ok, true)
    const me = (await board(A, P)).find((r) => r.is_me)
    assert.deepEqual([me.score, me.total, me.seconds], [score, 100, 6000])
    assert.equal(score, 65)
  })

  test('沒出題的送分題也算分：114020_1 其他全錯得 1 分', async () => {
    assert.equal((await submit(B, '114020_1', await wrongPicks('114020_1', 50))).ok, true)
    const me = (await board(B, '114020_1')).find((r) => r.is_me)
    assert.deepEqual([me.score, me.total], [1, 100])
  })

  test('同一份考卷只採計第一次', async () => {
    assert.equal((await submit(A, P, attempt(90).picks, '1 hour', 30)).ok, true)
    assert.equal((await board(A, P)).find((r) => r.is_me).score, 65)
  })

  test('不指定考卷：取各考卷第一次中最好的一次，並列出考過幾份', async () => {
    assert.equal((await submit(A, '114020_1', await wrongPicks('114020_1', 50))).ok, true)
    const me = (await board(A)).find((r) => r.is_me)
    assert.deepEqual([me.paper_id, me.score, me.papers], [P, 65, 2])
  })

  test('同分時用時短的排前面', async () => {
    // B 在 P 考出和 A 一樣的 65 分，但只用 50 分鐘
    assert.equal((await submit(B, P, attempt(60).picks, '3 hours', 50)).ok, true)
    const rows = await board(A, P)
    assert.deepEqual(rows.map((r) => r.is_me), [false, true])
  })

  test('排行榜不回傳 user id 或作答內容', async () => {
    const row = (await board(A))[0]
    assert.ok(!('user_id' in row) && !('picks' in row))
  })

  test('補一筆開始時間更早的模擬考，不會取代第一次', async () => {
    const G = '88888888-8888-4888-8888-000000000001'
    await createUser(db, G, '真名庚')
    assert.equal((await submit(G, P, attempt(10).picks, '1 hour', 30)).ok, true)
    // 開始、交卷都填 2000 年，滿分、0 秒
    const t = await tryAs(
      db,
      G,
      `insert into public.mock_exams (id, paper_id, started_at, submitted_at, picks) values ($1, $2, '2000-01-01', '2000-01-01', $3)`,
      [`dddddddd-0000-4000-8000-${String(++mockSeq).padStart(12, '0')}`, P, JSON.stringify(attempt(95).picks)],
    )
    assert.equal(t.ok, true)
    const me = (await board(G, P)).find((r) => r.is_me)
    assert.deepEqual([me.score, me.seconds], [attempt(10).score, 1800])
  })

  test('第一次的時間不合理（開始時間太舊、不到 10 分鐘交卷）就沒有成績，也不會改採第二次', async () => {
    const H = '88888888-8888-4888-8888-000000000002'
    await createUser(db, H, '真名辛')
    assert.equal((await submit(H, P, attempt(95).picks, '5 days', 100)).ok, true) // 5 天前開始
    assert.equal((await submit(H, P, attempt(95).picks, '1 hour', 30)).ok, true)
    assert.equal((await submit(H, '113020_1', {}, '1 hour', 5)).ok, true) // 5 分鐘就交卷
    assert.ok(!(await board(H)).some((r) => r.is_me))
  })

  test('寫不到 50 題就沒有成績，也不會改採第二次；剛好 50 題的有', async () => {
    const I = '88888888-8888-4888-8888-000000000003'
    await createUser(db, I, '真名壬')
    assert.equal((await submit(I, P, {}, '3 hours', 120)).ok, true) // 點進去就離開，時間到自動交白卷
    assert.equal((await submit(I, P, attempt(95).picks, '1 hour', 30)).ok, true)
    assert.equal((await submit(I, '113020_1', await wrongPicks('113020_1', 49))).ok, true)
    assert.ok(!(await board(I)).some((r) => r.is_me))
    assert.equal((await submit(I, '114020_1', await wrongPicks('114020_1', 50))).ok, true)
    assert.equal((await board(I)).find((r) => r.is_me).paper_id, '114020_1')
  })

  test('migration 之前就在榜上、寫不到 50 題的也拿掉', async () => {
    const J = '88888888-8888-4888-8888-000000000004'
    await createUser(db, J, '真名癸')
    assert.equal((await submit(J, P, {})).ok, true)
    assert.equal((await submit(J, '114020_1', await wrongPicks('114020_1', 50))).ok, true)
    await db.query(`update public.mock_exams set ranked = true where user_id = $1`, [J]) // 舊的紀錄一律是 true
    assert.equal((await board(J)).find((r) => r.is_me).papers, 2)
    await applyMigration(db, migrations.find((m) => m.includes('mock_min_answers')))
    const me = (await board(J)).find((r) => r.is_me)
    assert.deepEqual([me.paper_id, me.papers], ['114020_1', 1])
  })

  test('超過 2 小時交卷會被拒絕', async () => {
    assert.equal((await submit(A, '113020_1', {}, '5 hours', 125)).ok, false)
  })

  test('picks 只能有這份考卷的題目，答案只能是 A–D', async () => {
    assert.equal((await submit(A, '113020_1', { '113020_2_001': 'A' })).ok, false)
    assert.equal((await submit(A, '113020_1', { '113020_1_001': 'E' })).ok, false)
    assert.equal((await submit(A, '113020_1', { '113020_1_1': 'A' })).ok, false)
    assert.equal((await submit(A, '113020_1', ['A'])).ok, false)
  })

  test('看不到別人的模擬考，也不能替別人交', async () => {
    const r = await as(db, B, `select count(*)::int as n from public.mock_exams where user_id <> $1`, [B])
    assert.equal(r.rows[0].n, 0)
    const t = await tryAs(
      db,
      A,
      `insert into public.mock_exams (id, user_id, paper_id, started_at, submitted_at, picks)
       values ('eeeeeeee-0000-4000-8000-000000000001', $1, '113020_1', now() - interval '1 hour', now(), '{}')`,
      [B],
    )
    assert.equal(t.ok, false)
  })

  test('交卷後不能修改或刪除', async () => {
    for (const sql of [`update public.mock_exams set picks = '{}'`, `delete from public.mock_exams`]) {
      const t = await tryAs(db, A, sql)
      assert.ok(!t.ok || t.res.affectedRows === 0, sql)
    }
  })

  test('未登入不能讀寫模擬考，也不能看模擬考排行榜', async () => {
    assert.equal((await as(db, null, `select count(*)::int as n from public.mock_exams`)).rows[0].n, 0)
    assert.equal((await submit(null, '113020_1', {})).ok, false)
    assert.equal((await tryAs(db, null, `select * from public.leaderboard_mock()`)).ok, false)
  })
})

describe('回報疑義', () => {
  let reportSeq = 0
  const DEVICE = 'ffffffff-0000-4000-8000-000000000001'

  /** 以某個身分（null 為未登入）送一筆回報；extra 可以覆寫欄位 */
  const report = (userId, extra = {}) => {
    const row = {
      id: `ffffffff-1111-4000-8000-${String(++reportSeq).padStart(12, '0')}`,
      device_id: `ffffffff-2222-4000-8000-${String(reportSeq).padStart(12, '0')}`, // 預設每筆不同裝置，不會撞到頻率限制
      question_id: `115090_1_${String((reportSeq % 100) + 1).padStart(3, '0')}`, // 預設輪流不同題目，不會撞到同一題的匿名上限
      reason: 'answer',
      note: '正解應該是 B',
      ...extra,
    }
    const cols = Object.keys(row)
    return tryAs(
      db,
      userId,
      `insert into public.reports (${cols.join(', ')}) values (${cols.map((_, i) => `$${i + 1}`).join(', ')})`,
      cols.map((c) => row[c]),
    )
  }
  const stored = async (id) => (await db.query(`select * from public.reports where id = $1`, [id])).rows[0]

  test('沒登入也能回報，user_id 是 null', async () => {
    assert.equal((await report(null, { id: 'ffffffff-3333-4000-8000-000000000001' })).ok, true)
    assert.equal((await stored('ffffffff-3333-4000-8000-000000000001')).user_id, null)
  })

  test('登入時自動帶入 user_id', async () => {
    assert.equal((await report(A, { id: 'ffffffff-3333-4000-8000-000000000002' })).ok, true)
    assert.equal((await stored('ffffffff-3333-4000-8000-000000000002')).user_id, A)
  })

  test('不能冒用別人的 user_id；沒登入也不能填 user_id', async () => {
    assert.equal((await report(A, { user_id: B })).ok, false)
    assert.equal((await report(null, { user_id: B })).ok, false)
  })

  test('登入的人也可以送匿名回報（換帳號後才送出的回報）', async () => {
    const id = 'ffffffff-3333-4000-8000-000000000004'
    assert.equal((await report(A, { id, user_id: null })).ok, true)
    assert.equal((await stored(id)).user_id, null)
  })

  test('處理狀態、備註、建立時間由資料庫決定', async () => {
    const id = 'ffffffff-3333-4000-8000-000000000003'
    const t = await report(null, { id, status: 'fixed', admin_note: '已處理', created_at: '2000-01-01T00:00:00Z' })
    assert.equal(t.ok, true)
    const r = await stored(id)
    assert.equal(r.status, 'open')
    assert.equal(r.admin_note, null)
    assert.ok(new Date(r.created_at).getFullYear() > 2000)
  })

  test('可以回報詳解有誤', async () => {
    assert.equal((await report(null, { reason: 'explanation' })).ok, true)
  })

  test('原因、題目 id、答案、補充說明長度都有檢查', async () => {
    assert.equal((await report(null, { reason: 'spam' })).ok, false)
    assert.equal((await report(null, { question_id: 'x' })).ok, false)
    assert.equal((await report(null, { picked: 'E' })).ok, false)
    assert.equal((await report(null, { note: '長'.repeat(501) })).ok, false)
    assert.equal((await report(null, { note: '長'.repeat(500), picked: 'C', build: '0afa325' })).ok, true)
  })

  test('同一台裝置每分鐘最多 5 筆', async () => {
    const results = []
    for (let i = 0; i < 6; i++) results.push((await report(null, { device_id: DEVICE })).ok)
    assert.deepEqual(results, [true, true, true, true, true, false])
  })

  test('沒有人讀得到、改得到、刪得到回報', async () => {
    for (const user of [A, null]) {
      const r = await tryAs(db, user, `select * from public.reports`)
      assert.ok(!r.ok || r.res.rows.length === 0, `${user ?? '未登入'} 讀到了回報`)
      for (const sql of [`update public.reports set status = 'fixed'`, `delete from public.reports`]) {
        const t = await tryAs(db, user, sql)
        assert.ok(!t.ok || t.res.affectedRows === 0, sql)
      }
    }
  })

  test('匿名回報同一題每小時最多 10 筆，其他題目和登入的人不受影響', async () => {
    const Q = '113020_1_050'
    for (let i = 0; i < 10; i++) assert.equal((await report(null, { question_id: Q })).ok, true, `第 ${i + 1} 筆`)
    const blocked = await report(null, { question_id: Q })
    assert.equal(blocked.ok, false)
    assert.match(blocked.error, /這題目前匿名回報太多/)
    assert.equal((await report(null, { question_id: '113020_1_051' })).ok, true)
    assert.equal((await report(B, { question_id: Q })).ok, true)
  })

  test('匿名回報全站每天最多 1,000 筆，登入的人不受影響', async () => {
    const used = (await db.query(`select used from public.rate_limits where name = 'reports_anon'`)).rows[0].used
    await setUsed('reports_anon', 'day', 999)
    assert.equal((await report(null)).ok, true)
    const blocked = await report(null)
    assert.equal(blocked.ok, false)
    assert.match(blocked.error, /目前匿名回報太多/)
    assert.equal((await report(B)).ok, true)
    assert.ok(used > 0 && used < 999, '前面的匿名回報有計數')
    await setUsed('reports_anon', 'day', used) // 還原，後面的測試還要回報
  })

  test('登入的人每天最多回報 100 筆', async () => {
    await setUsed(`reports:${A}`, 'day', 99)
    assert.equal((await report(A)).ok, true)
    const blocked = await report(A)
    assert.equal(blocked.ok, false)
    assert.match(blocked.error, /今天回報太多/)
  })
})

describe('回報疑義和使用統計的裝置代碼分開', () => {
  test('migration 把已經有的回報換成新的亂數，其他內容不變，和使用統計對不起來', async () => {
    const shared = 'edededed-0000-4000-8000-000000000001'
    const id = 'edededed-0000-4000-8000-0000000000aa'
    await db.query(`insert into public.usage_daily (device_id, day, character_mode, signed_in) values ($1, current_date, true, true)`, [shared])
    await db.query(`insert into public.reports (id, user_id, device_id, question_id, reason, note) values ($1, $2, $3, '115090_1_001', 'typo', '缺字')`, [id, B, shared])
    const before = (await db.query(`select * from public.reports where id = $1`, [id])).rows[0]
    await applyMigration(db, migrations.find((f) => f.includes('report_device')))
    const after = (await db.query(`select * from public.reports where id = $1`, [id])).rows[0]
    assert.notEqual(after.device_id, shared)
    assert.deepEqual({ ...after, device_id: null }, { ...before, device_id: null })
    const linked = await db.query(`select 1 from public.reports r join public.usage_daily u on u.device_id = r.device_id`)
    assert.equal(linked.rows.length, 0)
    await db.query(`delete from public.reports where id = $1`, [id])
    await db.query(`delete from public.usage_daily where device_id = $1`, [shared])
  })
})

describe('匿名使用統計', () => {
  const DEV = 'abababab-0000-4000-8000-000000000001'
  const ping = (userId, answered, device = DEV, extra = { cm: true, signed: false, build: 'abc1234' }) =>
    tryAs(db, userId, `select public.ping_usage($1, $2, $3, $4, $5)`, [device, answered, extra.cm, extra.signed, extra.build])
  const row = async (device = DEV) =>
    (await db.query(`select * from public.usage_daily where device_id = $1`, [device])).rows

  test('沒登入也能記錄，同一台裝置同一天只有一筆', async () => {
    assert.equal((await ping(null, 3)).ok, true)
    assert.equal((await ping(null, 8)).ok, true)
    const rows = await row()
    assert.equal(rows.length, 1)
    assert.equal(rows[0].answered, 8)
  })

  test('作答題數只增不減（重送或亂序時舊的數字不會蓋掉新的）', async () => {
    assert.equal((await ping(null, 5)).ok, true)
    assert.equal((await row())[0].answered, 8)
  })

  test('登入過一次就記成有登入；日期由資料庫用台灣時間決定', async () => {
    assert.equal((await ping(A, 9, DEV, { cm: false, signed: true, build: 'x' })).ok, true)
    assert.equal((await ping(null, 9, DEV, { cm: false, signed: false, build: 'x' })).ok, true)
    const r = (await row())[0]
    assert.equal(r.signed_in, true)
    assert.equal(r.character_mode, false)
    const today = (await db.query(`select (now() at time zone 'Asia/Taipei')::date as d`)).rows[0].d
    assert.equal(r.day.toISOString(), today.toISOString())
  })

  test('最遠走到哪一步只往前不往回；舊版前端不帶這個參數，照樣能記，也不會清掉', async () => {
    const device = 'abababab-0000-4000-8000-000000000002'
    const old = { device, answered: 0, character_mode: true, signed_in: false, build: 'abc1234' }
    // PostgREST 用參數名稱呼叫，沒給的用預設值
    const call = (args) =>
      tryAs(db, null, `select public.ping_usage(${Object.keys(args).map((n, i) => `${n} => $${i + 1}`).join(', ')})`, Object.values(args))
    for (const [sent, kept] of [[null, null], [0, 0], [4, 4], [2, 4], [null, 4], [7, 7]]) {
      const r = await call(sent === null ? old : { ...old, step: sent })
      assert.equal(r.ok, true, r.error)
      assert.equal((await row(device))[0].step, kept, `送 ${sent ?? '舊版'}`)
    }
    for (const step of [-1, 8]) assert.equal((await call({ ...old, step })).ok, false)
    // 兩個同名函式並存的話，舊版前端的呼叫會對不上是哪一個
    assert.equal((await db.query(`select 1 from pg_proc where proname = 'ping_usage'`)).rows.length, 1)
  })

  test('聲音：今天開過一次就算有開，聽了幾句只增不減；舊版前端不帶這兩個參數，不會清掉', async () => {
    const device = 'abababab-0000-4000-8000-000000000003'
    const old = { device, answered: 0, character_mode: true, signed_in: false, build: 'abc1234', step: 4 }
    const call = (args) =>
      tryAs(db, null, `select public.ping_usage(${Object.keys(args).map((n, i) => `${n} => $${i + 1}`).join(', ')})`, Object.values(args))
    for (const [sent, kept] of [
      [{}, [null, null]], // 舊版前端
      [{ sound: false, voices: 0 }, [false, 0]],
      [{}, [false, 0]],
      [{ sound: true, voices: 3 }, [true, 3]],
      [{ sound: false, voices: 1 }, [true, 3]], // 關掉了，或舊的晚到
      [{}, [true, 3]],
    ]) {
      const r = await call({ ...old, ...sent })
      assert.equal(r.ok, true, r.error)
      const { sound, voices } = (await row(device))[0]
      assert.deepEqual([sound, voices], kept, `送 ${JSON.stringify(sent)}`)
    }
    for (const voices of [-1, 5001]) assert.equal((await call({ ...old, sound: true, voices })).ok, false)
    assert.equal((await db.query(`select 1 from pg_proc where proname = 'ping_usage'`)).rows.length, 1)
  })

  test('不記錄 user id：登入時呼叫也連不回是誰', async () => {
    const cols = (await db.query(`select column_name from information_schema.columns where table_name = 'usage_daily'`)).rows.map((c) => c.column_name)
    assert.ok(!cols.includes('user_id'), cols.join(','))
  })

  test('題數超出範圍、沒有裝置代碼會被拒絕', async () => {
    assert.equal((await ping(null, -1)).ok, false)
    assert.equal((await ping(null, 5001)).ok, false)
    assert.equal((await ping(null, 1, null)).ok, false)
  })

  test('每天最多記 5,000 台新裝置：超過的不記也不報錯，已經記過的裝置照常更新', async () => {
    await setUsed('usage_new_devices', 'day', 5000)
    const NEW = 'abababab-0000-4000-8000-000000000099'
    assert.equal((await ping(null, 3, NEW)).ok, true)
    assert.equal((await row(NEW)).length, 0)
    assert.equal((await ping(null, 20)).ok, true)
    assert.equal((await row())[0].answered, 20)
    await setUsed('usage_new_devices', 'day', 0)
    assert.equal((await ping(null, 3, NEW)).ok, true)
    assert.equal((await row(NEW)).length, 1)
    // 已經記過的裝置再送一次，不會再用掉額度
    assert.equal((await ping(null, 4, NEW)).ok, true)
    const used = await db.query(`select used from public.rate_limits where name = 'usage_new_devices'`)
    assert.equal(used.rows[0].used, 1)
  })

  test('沒有人能直接讀寫這張表', async () => {
    for (const user of [A, null]) {
      const r = await tryAs(db, user, `select * from public.usage_daily`)
      assert.ok(!r.ok || r.res.rows.length === 0, `${user ?? '未登入'} 讀到了使用統計`)
      const ins = await tryAs(db, user, `insert into public.usage_daily (device_id, day, character_mode, signed_in) values ($1, current_date, true, true)`, ['cdcdcdcd-0000-4000-8000-000000000001'])
      assert.equal(ins.ok, false)
      for (const sql of [`update public.usage_daily set answered = 4999`, `delete from public.usage_daily`]) {
        const t = await tryAs(db, user, sql)
        assert.ok(!t.ok || t.res.affectedRows === 0, sql)
      }
    }
  })
})

describe('送禮', () => {
  let giftSeq = 0
  const give = (userId, extra = {}) => {
    const g = { character: 'fei', gift: 'strawberry_cake', price: 60, stage: 0, line: 'fei-gift-001', ...extra }
    return tryAs(
      db,
      userId,
      `insert into public.gifts (id, character_id, gift_id, price, stage, line_id, given_at)
       values ($1, $2, $3, $4, $5, $6, now())`,
      [`fafafafa-0000-4000-8000-${String(++giftSeq).padStart(12, '0')}`, g.character, g.gift, g.price, g.stage, g.line],
    )
  }

  test('登入後可以送禮，user_id 自動帶入', async () => {
    assert.equal((await give(A)).ok, true)
    const r = await as(db, A, `select user_id, gift_id from public.gifts`)
    assert.deepEqual(r.rows, [{ user_id: A, gift_id: 'strawberry_cake' }])
  })

  test('同一個 id 重送不會重複', async () => {
    const id = 'fafafafa-1111-4000-8000-000000000001'
    const sql = `insert into public.gifts (id, character_id, gift_id, price, stage, given_at)
                 values ($1, 'yiqing', 'latte', 20, 0, now()) on conflict (id) do nothing`
    await as(db, A, sql, [id])
    await as(db, A, sql, [id])
    const r = await as(db, A, `select count(*)::int as n from public.gifts where id = $1`, [id])
    assert.equal(r.rows[0].n, 1)
  })

  test('看不到別人送的禮物，也不能替別人送', async () => {
    const r = await as(db, B, `select count(*)::int as n from public.gifts`)
    assert.equal(r.rows[0].n, 0)
    const t = await tryAs(
      db,
      B,
      `insert into public.gifts (id, user_id, character_id, gift_id, price, stage, given_at)
       values ('fafafafa-2222-4000-8000-000000000001', $1, 'fei', 'latte', 20, 0, now())`,
      [A],
    )
    assert.equal(t.ok, false)
  })

  test('欄位格式與範圍有檢查', async () => {
    assert.equal((await give(A, { character: 'Fei!' })).ok, false)
    assert.equal((await give(A, { gift: 'x'.repeat(41) })).ok, false)
    assert.equal((await give(A, { price: -1 })).ok, false)
    assert.equal((await give(A, { price: 1001 })).ok, false)
    assert.equal((await give(A, { stage: 6 })).ok, false)
    assert.equal((await give(A, { line: 'x'.repeat(61) })).ok, false)
  })

  test('送出去就不能修改或刪除', async () => {
    for (const sql of [`update public.gifts set price = 0`, `delete from public.gifts`]) {
      const t = await tryAs(db, A, sql)
      assert.ok(!t.ok || t.res.affectedRows === 0, sql)
    }
  })

  test('未登入不能讀寫', async () => {
    const r = await tryAs(db, null, `select * from public.gifts`)
    assert.ok(!r.ok || r.res.rows.length === 0)
    assert.equal((await give(null)).ok, false)
  })
})

describe('刪除帳號', () => {
  const C = '55555555-5555-4555-8555-555555555555'
  const count = async (table, col = 'user_id') =>
    (await db.query(`select count(*)::int as n from public.${table} where ${col} = $1`, [C])).rows[0].n

  before(async () => {
    await createUser(db, C, '真名丙')
    await answer(db, C, keys[0].question_id, keys[0].a)
    await as(
      db,
      C,
      `insert into public.mock_exams (id, paper_id, started_at, submitted_at, picks)
       values ('cccccccc-0000-4000-8000-000000000001', '115090_1', now() - interval '3 hours', now() - interval '1 hour', '{}')`,
    )
    await as(
      db,
      C,
      `insert into public.gifts (id, character_id, gift_id, price, stage, given_at)
       values ('cccccccc-1111-4000-8000-000000000001', 'fei', 'latte', 20, 0, now())`,
    )
    await as(
      db,
      C,
      `insert into public.reports (id, device_id, question_id, reason)
       values ('cccccccc-2222-4000-8000-000000000001', 'cccccccc-3333-4000-8000-000000000001', '115090_1_001', 'typo')`,
    )
  })

  test('沒登入不能呼叫', async () => {
    assert.equal((await tryAs(db, null, `select public.delete_my_account()`)).ok, false)
  })

  test('刪掉自己的帳號與所有資料；回報留著但連不回是誰；別人的資料不受影響', async () => {
    const othersBefore = (await db.query(`select count(*)::int as n from public.answers where user_id <> $1`, [C])).rows[0].n
    assert.equal(await count('answers'), 1)
    assert.equal((await tryAs(db, C, `select public.delete_my_account()`)).ok, true)
    assert.equal((await db.query(`select count(*)::int as n from auth.users where id = $1`, [C])).rows[0].n, 0)
    assert.equal(await count('profiles', 'id'), 0)
    for (const table of ['answers', 'mock_exams', 'gifts', 'reports']) assert.equal(await count(table), 0, table)
    const r = await db.query(`select user_id from public.reports where id = 'cccccccc-2222-4000-8000-000000000001'`)
    assert.deepEqual(r.rows, [{ user_id: null }])
    const othersAfter = (await db.query(`select count(*)::int as n from public.answers where user_id <> $1`, [C])).rows[0].n
    assert.equal(othersAfter, othersBefore)
  })
})

describe('帳號密碼註冊', () => {
  const signUp = (id, email, provider = 'email') =>
    db
      .query(`insert into auth.users (id, email, raw_app_meta_data) values ($1, $2, $3)`, [
        id,
        email,
        JSON.stringify({ provider, providers: [provider] }),
      ])
      .then(
        () => true,
        () => false,
      )

  test('Email 方式只接受「帳號名稱@users.invalid」', async () => {
    assert.equal(await signUp('66666666-6666-4666-8666-000000000001', 'roger_01@users.invalid'), true)
    assert.equal(await signUp('66666666-6666-4666-8666-000000000002', 'someone@gmail.com'), false)
    assert.equal(await signUp('66666666-6666-4666-8666-000000000003', 'ab@users.invalid'), false) // 太短
    assert.equal(await signUp('66666666-6666-4666-8666-000000000004', 'Roger@users.invalid'), false) // 前端會轉小寫
    assert.equal(await signUp('66666666-6666-4666-8666-000000000005', 'a.b_c@users.invalid'), false)
  })

  test('註冊後預設暱稱一樣是「同學」加四碼，不是帳號名稱', async () => {
    const r = await db.query(`select display_name from public.profiles where id = '66666666-6666-4666-8666-000000000001'`)
    assert.match(r.rows[0].display_name, /^同學[0-9A-F]{4}$/)
  })

  test('不能改成真實的 Email', async () => {
    const r = await db
      .query(`update auth.users set email = 'someone@gmail.com' where id = '66666666-6666-4666-8666-000000000001'`)
      .then(
        () => true,
        () => false,
      )
    assert.equal(r, false)
  })

  test('Google 登入不受影響', async () => {
    assert.equal(await signUp('66666666-6666-4666-8666-000000000006', 'someone@gmail.com', 'google'), true)
  })

  test('Google 帳號也不能把 Email 改成別人的 Email 或帳號名稱', async () => {
    const G = '66666666-6666-4666-8666-000000000006'
    await db.query(`insert into auth.identities (user_id, provider, identity_data) values ($1, 'google', '{"email": "someone@gmail.com"}')`, [G])
    for (const email of ['victim@gmail.com', 'taken_name@users.invalid']) {
      const ok = await db.query(`update auth.users set email = $2 where id = $1`, [G, email]).then(() => true, () => false)
      assert.equal(ok, false, email)
    }
  })

  test('Google 帳號的 Email 換了（Google 身分上的 Email 先更新），可以同步過來', async () => {
    const G = '66666666-6666-4666-8666-000000000006'
    await db.query(`update auth.identities set identity_data = '{"email": "new@gmail.com"}' where user_id = $1`, [G])
    await db.query(`update auth.users set email = 'new@gmail.com' where id = $1`, [G])
    // Email 沒變的更新（GoTrue 登入時會整筆更新）不受影響
    await db.query(`update auth.users set email = 'new@gmail.com' where id = $1`, [G])
  })
})

describe('寫入數量限制', () => {
  const Q = '99999999-9999-4999-8999-000000000001'
  let seq = 0
  const id = () => `99999999-0000-4000-8000-${String(++seq).padStart(12, '0')}`
  const insertAnswers = (n, ids = Array.from({ length: n }, id)) =>
    tryAs(
      db,
      Q,
      `insert into public.answers (id, question_id, picked, correct, answered_at)
       select x::uuid, '115090_1_001', 'C', true, now() from unnest($1::text[]) as x
       on conflict (id) do nothing`,
      [ids],
    )

  before(async () => {
    await createUser(db, Q, '真名壬')
  })

  test('作答每人每天最多 10,000 筆，超過的整批拒絕', async () => {
    assert.equal((await insertAnswers(500)).ok, true) // 前端一批 500 筆
    await setUsed(`answers:${Q}`, 'day', 9998)
    const blocked = await insertAnswers(3)
    assert.equal(blocked.ok, false)
    assert.match(blocked.error, /今天寫入的紀錄太多了/)
    const n = (await db.query(`select count(*)::int as n from public.answers where user_id = $1`, [Q])).rows[0].n
    assert.equal(n, 500, '被拒絕的那批一筆都沒寫進去')
    assert.equal((await insertAnswers(2)).ok, true)
    assert.equal((await insertAnswers(1)).ok, false)
  })

  test('重送已經存在的作答（upsert）不算額度', async () => {
    const ids = [id(), id()]
    await setUsed(`answers:${Q}`, 'day', 9000)
    assert.equal((await insertAnswers(2, ids)).ok, true)
    await setUsed(`answers:${Q}`, 'day', 10000)
    assert.equal((await insertAnswers(2, ids)).ok, true)
  })

  test('別人的額度不受影響', async () => {
    assert.equal((await answer(db, B, '115090_1_001', 'C')).correct, true)
  })

  test('模擬考每人每天最多 100 次、送禮最多 300 次', async () => {
    await setUsed(`mock_exams:${Q}`, 'day', 100)
    const mock = await tryAs(
      db,
      Q,
      `insert into public.mock_exams (id, paper_id, started_at, submitted_at, picks) values ($1, '115090_1', now() - interval '1 hour', now(), '{}')`,
      [id()],
    )
    assert.equal(mock.ok, false)
    await setUsed(`gifts:${Q}`, 'day', 299)
    const gift = (gid) =>
      tryAs(db, Q, `insert into public.gifts (id, character_id, gift_id, price, stage, given_at) values ($1, 'fei', 'latte', 20, 0, now())`, [gid])
    assert.equal((await gift(id())).ok, true)
    assert.equal((await gift(id())).ok, false)
  })

  test('沒有人讀得到計數，也不能自己呼叫 take_quota', async () => {
    for (const user of [Q, null]) {
      const r = await tryAs(db, user, `select * from public.rate_limits`)
      assert.ok(!r.ok || r.res.rows.length === 0)
      const t = await tryAs(db, user, `select public.take_quota('x', 'day', 1)`)
      assert.equal(t.ok, false)
      for (const sql of [`update public.rate_limits set used = 0`, `delete from public.rate_limits`]) {
        const u = await tryAs(db, user, sql)
        assert.ok(!u.ok || u.res.affectedRows === 0, sql)
      }
    }
  })
})

describe('排行榜隱藏與門檻', () => {
  test('hidden 的人別人看不到，自己看得到', async () => {
    await db.query(`update public.profiles set hidden = true where id = $1`, [A])
    try {
      for (const fn of ['leaderboard_weekly()', 'leaderboard_mock()']) {
        const others = (await as(db, B, `select * from public.${fn}`)).rows
        const self = (await as(db, A, `select * from public.${fn}`)).rows
        assert.ok(!others.some((r) => !r.is_me && r.display_name === self.find((x) => x.is_me)?.display_name), fn)
        assert.ok(self.some((r) => r.is_me), `${fn}：自己還看得到`)
      }
      // 連續天數：E 有連續 3 天（排行榜防偽造的測試），隱藏後 B 看不到
      const E = '77777777-7777-4777-8777-000000000002'
      await db.query(`update public.profiles set hidden = true where id = $1`, [E])
      const streakOthers = (await as(db, B, `select count(*)::int as n from public.leaderboard_streaks() where streak = 3`)).rows[0].n
      const streakSelf = (await as(db, E, `select * from public.leaderboard_streaks()`)).rows
      assert.equal(streakOthers, 0)
      assert.equal(streakSelf.find((r) => r.is_me)?.streak, 3)
    } finally {
      await db.query(`update public.profiles set hidden = false`)
    }
  })

  test('門檻參數不能調低：連續天數傳 1 也要一天 10 題，週榜傳 0 也要 50 題才排名', async () => {
    const C = '44444444-4444-4444-8444-444444444444' // 今天只做了 9 題
    assert.ok(!(await as(db, C, `select * from public.leaderboard_streaks(1)`)).rows.some((r) => r.is_me))
    const b = (await as(db, B, `select * from public.leaderboard_weekly(0)`)).rows.find((r) => r.is_me)
    assert.ok(b.answered < 50 && !b.qualified)
  })
})

describe('同步與排行榜效能', () => {
  const R = 'abcdabcd-0000-4000-8000-000000000001'
  let seq = 0
  const id = () => `abcdabcd-1111-4000-8000-${String(++seq).padStart(12, '0')}`
  const days = async () =>
    (await db.query(`select day::text, answered from public.answer_days where user_id = $1 order by day`, [R])).rows

  before(async () => {
    await createUser(db, R, '真名癸')
  })

  test('每天題數：作答寫入時加一，不列入排行榜的（回填、沒有正解）不算', async () => {
    await answer(db, R, '115090_1_001', 'C')
    await answer(db, R, '115090_1_002', 'A', true, '10 days') // 回填
    await answer(db, R, '999999_1_001', 'A') // 沒有正解
    const rows = await days()
    assert.equal(rows.length, 1)
    assert.equal(rows[0].answered, 1)
  })

  test('每天題數：upsert 重送已存在的作答不會重複計算', async () => {
    const same = id()
    for (let i = 0; i < 2; i++) {
      await as(
        db,
        R,
        `insert into public.answers (id, question_id, picked, correct, answered_at) values ($1, '115090_1_003', 'A', true, now())
         on conflict (id) do nothing`,
        [same],
      )
    }
    assert.equal((await days())[0].answered, 2)
  })

  test('每天題數：沒有人讀得到，刪除帳號時一起刪掉', async () => {
    for (const user of [R, null]) {
      const r = await tryAs(db, user, `select * from public.answer_days`)
      assert.ok(!r.ok || r.res.rows.length === 0)
    }
    const T = 'abcdabcd-0000-4000-8000-000000000002'
    await createUser(db, T, '真名子')
    await answer(db, T, '115090_1_001', 'C')
    assert.equal((await tryAs(db, T, `select public.delete_my_account()`)).ok, true)
    assert.equal((await db.query(`select count(*)::int as n from public.answer_days where user_id = $1`, [T])).rows[0].n, 0)
  })

  test('先作答、之後才匯入正解：重新判分時補算每天題數', async () => {
    // ROGER 那筆作答是套用第一個 migration 後就寫入的（那時還沒有 trigger、也還沒有正解），
    // 匯入正解重新判分時 graded 才變成 true，靠的是 recount_answer_day
    const rows = (await db.query(`select answered from public.answer_days where user_id = $1`, [ROGER])).rows
    assert.deepEqual(rows, [{ answered: 1 }])
  })

  test('既有的作答在 migration 時補算每天題數', async () => {
    // 套用前的資料：一筆已判分的作答
    const fresh = await createDb()
    const at = migrations.indexOf('20261025230000_sync_and_leaderboard_perf.sql')
    for (const m of migrations.slice(0, at)) await applyMigration(fresh, m)
    await applySeed(fresh)
    await createUser(fresh, R, '真名癸')
    await answer(fresh, R, '115090_1_001', 'C')
    await answer(fresh, R, '115090_1_002', 'A')
    for (const m of migrations.slice(at)) await applyMigration(fresh, m)
    const rows = (await fresh.query(`select answered from public.answer_days where user_id = $1`, [R])).rows
    assert.deepEqual(rows, [{ answered: 2 }])
  })

  test('正解表的 paper_id 由題目 id 算出來', async () => {
    const r = await db.query(`select paper_id from public.question_keys where question_id = '115090_1_062'`)
    assert.equal(r.rows[0].paper_id, '115090_1')
    const n = await db.query(`select count(*)::int as n from public.question_keys where paper_id = '115090_2'`)
    assert.equal(n.rows[0].n, 100)
  })

  test('增量同步：只拉 synced_at 比較新的作答，用得到索引', async () => {
    const r = await as(db, R, `select count(*)::int as n from public.answers where synced_at > now() - interval '1 hour'`)
    assert.ok(r.rows[0].n >= 3)
    const idx = await db.query(`select indexdef from pg_indexes where indexname = 'answers_user_synced_at'`)
    assert.match(idx.rows[0].indexdef, /\(user_id, synced_at\)/)
  })
})


describe('收藏、不確定、筆記（question_marks）', () => {
  const M = 'c0c0c0c0-0000-4000-8000-000000000001'
  const N = 'c0c0c0c0-0000-4000-8000-000000000002'
  before(async () => {
    await createUser(db, M, '真名子')
    await createUser(db, N, '真名丑')
  })
  // 前端的同步：upsert，衝突時整列更新（supabase-js 的 upsert）
  const save = (user, qid, fields, updatedAt = 'now()') =>
    tryAs(
      db,
      user,
      `insert into public.question_marks (user_id, question_id, favorite, unsure, note, updated_at)
       values ($1, $2, $3, $4, $5, ${updatedAt})
       on conflict (user_id, question_id) do update
         set favorite = excluded.favorite, unsure = excluded.unsure, note = excluded.note, updated_at = excluded.updated_at`,
      [user, qid, fields.favorite ?? false, fields.unsure ?? false, fields.note ?? null],
    )
  const mine = async (user) =>
    (await as(db, user, `select question_id, favorite, unsure, note from public.question_marks order by question_id`)).rows

  test('可以收藏、標不確定、寫筆記，之後再改', async () => {
    assert.equal((await save(M, '115090_1_001', { favorite: true, note: '  記得看圖  ' })).ok, true)
    assert.deepEqual(await mine(M), [{ question_id: '115090_1_001', favorite: true, unsure: false, note: '記得看圖' }])
    assert.equal((await save(M, '115090_1_001', { favorite: false, unsure: true, note: '' })).ok, true)
    assert.deepEqual(await mine(M), [{ question_id: '115090_1_001', favorite: false, unsure: true, note: null }])
  })

  test('看不到別人的，也不能替別人寫、改或刪', async () => {
    assert.deepEqual(await mine(N), [])
    assert.equal((await save(N, '115090_1_001', { favorite: true }).then(() => tryAs(db, N, `insert into public.question_marks (user_id, question_id, updated_at) values ($1, '115090_1_002', now())`, [M]))).ok, false)
    await as(db, N, `update public.question_marks set favorite = true where user_id = $1`, [M])
    assert.equal((await mine(M))[0].favorite, false)
    const del = await tryAs(db, M, `delete from public.question_marks where question_id = '115090_1_001'`)
    assert.equal(del.ok && del.res.affectedRows !== 0, false) // 沒有 delete policy：刪不到任何一列
    assert.equal((await mine(M)).length, 1)
  })

  test('未登入不能讀寫', async () => {
    assert.equal((await tryAs(db, null, `select * from public.question_marks`)).res?.rows?.length ?? 0, 0)
    assert.equal((await tryAs(db, null, `insert into public.question_marks (user_id, question_id, updated_at) values ($1, '115090_1_003', now())`, [M])).ok, false)
  })

  test('兩台裝置都改過：改的時間比較新的贏，舊的修改晚到也不會蓋掉', async () => {
    await save(M, '115090_1_010', { favorite: true }, `now() - interval '1 minute'`)
    await save(M, '115090_1_010', { favorite: false, note: '新的' }, 'now()')
    await save(M, '115090_1_010', { favorite: true, note: '離線時的舊修改' }, `now() - interval '1 hour'`)
    const row = (await mine(M)).find((r) => r.question_id === '115090_1_010')
    assert.deepEqual(row, { question_id: '115090_1_010', favorite: false, unsure: false, note: '新的' })
  })

  test('改的時間不能在未來（否則之後的修改永遠蓋不過去）；同步時間由資料庫決定', async () => {
    await save(M, '115090_1_011', { favorite: true }, `now() + interval '10 years'`)
    await save(M, '115090_1_011', { favorite: false }, `now() + interval '1 second'`)
    const r = await as(db, M, `select favorite, updated_at <= now() + interval '5 minutes' as sane, synced_at from public.question_marks where question_id = '115090_1_011'`)
    assert.deepEqual([r.rows[0].favorite, r.rows[0].sane], [false, true])
  })

  test('題目 id 格式、筆記長度有限制', async () => {
    assert.equal((await save(M, 'bad', { favorite: true })).ok, false)
    assert.equal((await save(M, '115090_1_012', { note: 'x'.repeat(2001) })).ok, false)
    assert.equal((await save(M, '115090_1_012', { note: 'x'.repeat(2000) })).ok, true)
  })

  test('每人每天最多 2,000 次寫入（新增和修改都算）', async () => {
    await setUsed(`question_marks:${N}`, 'day', 1999)
    assert.equal((await save(N, '115090_1_020', { favorite: true })).ok, true)
    assert.equal((await save(N, '115090_1_020', { favorite: false })).ok, false)
  })

  test('刪除帳號時一起刪掉', async () => {
    await as(db, M, `select public.delete_my_account()`)
    const r = await db.query(`select count(*)::int as n from public.question_marks where user_id = $1`, [M])
    assert.equal(r.rows[0].n, 0)
  })
})

describe('全站各題正確率（question_stats）', () => {
  const Q = '114090_2_010' // 前面的測試沒有寫過的題目，正解在 before 讀
  const people = Array.from({ length: 6 }, (_, i) => `5a5a5a5a-0000-4000-8000-00000000000${i}`)
  let right, wrong
  const stat = async (qid = Q) =>
    (await db.query(`select answered, correct from public.question_stats where question_id = $1`, [qid])).rows[0]
  before(async () => {
    for (const [i, id] of people.entries()) await createUser(db, id, `真名${i}`)
    const k = (await db.query(`select answers, free_point from public.question_keys where question_id = $1`, [Q])).rows[0]
    assert.equal(k.free_point, false)
    right = k.answers[0]
    wrong = ['A', 'B', 'C', 'D'].find((x) => !k.answers.includes(x))
    assert.equal(await stat(), undefined)
  })

  test('只算每個人第一次作答：先錯後對算答錯，重做不增加人數', async () => {
    await answer(db, people[0], Q, wrong)
    await answer(db, people[0], Q, right)
    assert.deepEqual(await stat(), { answered: 1, correct: 0 })
    await answer(db, people[1], Q, right)
    assert.deepEqual(await stat(), { answered: 2, correct: 1 })
  })

  test('離線作答一次上傳：同一批裡同一題寫兩次，只算作答時間較早的那次', async () => {
    await as(
      db,
      people[2],
      `insert into public.answers (id, question_id, picked, correct, answered_at) values
       ('5b5b5b5b-0000-4000-8000-000000000001', $1, $2, false, now() - interval '1 minute'),
       ('5b5b5b5b-0000-4000-8000-000000000002', $1, $3, false, now() - interval '1 hour')`,
      [Q, wrong, right],
    )
    assert.deepEqual(await stat(), { answered: 3, correct: 2 })
  })

  test('重送已存在的作答（upsert）不重複計算；沒有正解的題目不算', async () => {
    await as(
      db,
      people[2],
      `insert into public.answers (id, question_id, picked, correct, answered_at)
       values ('5b5b5b5b-0000-4000-8000-000000000001', $1, $2, false, now()) on conflict (id) do nothing`,
      [Q, wrong],
    )
    assert.deepEqual(await stat(), { answered: 3, correct: 2 })
    await answer(db, people[2], '999999_1_001', 'A')
    assert.equal(await stat('999999_1_001'), undefined)
  })

  test('少於 5 人寫過的題目讀不到，滿 5 人後沒登入也讀得到', async () => {
    const read = (user) => tryAs(db, user, `select answered, correct from public.question_stats where question_id = $1`, [Q])
    await answer(db, people[3], Q, wrong)
    for (const user of [people[0], null]) assert.deepEqual((await read(user)).res.rows, [])
    await answer(db, people[4], Q, right)
    for (const user of [people[0], null]) assert.deepEqual((await read(user)).res.rows, [{ answered: 5, correct: 3 }])
  })

  test('沒有人能直接改數字', async () => {
    for (const user of [people[0], null]) {
      assert.equal((await tryAs(db, user, `update public.question_stats set correct = 0`)).ok, false)
      assert.equal((await tryAs(db, user, `insert into public.question_stats values ('115090_1_001', 99, 99)`)).ok, false)
      assert.equal((await tryAs(db, user, `delete from public.question_stats`)).ok, false)
    }
    assert.deepEqual(await stat(), { answered: 5, correct: 3 })
  })

  test('更正正解後重新判分：答對人數跟著改，人數不變', async () => {
    const regrade = (answers) =>
      db.exec(`update public.question_keys set answers = '{${answers}}' where question_id = '${Q}';
               update public.answers a set correct = a.picked = any (k.answers), graded = true
               from public.question_keys k where k.question_id = a.question_id and a.question_id = '${Q}'`)
    await regrade(wrong)
    assert.deepEqual(await stat(), { answered: 5, correct: 2 })
    await regrade(right)
    assert.deepEqual(await stat(), { answered: 5, correct: 3 })
  })

  test('刪除帳號不影響彙總數字', async () => {
    assert.equal((await tryAs(db, people[4], `select public.delete_my_account()`)).ok, true)
    assert.deepEqual(await stat(), { answered: 5, correct: 3 })
  })

  test('累計的數字和從作答紀錄重算的一致；migration 前就有的作答也補算', async () => {
    const fresh = await createDb()
    const at = migrations.indexOf('20261223000000_question_stats.sql')
    for (const m of migrations.slice(0, at)) await applyMigration(fresh, m)
    await applySeed(fresh)
    for (const id of people) await createUser(fresh, id, '真名')
    const write = async () => {
      for (const [i, id] of people.entries())
        for (const [j, qid] of [Q, '114090_2_011', '114090_2_012'].entries())
          await answer(fresh, id, qid, 'ABCD'[(i + j) % 4], true, `${i + 1} minutes`)
    }
    await write()
    for (const m of migrations.slice(at)) await applyMigration(fresh, m)
    await write() // 全部是第二次作答，數字不能變
    const got = (await fresh.query(`select * from public.question_stats order by 1`)).rows
    const want = (
      await fresh.query(
        `select question_id, count(*)::int as answered, (count(*) filter (where correct))::int as correct from (
           select distinct on (user_id, question_id) question_id, correct from public.answers
           order by user_id, question_id, synced_at, answered_at, id) f group by 1 order by 1`,
      )
    ).rows
    assert.equal(got.length, 3)
    assert.deepEqual(got, want)
  })
})

// 改進清單第 41 項：原本靠人記，新增 migration 時忘了就會漏
describe('線上錯誤回報（client_errors）', () => {
  const STACK = ['TypeError: x is undefined', '    at a (assets/index-abc.js:1:100)', '    at b (assets/index-abc.js:1:200)', '    at c (assets/index-abc.js:1:300)'].join('\n')
  const report = (userId, over = {}) => {
    const r = { kind: 'error', message: 'TypeError: x is undefined', stack: STACK, page: '#/bank/115090_1', browser: 'Safari 18 / iOS 18', build: 'aaaaaaa', ...over }
    return tryAs(db, userId, `select public.report_error($1, $2, $3, $4, $5, $6)`, [r.kind, r.message, r.stack, r.page, r.browser, r.build])
  }
  const rows = async (where = 'true', params = []) => (await db.query(`select * from public.client_errors where ${where} order by first_seen`, params)).rows

  test('沒登入、登入都能回報；同一種錯誤合成一列，累計裝置數', async () => {
    assert.equal((await report(null)).ok, true)
    assert.equal((await report(A, { page: '#/bank' })).ok, true)
    const r = await rows()
    assert.equal(r.length, 1)
    assert.equal(r[0].devices, 2)
    assert.equal(r[0].page, '#/bank/115090_1') // 第一次發生的地方
  })

  test('stack 只有第四行以後不同，算同一種；瀏覽器、版本、訊息不同，分開算', async () => {
    await report(null, { stack: STACK.replace('1:300', '1:999') })
    assert.equal((await rows()).length, 1)
    await report(null, { browser: 'Chrome 140 / Windows' })
    await report(null, { build: 'bbbbbbb' })
    await report(null, { message: '另一個錯誤' })
    const r = await rows()
    assert.equal(r.length, 4)
    assert.deepEqual(r.map((x) => x.devices).sort(), [1, 1, 1, 3])
  })

  test('太長的內容截短，沒有 stack、頁面、瀏覽器也收', async () => {
    const long = await report(null, { message: '長'.repeat(1000), stack: 's'.repeat(9000), page: 'p'.repeat(500), browser: 'b'.repeat(500), build: 'c'.repeat(99) })
    assert.equal(long.ok, true, long.error)
    const [r] = await rows(`build like 'ccc%'`)
    assert.deepEqual([r.message, r.stack, r.page, r.browser, r.build].map((x) => x.length), [300, 2000, 60, 60, 40])
    assert.equal((await report(null, { build: 'nostack', stack: null, page: null, browser: null })).ok, true)
    assert.equal((await rows(`build = 'nostack'`)).length, 1)
  })

  test('種類不對、沒有訊息或版本會被拒絕', async () => {
    for (const bad of [{ kind: 'other' }, { kind: null }, { message: '' }, { message: null }, { build: null }]) {
      assert.equal((await report(null, bad)).ok, false, JSON.stringify(bad))
    }
  })

  test('每天的上限：超過就不記、也不報錯；新錯誤滿了，已經有的照樣累計', async () => {
    const before = (await rows()).length
    await setUsed('errors_new', 'day', 300)
    assert.equal((await report(null, { build: 'full' })).ok, true)
    assert.equal((await report(null)).ok, true)
    assert.equal((await rows()).length, before)
    const [known] = await rows(`build = 'aaaaaaa' and browser like 'Safari%' and message like 'TypeError%'`)
    assert.equal(known.devices, 4)
    await setUsed('errors_new', 'day', 0)
    await setUsed('errors', 'day', 5000)
    assert.equal((await report(null)).ok, true)
    assert.equal((await rows(`build = 'aaaaaaa' and browser like 'Safari%' and message like 'TypeError%'`))[0].devices, 4)
    await setUsed('errors', 'day', 0)
  })

  test('超過 90 天沒再發生的，收到新的錯誤時刪掉', async () => {
    await db.query(`update public.client_errors set last_seen = now() - interval '91 days' where build = 'bbbbbbb'`)
    await db.query(`update public.client_errors set last_seen = now() - interval '89 days' where build = 'nostack'`)
    await report(null, { build: 'ddddddd' })
    assert.equal((await rows(`build = 'bbbbbbb'`)).length, 0)
    assert.equal((await rows(`build = 'nostack'`)).length, 1)
  })

  test('不記錄是誰、哪一台裝置', async () => {
    const cols = (await db.query(`select column_name from information_schema.columns where table_name = 'client_errors'`)).rows.map((c) => c.column_name)
    assert.ok(!cols.includes('user_id') && !cols.includes('device_id'), cols.join(','))
  })

  test('沒有人能直接讀寫這張表', async () => {
    for (const user of [A, null]) {
      const r = await tryAs(db, user, `select * from public.client_errors`)
      assert.ok(!r.ok || r.res.rows.length === 0, `${user ?? '未登入'} 讀到了錯誤回報`)
      const ins = await tryAs(db, user, `insert into public.client_errors (build, fingerprint, browser, kind, message) values ('x', 'x', 'x', 'error', 'x')`)
      assert.equal(ins.ok, false)
      for (const sql of [`update public.client_errors set devices = 0`, `delete from public.client_errors`]) {
        const t = await tryAs(db, user, sql)
        assert.ok(!t.ok || t.res.affectedRows === 0, sql)
      }
    }
  })
})

describe('supabase/README.md 裡貼到 Dashboard 執行的查詢', () => {
  // 資料表改了欄位、忘了改文件，會在這裡先發現
  const readme = readFileSync(new URL('../README.md', import.meta.url), 'utf8')
  const queries = [...readme.matchAll(/^ *```sql\n([\s\S]*?)^ *```/gm)].map((m) => m[1])
  const daily = queries.find((q) => q.includes('最近 14 天'))

  test('每一段都跑得動，而且只讀資料、一段只有一個查詢', async () => {
    assert.ok(queries.length >= 5, `只找到 ${queries.length} 段`)
    for (const q of queries) {
      assert.match(q.replace(/^ *--.*\n/gm, '').trim(), /^(select|with)\b[^;]*;$/, q)
      await db.query(q)
    }
  })

  test('每天的狀況：第一次來、新帳號、回報、出錯各算在對的日子，測試用的 dev 不算', async () => {
    const own = await createDb()
    for (const m of migrations) await applyMigration(own, m)
    const today = `(now() at time zone 'Asia/Taipei')::date`
    const OLD = 'abababab-0000-4000-8000-000000000011'
    const NEW = 'abababab-0000-4000-8000-000000000012'
    const DEV = 'abababab-0000-4000-8000-000000000013'
    await own.exec(`insert into public.usage_daily (device_id, day, answered, character_mode, signed_in, build) values
      ('${OLD}', ${today} - 1, 3, true, false, 'aaaaaaa'), ('${OLD}', ${today}, 5, true, true, 'aaaaaaa'),
      ('${NEW}', ${today}, 0, false, false, null), ('${DEV}', ${today}, 100, true, true, 'dev')`)
    await createUser(own, A, '新來的')
    await own.exec(`insert into public.reports (id, device_id, question_id, reason) values (gen_random_uuid(), gen_random_uuid(), '115090_1_001', 'typo')`)
    await own.exec(`insert into public.client_errors (build, fingerprint, browser, kind, message, last_seen) values
      ('aaaaaaa', '1', 'x', 'error', 'x', now() - interval '1 day'), ('dev', '2', 'x', 'error', 'x', now())`)
    const rows = (await own.query(daily)).rows.map(({ 日期, ...r }) => (assert.match(日期, /^\d\d\/\d\d$/), Object.values(r).map(Number)))
    //                             打開 第一次 作答 題數 角色 登入 帳號 回報 出錯
    assert.deepEqual(rows[0], [2, 1, 1, 5, 1, 1, 1, 1, 0])
    assert.deepEqual(rows[1], [1, 1, 1, 3, 1, 0, 0, 0, 1])
    assert.equal(rows.length, 14)
    assert.ok(rows.slice(2).flat().every((n) => n === 0))
    await own.close()
  })

  test('停在哪一步：只看第一次來的那一天，有作答、重複打開的另外算，舊版前端和測試用的 dev 不算', async () => {
    const own = await createDb()
    for (const m of migrations) await applyMigration(own, m)
    // at 是當天幾點來（秒），預設每台錯開十分鐘
    const put = (n, daysAgo, answered, step, { build = 'aaaaaaa', at = n * 600 } = {}) =>
      own.query(
        `with t as (select (now() at time zone 'Asia/Taipei')::date - $2::int as day)
         insert into public.usage_daily (device_id, day, answered, character_mode, signed_in, build, step, first_seen)
         select $1, day, $3, true, false, $4, $5, (day + $6 * interval '1 second') at time zone 'Asia/Taipei' from t`,
        [`abababab-0000-4000-8000-${String(n).padStart(12, '0')}`, daysAgo, answered, build, step, at],
      )
    await put(1, 1, 0, 2) // 昨天看了說明就走，今天回來有作答：算停在說明
    await put(1, 0, 5, 7)
    await put(2, 0, 0, 2)
    await put(3, 0, 0, 7) // 看到題目沒有作答
    await put(4, 0, 9, 7)
    await put(5, 0, 0, null) // 舊版前端
    await put(6, 0, 0, 1, { build: 'dev' })
    await put(7, 14, 0, 4) // 14 天前
    await put(8, 0, 0, 1) // 停在封面
    await put(9, 0, 0, 1, { at: 4 * 600 + 2 }) // 4 號來了之後 2 秒又多一台：重複打開
    const r = await own.query(queries.find((q) => q.includes('最遠走到')))
    const rows = r.rows.map(({ 日期, ...x }) => (assert.match(日期, /^\d\d\/\d\d$/), x))
    const nobody = { 重複打開: 0, 還沒載入好: 0, 封面: 0, 說明: 0, 選稱呼: 0, 地圖: 0, 劇情: 0, 題庫: 0, 看到題目: 0, 有作答: 0 }
    assert.deepEqual(rows, [{ 第一次來: 5, ...nobody, 重複打開: 1, 封面: 1, 說明: 1, 看到題目: 1, 有作答: 1 }, { 第一次來: 1, ...nobody, 說明: 1 }])
    await own.close()
  })

  test('有沒有開聲音：只算角色模式裡到過地圖、劇情或題目的，同一台幾天合在一起；舊版前端不算', async () => {
    const own = await createDb()
    for (const m of migrations) await applyMigration(own, m)
    const put = (n, daysAgo, step, sound, voices, { answered = 0, mode = true, build = 'aaaaaaa' } = {}) =>
      own.query(
        `insert into public.usage_daily (device_id, day, answered, character_mode, signed_in, build, step, sound, voices)
         values ($1, (now() at time zone 'Asia/Taipei')::date - $2::int, $3, $4, false, $5, $6, $7, $8)`,
        [`abababab-0000-4000-8000-${String(n).padStart(12, '0')}`, daysAgo, answered, mode, build, step, sound, voices],
      )
    await put(1, 1, 5, false, 0, { answered: 2 }) // 昨天沒開，今天開了、聽了 6 句
    await put(1, 0, 7, true, 6, { answered: 10 })
    await put(2, 0, 7, true, 20, { answered: 30 })
    await put(3, 0, 4, true, 0) // 開了，還沒聽到配音
    await put(4, 0, 7, false, 0, { answered: 4 })
    await put(5, 0, 1, false, 0) // 停在封面，還沒機會聽
    await put(6, 0, 6, false, 0) // 只逛題庫
    await put(7, 0, 7, false, 0, { mode: false })
    await put(8, 0, 7, null, null) // 舊版前端
    await put(9, 0, 7, true, 9, { build: 'dev' })
    await put(10, 14, 7, true, 9) // 14 天前
    const r = await own.query(queries.find((q) => q.includes('聽過配音')))
    assert.deepEqual(r.rows, [{ 有機會聽到: 4, 開過聲音: 3, 聽過配音: 2, 聽了幾句: 13, 開聲音的作答幾題: 12, 沒開的作答幾題: 4 }])
    await own.close()
  })

  test('有沒有回來：隔天以後、離上次 3 小時以上才算，開著網站過午夜的不算', async () => {
    const own = await createDb()
    for (const m of migrations) await applyMigration(own, m)
    // from、to 是離今天半夜 12 點（台灣時間）幾小時，例如 -2 是昨天晚上十點
    const put = (n, from, to, answered, build = 'aaaaaaa') =>
      own.query(
        `with t as (select date_trunc('day', now() at time zone 'Asia/Taipei') as midnight)
         insert into public.usage_daily (device_id, day, answered, character_mode, signed_in, build, first_seen, last_seen)
         select $1, (midnight + $2 * interval '1 hour')::date, $4, true, false, $5,
                (midnight + $2 * interval '1 hour') at time zone 'Asia/Taipei', (midnight + $3 * interval '1 hour') at time zone 'Asia/Taipei' from t`,
        [`abababab-0000-4000-8000-${String(n).padStart(12, '0')}`, from, to, answered, build],
      )
    await put(1, -2, -0.2, 5) // 開著過了午夜，不算回來
    await put(1, 0.1, 0.6, 3)
    await put(2, -4, -3.5, 10) // 昨晚寫過題目，今天早上又來
    await put(2, 9, 9.5, 0)
    await put(3, -12, -12, 0) // 昨天沒作答，今天又來
    await put(3, 10, 10, 2)
    await put(4, -5, -5, 0)
    await put(5, 1, 2, 1) // 今天才第一次來
    await put(6, -30, -30, 9, 'dev')
    await put(6, 3, 3, 9, 'dev')
    await put(7, -14 * 24 + 1, -14 * 24 + 1, 4) // 14 天前
    await put(7, 5, 5, 4)
    const r = await own.query(queries.find((q) => q.includes('有沒有再回來')))
    assert.deepEqual(
      r.rows.map(({ 日期, ...x }) => (assert.match(日期, /^\d\d\/\d\d$/), x)),
      [
        { 第一次來: 1, 之後有回來: 0, 第一天有作答: 1, 其中有回來: 0 },
        { 第一次來: 4, 之後有回來: 2, 第一天有作答: 2, 其中有回來: 1 },
      ],
    )
    await own.close()
  })
})

describe('資料庫的整體安全設定', () => {
  test('public 的每張表都開了 RLS；沒有會繞過 RLS 的 view', async () => {
    const r = await db.query(
      `select c.relname, c.relkind from pg_class c join pg_namespace n on n.oid = c.relnamespace
       where n.nspname = 'public' and (
         (c.relkind in ('r', 'p') and not c.relrowsecurity)
         or c.relkind = 'm'
         or (c.relkind = 'v' and not coalesce(c.reloptions && array['security_invoker=true', 'security_invoker=on'], false))
       ) order by 1`,
    )
    // 新的表要 enable row level security；view 預設用擁有者的權限查，要 with (security_invoker = true)；materialized view 沒有 RLS，不要用
    assert.deepEqual(r.rows, [])
  })

  test('用擁有者權限執行（security definer）的函式：沒登入能呼叫的只有使用統計和錯誤回報', async () => {
    // Postgres 預設所有人都能執行新函式，PostgREST 會把它開成 API；trigger 函式不能直接呼叫，不用檢查
    const r = await db.query(
      `select p.proname, has_function_privilege('anon', p.oid, 'execute') as anon,
              has_function_privilege('authenticated', p.oid, 'execute') as authed
       from pg_proc p join pg_namespace n on n.oid = p.pronamespace
       where n.nspname = 'public' and p.prosecdef and p.prorettype <> 'trigger'::regtype
       order by 1`,
    )
    const callable = (role) => r.rows.filter((x) => x[role]).map((x) => x.proname)
    // 新增 security definer 函式時要 revoke execute ... from public, anon（登入才能用的再 grant 給 authenticated），並更新這裡
    assert.deepEqual(callable('anon'), ['ping_usage', 'report_error'])
    assert.deepEqual(callable('authed'), ['delete_my_account', 'leaderboard_mock', 'leaderboard_streaks', 'leaderboard_weekly', 'ping_usage', 'report_error'])
  })
})
