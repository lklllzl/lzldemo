import type { Component } from 'vue'
import {
  AppWindow,
  CheckCircle2,
  CircleDashed,
  Clock3,
  KeyRound,
  Laptop,
  LoaderCircle,
  LockKeyhole,
  MonitorSmartphone,
  ShieldCheck,
  TriangleAlert,
  Wifi,
  XCircle,
} from 'lucide-vue-next'

import type {
  FaultType,
  TicketPriority,
  TicketStatus,
  VectorStatus,
} from '@/types'

export interface Meta<T extends string = string> {
  label: string
  description?: string
  color?: string
  tone?: string
  icon?: Component
  value?: T
}

export const FAULT_TYPES: FaultType[] = [
  '网络故障',
  '远程接入',
  '硬件外设',
  '账号权限',
  '应用软件',
  '终端系统',
]

export const faultTypeMeta: Record<FaultType, Meta<FaultType>> = {
  网络故障: {
    label: '网络故障',
    value: '网络故障',
    color: '#3b82f6',
    tone: 'pill-sky',
    icon: Wifi,
    description: '断网、DNS、Wi-Fi 与内网访问',
  },
  远程接入: {
    label: '远程接入',
    value: '远程接入',
    color: '#7c5cf5',
    tone: 'pill-violet',
    icon: ShieldCheck,
    description: 'VPN、远程桌面与零信任接入',
  },
  硬件外设: {
    label: '硬件外设',
    value: '硬件外设',
    color: '#ec8d18',
    tone: 'pill-amber',
    icon: MonitorSmartphone,
    description: '显示器、打印机与终端外设',
  },
  账号权限: {
    label: '账号权限',
    value: '账号权限',
    color: '#e54866',
    tone: 'pill-rose',
    icon: KeyRound,
    description: '密码、登录与系统权限申请',
  },
  应用软件: {
    label: '应用软件',
    value: '应用软件',
    color: '#17a58d',
    tone: 'pill-teal',
    icon: AppWindow,
    description: '邮箱、浏览器与业务系统',
  },
  终端系统: {
    label: '终端系统',
    value: '终端系统',
    color: '#64748b',
    tone: 'pill-slate',
    icon: Laptop,
    description: '系统卡顿、蓝屏与终端环境',
  },
}

export const TICKET_STATUSES: TicketStatus[] = [
  'pending',
  'processing',
  'resolved',
  'closed',
]

export const ticketStatusMeta: Record<TicketStatus, Meta<TicketStatus>> = {
  pending: {
    label: '待处理',
    value: 'pending',
    tone: 'pill-amber',
    color: '#ee9b16',
    icon: Clock3,
    description: '等待受理与排查',
  },
  processing: {
    label: '处理中',
    value: 'processing',
    tone: 'pill-sky',
    color: '#2c9be6',
    icon: LoaderCircle,
    description: '正在定位与解决问题',
  },
  resolved: {
    label: '已解决',
    value: 'resolved',
    tone: 'pill-teal',
    color: '#0fb493',
    icon: CheckCircle2,
    description: '方案已填写，等待确认',
  },
  closed: {
    label: '已关闭',
    value: 'closed',
    tone: 'pill-slate',
    color: '#64748b',
    icon: LockKeyhole,
    description: '流程结束，不可再修改',
  },
}

export const TICKET_PRIORITIES: TicketPriority[] = ['P1', 'P2', 'P3', 'P4']

export const priorityMeta: Record<TicketPriority, Meta<TicketPriority>> = {
  P1: {
    label: '紧急',
    value: 'P1',
    tone: 'priority-p1',
    color: '#e94765',
    description: '业务中断，需立即处理',
  },
  P2: {
    label: '高',
    value: 'P2',
    tone: 'priority-p2',
    color: '#ee9b16',
    description: '影响较大，尽快处理',
  },
  P3: {
    label: '中',
    value: 'P3',
    tone: 'priority-p3',
    color: '#2c9be6',
    description: '局部影响，正常排期',
  },
  P4: {
    label: '低',
    value: 'P4',
    tone: 'priority-p4',
    color: '#0fb493',
    description: '咨询或优化类需求',
  },
}

export const vectorStatusMeta: Record<VectorStatus, Meta<VectorStatus>> = {
  pending: { label: '待索引', tone: 'pill-slate', icon: CircleDashed, value: 'pending' },
  indexing: { label: '索引构建中', tone: 'pill-sky', icon: LoaderCircle, value: 'indexing' },
  indexed: { label: '可被检索', tone: 'pill-teal', icon: CheckCircle2, value: 'indexed' },
  failed: { label: '索引失败', tone: 'pill-rose', icon: TriangleAlert, value: 'failed' },
  reindexing: { label: '重建索引中', tone: 'pill-sky', icon: LoaderCircle, value: 'reindexing' },
  deleting: { label: '删除中', tone: 'pill-slate', icon: XCircle, value: 'deleting' },
}

export const SOURCE_TYPE_LABEL: Record<string, string> = {
  text: '在线文本',
  md: 'Markdown',
  txt: '纯文本',
  pdf: 'PDF 文档',
}

export const TOOL_LABEL: Record<string, string> = {
  search_knowledge: '检索知识库',
  query_ticket: '查询工单详情',
  search_history_tickets: '检索历史工单',
}

export const ROLE_LABEL: Record<string, string> = {
  admin: '管理员',
  user: '普通用户',
}

export const PERMISSION_LABEL: Record<string, string> = {
  'ticket:create': '创建工单',
  'ticket:read': '查看工单（本人）',
  'ticket:read:any': '查看全部工单',
  'ticket:update': '修改工单',
  'ticket:transition': '流转 / 关闭工单',
  'ticket:delete': '软删除工单',
  'ticket:analyze': '触发 AI 分析',
  'knowledge:read': '查看知识库',
  'knowledge:write': '写入知识库',
  'knowledge:delete': '删除知识文档',
  'knowledge:reindex': '重建知识索引',
  'chat:use': '使用 AI 助手',
  'chat:read:any': '查看全部会话',
  'user:manage': '创建用户与分配角色',
}

export const ERROR_MESSAGE: Record<number, string> = {
  1001: '提交的内容不符合要求，请检查后重试',
  1002: '不支持该文件类型，仅支持 Markdown、TXT、PDF',
  1003: '文件超过大小限制',
  1004: '文件内容无法解析，请确认文件可正常打开',
  2001: '用户名或密码不正确',
  2002: '登录已过期，请重新登录',
  2003: '当前账号无权执行此操作',
  2004: '账号已被禁用，请联系管理员',
  2005: '登录凭据已失效，请重新登录',
  3001: '请求的资源不存在或已被删除',
  3002: '内容与已有数据冲突，请检查后重试',
  4001: '当前工单状态不允许执行此流转',
  4002: '已关闭的工单不可再修改',
  4003: '标记为已解决前，请填写处理方案',
  4004: '该工单已被删除',
  4005: '文档正在处理中，请稍后再试',
  5001: 'AI 模型响应超时，请稍后重试',
  5002: 'AI 输出格式异常，请稍后重试',
  5003: '知识检索失败，请稍后重试',
  5004: '工具调用失败，请稍后重试',
  5005: '向量库暂不可用，知识检索已降级',
  5006: 'Embedding 服务暂不可用，请检查模型配置',
  5007: '模型服务调用失败，请检查服务配置',
  5008: '对话上下文超过模型限制，请开启新对话',
  9000: '服务器开小差了，请稍后重试',
}
