# acad-application-template-model

S6-ACAD-005 会员空间平台 · 训练营申请表与申请表模板模型（Python 3.11+ / SQLAlchemy 2 / Alembic / PostgreSQL 16）。

## Scope (per order)
- `acad_application_template`：name；questions（JSONB 数组，每题含 key、label、type（text/textarea/single/multi/file）、required、max_length、options）；version；status（draft/published）。**已发布模板不可修改**——DB trigger 硬闸拒绝任何对 published 行的 UPDATE，"修改"走 `app/service.py::revise_published_template` 复制为 version+1 的新 draft 记录。
- `acad_bootcamp_application`：session_id；template_id+template_version；applicant_contact_id（会员填写）；lead_id（非会员写招商线索后回填，**申请表不存手机号**）；applicant_profile（JSONB：企业简称、职位、赛道代码，申请人自填）；answers（JSONB，key 对应模板题目）；attachment_file_ids（≤5，CHECK 强制）；completeness（0–100 CHECK）；status（draft/submitted/screening/interview/accepted/rejected/withdrawn）；reviewer_id、decision_note（≤300 字 CHECK）、decided_at。
- **同一联系人同一课期只能有一份非 withdrawn 的申请**：部分唯一索引 `uq_acad_app_contact_session_active (session_id, applicant_contact_id) WHERE status <> 'withdrawn' AND applicant_contact_id IS NOT NULL`（非会员 contact 为 NULL，NULL 不参与唯一）。
- 业务表统一含 id(UUID)/org_id/site_id/created_at/created_by/updated_at/deleted_at（软删除）；配置只从环境变量读（`DATABASE_URL`），alembic.ini 不存凭证。

## Run / Test
```sh
# 前置：本地 PostgreSQL 16（示例端口 5433），创建数据库
#   createdb -h 127.0.0.1 -p 5433 -U postgres acad_application_test
export DATABASE_URL="postgresql+psycopg://postgres@127.0.0.1:5433/acad_application_test"
pip install -r requirements.txt

alembic upgrade head       # AC-3：upgrade 执行成功（见 VERIFICATION.md §1）
alembic check              # 零漂移：No new upgrade operations detected
alembic downgrade base     # AC-3：downgrade 执行成功（往返验证，见 VERIFICATION.md §1）

python -m pytest -v        # 15 tests（AC-1/AC-2 + 字段约束），见 VERIFICATION.md §2
```

## Integration points (order dependency clause: stub/mock first)
- `session_id`：课期（训练营场次）表属其他工单，未建跨工单 FK，README 此处即对接点。
- `applicant_contact_id` / `lead_id` / `reviewer_id`：S2-CRM 对象（订单依赖 S2-CRM，先桩），不建跨工单 FK；非会员申请流程 = 写招商线索 → 回填 lead_id。
- `answers` 的 key 校验（key 必须对应 template_version 指向模板的题目）属校验服务（completeness 写入方）职责，本单只建模；模板题目五类 type 已在 questions JSONB 契约中约定。
- `attachment_file_ids` 引用文件服务的 file id（字符串数组，≤5），文件存储属其他工单。

## Immutability design (AC-1)
三层保证：
1. **DB trigger**（migration 0001）：`BEFORE UPDATE ON acad_application_template`，`OLD.status='published'` 行任何 UPDATE 直接 RAISE EXCEPTION（触发器函数 `acad_app_template_lock_guard`）。**边界（如实披露）**：触发器只作用于 UPDATE——①published 行的软删（UPDATE `deleted_at`）同样被拦，已发布模板的下线/退役属后续工单的状态生命周期，不在本单 schema 内；②硬 DELETE 不经此闸——但一旦有申请引用，FK `ON DELETE RESTRICT` 会先行阻止删除；无引用时的硬删除属管理员级运维动作，超出本单范围。
2. **Service**（`app/service.py`）：`revise_published_template` 复制为新 version+1 draft 行（沿用 org/site，旧行原样不动）——应用层唯一合法的"修改已发布模板"路径。
3. **引用语义**：申请表通过 (template_id, template_version) 指向具体版本；旧申请不被新版本影响（test_old_application_still_points_to_old_version）。

## AC mapping（详见 VERIFICATION.md）
- AC-1 → tests/test_template_immutable.py（4 tests：版本复制 / 旧申请指向旧版本 / trigger 硬闸 / draft 仍可编辑）
- AC-2 → tests/test_partial_unique.py（5 tests：第二份失败 / withdrawn 释放 / 跨课期 / 跨联系人 / NULL contact 不受阻）
- AC-3 → VERIFICATION.md §1（upgrade / check / downgrade 真实命令输出）+ §2 pytest 输出

## Data & confidentiality
只用虚构测试数据（晨曦科技（虚构）、00000000-… 合成 UUID）；无客户名称；无真实 PII（申请表不存手机号，测试数据也无手机号）；配置只读环境变量；无第三方外发 SDK。
