// OpenCode 플러그인(<repo>/.opencode/plugins/plan-capsule.js). 압축 직전 계획 캡슐을 요약 맥락에 넣고, 사용자 입력을 inbox에 남긴다.
// 핵심 목표(2026-11-03 사용자 지시, 모든 하네스·스킬·훅 변경의 판정 기준).
// - 이 하네스의 목표는 하네스가 설치된 전 프로젝트에서 장기 맥락 유실·계획 밀림·원장 이탈을 근원에서 막는 범용 전역 엔진이다.
// - 협소한 확인·파악으로 하네스를 강화하지 않는다. 문제가 난 한 프로젝트·한 증상만 보고 경고·검사·예외를 하나 더 붙이는 변경은 하지 않는다.
// - 변경 전에 전방위 실측을 한다. 모든 프로젝트·모든 체크아웃(작업트리)·모든 도구(Claude Code·Codex·opencode)에서 같은 증상이 어떻게 나타나는지 재고, 같은 뿌리인지 확인한 뒤에 고친다.
// - 해결은 땜빵(경고 추가·한 번 비우기·몰래 덮어쓰기)이 아니라 원인 경로 차단이다. 원장 정본이 무시되는 경로를 남기지 않는다.
// - 사용자 원문: 「땜빵식 해당 문제 부분만 협소하게 보지 않도록 이제부터 이 하네스는 반드시 협소한 확인파악 하네스 강화하면 안되게 전방위적인 실측, 범용적 전역 하네스가 목표가 이 목표를 반드시 이 하네스, 스킬 ,훅에 목표로 기재해. 반듯..핵심 목표」.
// 근거: opencode.ai/docs/plugins 및 설치된 @opencode-ai/plugin·sdk의 chat.message/session.get 계약.
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export const PlanCapsule = async ({ directory, client }) => {
  // 판정 엔진 하나(H2): 전역 release(~/.plan-harness/bin/plan.mjs)가 있으면 그것을, 없을 때만 체크아웃 사본을 부른다.
  const globalCli = path.join(os.homedir(), ".plan-harness", "bin", "plan.mjs");
  const cli = fs.existsSync(globalCli) ? globalCli : path.join(directory, ".plan", "bin", "plan.mjs");
  const plan = (args, input) => {
    try {
      return execFileSync("node", [cli, ...args], { cwd: directory, input, encoding: "utf8" });
    } catch (e) {
      return `[plan] 실패: ${e.message}`;
    }
  };
  return {
    "experimental.session.compacting": async (_input, output) => {
      output.context.push(plan(["inject", "--event", "compact"]));
    },
    "chat.message": async (input, output) => {
      const text = (output?.parts ?? []).filter((p) => p?.type === "text" && !p.synthetic && !p.ignored).map((p) => p.text).join("\n");
      if (!text.trim()) return;
      const sessionID = input.sessionID;
      let session;
      try { session = (await client.session.get({ path: { id: sessionID } })).data; } catch {}
      const origin = session?.parentID || (output.message?.role && output.message.role !== "user") ? "agent" : session?.id === sessionID && output.message?.role === "user" ? "user" : "unknown";
      plan(["capture", "--tool", "opencode"], JSON.stringify({ prompt: text, origin, session_id: sessionID, parent_session_id: session?.parentID, message_id: output.message?.id }));
    },
  };
};
