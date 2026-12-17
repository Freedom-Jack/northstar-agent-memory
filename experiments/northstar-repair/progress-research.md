# 为什么要保留目标变化与控制依据

2026-12-12 查阅。以下论文仅阅读列出的部分。没有运行外部项目、下载数据或复现其数字。

## 外部证据与适用范围

- Lin Yang 的 [When Instructions Change](https://arxiv.org/html/2611.40691v1) 于 [2026-11-30 提交](https://arxiv.org/abs/2611.40691)。摘要和第 3.1–3.2 节将仍然有效的约束被遗漏、已经失效的约束继续影响回答分开。每条约束可带来源、出现轮次、作用范围、当前状态及最近一次变化的依据。作者研究多轮指令服从。直接拿撤销当暂停会混淆两类失败，是否适合开放式陪练还要另测。
- Meiling Tao 等的 [Intent-Driven Situation Tracking for User-Centric Multi-Turn Agents](https://arxiv.org/html/2608.15755v1) 于 [2026-08-16 提交](https://arxiv.org/abs/2608.15755)。摘要与第 3.2 节介绍来源可追溯的工具观察和另行跟踪的用户任务状态。作者使用可解析的工具结果，本项目看到的自述和助手反馈更弱。两种结果均保留原说话人和未独立验证的标注。
- Yifei Zhang 等的 [ATOD](https://aclanthology.org/2026.aacl-long.109/) 于 2026 年 11 月刊于 AACL-IJCNLP。核读摘要、出版信息和[作者仓库说明](https://github.com/amazon-science/ATOD)。作者将目标是否被发现和在成功发现目标条件下的状态准确率分开，明确限定在对话状态跟踪。能认出一句目标不保证后续给出有用的练习。这里把时机、提案、接受、实际开始再分开检查。
- 开源实现阅读了 Rasa [DialogueStateTracker.applied_events 与 replay_events](https://raw.githubusercontent.com/RasaHQ/rasa/main/rasa/shared/core/trackers.py) 及 [CALM 演示中的纠正、取消与澄清流程](https://raw.githubusercontent.com/RasaHQ/rasa-calm-demo/main/data/flows/patterns.yml)。前者先计算仍适用的事件，再据其重放。后者将不同的对话修复动作分开。两项均为访问日的 main 分支，未核定发布日，未引入依赖。模型输出的语义标签可能错误，与已有可信事件相比存在额外风险。

## 本地解释与待检验的取舍

旧方向引擎在提取目标时只看开头的一句，独立匹配领域词、意愿前缀、活动动词与预设授课顺序。即使控制句在同一线程内，覆盖状态也会受短语是否匹配影响。固定题目进一步掩盖了活动目标和实际练习不一致的问题。[旧开发成绩](../northstar-stage2/direction-results.md)显示短进度和按证据选择在主集打平。增加冗余的持久化目标表缺乏依据。

新实验按[预登记](progress-protocol.md)读取当前授权版本一次，传编号、角色与完整话语。模型同时给出可核对的事件、建议范围、直接判断及一项活动。程序核对原句、版次范围及角色，依序处理取消、改向、暂停、限缩与解除。未知状态保持未知。超过可完整读取的上限直接退出，保留原会话，防止截尾丢掉约束。模型不可用时退回原话位置与澄清，不凭前几句话启动活动。

同一份模型响应先看原始判断，再看程序核验后的交付，控制了模型和输入差异。它无法测量事件提示本身的作用。程序也无法仅凭引文存在证明语义正确，遗漏一次限制、把反讽或转述当本人意见、错把改了参数当作取得进展都可能导致偏差。逐题核对不可省略。影子测算不改变个人设置。
