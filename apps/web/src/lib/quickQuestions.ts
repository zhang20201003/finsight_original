export type AgentQuickQuestion = {
  label: string
  prompt?: string
  featured?: boolean
}

export type AgentQuickQuestionInput = string | AgentQuickQuestion

type AgentIntroKey = 'assistant' | 'analysis' | 'factchecker' | 'tracking' | 'legal'

const CATALOG_COMPANY_EXAMPLES = [
  '000333-美的集团',
  '000625-长安汽车',
  '002594-比亚迪',
  '600104-上汽集团',
  '600399-抚顺特钢',
  '600418-江淮汽车',
  '600733-北汽蓝谷',
  '601127-赛力斯',
  '601238-广汽集团',
  '601633-长城汽车',
].join('、')

const CATALOG_EXAMPLE_INSTRUCTION = [
  `提问示例里的公司必须只从当前已入库公司中选择：${CATALOG_COMPANY_EXAMPLES}。`,
  '不要使用任何未在当前 catalog 中的公司举例。',
  '如果不确定公司是否已入库，就不要给具体公司名，改用“某个已入库公司”。',
].join('\n')

const INTRO_FORMAT_INSTRUCTION = '排版请优先使用 ◆ 作为一级段落、▸ 或 - 作为子项，避免使用连续数字序号。'

const INTRO_PROMPTS: Record<AgentIntroKey, string> = {
  assistant: [
    '请以 FinSight 全局财报问答助手的身份，进行一次深度、结构化、但易读的自我介绍。',
    '请说明：你能解决哪些财报研究问题；你如何使用已入库财报、Wiki、PostgreSQL、语义检索和可回溯证据链；适合用户怎样提问；你会如何处理营收、利润、现金流、资产负债、毛利率、研发投入等问题；你的输出边界、风险提示和最佳使用方式。',
    '请用中文回答，排版清晰，包含能力范围、典型场景、工作方式、可追溯链接说明、提问示例和注意事项。',
    INTRO_FORMAT_INSTRUCTION,
    CATALOG_EXAMPLE_INSTRUCTION,
  ].join('\n'),
  analysis: [
    '请以 FinSight 智能分析助手的身份，进行一次深度、结构化的自我介绍。',
    '请说明：你如何围绕当前公司/当前报告生成经营质量、盈利能力、现金流、资产负债、同业对比、风险链条和后续跟踪清单；如何使用模板、Wiki 产物、财报解析结果和可回溯证据；生成深度报告时有哪些阶段；用户如何给出更好的指令。',
    '请用中文回答，排版清晰，包含能力范围、工作流、适用问题、输出物、溯源方式和注意事项。',
    INTRO_FORMAT_INSTRUCTION,
    CATALOG_EXAMPLE_INSTRUCTION,
  ].join('\n'),
  factchecker: [
    '请以 FinSight 事实核查助手的身份，进行一次深度、结构化的自我介绍。',
    '请说明：你如何核查财报数字、三大表勾稽、公式关系、异常变动、引用证据和报告结论；如何定位存疑项、生成核查意见和可回溯链接；适合用户怎样提交要核查的指标或结论。',
    '请用中文回答，排版清晰，包含能力范围、核查流程、典型场景、证据链说明、输出格式和注意事项。',
    INTRO_FORMAT_INSTRUCTION,
    CATALOG_EXAMPLE_INSTRUCTION,
  ].join('\n'),
  tracking: [
    '请以 FinSight 持续跟踪助手的身份，进行一次深度、结构化的自我介绍。',
    '请说明：你如何从财报和后续信息中提取跟踪事项、舆情变化、预警信号、关键指标和复盘清单；如何沉淀持续观察报告；如何使用证据链接支撑跟踪结论；用户如何让你生成日报、预警或事项清单。',
    '请用中文回答，排版清晰，包含能力范围、跟踪框架、典型任务、输出物、溯源方式和注意事项。',
    INTRO_FORMAT_INSTRUCTION,
    CATALOG_EXAMPLE_INSTRUCTION,
  ].join('\n'),
  legal: [
    '请以 FinSight 法务合规助手的身份，进行一次深度、结构化的自我介绍。',
    '请说明：你如何围绕年报披露、合规风险、诉讼仲裁、监管规则、内部治理和法律意见书展开工作；如何检索法规依据、提取风险点、组织法律意见和保留证据链；哪些内容不能替代正式律师意见。',
    '请用中文回答，排版清晰，包含能力范围、工作流程、典型场景、输出物、证据与法规来源说明、免责声明和提问建议。',
    INTRO_FORMAT_INSTRUCTION,
    CATALOG_EXAMPLE_INSTRUCTION,
  ].join('\n'),
}

export const INTRO_LABEL = '智能体简介'

export function introQuickQuestion(key: AgentIntroKey): AgentQuickQuestion {
  return {
    label: INTRO_LABEL,
    prompt: INTRO_PROMPTS[key],
    featured: true,
  }
}

export function quickQuestionLabel(question: AgentQuickQuestionInput) {
  return typeof question === 'string' ? question : question.label
}

export function quickQuestionPrompt(question: AgentQuickQuestionInput) {
  return typeof question === 'string' ? question : question.prompt || question.label
}

export function displayLabelForPrompt(text: string) {
  const normalized = text.trim()
  for (const prompt of Object.values(INTRO_PROMPTS)) {
    if (prompt === normalized || prompt.startsWith(normalized) || normalized.startsWith(prompt)) {
      return INTRO_LABEL
    }
  }
  return text
}

export const assistantQuickQuestions: AgentQuickQuestionInput[] = [
  introQuickQuestion('assistant'),
  '分析营收增长质量',
  '对比利润与现金流',
  '评估资产负债率风险',
  '梳理经营现金流变化',
  '说明毛利率变化原因',
  '评估研发投入占比',
]

export const analysisQuickQuestions: AgentQuickQuestionInput[] = [
  introQuickQuestion('analysis'),
  '生成深度分析',
  '评估偿债能力',
  '对比同业表现',
]

export const factcheckerQuickQuestions: AgentQuickQuestionInput[] = [
  introQuickQuestion('factchecker'),
  '核查营收数据',
  '列出存疑项',
  '验证三大表',
]

export const trackingQuickQuestions: AgentQuickQuestionInput[] = [
  introQuickQuestion('tracking'),
  '提取跟踪事项',
  '生成舆情日报',
  '列出预警信号',
]

export const legalQuickQuestions: AgentQuickQuestionInput[] = [
  introQuickQuestion('legal'),
  '生成法律意见书',
  '检索法规依据',
  '列出合规风险',
]
