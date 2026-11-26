#!/usr/bin/env node
// 계획 하네스 실행기(H2 「판정 엔진 하나」, HCG-045). 설치기가 프로젝트의 .plan/bin/plan.mjs로 까는 바뀌지 않는 작은 파일이다.
// 판정은 하지 않는다. 전역 엔진(계정 홈의 ~/.plan-harness/bin/plan.mjs)으로 인수·표준 입력·종료 코드를 그대로 넘기고,
// 전역 엔진은 저장소의 판 고정 파일로 다시 넘긴다. 그래서 어느 브랜치에 이 파일이 남아도 낡은 엔진이 원장을 판정하지 않는다.
// 계정 홈은 HOME 환경 변수가 아니라 계정 정보(os.userInfo)로 정한다. 셸 한 줄(HOME=…)로 가짜 홈의 옛 엔진에 넘기는 길을 막는다(엔진의 대화 기록 뿌리와 같은 기준).
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const MARK = '계획 하네스 실행기(H2';
const args = process.argv.slice(2);
let home = null;
try {
  home = os.userInfo().homedir || null;
} catch {}
const engine = home ? path.join(home, '.plan-harness', 'bin', 'plan.mjs') : null;
// 전역 엔진이 없으면 판정하지 않는다. 입력 포착·세션 주입도 성공(0)으로 끝내지 않고 1로 끝내 훅 오류로 보이게 한다(조용한 입력 유실 방지).
// 차단 코드 2는 쓰지 않으므로 세션은 막히지 않는다.
const stop = (why) => {
  process.stderr.write(`[plan] ${why} 판정하지 않는다.${args[0] === 'capture' ? ' 이 입력을 원장 입력함에 기록하지 못했다.' : ''} 하네스 원본 INSTRUCTIONS의 전역 설치(global-apply A1)를 먼저 한다.\n`);
  process.exit(1);
};
if (!engine || !fs.existsSync(engine)) stop(`전역 하네스 엔진이 없다(${engine ?? '계정 홈 없음'}).`);
// 전역 엔진 자리에 실행기가 있으면 자기 자신을 끝없이 다시 부르게 된다. 파일 머리에 실행기 표지가 있으면 멈춘다.
let head = '';
try {
  head = fs.readFileSync(engine, 'utf8').slice(0, 300);
} catch {}
if (head.includes(MARK)) stop(`전역 하네스 엔진 자리(${engine})에 엔진이 아니라 실행기가 있다. 자기 자신을 다시 부르지 않게 멈춘다.`);
const r = spawnSync(process.execPath, [engine, ...args], { stdio: 'inherit' });
if (r.error) process.stderr.write(`[plan] 전역 하네스 엔진을 실행하지 못했다: ${r.error.message}\n`);
process.exit(r.status ?? 1);
