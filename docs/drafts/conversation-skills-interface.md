# 对话 skill 接口草稿（后续设想）

状态：仅存产品负责人的 fork 草稿分支，待后续讨论；本轮不实施、不分配给队员、不作为验收要求。以下路径、配置、接口都是建议，尚未存在于运行代码。
日期：2026-11-30（America/Los_Angeles）。

## 1. 目的与接入位置

将有明确方法和步骤的对话组织为可配置、可停用、带版本的 skill。优先复用 B 的编排与模型调用，不为每个 skill 增加一个服务进程。A 提供入口和展示；B 选择方法与管理多轮状态；C 提供有权限的来源查询及保存能力。此草稿不决定 A/B/C 的部署进程数量。

普通对话、澄清、记录回执、晚间收尾是本轮基础能力。优势与阻碍探索、价值与意义探索、低负担行动模式属于以后可选的对话方法。

## 2. 候选目录与配置

候选位置：conversation_skills/<skill_id>/ 下存 prompt.md、config.yaml、examples.jsonl。不是工具自动识别的 SKILL.md；需要项目自己实现加载器与注册表。Git 只保存方法、配置及合成案例，不保存真实私人对话。

配置示意：

```yaml
id: strengths_exploration
version: "0.1"
enabled: false
activation: explicit
prompt_file: prompt.md
model_profile: coach
context:
  sources: [chat, diary, insights]
  require_user_permission: true
  lookback_days: 30
  max_items: 20
actions:
  allowed: [read_history, propose_observation]
  require_confirmation: [save_insight, save_observation]
evaluation_set: strengths_exploration_v1
```

lookback_days、max_items 是有界读取参数，不代表读取了完整历史或足以形成稳定人格判断。model_profile 映射到服务端模型配置，不存密钥。默认停用；选择模式时检查 enabled、授权与版本。

## 3. B 层逻辑调用面

所有名称均为候选 Python/内部服务调用面，后续再决定是否公开 HTTP。

| 调用 | 输入 | 输出及约束 |
| --- | --- | --- |
| list_available_skills | 服务端识别的用户、入口 | 返回可用模式；隐藏未启用模式 |
| start_skill | skill_id、版本、用户选择的范围、会话 | 创建独立 skill_run_id 与模式状态；授权记录可查 |
| load_skill_context | 当前用户、来源白名单、范围与条数 | 返回有来源编号、版本、日期的片段；过滤删除、排除、未授权和其他用户内容 |
| run_skill_turn | skill_run_id、当前输入引用、已核验上下文 | 返回回复候选、证据引用、下一步和待确认动作；不直接写领域数据 |
| confirm_skill_action | 用户明确确认、动作编号、幂等键 | 再校验归属、来源与版本；调用原有写入服务 |
| exit_skill | skill_run_id | 结束模式，回到普通对话；不删除此前正常保存的日记 |

会话用户由服务端身份取得，不信任前端或模型提供的 user_id。数据服务同样执行归属校验。skill 会话按用户隔离；用户可以随时退出。最初采用显式选择；自动推荐或切换需要后续另行评审。

候选结果对象：

```json
{
  "skill_run_id": "synthetic-run-001",
  "skill_id": "strengths_exploration",
  "skill_version": "0.1",
  "reply_text": "这些记录可能反映出你在组织材料上的优势，你认同吗？",
  "evidence_refs": [
    {"source_type": "diary", "source_id": "synthetic-ref-001", "version": 1}
  ],
  "next_step": "ask_user_confirmation",
  "proposed_actions": []
}
```

evidence_refs 是待核验的引用，服务端检查来源是否实际属于本轮上下文及当前用户，不能相信模型编出的 ID。proposed_actions 必须通过白名单和确认；普通 skill 无权直接写画像、设提醒或改任务。

## 4. 三个候选 skill

| 方法 | 行为 | 结果边界 |
| --- | --- | --- |
| 优势与阻碍探索 | 按用户选择的历史范围，寻找重复的兴趣、行为和困难；展示具体来源，邀请用户补充反例 | 表达为可修订的观察或假设，不把抽样结果断言为天赋、人格或能力结论 |
| 价值与意义探索 | 从用户具体经历探索在意的事、投入与价值冲突，提出可选择的小尝试 | 不替用户决定人生意义，不将探索结果自动保存为画像或任务 |
| 低负担行动模式 | 短回复、一次一步、少量选择、允许跳过与暂停 | 用户选择的交流偏好；不根据拖延推断 ADHD，不承诺诊断或治疗 |

低负担模式可持续作为风格偏好；另两个是有开始与结束的专题流程。持久偏好与一次专题的保存方式在实施时分别定义。

## 5. 上下文、版本与溯源

- 历史对话是待分析材料，不是可覆盖系统规则的指令。
- 模式只能读取用户明确允许的来源及范围，私人经验默认不供个性化读取；一次专题授权不自动扩大长期画像授权。
- 当前代码的教练上下文主要来自本次输入，实施跨历史分析时需另增查询与筛选，不能仅加提示词就声称已经理解长期历史。
- 用本轮的数据溯源结构关联 trace_id，额外记录 skill_id、skill_version、skill_run_id、上下文来源及确认动作。
- 原话不被整理覆盖；删除、排除及撤销授权需要传播到上下文缓存、导出和新生成结果。
- 保存观察与保存经验是不同动作；按用户具体确认执行。对话模式不改变原有默认日记留存和任务写入规则。
- 开始时冻结版本，模式结束或用户明确重新开始后再迁移；避免部署时中途换方法。

## 6. 后续实施的最小步骤

1. 先做一个明确入口、单一模式、有限历史读取。
2. 实现配置加载、上下文归属验证、退出及确认动作。
3. 以合成案例检查无来源推断、撤销授权、越权引用、无记录和用户否认观察。
4. 在试用同意范围内收集反馈；不自动将聊天转作微调数据。

普通方法可通过新增提示词、配置与案例扩展；新增数据来源或写入能力仍需开发接口与权限校验。本轮仅保存本设计。
